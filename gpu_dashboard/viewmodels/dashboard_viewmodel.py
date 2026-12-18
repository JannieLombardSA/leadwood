"""VIEWMODEL – the live dashboard: header, stat tiles with history, details and
programs. Everything is turned into ready-to-show text here, so the View only
draws."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..models.gpu import GpuInfo, GpuService
from ..models.system import OsInfo, prime_mode
from ..services.settings import Settings
from .jobs import Background

HISTORY_SECONDS = 180


# --------------------------------------------------------- display types ---

@dataclass(frozen=True)
class Status:
    level: str          # "good", "warning", "serious", "critical"
    label: str


@dataclass(frozen=True)
class Tile:
    key: str
    title: str
    value: str                       # big number, e.g. "46"
    unit: str                        # e.g. "°C"
    caption: str                     # small line under the value
    history: tuple[float | None, ...] = ()
    y_min: float = 0
    y_max: float = 100
    tooltip_unit: str = ""
    progress: float | None = None    # 0–1 for a bar, None for none
    status: Status | None = None
    available: bool = True


@dataclass(frozen=True)
class Header:
    title: str
    subtitle: str
    badges: tuple[str, ...]


@dataclass(frozen=True)
class DetailGroup:
    title: str
    rows: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ProcessRow:
    name: str
    pid: str
    kind: str
    memory: str
    path: str


@dataclass(frozen=True)
class DashboardState:
    gpu_names: tuple[str, ...]
    selected: int
    header: Header
    tiles: tuple[Tile, ...]
    performance_note: str
    details: tuple[DetailGroup, ...]
    processes: tuple[ProcessRow, ...]
    processes_note: str
    live: bool


# ---------------------------------------------------------- formatting ---

def _n(value, digits=0, unit="") -> str:
    if value is None:
        return "–"
    text = f"{value:,.{digits}f}"
    return f"{text} {unit}".strip()


def temperature_status(temp: int | None, slowdown: int | None) -> Status | None:
    if temp is None:
        return None
    limit = slowdown or 90
    if temp >= limit:
        return Status("critical", "Throttling")
    if temp >= limit - 5:
        return Status("serious", "Hot")
    if temp >= limit - 15:
        return Status("warning", "Warm")
    return Status("good", "Normal")


def performance_note(gpu: GpuInfo) -> str:
    if not gpu.live:
        return ""
    reasons = [r for r in gpu.clock_reasons if not r.startswith("Idle")]
    if reasons:
        return "Running below full speed because: " + "; ".join(reasons) + "."
    if gpu.clock_reasons:
        return "The GPU is idle and has slowed down to save power. That's normal."
    if gpu.util_gpu is not None and gpu.util_gpu > 0:
        return "The GPU can run at full speed – nothing is holding it back."
    return ""


@dataclass
class _History:
    temp: deque = field(default_factory=deque)
    load: deque = field(default_factory=deque)
    memory: deque = field(default_factory=deque)
    power: deque = field(default_factory=deque)
    clock: deque = field(default_factory=deque)
    fan: deque = field(default_factory=deque)


# ---------------------------------------------------------- viewmodel ---

class DashboardViewModel(QObject):
    stateChanged = pyqtSignal(object)        # DashboardState, or None when no NVIDIA card
    errorChanged = pyqtSignal(str)

    def __init__(self, gpu_service: GpuService, os_info: OsInfo, settings: Settings,
                 parent: QObject | None = None):
        super().__init__(parent)
        self._service = gpu_service
        self._os = os_info
        self._settings = settings
        self._background = Background()
        self._reading = False
        self._gpus: list[GpuInfo] = []
        self._selected = 0
        self._history: dict[str, _History] = {}
        self._prime = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    # ---- properties --------------------------------------------------------

    @property
    def live(self) -> bool:
        return self._settings.live_figures

    @property
    def refresh_seconds(self) -> int:
        return self._settings.refresh_seconds

    @property
    def gpus(self) -> list[GpuInfo]:
        return list(self._gpus)

    # ---- commands -----------------------------------------------------------

    def start(self):
        self._background.run(prime_mode, self._on_prime)
        self.refresh()
        self._timer.start(self.refresh_seconds * 1000)

    def refresh(self):
        if self._reading:
            return
        self._reading = True
        live = self.live
        self._background.run(lambda: self._service.read(live=live), self._on_read)

    def select(self, index: int):
        self._selected = index
        self._publish()

    def set_live(self, on: bool):
        self._settings.live_figures = on
        self.refresh()

    def set_refresh_seconds(self, seconds: int):
        self._settings.refresh_seconds = seconds
        self._timer.start(self.refresh_seconds * 1000)

    def report_text(self) -> str:
        """A plain-text summary for pasting into a forum post or bug report."""
        state = self._build_state()
        if state is None:
            return "No NVIDIA graphics card found."
        lines = [f"{state.header.title}", state.header.subtitle, ""]
        for group in state.details:
            lines.append(f"[{group.title}]")
            lines += [f"  {label}: {value}" for label, value in group.rows]
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    # ---- results -----------------------------------------------------------

    def _on_prime(self, result):
        if isinstance(result, str):
            self._prime = result
            self._publish()

    def _on_read(self, result):
        self._reading = False
        if isinstance(result, Exception):
            self.errorChanged.emit(f"Couldn't read the graphics card: {result}")
            return
        self.errorChanged.emit("")
        self._gpus = result
        self._selected = min(self._selected, max(0, len(result) - 1))
        keep = max(10, HISTORY_SECONDS // self.refresh_seconds)
        for gpu in result:
            h = self._history.setdefault(gpu.slot, _History())
            for buf, value in ((h.temp, gpu.temp), (h.load, gpu.util_gpu),
                               (h.memory, gpu.mem_used), (h.power, gpu.power),
                               (h.clock, gpu.clk_gr), (h.fan, gpu.fan)):
                buf.append(value if gpu.live else None)
                while len(buf) > keep:
                    buf.popleft()
        self._publish()

    def _publish(self):
        self.stateChanged.emit(self._build_state())

    # ---- building the display state -------------------------------------------

    def _build_state(self) -> DashboardState | None:
        if not self._gpus:
            return None
        gpu = self._gpus[self._selected]
        h = self._history.get(gpu.slot, _History())
        return DashboardState(
            gpu_names=tuple(g.name for g in self._gpus),
            selected=self._selected,
            header=self._header(gpu),
            tiles=self._tiles(gpu, h),
            performance_note=performance_note(gpu),
            details=self._details(gpu),
            processes=tuple(ProcessRow(p.name, str(p.pid), p.kind,
                                       _n(p.memory_mib, unit="MiB"), p.path)
                            for p in sorted(gpu.processes,
                                            key=lambda p: -(p.memory_mib or 0))),
            processes_note=self._processes_note(gpu),
            live=gpu.live,
        )

    def _header(self, gpu: GpuInfo) -> Header:
        bits = []
        if gpu.mem_total:
            bits.append(f"{gpu.mem_total / 1024:.0f} GB video memory")
        if gpu.pcie_gen and gpu.pcie_width_max:
            bits.append(f"PCIe Gen {gpu.pcie_gen_max or gpu.pcie_gen} ×{gpu.pcie_width_max}")
        bits.append(self._os.name)
        badges = []
        if gpu.kernel_driver == "nvidia" and gpu.driver_version:
            badges.append(f"Driver {gpu.driver_version}")
        elif gpu.kernel_driver == "nouveau":
            badges.append("Basic nouveau driver")
        else:
            badges.append("No driver loaded")
        if gpu.cuda_version:
            badges.append(f"CUDA {gpu.cuda_version}")
        if self._prime:
            badges.append({"on-demand": "Hybrid: on demand", "nvidia": "Hybrid: always NVIDIA",
                           "intel": "Hybrid: NVIDIA off"}.get(self._prime, self._prime))
        return Header(gpu.name, "  ·  ".join(bits), tuple(badges))

    def _tiles(self, gpu: GpuInfo, h: _History) -> tuple[Tile, ...]:
        if not gpu.live:
            reason = ("Switch on live figures to see this" if gpu.kernel_driver == "nvidia"
                      else "Needs the NVIDIA driver")
            return tuple(Tile(k, t, "–", "", reason, available=False) for k, t in (
                ("temp", "Temperature"), ("load", "GPU load"), ("memory", "Video memory"),
                ("power", "Power"), ("clock", "Graphics clock"), ("fan", "Fan")))

        th = gpu.thresholds
        temp_caption = (f"Slows down at {th.slowdown_c} °C" if th.slowdown_c
                        else "Safe limit not reported")
        tiles = [Tile("temp", "Temperature", _n(gpu.temp), "°C", temp_caption,
                      tuple(h.temp), 20, max(100, (th.slowdown_c or 90) + 5), "°C",
                      status=temperature_status(gpu.temp, th.slowdown_c),
                      available=gpu.temp is not None)]

        mem_bits = [f"Memory controller {gpu.util_mem} %"] if gpu.util_mem is not None else []
        if gpu.util_enc is not None and gpu.util_dec is not None:
            mem_bits.append(f"video encode {gpu.util_enc} % · decode {gpu.util_dec} %")
        tiles.append(Tile("load", "GPU load", _n(gpu.util_gpu), "%",
                          " · ".join(mem_bits) or "How busy the graphics chip is",
                          tuple(h.load), 0, 100, "%", available=gpu.util_gpu is not None))

        total = gpu.mem_total or 0
        tiles.append(Tile("memory", "Video memory", _n(gpu.mem_used), "MiB",
                          f"of {_n(total)} MiB  ·  {_n(gpu.mem_free)} MiB free",
                          tuple(h.memory), 0, total or 1, "MiB",
                          progress=(gpu.mem_used / total) if total and gpu.mem_used is not None else None,
                          available=gpu.mem_used is not None))

        if gpu.power is not None:
            limit = gpu.power_limit or gpu.power_max
            tiles.append(Tile("power", "Power draw", _n(gpu.power, 1), "W",
                              f"Limit {_n(limit)} W" if limit else "Limit not reported",
                              tuple(h.power), 0, limit or max([v for v in h.power if v] or [1]),
                              "W", available=True))
        else:
            tiles.append(Tile("power", "Power draw", "–", "",
                              "This card doesn't report it (common on laptops)", available=False))

        max_clock = gpu.clk_gr_max or 2000
        tiles.append(Tile("clock", "Graphics clock", _n(gpu.clk_gr), "MHz",
                          f"Max {_n(gpu.clk_gr_max)} MHz  ·  memory {_n(gpu.clk_mem)} MHz",
                          tuple(h.clock), 0, max_clock, "MHz",
                          available=gpu.clk_gr is not None))

        if gpu.fan is not None:
            tiles.append(Tile("fan", "Fan", _n(gpu.fan), "%", "Target fan speed",
                              tuple(h.fan), 0, 100, "%"))
        else:
            tiles.append(Tile("fan", "Fan", "–", "",
                              "Controlled by the laptop, not the card", available=False))
        return tuple(tiles)

    def _details(self, gpu: GpuInfo) -> tuple[DetailGroup, ...]:
        driver_names = {"nvidia": "NVIDIA", "nouveau": "nouveau (basic open-source)",
                        "none": "none loaded"}
        groups = [
            DetailGroup("Card", (
                ("Model", gpu.name),
                ("VBIOS", gpu.vbios or "–"),
                ("Compute capability", gpu.compute_cap or "–"),
                ("PCI slot", gpu.slot),
                ("PCIe link now", f"Gen {_n(gpu.pcie_gen)} ×{_n(gpu.pcie_width)}"),
                ("PCIe link max", f"Gen {_n(gpu.pcie_gen_max)} ×{_n(gpu.pcie_width_max)}"),
                ("Monitor plugged into it", gpu.display_active or "–"),
            )),
            DetailGroup("Driver", (
                ("Kernel driver", driver_names.get(gpu.kernel_driver, gpu.kernel_driver)),
                ("Driver version", gpu.driver_version or "–"),
                ("CUDA version", gpu.cuda_version or "–"),
                ("Persistence mode", gpu.persistence or "–"),
                ("Hybrid graphics mode", self._prime or "–"),
            )),
        ]
        if not gpu.live:
            return tuple(groups)
        th = gpu.thresholds
        groups += [
            DetailGroup("Temperature", (
                ("GPU", _n(gpu.temp, unit="°C")),
                ("Slows down at", _n(th.slowdown_c, unit="°C")),
                ("Shuts down at", _n(th.shutdown_c, unit="°C")),
                ("Max operating", _n(th.max_operating_c, unit="°C")),
                ("Target", _n(th.target_c, unit="°C")),
                ("Fan", _n(gpu.fan, unit="%")),
            )),
            DetailGroup("Memory", (
                ("Total", _n(gpu.mem_total, unit="MiB")),
                ("Used", _n(gpu.mem_used, unit="MiB")),
                ("Free", _n(gpu.mem_free, unit="MiB")),
                ("Reserved by driver", _n(gpu.mem_reserved, unit="MiB")),
                ("Memory controller load", _n(gpu.util_mem, unit="%")),
            )),
            DetailGroup("Clocks", (
                ("Graphics", f"{_n(gpu.clk_gr)} of {_n(gpu.clk_gr_max, unit='MHz')}"),
                ("Shader (SM)", _n(gpu.clk_sm, unit="MHz")),
                ("Memory", f"{_n(gpu.clk_mem)} of {_n(gpu.clk_mem_max, unit='MHz')}"),
                ("Video", _n(gpu.clk_video, unit="MHz")),
                ("Performance state", f"{gpu.pstate or '–'}  (P0 = full speed … P8 = idle)"),
                ("Why not full speed", "; ".join(gpu.clock_reasons) or "Nothing is limiting it"),
            )),
            DetailGroup("Power", (
                ("Drawing now", _n(gpu.power, 1, "W")),
                ("Limit", _n(gpu.power_limit, 0, "W")),
                ("Default limit", _n(gpu.power_default, 0, "W")),
                ("Maximum limit", _n(gpu.power_max, 0, "W")),
            )),
            DetailGroup("Activity", (
                ("GPU load", _n(gpu.util_gpu, unit="%")),
                ("Video encoder", _n(gpu.util_enc, unit="%")),
                ("Video decoder", _n(gpu.util_dec, unit="%")),
                ("Programs using it", str(len(gpu.processes))),
            )),
        ]
        return tuple(groups)

    @staticmethod
    def _processes_note(gpu: GpuInfo) -> str:
        if not gpu.live:
            return "Switch on live figures to see which programs use the GPU."
        if not gpu.processes:
            return "No programs are using the NVIDIA GPU right now."
        return (f"{len(gpu.processes)} program(s) using the NVIDIA GPU. "
                "Games launched with “dedicated GPU” show up here.")
