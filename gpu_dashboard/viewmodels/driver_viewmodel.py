"""VIEWMODEL: one driver (NVIDIA or Mesa): what's installed, where it
comes from, whether there's an update, and running the update.

The flow: set_vendors() decides whether this driver matters on this
computer; if so, check_for_updates() reads the installed package (in
the background), runs the backend's check command, and then looks up
where the package would come from. start_update() runs the backend's
update script as root through pkexec, streaming its output to the log.
"""

import logging
from dataclasses import dataclass, replace

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

from ..models.driver_backends import InstalledDriver, PackageSource
from ..models.system import CommandResult
from ..services.process_runner import ProcessRunner
from .jobs import Background

# pkexec exits with 126 when the person cancels the password window
# and 127 when they aren't allowed; with no output, nothing ran.
PKEXEC_REFUSED = (126, 127)
# Which card makes each driver serves: the Driver page only shows a
# section for drivers this computer's cards use.
RELEVANT_VENDORS = {"nvidia": {"nvidia"}, "mesa": {"amd", "intel"}}
# How many lines of a failed update's output go into the log.
LOG_TAIL_LINES = 30
TITLES = {"nvidia": "driver.title.nvidia", "mesa": "driver.title.mesa"}
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class DriverState:
    """One driver section of the Driver page, ready to show."""

    title: str          # the section title, e.g. "NVIDIA driver"
    level: str          # good, warning, info, critical or busy
    heading: str        # the status card's heading
    message: str        # the status card's explanation
    rows: tuple         # ((label, value), ...) for the Details card
    can_update: bool    # whether the Update button may be pressed
    update_label: str   # "Update" or "Install"
    busy: bool = False  # True shows the moving progress bar


