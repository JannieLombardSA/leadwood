"""VIEWMODEL – everything the window shows, ready to display, plus the actions
its buttons call.

The View only listens to these signals and calls these methods. It never
reads hardware, runs commands or decides what a message should say. That
logic all lives here and in the models, so it can be tested without a window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import QObject, QProcess, QRunnable, QThreadPool, QTimer, pyqtSignal

from ..models.driver_backends import DriverBackend, InstalledDriver
from ..models.gpu import GpuInfo, GpuService
from ..models.system import CommandResult, OsInfo, secure_boot_state
from ..services.process_runner import ProcessRunner

REFRESH_MS = 3000


# ----------------------------------------------------- display-ready data ---

@dataclass(frozen=True)
class GpuCard:
    """One card as the View shows it: a title and (label, value) rows."""
    key: str
    title: str
    rows: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class DriverPanel:
    system: str = "…"
    method: str = "…"
    secure_boot: str = "…"
    installed: str = "…"
    available: str = "…"
    recommended: str = "Click “Check for updates”"


def gpu_to_card(number: int, gpu: GpuInfo) -> GpuCard:
    rows: list[tuple[str, str]] = [("Model", gpu.name)]
    driver_names = {"nvidia": "NVIDIA driver", "nouveau": "nouveau (basic open-source driver)",
                    "none": "none loaded"}
    rows.append(("Driver in use", driver_names.get(gpu.kernel_driver, gpu.kernel_driver)))
    if gpu.driver_version:
        rows.append(("Driver version", gpu.driver_version))
    if gpu.memory_total_mib is not None:
        used = f"{gpu.memory_used_mib:,}" if gpu.memory_used_mib is not None else "?"
        rows.append(("Video memory", f"{used} of {gpu.memory_total_mib:,} MiB in use"))
    if gpu.temperature_c is not None:
        rows.append(("Temperature", f"{gpu.temperature_c} °C"))
    if gpu.utilisation_pct is not None:
        rows.append(("GPU load", f"{gpu.utilisation_pct} %"))
    if gpu.power_w is not None:
        limit = f" (limit {gpu.power_limit_w:.0f} W)" if gpu.power_limit_w else ""
        rows.append(("Power draw", f"{gpu.power_w:.1f} W{limit}"))
    if gpu.core_clock_mhz is not None:
        rows.append(("Core clock", f"{gpu.core_clock_mhz:,} MHz"))
    if gpu.memory_clock_mhz is not None:
        rows.append(("Memory clock", f"{gpu.memory_clock_mhz:,} MHz"))
    if gpu.pstate:
        rows.append(("Performance state", f"{gpu.pstate}  (P0 = full speed, P8 = idle)"))
    if gpu.vbios:
        rows.append(("VBIOS", gpu.vbios))
    if not gpu.live:
        if gpu.kernel_driver == "nvidia":
            rows.append(("Live figures", "Off – tick “Live figures” to see them"))
        else:
            rows.append(("Live figures", "Need the NVIDIA driver – click “Update driver”"))
    rows.append(("PCI slot", gpu.slot))
    return GpuCard(gpu.slot, f"Card {number}", tuple(rows))


# ------------------------------------------------------- background jobs ---

class _JobSignals(QObject):
    done = pyqtSignal(object)


class _Job(QRunnable):
    """Runs a slow function off the main thread so the window never freezes."""

    def __init__(self, fn: Callable[[], object]):
        super().__init__()
        self.fn = fn
        self.signals = _JobSignals()

    def run(self):
        try:
            result = self.fn()
        except Exception as error:      # report, don't crash the app
            result = error
        self.signals.done.emit(result)


# ------------------------------------------------------------ viewmodel ---

class MainViewModel(QObject):
    cardsChanged = pyqtSignal(list)            # list[GpuCard]
    driverChanged = pyqtSignal(object)         # DriverPanel
    statusChanged = pyqtSignal(str)
    updatingChanged = pyqtSignal(bool)
    checkingChanged = pyqtSignal(bool)
    canUpdateChanged = pyqtSignal(bool)
    logCleared = pyqtSignal()
    logAppended = pyqtSignal(str)
    restartSuggested = pyqtSignal()

    def __init__(self, gpu_service: GpuService, backend: DriverBackend, os_info: OsInfo,
                 secure_boot: Callable[[], str] = secure_boot_state,
                 parent: QObject | None = None):
        super().__init__(parent)
        self._gpus = gpu_service
        self._backend = backend
        self._os = os_info
        self._secure_boot = secure_boot
        self._pool = QThreadPool.globalInstance()
        self._jobs: set[_Job] = set()
        self._reading_gpus = False
        self._live = True
        self._driver = InstalledDriver()
        self._panel = DriverPanel()
        self._has_cards = False
        self._updating = False

        self._checker = ProcessRunner(self)
        self._checker.finished.connect(self._on_check_finished)
        self._updater = ProcessRunner(self)
        self._updater.output.connect(self.logAppended)
        self._updater.finished.connect(self._on_update_finished)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_cards)

    # ---- state the View may ask for ------------------------------------

    @property
    def is_updating(self) -> bool:
        return self._updating

    @property
    def live_figures(self) -> bool:
        return self._live

    # ---- commands --------------------------------------------------------

    def start(self):
        """Call once the View is connected."""
        self._panel = DriverPanel(system=self._os.name, method=self._backend.label,
                                  secure_boot=self._secure_boot().capitalize())
        self.driverChanged.emit(self._panel)
        self.refresh()
        self._timer.start(REFRESH_MS)

    def refresh(self):
        self.refresh_cards()
        self.refresh_driver()

    def set_live_figures(self, on: bool):
        self._live = on
        self.refresh_cards()

    def refresh_cards(self):
        if self._reading_gpus:              # previous read still busy: skip this tick
            return
        self._reading_gpus = True
        live = self._live
        self._submit(lambda: self._gpus.read(live=live), self._on_cards_read)

    def refresh_driver(self):
        self._submit(self._backend.installed, self._on_driver_read)

    def check_for_updates(self):
        command = self._backend.check_command()
        if command is None:
            self.statusChanged.emit(
                self._backend.interpret_check(CommandResult(0, ""), self._driver).message)
            self.refresh_driver()
            return
        self.checkingChanged.emit(True)
        self.statusChanged.emit("Checking… (this takes a few seconds)")
        self._checker.start(command[0], command[1:])

    def update_confirmation(self) -> str | None:
        """Text for the 'are you sure?' question, or None if updating isn't possible."""
        if self._backend.update_script(self._driver) is None:
            return None
        return (self._backend.update_description(self._driver) + "\n\n"
                "• Your desktop will ask for your password.\n"
                "• It can take several minutes. Don't switch off the computer.\n"
                "• You'll need to restart afterwards.\n\nContinue?")

    def start_update(self):
        script = self._backend.update_script(self._driver)
        if script is None or self._updating:
            return
        self._set_updating(True)
        self.logCleared.emit()
        self.statusChanged.emit("Waiting for your password…")
        # pkexec shows the desktop's password dialog and runs the script as root.
        self._updater.start("pkexec", ["env", "DEBIAN_FRONTEND=noninteractive",
                                       "sh", "-c", script])

    def restart_computer(self):
        QProcess.startDetached("systemctl", ["reboot"])

    # ---- results coming back ---------------------------------------------

    def _submit(self, fn, on_done):
        job = _Job(fn)
        self._jobs.add(job)

        def finish(result, job=job):
            self._jobs.discard(job)
            on_done(result)

        job.signals.done.connect(finish)
        self._pool.start(job)

    def _on_cards_read(self, result):
        self._reading_gpus = False
        if isinstance(result, Exception):
            self.statusChanged.emit(f"Couldn't read the graphics card: {result}")
            return
        self._has_cards = bool(result)
        self.cardsChanged.emit([gpu_to_card(i, g) for i, g in enumerate(result, start=1)])
        self._emit_can_update()

    def _on_driver_read(self, result):
        if isinstance(result, Exception):
            self.statusChanged.emit(f"Couldn't read the driver details: {result}")
            return
        self._driver = result
        if result.is_installed:
            installed = f"{result.package}  (version {result.version})"
            available = result.available_version or "unknown"
        else:
            installed = "No NVIDIA driver package installed"
            available = "–"
        self._panel = DriverPanel(self._panel.system, self._panel.method,
                                  self._panel.secure_boot, installed, available,
                                  self._panel.recommended)
        self.driverChanged.emit(self._panel)
        self._emit_can_update()

    def _on_check_finished(self, exit_code, output):
        self.checkingChanged.emit(False)
        check = self._backend.interpret_check(CommandResult(exit_code, output), self._driver)
        if check.recommended:
            self._panel = DriverPanel(self._panel.system, self._panel.method,
                                      self._panel.secure_boot, self._panel.installed,
                                      self._panel.available, check.recommended)
            self.driverChanged.emit(self._panel)
        self.statusChanged.emit(check.message)
        self._emit_can_update()

    def _on_update_finished(self, exit_code, output):
        self._set_updating(False)
        if exit_code in (126, 127) and not output.strip():
            self.statusChanged.emit("Cancelled – the password wasn't entered.")
            return
        busy = self._backend.busy_message(output)
        if busy:
            self.statusChanged.emit(busy)
            return
        if exit_code != 0:
            self.statusChanged.emit("Something went wrong – the log below says what. "
                                    "Don't restart until you've read it.")
            return
        self.refresh_driver()
        self.statusChanged.emit("Done. Restart the computer to start using the new driver.")
        self.restartSuggested.emit()

    # ---- helpers ---------------------------------------------------------

    def _set_updating(self, value: bool):
        self._updating = value
        self.updatingChanged.emit(value)
        self._emit_can_update()

    def _emit_can_update(self):
        possible = (self._backend.can_update and self._has_cards and not self._updating
                    and self._backend.update_script(self._driver) is not None)
        self.canUpdateChanged.emit(possible)
