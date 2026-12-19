"""VIEWMODEL: the live dashboard: cards, tiles, details and programs.

Everything is turned into ready-to-show text here, so the View only
draws. The ViewModel never touches widgets.
"""

import logging
from collections import deque
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .details import build_details, build_header, display_name
from .format import with_unit
from .jobs import Background
from .tiles import GraphTiming, TileBuilder

# The graphs show the last 3 minutes, but never fewer than 10 points
# (with a 10-second refresh that would be only 18 points anyway).
HISTORY_SECONDS = 180
MIN_POINTS = 10
# The figures that have history graphs, in tile order.
FIGURES = ("temp", "util", "memory", "power", "clock", "fan")
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessRow:
    """One program using the GPU, ready to show."""

    name: str      # program name, e.g. "blender"
    kind: str      # "Graphics", "Compute" or both
    memory: str    # video memory, formatted
    pid: str       # process number, as text (no thousands separator)
    path: str      # full path, shown as a tooltip


@dataclass(frozen=True)
class DashboardState:
    """Everything the Overview, Details and Programs pages show."""

    choices: tuple          # every card's name, for the card selector
    selected: int           # index of the card shown
    header: object          # the Header (title, subtitle, badges)
    tiles: tuple            # the six Tiles
    performance: str        # what (if anything) holds the GPU back
    details: tuple          # the DetailGroups
    processes: tuple        # the ProcessRows
    processes_note: str     # the line above the programs table
    timing: GraphTiming     # for the graphs' time labels
    built_in_off: str       # why built-in graphics are missing, or ''


def performance_note(words, gpu):
    """Explain whether anything is holding the GPU back.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo

    Returns:
    A sentence naming the limits (heat, power ...), "idle", "full
    speed", or '' when the card doesn't say (AMD, Intel, not live).
    Idle is left out of the limits: a resting GPU is not a problem.
    """
    if not gpu.live or gpu.vendor != "nvidia":
        return ""
    limits = [k for k in gpu.clock_reasons if k != "reason.idle"]
    if limits:
        return words.t("performance.limited", reasons=words.t(
            "list.separator").join(words.t(k) for k in limits))
    if gpu.clock_reasons:
        return words.t("performance.idle")
    return words.t("performance.full_speed")


def built_in_note(words, missing):
    """Explain that the processor's built-in graphics are switched off.

    Arguments:
    words -- the Words service
    missing -- the MissingBuiltIn, or None

    Returns:
    The explanation, or '' when nothing is missing.
    """
    if missing is None:
        return ""
    return words.t("built_in_off.text", processor=missing.processor,
                   make=words.t(f"vendor.{missing.make}"))


def live_reason(gpu, live):
    """Say why live figures can't be shown, if they can't.

    Arguments:
    gpu -- the GpuInfo
    live -- whether the person has live figures switched on

    Returns:
    A words key ("needs the NVIDIA driver", "live figures off"), or
    '' when the figures can be shown.
    """
    if gpu.vendor == "nvidia" and gpu.kernel_driver != "nvidia":
        return "tile.needs_driver"
    if not live or not gpu.live:
        return "tile.live_off"
    return ""


def history_values(gpu):
    """Pick the figures the history graphs record.

    Arguments:
    gpu -- the GpuInfo

    Returns:
    {figure: value or None}.
    """
    return {"temp": gpu.temp, "util": gpu.util_gpu, "memory": gpu.mem_used,
            "power": gpu.power, "clock": gpu.clk_gr, "fan": gpu.fan}


