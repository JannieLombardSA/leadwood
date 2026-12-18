"""VIEWMODEL: the live dashboard: cards, tiles, details and programs.

Everything is turned into ready-to-show text here, so the View only
draws. The ViewModel never touches widgets.
"""

import logging
from collections import deque
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .details import build_details, build_header, display_name
from .format import number, with_unit
from .jobs import Background
from .tiles import GraphTiming, TileBuilder

HISTORY_SECONDS = 180
MIN_POINTS = 10
FIGURES = ("temp", "util", "memory", "power", "clock", "fan")
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessRow:
    """One program using the GPU, ready to show."""

    name: str
    kind: str
    memory: str
    pid: str
    path: str


@dataclass(frozen=True)
class DashboardState:
    """Everything the Overview, Details and Programs pages show."""

    choices: tuple
    selected: int
    header: object
    tiles: tuple
    performance: str
    details: tuple
    processes: tuple
    processes_note: str
    timing: GraphTiming


def performance_note(words, gpu):
    """Return why the GPU isn't at full speed, or '' when unknown."""
    if not gpu.live or gpu.vendor != "nvidia":
        return ""
    limits = [k for k in gpu.clock_reasons if k != "reason.idle"]
    if limits:
        return words.t("performance.limited", reasons=words.t(
            "list.separator").join(words.t(k) for k in limits))
    if gpu.clock_reasons:
        return words.t("performance.idle")
    return words.t("performance.full_speed")


def live_reason(gpu, live):
    """Return the words key for why figures are hidden, or ''."""
    if gpu.vendor == "nvidia" and gpu.kernel_driver != "nvidia":
        return "tile.needs_driver"
    if not live or not gpu.live:
        return "tile.live_off"
    return ""


def history_values(gpu):
    """Return the values the history graphs record for one card."""
    return {"temp": gpu.temp, "util": gpu.util_gpu, "memory": gpu.mem_used,
            "power": gpu.power, "clock": gpu.clk_gr, "fan": gpu.fan}


class DashboardViewModel(QObject):
    """Reads the cards on a timer and publishes DashboardState."""

    stateChanged = pyqtSignal(object)       # DashboardState, or None
    vendorsChanged = pyqtSignal(object)     # set of makes present
    errorChanged = pyqtSignal(str)
    cardsRead = pyqtSignal(object)          # list of GpuInfo

    def __init__(self, context, parent=None):
        """Use the shared `context` (words, settings, GPU service)."""
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._background = Background()
        self._reading = False
        self._gpus = []
        self._selected = 0
        self._history = {}
        self._hybrid = ""
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    @property
    def live(self):
        """Return True when live figures are switched on."""
        return self._c.settings.live_figures

    @property
    def refresh_seconds(self):
        """Return how often the figures are refreshed (seconds)."""
        return self._c.settings.refresh_seconds

    def timing(self):
        """Return the graph timing for the refresh rate."""
        seconds = self.refresh_seconds
        return GraphTiming(seconds, max(MIN_POINTS,
                                        HISTORY_SECONDS // seconds))

    def start(self):
        """Read the cards now and then on the refresh timer."""
        self._background.run(self._c.hybrid_mode, self._on_hybrid)
        self.refresh()
        self._timer.start(self.refresh_seconds * 1000)

    def refresh(self):
        """Read the cards again, unless a reading is still running."""
        if self._reading:
            return
        self._reading = True
        live = self.live
        self._background.run(lambda: self._c.gpu_service.read(live=live),
                             self._on_read)

    def refresh_all(self):
        """Read everything again, including the Mesa and kernel versions."""
        self._c.gpu_service.clear_cache()
        self.refresh()

    def select(self, index):
        """Show card number `index`."""
        self._selected = index
        self._publish()

    def set_live(self, on):
        """Switch live figures on or off."""
        self._c.settings.live_figures = on
        self.refresh()

    def set_refresh_seconds(self, seconds):
        """Change how often the figures are refreshed."""
        self._c.settings.refresh_seconds = seconds
        self._timer.start(self.refresh_seconds * 1000)

    def report_text(self):
        """Return all details as plain text, for forum posts."""
        state = self._build()
        if state is None:
            return self._w.t("report.no_cards")
        lines = [state.header.title, state.header.subtitle, ""]
        for group in state.details:
            lines.append(self._w.t("report.group", title=group.title))
            lines += [self._w.t("report.row", label=label, value=value)
                      for label, value in group.rows]
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    def _on_hybrid(self, result):
        """Store the hybrid-graphics mode once it's known."""
        if isinstance(result, str):
            self._hybrid = result
            self._publish()

    def _on_read(self, result):
        """Store a new reading and publish it."""
        self._reading = False
        if isinstance(result, Exception):
            LOG.error("Reading the graphics cards failed: %s", result)
            self.errorChanged.emit(self._w.t("error.read_cards"))
            return
        self.errorChanged.emit("")
        self._gpus = result
        self._selected = min(self._selected, max(0, len(result) - 1))
        for gpu in result:
            self._record(gpu)
        self.vendorsChanged.emit({g.vendor for g in result})
        self.cardsRead.emit(result)
        self._publish()

    def _record(self, gpu):
        """Add one reading of `gpu` to its history graphs."""
        keep = self.timing().capacity
        history = self._history.setdefault(
            gpu.slot, {f: deque(maxlen=keep) for f in FIGURES})
        values = history_values(gpu)
        for figure in FIGURES:
            if history[figure].maxlen != keep:
                history[figure] = deque(history[figure], maxlen=keep)
            history[figure].append(values[figure] if gpu.live else None)

    def _publish(self):
        """Send the current DashboardState to the View."""
        self.stateChanged.emit(self._build())

    def _build(self):
        """Return the DashboardState for the selected card, or None."""
        if not self._gpus:
            return None
        gpu = self._gpus[self._selected]
        builder = TileBuilder(self._w, gpu, self._history[gpu.slot])
        builder.timing = self.timing()
        return DashboardState(
            choices=tuple(display_name(self._w, g) for g in self._gpus),
            selected=self._selected,
            header=build_header(self._w, gpu, (self._c.os_info.name,
                                               self._hybrid)),
            tiles=builder.all(live_reason(gpu, self.live)),
            performance=performance_note(self._w, gpu),
            details=build_details(self._w, gpu, self._hybrid),
            processes=self._process_rows(gpu),
            processes_note=self._processes_note(gpu),
            timing=builder.timing)

    def _process_rows(self, gpu):
        """Return the programs using `gpu`, biggest memory user first."""
        ordered = sorted(gpu.processes, key=lambda p: -(p.memory_mib or 0))
        return tuple(ProcessRow(
            p.name, self._w.t(p.kind_key),
            with_unit(self._w, p.memory_mib, "unit.mib"),
            str(p.pid), p.path) for p in ordered)

    def _processes_note(self, gpu):
        """Return the line above the programs table."""
        if gpu.vendor != "nvidia":
            return self._w.t("programs.only_nvidia")
        if not gpu.live:
            return self._w.t("programs.live_off")
        if not gpu.processes:
            return self._w.t("programs.none")
        return self._w.t("programs.count", count=len(gpu.processes))
