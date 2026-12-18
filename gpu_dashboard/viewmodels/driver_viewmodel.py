"""VIEWMODEL – the NVIDIA driver: what's installed, whether there's an update,
and running the update."""

from __future__ import annotations

from dataclasses import dataclass, replace

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

from ..models.driver_backends import DriverBackend, InstalledDriver, PackageSource
from ..models.system import CommandResult, OsInfo, secure_boot_state
from ..services.process_runner import ProcessRunner
from .jobs import Background


@dataclass(frozen=True)
class DriverState:
    level: str                 # "good", "warning", "info", "critical", "busy"
    title: str
    message: str
    rows: tuple[tuple[str, str], ...]
    can_update: bool
    update_label: str = "Update driver"
    busy: bool = False


class DriverViewModel(QObject):
    stateChanged = pyqtSignal(object)        # DriverState
    bannerChanged = pyqtSignal(str)          # short text for the top banner, '' for none
    logCleared = pyqtSignal()
    logAppended = pyqtSignal(str)
    restartSuggested = pyqtSignal()

    def __init__(self, backend: DriverBackend, os_info: OsInfo, parent: QObject | None = None):
        super().__init__(parent)
        self._backend = backend
        self._os = os_info
        self._background = Background()
        self._driver = InstalledDriver()
        self._recommended = ""
        self._source: PackageSource | None = None
        self._up_to_date = False
        self._secure_boot = "…"
        self._has_cards = False
        self._updating = False
        self._checking = False
        self._state = DriverState("info", "Checking your driver…", "", (), False)

        self._checker = ProcessRunner(self)
        self._checker.finished.connect(self._on_check_finished)
        self._updater = ProcessRunner(self)
        self._updater.output.connect(self.logAppended)
        self._updater.finished.connect(self._on_update_finished)

    @property
    def is_updating(self) -> bool:
        return self._updating

    # ---- commands ------------------------------------------------------------

    def start(self):
        self._background.run(secure_boot_state, self._on_secure_boot)
        self.check_for_updates()

    def set_has_cards(self, has_cards: bool):
        if has_cards != self._has_cards:
            self._has_cards = has_cards
            self._emit(self._state)

    def check_for_updates(self):
        if self._checking or self._updating:
            return
        self._checking = True
        self._emit(replace(self._state, level="busy", title="Checking for driver updates…",
                           message="This takes a few seconds.", busy=True))
        self._background.run(self._backend.installed, self._on_installed)

    def update_confirmation(self) -> str | None:
        if self._backend.update_script(self._driver) is None:
            return None
        return (self._backend.update_description(self._driver) + "\n\n"
                + self._source_text() + "\n\n"
                "• Your desktop will ask for your password.\n"
                "• It can take several minutes. Don't switch off the computer.\n"
                "• You'll need to restart afterwards.\n\nContinue?")

    def start_update(self):
        script = self._backend.update_script(self._driver)
        if script is None or self._updating:
            return
        self._updating = True
        self.logCleared.emit()
        self._emit(replace(self._state, level="busy", title="Updating the driver…",
                           message="Waiting for your password. Keep this window open.",
                           busy=True))
        # pkexec shows the desktop's password dialog and runs the script as root.
        self._updater.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive",
                                       "sh", "-c", script])

    def restart_computer(self):
        QProcess.startDetached("systemctl", ["reboot"])

    # ---- results ---------------------------------------------------------------

    def _on_secure_boot(self, result):
        self._secure_boot = result.capitalize() if isinstance(result, str) else "Unknown"
        self._emit(replace(self._state, rows=self._rows()))

    def _on_installed(self, result):
        if isinstance(result, Exception):
            self._checking = False
            self._finish_check(CommandResult(1, ""), error=str(result))
            return
        self._driver = result
        command = self._backend.check_command()
        if command is None:
            self._finish_check(CommandResult(0, ""))
        else:
            self._checker.start(command[0], command[1:])

    def _on_check_finished(self, exit_code, output):
        self._finish_check(CommandResult(exit_code, output))

    def _finish_check(self, result: CommandResult, error: str = ""):
        self._checking = False
        if error:
            self._emit(DriverState("critical", "Couldn't check the driver", error,
                                   self._rows(), False))
            return
        check = self._backend.interpret_check(result, self._driver)
        self._recommended = check.recommended or self._recommended
        self._up_to_date = "up to date" in check.message.lower()
        can_update = self._can_update()
        if not self._backend.can_update:
            level, title = "info", "Updates not supported here yet"
        elif self._up_to_date:
            level, title = "good", "Your driver is up to date"
        elif can_update:
            level = "warning"
            title = "Driver update available" if self._driver.is_installed else "Install the NVIDIA driver"
        else:
            level, title = "info", "Nothing to update"
        label = "Update driver" if self._driver.is_installed else "Install driver"
        self._emit(DriverState(level, title, check.message, self._rows(), can_update, label))
        self.bannerChanged.emit(title if level == "warning" else "")
        self._look_up_source()

    def _on_update_finished(self, exit_code, output):
        self._updating = False
        rows = self._rows()
        if exit_code in (126, 127) and not output.strip():
            self._emit(DriverState("info", "Update cancelled",
                                   "The password wasn't entered, so nothing changed.",
                                   rows, self._can_update()))
            return
        busy = self._backend.busy_message(output)
        if busy:
            self._emit(DriverState("warning", "Another update is running", busy, rows,
                                   self._can_update()))
            return
        if exit_code != 0:
            self._emit(DriverState("critical", "The update didn't finish",
                                   "Open “Show details” to see what went wrong. "
                                   "Don't restart until you've read it.", rows, self._can_update()))
            return
        self.bannerChanged.emit("")
        self._up_to_date = True
        self._emit(DriverState("good", "Driver updated – restart to use it",
                               "The new driver starts working after a restart.", rows, False))
        self._background.run(self._backend.installed, self._on_installed_after_update)
        self.restartSuggested.emit()

    def _on_installed_after_update(self, result):
        if isinstance(result, InstalledDriver):
            self._driver = result
            self._emit(replace(self._state, rows=self._rows()))

    def _look_up_source(self):
        package = self._backend.target_package(self._driver, self._recommended)
        self._background.run(lambda: self._backend.package_source(package), self._on_source)

    def _on_source(self, result):
        if isinstance(result, PackageSource):
            self._source = result
            self._emit(replace(self._state, rows=self._rows()))

    def _source_text(self) -> str:
        s = self._source
        packaged = (s.packaged_by if s and s.packaged_by else self._backend.packaged_by) or "–"
        lines = ["Where the driver comes from:",
                 "• Made by NVIDIA",
                 f"• Packaged and signed by {packaged}",
                 f"• Downloaded from {s.where if s else self._backend.source}"]
        if s and s.package:
            lines.append(f"• Package: {s.package}")
        if s and s.note:
            lines.append(f"\n⚠ {s.note}")
        return "\n".join(lines)

    # ---- helpers -------------------------------------------------------------------

    def _can_update(self) -> bool:
        return (self._backend.can_update and self._has_cards and not self._updating
                and not self._up_to_date
                and self._backend.update_script(self._driver) is not None)

    def _rows(self) -> tuple[tuple[str, str], ...]:
        d = self._driver
        return (
            ("System", self._os.name),
            ("Update method", self._backend.label),
            ("Secure Boot", self._secure_boot),
            ("Installed", f"{d.package}  ({d.version})" if d.is_installed else "No NVIDIA driver package"),
            ("Newest release of it", d.available_version or "–"),
            ("Recommended for your card", self._recommended or "–"),
        ) + self._source_rows()

    def _source_rows(self) -> tuple[tuple[str, str], ...]:
        s = self._source
        packaged = (s.packaged_by if s and s.packaged_by else self._backend.packaged_by) or "–"
        rows = [("Driver made by", "NVIDIA"),
                ("Packaged and signed by", packaged),
                ("Downloaded from", s.where if s else "Looking up…")]
        rows.append(("Driver package", s.package if s and s.package else "–"))
        rows.append(("Source check", "–" if s is None else s.note or (
            "Official distribution source ✓" if s.official else "Couldn't confirm")))
        return tuple(rows)

    def _emit(self, state: DriverState):
        self._state = replace(state, can_update=state.can_update and self._can_update())
        self.stateChanged.emit(self._state)