class DashboardViewModel(QObject):
    """Reads the cards on a timer and publishes DashboardState."""

    # Signals are how the View hears about changes; the ViewModel never
    # calls the View itself.
    stateChanged = pyqtSignal(object)       # DashboardState, or None
    vendorsChanged = pyqtSignal(object)     # set of makes present
    errorChanged = pyqtSignal(str)          # error words, or '' (none)
    cardsRead = pyqtSignal(object)          # list of GpuInfo

    def __init__(self, context, parent=None):
        """Set up the dashboard; nothing is read until start().

        Arguments:
        context -- the shared AppContext
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self._background = Background()
        self._reading = False     # True while a reading is under way
        self._gpus = []           # the latest GpuInfo of every card
        self._selected = 0        # index of the card shown
        self._history = {}        # {slot: {figure: deque of values}}
        self._hybrid = ""         # hybrid-graphics mode, once known
        self._cards_logged = False  # the cards found were logged
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)

    @property
    def live(self):
        """Tell whether live figures are switched on.

        Returns:
        True or False.
        """
        return self._c.settings.live_figures

    @property
    def refresh_seconds(self):
        """Give how often the figures are refreshed.

        Returns:
        Seconds.
        """
        return self._c.settings.refresh_seconds

    def timing(self):
        """Work out the graphs' timing for the refresh rate.

        Returns:
        A GraphTiming: seconds per point, and enough points for about
        HISTORY_SECONDS.
        """
        seconds = self.refresh_seconds
        return GraphTiming(seconds, max(MIN_POINTS,
                                        HISTORY_SECONDS // seconds))

    def start(self):
        """Read the cards now, then again on every timer tick.

        The hybrid-graphics mode is read once, in the background,
        because prime-select can take a moment.
        """
        self._background.run(self._c.hybrid_mode, self._on_hybrid)
        self.refresh()
        self._timer.start(self.refresh_seconds * 1000)

    def refresh(self):
        """Read the cards again, unless a reading is still running.

        Skipping keeps slow readings (a waking laptop chip can take
        seconds) from piling up behind each other.
        """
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
        """Show another card.

        Arguments:
        index -- its position in the card list
        """
        self._selected = index
        self._publish()

    def set_live(self, on):
        """Switch live figures on or off, and read again at once.

        Arguments:
        on -- True for live figures
        """
        self._c.settings.live_figures = on
        self.refresh()

    def set_refresh_seconds(self, seconds):
        """Change how often the figures are refreshed.

        Arguments:
        seconds -- the new interval
        """
        self._c.settings.refresh_seconds = seconds
        self._timer.start(self.refresh_seconds * 1000)

    def report_text(self):
        """Write every detail of the selected card as plain text.

        Used by "Copy full report", for pasting into a forum post or
        bug report.

        Returns:
        The report.
        """
        state = self._build()
        if state is None:
            return self._w.t("report.no_cards")
        lines = [state.header.title, state.header.subtitle, ""]
        if state.built_in_off:
            lines += [state.built_in_off, ""]
        for group in state.details:
            lines.append(self._w.t("report.group", title=group.title))
            lines += [self._w.t("report.row", label=label, value=value)
                      for label, value in group.rows]
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    def _on_hybrid(self, result):
        """Keep the hybrid-graphics mode once it is known.

        Arguments:
        result -- the mode, or an Exception if prime-select failed
                  (then the mode simply stays unknown)
        """
        if isinstance(result, str):
            self._hybrid = result
            self._publish()

    def _on_read(self, result):
        """Take in a new reading and show it.

        Arguments:
        result -- the list of GpuInfo, or the Exception if reading
                  failed (shown as an error bar; the last good figures
                  stay on screen)
        """
        self._reading = False
        if isinstance(result, Exception):
            LOG.error("Reading the graphics cards failed: %s", result)
            self.errorChanged.emit(self._w.t("error.read_cards"))
            return
        self.errorChanged.emit("")
        if not self._cards_logged:
            # Once per start: which cards were found, for the log.
            self._cards_logged = True
            LOG.info("Found %d graphics card(s): %s", len(result),
                     "; ".join(f"{g.name} ({g.vendor}, {g.kernel_driver})"
                               for g in result) or "none")
            missing = self._c.gpu_service.missing_built_in
            if missing is not None:
                LOG.info("Built-in %s graphics of %s are switched off",
                         missing.make, missing.processor)
        self._gpus = result
        # If a card disappeared, don't point past the end of the list.
        self._selected = min(self._selected, max(0, len(result) - 1))
        for gpu in result:
            self._record(gpu)
        self.vendorsChanged.emit({g.vendor for g in result})
        self.cardsRead.emit(result)
        self._publish()

    def _record(self, gpu):
        """Add one reading to a card's history graphs.

        Arguments:
        gpu -- the card's GpuInfo
        """
        keep = self.timing().capacity
        history = self._history.setdefault(
            gpu.slot, {f: deque(maxlen=keep) for f in FIGURES})
        values = history_values(gpu)
        for figure in FIGURES:
            # The refresh rate changed: resize the history, keeping
            # the newest points.
            if history[figure].maxlen != keep:
                history[figure] = deque(history[figure], maxlen=keep)
            # A reading without live figures is a gap in the graph,
            # not a zero.
            history[figure].append(values[figure] if gpu.live else None)

    def _publish(self):
        """Send the current DashboardState to the View."""
        self.stateChanged.emit(self._build())

    def _build(self):
        """Build what the pages show for the selected card.

        Returns:
        A DashboardState, or None when no card was found.
        """
        if not self._gpus:
            return None
        gpu = self._gpus[self._selected]
        # prime-select can report a mode even when only one graphics
        # chip is switched on; the badge only means something with two.
        hybrid = self._hybrid if len(self._gpus) > 1 else ""
        builder = TileBuilder(self._w, gpu, self._history[gpu.slot])
        builder.timing = self.timing()
        return DashboardState(
            choices=tuple(display_name(self._w, g) for g in self._gpus),
            selected=self._selected,
            header=build_header(self._w, gpu, (self._c.os_info.name,
                                               hybrid)),
            tiles=builder.all(live_reason(gpu, self.live)),
            performance=performance_note(self._w, gpu),
            details=build_details(self._w, gpu, hybrid),
            processes=self._process_rows(gpu),
            processes_note=self._processes_note(gpu),
            timing=builder.timing,
            built_in_off=built_in_note(
                self._w, self._c.gpu_service.missing_built_in))

    def _process_rows(self, gpu):
        """List the programs using a card.

        Arguments:
        gpu -- the GpuInfo

        Returns:
        ProcessRows, biggest video-memory user first.
        """
        ordered = sorted(gpu.processes, key=lambda p: -(p.memory_mib or 0))
        return tuple(ProcessRow(
            p.name, self._w.t(p.kind_key),
            with_unit(self._w, p.memory_mib, "unit.mib"),
            str(p.pid), p.path) for p in ordered)

    def _processes_note(self, gpu):
        """Write the line above the programs table.

        Arguments:
        gpu -- the GpuInfo

        Returns:
        The count, or why there's no list (only NVIDIA reports
        programs; live figures off; nothing running).
        """
        if gpu.vendor != "nvidia":
            return self._w.t("programs.only_nvidia")
        if not gpu.live:
            return self._w.t("programs.live_off")
        if not gpu.processes:
            return self._w.t("programs.none")
        return self._w.t("programs.count", count=len(gpu.processes))
