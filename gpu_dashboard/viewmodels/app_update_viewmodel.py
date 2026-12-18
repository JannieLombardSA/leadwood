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

USER_AGENT = "gpu-dashboard/" + __version__
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppUpdateState:
    """The App updates card, ready to show."""

    level: str          # good, warning, info, critical or busy
    message: str
    can_install: bool = False
    notes: str = ""


class AppUpdateViewModel(QObject):
    """Checks GitHub for a new version and installs it."""

    stateChanged = pyqtSignal(object)     # AppUpdateState
    bannerChanged = pyqtSignal(str)       # '' for no banner
    restartReady = pyqtSignal()

    version = __version__
    project_url = PROJECT_URL
    releases_url = PROJECT_URL + "/releases" if PROJECT_URL else ""

    def __init__(self, context, parent=None):
        """Use the shared `context` (words, settings, update source)."""
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._downloader = app_update.Downloader(USER_AGENT)
        self._background = Background()
        self._release = None
        self._busy = False

    @property
    def auto_check(self):
        """Return True when the app checks for updates at start."""
        return self._c.settings.check_app_updates

    def set_auto_check(self, on):
        """Switch the start-up check on or off."""
        self._c.settings.check_app_updates = on

    def start(self):
        """Check now if the person allows checks at start."""
        if self.auto_check:
            self.check()
        else:
            self._emit("info", self._w.t("app_update.auto_off"))

    def check(self):
        """Ask GitHub for the latest version, in the background."""
        if self._busy:
            return
        if not UPDATE_REPO:
            self._emit("info", self._w.t("app_update.not_set_up"))
            return
        self._busy = True
        self._emit("busy", self._w.t("app_update.checking"))
        self._background.run(self._fetch, self._on_checked)

    def install_confirmation(self):
        """Return the "are you sure?" text naming the exact download."""
        if self._release is None:
            return ""
        return self._w.t("app_update.confirm",
                         version=self._release.version,
                         url=self._release.tarball_url)

    def install(self):
        """Download, verify and install the new version."""
        target = self._c.install_dir()
        if self._release is None or self._busy:
            return
        if target is None:
            self._emit("info", self._w.t("app_update.not_managed"))
            return
        self._busy = True
        release = self._release
        LOG.info("Installing app version %s from %s", release.version,
                 release.tarball_url)
        self._emit("busy", self._w.t("app_update.downloading",
                                     version=release.version))
        self._background.run(
            lambda: app_update.install_release(release, target,
                                               self._downloader),
            self._on_installed)

    def restart_app(self):
        """Start the new version and close this one."""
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
        """Return the latest Release from the configured source."""
        if self._c.fetch_release is not None:
            return self._c.fetch_release()
        return app_update.fetch_latest(UPDATE_REPO, self._downloader)

    def _on_checked(self, result):
        """Publish the outcome of an update check."""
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
        """Publish the outcome of an installation."""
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
        """Publish an AppUpdateState."""
        self.stateChanged.emit(AppUpdateState(level, message, can_install))
