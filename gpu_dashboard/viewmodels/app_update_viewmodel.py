"""VIEWMODEL – updating GPU Dashboard itself."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, pyqtSignal
from PyQt6.QtWidgets import QApplication

from .. import PROJECT_URL, UPDATE_REPO, __version__
from ..models import app_update
from ..services.settings import Settings
from .jobs import Background

USER_AGENT = f"gpu-dashboard/{__version__}"


@dataclass(frozen=True)
class AppUpdateState:
    level: str               # "good", "warning", "info", "critical", "busy"
    message: str
    can_install: bool = False
    new_version: str = ""
    notes: str = ""
    page_url: str = PROJECT_URL


class AppUpdateViewModel(QObject):
    stateChanged = pyqtSignal(object)     # AppUpdateState
    bannerChanged = pyqtSignal(str)       # '' for none
    restartReady = pyqtSignal()

    def __init__(self, settings: Settings,
                 fetch: Callable[[], app_update.Release | None] | None = None,
                 install_dir: Callable[[], object] = app_update.managed_install_dir,
                 parent: QObject | None = None):
        super().__init__(parent)
        self._settings = settings
        self._fetch = fetch or (lambda: app_update.fetch_latest(UPDATE_REPO, USER_AGENT))
        self._install_dir = install_dir
        self._background = Background()
        self._release: app_update.Release | None = None
        self._busy = False

    version = __version__
    project_url = PROJECT_URL
    releases_url = f"{PROJECT_URL}/releases" if PROJECT_URL else ""

    def install_confirmation(self) -> str:
        r = self._release
        if r is None:
            return ""
        return (f"GPU Dashboard {r.version} will be downloaded from the project's official "
                f"GitHub releases:\n\n{r.tarball_url}\n\n"
                "Its SHA-256 checksum is checked against the SHA256SUMS file published with "
                "the same release before anything is changed. No password is needed.\n\nContinue?")

    @property
    def auto_check(self) -> bool:
        return self._settings.check_app_updates

    def set_auto_check(self, on: bool):
        self._settings.check_app_updates = on

    def start(self):
        if self.auto_check:
            self.check()
        else:
            self.stateChanged.emit(AppUpdateState(
                "info", "Automatic checks are off. Click “Check now” to look for a new version."))

    def check(self):
        if self._busy:
            return
        if not UPDATE_REPO:
            self.stateChanged.emit(AppUpdateState(
                "info", "App updates aren't set up yet: this copy doesn't know which GitHub "
                        "project to check (UPDATE_REPO in gpu_dashboard/__init__.py)."))
            return
        self._busy = True
        self.stateChanged.emit(AppUpdateState("busy", "Looking for a new version…"))
        self._background.run(self._fetch, self._on_checked)

    def install(self):
        target = self._install_dir()
        if self._release is None or self._busy:
            return
        if target is None:
            self.stateChanged.emit(AppUpdateState(
                "info", "This copy wasn't installed with install.sh, so it can't update "
                        "itself. Download the new version from the project page.",
                new_version=self._release.version, page_url=self._release.page_url))
            return
        self._busy = True
        release = self._release
        self.stateChanged.emit(AppUpdateState("busy", f"Downloading version {release.version}…",
                                              new_version=release.version))
        self._background.run(lambda: app_update.install_release(release, target, USER_AGENT),
                             self._on_installed)

    def restart_app(self):
        env = dict(os.environ)
        root = self._install_dir()
        if root is not None:
            env["PYTHONPATH"] = str(root)
        qenv = QProcessEnvironment()
        for key, value in env.items():
            qenv.insert(key, value)
        process = QProcess()
        process.setProgram(sys.executable)
        process.setArguments(["-m", "gpu_dashboard"])
        process.setProcessEnvironment(qenv)
        process.startDetached()
        QApplication.quit()

    # ---- results -----------------------------------------------------------------

    def _on_checked(self, result):
        self._busy = False
        if isinstance(result, Exception):
            self.stateChanged.emit(AppUpdateState(
                "info", "Couldn't reach GitHub to check for a new version "
                        "(no internet, or no release published yet)."))
            return
        if result is None or not app_update.is_newer(result.version, __version__):
            self._release = None
            self.bannerChanged.emit("")
            self.stateChanged.emit(AppUpdateState("good", f"You have the latest version ({__version__})."))
            return
        self._release = result
        self.bannerChanged.emit(f"GPU Dashboard {result.version} is available")
        self.stateChanged.emit(AppUpdateState(
            "warning", f"Version {result.version} is available (you have {__version__}).",
            can_install=True, new_version=result.version, notes=result.notes,
            page_url=result.page_url))

    def _on_installed(self, result):
        self._busy = False
        if isinstance(result, Exception):
            self.stateChanged.emit(AppUpdateState(
                "critical", f"The update didn't install: {result}",
                can_install=True, new_version=self._release.version if self._release else ""))
            return
        self.bannerChanged.emit("")
        self.stateChanged.emit(AppUpdateState(
            "good", "Updated. Restart GPU Dashboard to start the new version."))
        self.restartReady.emit()