class DriverViewModel(QObject):
    """Checks and updates one kind of driver through its backend."""

    stateChanged = pyqtSignal(object)        # DriverState
    relevantChanged = pyqtSignal(bool)       # show or hide the section
    bannerChanged = pyqtSignal(str)          # '' for no banner
    logCleared = pyqtSignal()                # an update is starting
    logAppended = pyqtSignal(str)            # text the update printed
    restartSuggested = pyqtSignal()          # the update succeeded

    def __init__(self, context, backend, parent=None):
        """Set up the driver section; nothing runs until set_vendors().

        Arguments:
        context -- the shared AppContext
        backend -- this driver's backend for this distribution
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._backend = backend
        self._background = Background()
        self._driver = InstalledDriver()   # what's installed
        self._recommended = ""             # the distribution's choice
        self._source = None                # PackageSource, once known
        self._secure_boot = ""             # words, once known
        self._up_to_date = False
        self._started = False              # the first check has run
        self._relevant = False             # a card uses this driver
        self._checking = False
        self._updating = False
        self._state = self._make_state(("busy", "driver.checking", ""))
        self._checker = ProcessRunner(self)
        self._checker.finished.connect(self._on_check_finished)
        self._updater = ProcessRunner(self)
        self._updater.output.connect(self.logAppended)
        self._updater.finished.connect(self._on_update_finished)

    @property
    def kind(self):
        """Say which driver this is.

        Returns:
        "nvidia" or "mesa".
        """
        return self._backend.kind

    @property
    def is_updating(self):
        """Tell whether an update is running (the window won't close).

        Returns:
        True while it runs.
        """
        return self._updating

    @property
    def relevant(self):
        """Tell whether a card on this computer uses this driver.

        Returns:
        True or False.
        """
        return self._relevant

    def set_vendors(self, vendors):
        """Decide whether this driver matters on this computer.

        Called after every reading; the first time a matching card is
        seen, the Secure Boot state is read and the check starts.

        Arguments:
        vendors -- the set of card makes found, e.g. {"nvidia", "intel"}
        """
        relevant = bool(vendors & RELEVANT_VENDORS[self._backend.kind])
        if relevant != self._relevant:
            self._relevant = relevant
            self.relevantChanged.emit(relevant)
            self._emit(self._state)
        if relevant and not self._started:
            self._started = True
            self._background.run(self._c.secure_boot, self._on_secure_boot)
            self.check_for_updates()

    def check_for_updates(self):
        """Look up the installed driver, then check for an update.

        Ignored while a check or an update is already running.
        """
        if self._checking or self._updating:
            return
        self._checking = True
        self._emit(replace(self._state, level="busy", busy=True,
                           heading=self._w.t("driver.checking"),
                           message=self._w.t("driver.checking_detail")))
        self._background.run(self._backend.installed, self._on_installed)

    def update_confirmation(self):
        """Write the "are you sure?" text for the update.

        It says what will happen, where the download comes from (with
        any warning) and what to expect.

        Returns:
        The text, or '' when there is nothing to update.
        """
        if self._backend.update_script(self._driver) is None:
            return ""
        return "\n\n".join((
            self._w.message(self._backend.update_message(self._driver)),
            self._source_text(),
            self._w.t("confirm.steps")))

    def start_update(self):
        """Run the update as root through pkexec.

        pkexec shows the desktop's own password window; the app never
        sees the password.
        """
        script = self._backend.update_script(self._driver)
        if script is None or self._updating:
            return
        LOG.info("Starting %s driver update", self._backend.kind)
        self._updating = True
        self.logCleared.emit()
        self._emit(replace(self._state, level="busy", busy=True,
                           heading=self._w.t("driver.updating"),
                           message=self._w.t("driver.password")))
        # DEBIAN_FRONTEND=noninteractive stops apt from waiting for an
        # answer in a terminal nobody can see.
        self._updater.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive",
                                       "sh", "-c", script])

    def restart_computer(self):
        """Restart the computer (after the person agreed).

        startDetached keeps the restart going even as the app closes.
        """
        LOG.info("Restart requested after a driver update")
        QProcess.startDetached("systemctl", ["reboot"])

    # ---- results ------------------------------------------------------

    def _on_secure_boot(self, result):
        """Show the Secure Boot state once it is known.

        Arguments:
        result -- "enabled", "disabled", "unknown", or an Exception
        """
        state = result if isinstance(result, str) else "unknown"
        self._secure_boot = self._w.t("secure_boot." + state)
        self._emit(replace(self._state, rows=self._rows()))

    def _on_installed(self, result):
        """Take in the installed driver, then run the update check.

        Arguments:
        result -- an InstalledDriver, or an Exception if reading failed
        """
        if isinstance(result, Exception):
            LOG.error("Reading the installed driver failed: %s", result)
            self._finish_check(None)
            return
        self._driver = result
        command = self._backend.check_command()
        # Backends without a check command (Debian, Mesa on apt) only
        # compare installed and available versions, which are known.
        if command is None:
            self._finish_check(CommandResult(0, ""))
        else:
            self._checker.start(command[0], command[1:])

    def _on_check_finished(self, exit_code, output):
        """Take in the check command's result.

        Arguments:
        exit_code -- its exit code
        output -- everything it printed
        """
        self._finish_check(CommandResult(exit_code, output))

    def _finish_check(self, result):
        """Show the outcome of a check, then look up the source.

        Arguments:
        result -- the check command's CommandResult, or None when
                  reading the installed driver failed
        """
        self._checking = False
        if result is None:
            self._emit(self._make_state(
                ("critical", "driver.check_failed", "")))
            return
        check = self._backend.interpret_check(result, self._driver)
        # Keep an earlier recommendation if this check gave none.
        self._recommended = check.recommended or self._recommended
        self._up_to_date = check.up_to_date
        LOG.info("%s driver check: %s", self._backend.kind,
                 check.message.key)
        level, heading = self._outcome(check)
        self._emit(self._make_state(
            (level, heading, self._w.message(check.message))))
        # Only "an update is available" deserves the bar at the top of
        # every page.
        show = level == "warning" and self._relevant
        self.bannerChanged.emit(self._w.t(heading) if show else "")
        self._look_up_source()

    def _outcome(self, check):
        """Turn a CheckResult into the status card's level and heading.

        Arguments:
        check -- the CheckResult

        Returns:
        (level, heading words key).
        """
        if not self._backend.can_update:
            return "info", "driver.unsupported"
        if check.up_to_date:
            return "good", "driver.up_to_date"
        if self._can_update():
            if self._driver.is_installed:
                return "warning", "driver.update_available"
            return "warning", "driver.install_available"
        return "info", "driver.nothing_to_do"

    def _on_update_finished(self, exit_code, output):
        """Show how the update went.

        Arguments:
        exit_code -- the update's exit code (0 is success)
        output -- everything it printed
        """
        self._updating = False
        LOG.info("%s driver update ended with code %s",
                 self._backend.kind, exit_code)
        if exit_code in PKEXEC_REFUSED and not output.strip():
            self._emit(self._make_state((
                "info", "driver.cancelled",
                self._w.t("driver.cancelled_detail"))))
            return
        busy = self._backend.busy_key(output)
        if busy:
            self._emit(self._make_state(
                ("warning", "driver.busy", self._w.t(busy))))
            return
        if exit_code != 0:
            # The end of the update's output usually says what failed.
            LOG.error("%s driver update failed with code %s; last "
                      "output:\n%s", self._backend.kind, exit_code,
                      "\n".join(output.splitlines()[-LOG_TAIL_LINES:]))
            self._emit(self._make_state((
                "critical", "driver.failed",
                self._w.t("driver.failed_detail"))))
            return
        self._up_to_date = True
        self.bannerChanged.emit("")
        self._emit(self._make_state((
            "good", "driver.updated",
            self._w.t("driver.updated_detail"))))
        # Read the installed version again, so the page shows the new
        # one.
        self._background.run(self._backend.installed, self._on_refreshed)
        self.restartSuggested.emit()

    def _on_refreshed(self, result):
        """Show the driver as installed after an update.

        Arguments:
        result -- an InstalledDriver, or an Exception (then ignored)
        """
        if isinstance(result, InstalledDriver):
            self._driver = result
            self._emit(replace(self._state, rows=self._rows()))

    def _look_up_source(self):
        """Find where the driver package comes from, in the background."""
        # The package that would download: Ubuntu's recommended one
        # can differ from the installed one.
        package = self._backend.target_package(self._driver,
                                               self._recommended)
        self._background.run(lambda: self._backend.package_source(package),
                             self._on_source)

    def _on_source(self, result):
        """Show the package source once it is known.

        Arguments:
        result -- a PackageSource, or an Exception (then ignored)
        """
        if isinstance(result, PackageSource):
            self._source = result
            self._emit(replace(self._state, rows=self._rows()))

    # ---- helpers ------------------------------------------------------

    def _can_update(self):
        """Decide whether the Update button may be pressed.

        Returns:
        True only when the backend supports updates, a card uses this
        driver, nothing is running, the driver isn't already up to
        date, and there is a command to run.
        """
        return (self._backend.can_update and self._relevant
                and not self._updating and not self._up_to_date
                and self._backend.update_script(self._driver) is not None)

    def _make_state(self, outcome):
        """Build a DriverState.

        Arguments:
        outcome -- (level, heading words key, message text), passed as
                   one value to keep to three arguments

        Returns:
        The DriverState.
        """
        level, heading, text = outcome
        label = ("driver.update" if self._driver.is_installed
                 else "driver.install")
        return DriverState(self._w.t(TITLES[self._backend.kind]), level,
                           self._w.t(heading), text, self._rows(),
                           self._can_update(), self._w.t(label))

    def _emit(self, state):
        """Send a state to the View.

        The button and busy flags are worked out again here, so every
        state sent agrees with what is actually running.

        Arguments:
        state -- the DriverState to send
        """
        self._state = replace(state, can_update=self._can_update(),
                              busy=state.busy or self._checking
                              or self._updating)
        self.stateChanged.emit(self._state)

    def _rows(self):
        """Build the Details card's rows.

        Returns:
        ((label, value), ...); an unknown value shows a dash.
        """
        w = self._w
        d = self._driver
        installed = (w.t("driver.installed_value", package=d.package,
                         version=d.version) if d.is_installed
                     else w.t("driver.none_installed"))
        rows = [
            ("driver.row.system", self._c.os_info.name),
            ("driver.row.method", w.t(self._backend.label_key)),
            ("driver.row.secure_boot", self._secure_boot),
            ("driver.row.installed", installed),
            ("driver.row.newest", d.available_version),
            ("driver.row.recommended", self._recommended),
        ] + self._source_rows()
        return tuple((w.t(label), value or w.t("value.none"))
                     for label, value in rows)

    def _source_rows(self):
        """Build the rows that say where the driver comes from.

        Returns:
        A list of (label key, value); "looking up" until the source
        is known.
        """
        w = self._w
        s = self._source
        if s is None:
            return [("source.row.from", w.t("source.looking_up"))]
        return [
            ("source.row.maker", w.t(s.maker_key)),
            ("source.row.packager", s.packager_key and w.t(s.packager_key)),
            ("source.row.from", self._where(s)),
            ("source.row.package", s.package),
            ("source.row.check", self._check_text(s)),
        ]

    def _where(self, source):
        """Write where a package downloads from.

        Arguments:
        source -- the PackageSource

        Returns:
        "server (section)", the server or repository alone, or
        "unknown".
        """
        if not source.location:
            return self._w.t("source.unknown")
        if source.section:
            return self._w.t("source.where", location=source.location,
                             section=source.section)
        return source.location

    def _check_text(self, source):
        """Write the Source check line.

        Arguments:
        source -- the PackageSource

        Returns:
        Its warning if it has one; otherwise "official" or "couldn't
        confirm".
        """
        if source.note is not None:
            return self._w.message(source.note)
        if source.official:
            return self._w.t("source.official")
        return self._w.t("source.unconfirmed")

    def _source_text(self):
        """Write the "where it comes from" part of the confirmation.

        Returns:
        Several lines; a line whose value is unknown is left out.
        """
        w = self._w
        s = self._source or PackageSource("", maker_key=self._backend
                                          .maker_key)
        lines = [w.t("confirm.source.title"),
                 w.t("confirm.source.maker", maker=w.t(s.maker_key)),
                 s.packager_key and w.t("confirm.source.packager",
                                        packager=w.t(s.packager_key)),
                 w.t("confirm.source.from", where=self._where(s)),
                 s.package and w.t("confirm.source.package",
                                   package=s.package),
                 s.note is not None and w.t("confirm.source.warning",
                                            note=w.message(s.note))]
        return "\n".join(line for line in lines if line)
