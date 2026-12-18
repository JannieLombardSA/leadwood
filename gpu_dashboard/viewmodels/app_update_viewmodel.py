"""VIEWMODEL: keeping GPU Dashboard itself up to date."""

import logging
import os
import sys
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, pyqtSignal
from PyQt6.QtWidgets import QApplication

from .. import PROJECT_URL, UPDATE_REPO, __version__
from ..models import app_update
from .jobs import Background

# GitHub asks every program to name itself; the version helps it count
# which versions are still in use.
USER_AGENT = "gpu-dashboard/" + __version__
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppUpdateState:
    """The App updates card, ready to show."""

    level: str          # good, warning, info, critical or busy
    message: str        # what the card says
    can_install: bool = False   # shows the Install update button
    notes: str = ""     # the new version's release notes, if any


class AppUpdateViewModel(QObject):
    """Checks GitHub for a new version and installs it."""

    stateChanged = pyqtSignal(object)     # AppUpdateState
    bannerChanged = pyqtSignal(str)       # '' for no banner
    restartReady = pyqtSignal()           # installed; offer a restart

    # Shown on the Settings page (version, project page, where updates
    # come from).
    version = __version__
    project_url = PROJECT_URL
    releases_url = PROJECT_URL + "/releases" if PROJECT_URL else ""

    def __init__(self, context, parent=None):
        """Set up the update checker; nothing runs until start().

        Arguments:
        context -- the shared AppContext
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._downloader = app_update.Downloader(USER_AGENT)
        self._background = Background()
        self._release = None    # the newer Release, if one was found
        self._busy = False      # checking or installing

    @property
    def auto_check(self):
        """Tell whether the app checks for updates at start.

        Returns:
        True or False.
        """
        return self._c.settings.check_app_updates

    def set_auto_check(self, on):
        """Switch the start-up check on or off.

        Arguments:
        on -- True to check at start
        """
        self._c.settings.check_app_updates = on

    def start(self):
        """Check now if the person allows checks at start."""
        if self.auto_check:
            self.check()
        else:
            self._emit("info", self._w.t("app_update.auto_off"))

    def check(self):
        """Ask GitHub for the newest version, in the background.

        Ignored while a check or installation is running. UPDATE_REPO
        is empty in copies built without an update source; then no
        check is made.
        """
        if self._busy:
            return
        if not UPDATE_REPO:
            self._emit("info", self._w.t("app_update.not_set_up"))
            return
        self._busy = True
        self._emit("busy", self._w.t("app_update.checking"))
        self._background.run(self._fetch, self._on_checked)

    def install_confirmation(self):
        """Write the "are you sure?" text, naming the exact download.

        Returns:
        The text, or '' when there is no newer version.
        """
        if self._release is None:
            return ""
        return self._w.t("app_update.confirm",
                         version=self._release.version,
                         url=self._release.tarball_url)

    def install(self):
        """Download, check and install the new version, in the background.

        Copies not installed by install.sh are never overwritten; the
        card says to update them the way they were installed.
        """
        target = self._c.install_dir()
        if self._release is None or self._busy:
            return
        if target is None:
            self._emit("info", self._w.t("app_update.not_managed"))
            return
        self._busy = True
        # Kept in a local name so the background work uses this release
        # even if another check changes self._release meanwhile.
        release = self._release
        LOG.info("Installing app version %s from %s", release.version,
                 release.tarball_url)
        self._emit("busy", self._w.t("app_update.downloading",
                                     version=release.version))
        self._background.run(
            lambda: app_update.install_release(release, target,
                                               self._downloader),
            self._on_installed)

    # ---- release notes ("What's new") --------------------------------

    def whats_new_pending(self):
        """Decide whether to show this version's release notes.

        Shown once after an update. A fresh install marks them as seen
        straight away: someone who just installed the app doesn't need
        to be told what changed.

        Returns:
        True if the notes should be offered now.
        """
        settings = self._c.settings
        if settings.last_seen_version == __version__:
            return False
        if settings.is_new or not self.whats_new_lines():
            self.mark_whats_new_seen()
            return False
        return True

    def whats_new_lines(self):
        """Give this version's release notes.

        Returns:
        The note lines; empty when this version has none.
        """
        return self._w.release_notes(__version__)

    def whats_new_text(self):
        """Write the release notes as one text, one bullet per line.

        Returns:
        The text.
        """
        return "\n".join(self._w.t("whats_new.bullet", line=line)
                         for line in self.whats_new_lines())

    def mark_whats_new_seen(self):
        """Remember that this version's notes were shown."""
        self._c.settings.last_seen_version = __version__

    def restart_app(self):
        """Start the new version and close this one.

        The new copy is started as a separate process, detached so it
        keeps running when this one quits.
        """
        environment = QProcessEnvironment.systemEnvironment()
        root = self._c.install_dir()
        if root is not None:
            environment.insert("PYTHONPATH", str(root))
        process = QProcess()
        process.setProgram(sys.executable)
        process.setArguments(["-m", "gpu_dashboard"])
        process.setProcessEnvironment(environment)
        process.setWorkingDirectory(os.path.expanduser("~"))
        process.startDetached()
        QApplication.quit()

    def _fetch(self):
        """Fetch the newest release (runs in the background).

        Returns:
        A Release or None; from the context's stand-in when tests or
        previews provide one, otherwise from GitHub.
        """
        if self._c.fetch_release is not None:
            return self._c.fetch_release()
        return app_update.fetch_latest(UPDATE_REPO, self._downloader)

    def _on_checked(self, result):
        """Show the outcome of an update check.

        Arguments:
        result -- a Release, None (no complete release), or an
                  Exception (GitHub couldn't be reached; not shown as
                  an error, because being offline is normal)
        """
        self._busy = False
        if isinstance(result, Exception):
            LOG.warning("App update check failed: %s", result)
            self._emit("info", self._w.t("app_update.unreachable"))
            return
        if result is None or not app_update.is_newer(result.version,
                                                     __version__):
            self._release = None
            self.bannerChanged.emit("")
            self._emit("good", self._w.t("app_update.latest",
                                         version=__version__))
            return
        self._release = result
        self.bannerChanged.emit(self._w.t("app_update.banner",
                                          version=result.version))
        self.stateChanged.emit(AppUpdateState(
            "warning", self._w.t("app_update.available",
                                 version=result.version,
                                 current=__version__),
            True, result.notes.strip()))

    def _on_installed(self, result):
        """Show the outcome of an installation.

        Arguments:
        result -- None on success; an UpdateError (a refused update,
                  with its own explanation) or another Exception
        """
        self._busy = False
        if isinstance(result, app_update.UpdateError):
            LOG.error("App update refused: %s", result.key)
            self._emit("critical", self._w.t(result.key), True)
            return
        if isinstance(result, Exception):
            LOG.error("App update failed: %s", result)
            self._emit("critical", self._w.t("app_update.error.other"),
                       True)
            return
        self.bannerChanged.emit("")
        self._emit("good", self._w.t("app_update.installed"))
        self.restartReady.emit()

    def _emit(self, level, message, can_install=False):
        """Send a state to the View.

        Arguments:
        level -- good, warning, info, critical or busy
        message -- what the card says
        can_install -- whether to show the Install button (True after
                       a failure, so the person can try again)
        """
        self.stateChanged.emit(AppUpdateState(level, message, can_install))
