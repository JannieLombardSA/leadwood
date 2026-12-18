"""VIEWMODEL: one driver (NVIDIA or Mesa): what's installed, where it
comes from, whether there's an update, and running the update."""

import logging
from dataclasses import dataclass, replace

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

from ..models.driver_backends import InstalledDriver, PackageSource
from ..models.system import CommandResult
from ..services.process_runner import ProcessRunner
from .jobs import Background

PKEXEC_REFUSED = (126, 127)
RELEVANT_VENDORS = {"nvidia": {"nvidia"}, "mesa": {"amd", "intel"}}
TITLES = {"nvidia": "driver.title.nvidia", "mesa": "driver.title.mesa"}
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class DriverState:
    """One driver section of the Driver page, ready to show."""

    title: str
    level: str          # good, warning, info, critical or busy
    heading: str
    message: str
    rows: tuple
    can_update: bool
    update_label: str
    busy: bool = False


class DriverViewModel(QObject):
    """Checks and updates one kind of driver through its backend."""

    stateChanged = pyqtSignal(object)        # DriverState
    relevantChanged = pyqtSignal(bool)
    bannerChanged = pyqtSignal(str)          # '' for no banner
    logCleared = pyqtSignal()
    logAppended = pyqtSignal(str)
    restartSuggested = pyqtSignal()

    def __init__(self, context, backend, parent=None):
        """Use the shared `context` and this driver's `backend`."""
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._backend = backend
        self._background = Background()
        self._driver = InstalledDriver()
        self._recommended = ""
        self._source = None
        self._secure_boot = ""
        self._up_to_date = False
        self._started = False
        self._relevant = False
        self._checking = False
        self._updating = False
        self._state = self._make_state(("busy", "driver.checking", ""))
        self._checker = ProcessRunner(self)
        self._checker.finished.connect(self._on_check_finished)
        self._updater = ProcessRunner(self)
        self._updater.output.connect(self.logAppended)
        self._updater.finished.connect(self._on_update_finished)

    @property
    def is_updating(self):
        """Return True while an update is running."""
        return self._updating

    @property
    def relevant(self):
        """Return True when a card on this computer uses this driver."""
        return self._relevant

    def set_vendors(self, vendors):
        """Show this driver only if a card of a matching make exists."""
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
        """Look up the installed driver, then check for an update."""
        if self._checking or self._updating:
            return
        self._checking = True
        self._emit(replace(self._state, level="busy", busy=True,
                           heading=self._w.t("driver.checking"),
                           message=self._w.t("driver.checking_detail")))
        self._background.run(self._backend.installed, self._on_installed)

    def update_confirmation(self):
        """Return the "are you sure?" text, or '' if updating can't run."""
        if self._backend.update_script(self._driver) is None:
            return ""
        return "\n\n".join((
            self._w.message(self._backend.update_message(self._driver)),
            self._source_text(),
            self._w.t("confirm.steps")))

    def start_update(self):
        """Run the update as root through pkexec."""
        script = self._backend.update_script(self._driver)
        if script is None or self._updating:
            return
        LOG.info("Starting %s driver update", self._backend.kind)
        self._updating = True
        self.logCleared.emit()
        self._emit(replace(self._state, level="busy", busy=True,
                           heading=self._w.t("driver.updating"),
                           message=self._w.t("driver.password")))
        self._updater.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive",
                                       "sh", "-c", script])

    def restart_computer(self):
        """Restart the computer."""
        LOG.info("Restart requested after a driver update")
        QProcess.startDetached("systemctl", ["reboot"])

    # ---- results ------------------------------------------------------

    def _on_secure_boot(self, result):
        """Store the Secure Boot state once it's known."""
        state = result if isinstance(result, str) else "unknown"
        self._secure_boot = self._w.t("secure_boot." + state)
        self._emit(replace(self._state, rows=self._rows()))

    def _on_installed(self, result):
        """Store the installed driver, then run the update check."""
        if isinstance(result, Exception):
            LOG.error("Reading the installed driver failed: %s", result)
            self._finish_check(None)
            return
        self._driver = result
        command = self._backend.check_command()
        if command is None:
            self._finish_check(CommandResult(0, ""))
        else:
            self._checker.start(command[0], command[1:])

    def _on_check_finished(self, exit_code, output):
        """Turn the check command's output into the driver state."""
        self._finish_check(CommandResult(exit_code, output))

    def _finish_check(self, result):
        """Publish the outcome of a check (None: it failed)."""
        self._checking = False
        if result is None:
            self._emit(self._make_state(
                ("critical", "driver.check_failed", "")))
            return
        check = self._backend.interpret_check(result, self._driver)
        self._recommended = check.recommended or self._recommended
        self._up_to_date = check.up_to_date
        LOG.info("%s driver check: %s", self._backend.kind,
                 check.message.key)
        level, heading = self._outcome(check)
        self._emit(self._make_state(
            (level, heading, self._w.message(check.message))))
        show = level == "warning" and self._relevant
        self.bannerChanged.emit(self._w.t(heading) if show else "")
        self._look_up_source()

    def _outcome(self, check):
        """Return (level, heading key) for a CheckResult."""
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
        """Publish the outcome of an update."""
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
            self._emit(self._make_state((
                "critical", "driver.failed",
                self._w.t("driver.failed_detail"))))
            return
        self._up_to_date = True
        self.bannerChanged.emit("")
        self._emit(self._make_state((
            "good", "driver.updated",
            self._w.t("driver.updated_detail"))))
        self._background.run(self._backend.installed, self._on_refreshed)
        self.restartSuggested.emit()

    def _on_refreshed(self, result):
        """Store the driver as installed after an update."""
        if isinstance(result, InstalledDriver):
            self._driver = result
            self._emit(replace(self._state, rows=self._rows()))

    def _look_up_source(self):
        """Find where the driver package comes from, in the background."""
        package = self._backend.target_package(self._driver,
                                               self._recommended)
        self._background.run(lambda: self._backend.package_source(package),
                             self._on_source)

    def _on_source(self, result):
        """Store the package source once it's known."""
        if isinstance(result, PackageSource):
            self._source = result
            self._emit(replace(self._state, rows=self._rows()))

    # ---- helpers ------------------------------------------------------

    def _can_update(self):
        """Return True when the Update button may be pressed."""
        return (self._backend.can_update and self._relevant
                and not self._updating and not self._up_to_date
                and self._backend.update_script(self._driver) is not None)

    def _make_state(self, outcome):
        """Return a DriverState for (level, heading key, message text)."""
        level, heading, text = outcome
        label = ("driver.update" if self._driver.is_installed
                 else "driver.install")
        return DriverState(self._w.t(TITLES[self._backend.kind]), level,
                           self._w.t(heading), text, self._rows(),
                           self._can_update(), self._w.t(label))

    def _emit(self, state):
        """Publish `state` with the Update button's current rule."""
        self._state = replace(state, can_update=self._can_update(),
                              busy=state.busy or self._checking
                              or self._updating)
        self.stateChanged.emit(self._state)

    def _rows(self):
        """Return the (label, value) rows of the Details card."""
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
        """Return the rows that say where the driver comes from."""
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
        """Return "server (section)" for a PackageSource."""
        if not source.location:
            return self._w.t("source.unknown")
        if source.section:
            return self._w.t("source.where", location=source.location,
                             section=source.section)
        return source.location

    def _check_text(self, source):
        """Return the Source check line for a PackageSource."""
        if source.note is not None:
            return self._w.message(source.note)
        if source.official:
            return self._w.t("source.official")
        return self._w.t("source.unconfirmed")

    def _source_text(self):
        """Return the "where it comes from" block of the confirmation."""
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
