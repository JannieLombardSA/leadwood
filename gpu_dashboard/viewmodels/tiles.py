"""VIEWMODEL: building the six Overview tiles for one graphics card.

Each tile is ready to show: a title, a big figure, a unit, a caption
and its history graph. A figure the card can't report becomes a muted
tile whose caption says why.
"""

from dataclasses import dataclass

from .format import joined, number

# The temperature levels are measured against the card's own limit:
# within 15 °C of it is Warm, within 5 °C is Hot, at it is Critical.
DEFAULT_LIMIT_C = 90      # used when the card reports no limit
# Built-in graphics show the processor's temperature (same chip), so
# they are judged like a processor: most slow down at about 95 °C.
PROCESSOR_LIMIT_C = 95
# Cards that report only a shutdown limit: treat 10 °C below it as the
# limit, so the warning comes in time.
CRITICAL_MARGIN_C = 10
HOT_MARGIN_C = 5
WARM_MARGIN_C = 15
# The temperature graph runs from 20 °C to 5 °C above the limit, so a
# line near the top really means "close to the limit".
TEMP_GRAPH_FLOOR_C = 20
TEMP_GRAPH_HEADROOM_C = 5
PERCENT = 100

# Words key explaining a missing figure, when the reader gave no reason.
DEFAULT_REASONS = {
    "temp": "tile.temp.not_reported",
    "util": "tile.load.not_reported",
    "memory": "tile.memory.not_reported",
    "power": "tile.power.not_reported",
    "clock": "tile.clock.not_reported",
    "fan": "tile.fan.not_reported",
}
# (figure, words key of its title), in the order the tiles appear.
TILE_TITLES = (
    ("temp", "tile.temp.title"), ("util", "tile.load.title"),
    ("memory", "tile.memory.title"), ("power", "tile.power.title"),
    ("clock", "tile.clock.title"), ("fan", "tile.fan.title"),
)


@dataclass(frozen=True)
class Status:
    """A level ("good", "warning", "critical") and its word."""

    level: str     # "good", "warning" or "critical" (decides colour/icon)
    label: str     # the word shown beside the icon, e.g. "Hot"


@dataclass(frozen=True)
class Graph:
    """A history graph: its values, fixed scale and time steps."""

    values: tuple            # oldest first; None marks a gap
    y_min: float             # bottom of the scale
    y_max: float             # top of the scale
    unit: str                # for the hover text
    seconds_per_point: int   # time between readings
    capacity: int            # how many points fit across the graph


@dataclass(frozen=True)
class Tile:
    """One Overview tile, ready to show."""

    key: str                 # the figure, e.g. "temp"
    title: str               # e.g. "Temperature"
    value: str               # the big number, already formatted
    unit: str                # shown smaller beside it
    caption: str             # one line of context under it
    graph: Graph = None      # None: no graph for this tile
    progress: float = None   # 0-1 for a bar (video memory), or None
    status: Status = None    # level pill (temperature only)
    available: bool = True   # False: shown muted, caption says why


@dataclass(frozen=True)
class GraphTiming:
    """How far apart the graph's points are and how many it holds.

    Every graph covers about the same time span, so a slower refresh
    rate gives fewer points per graph rather than a longer graph.
    """

    seconds_per_point: int
    capacity: int


def temperature_status(words, temp, limit):
    """Judge a temperature against the card's limit.

    Arguments:
    words -- the Words service
    temp -- the temperature in °C, or None
    limit -- the card's limit from temperature_limit()

    Returns:
    A Status (level and word), or None when there's no temperature.
    """
    if temp is None:
        return None
    if temp >= limit:
        return Status("critical", words.t("status.throttling"))
    if temp >= limit - HOT_MARGIN_C:
        return Status("warning", words.t("status.hot"))
    if temp >= limit - WARM_MARGIN_C:
        return Status("warning", words.t("status.warm"))
    return Status("good", words.t("status.normal"))


def temperature_limit(thresholds):
    """Choose the temperature at which a card counts as too hot.

    Arguments:
    thresholds -- the card's Thresholds

    Returns:
    The slow-down limit if the card reports one (that is when it loses
    speed); otherwise 10 °C below its shutdown limit; otherwise 90 °C.
    """
    if thresholds.slowdown_c:
        return thresholds.slowdown_c
    if thresholds.shutdown_c:
        return thresholds.shutdown_c - CRITICAL_MARGIN_C
    return DEFAULT_LIMIT_C


class TileBuilder:
    """Builds the tiles for one card from its figures and history."""

    def __init__(self, words, gpu, history):
        """Set up the builder for one card.

        Arguments:
        words -- the Words service
        gpu -- the card's GpuInfo
        history -- {figure: recent values}, for the graphs
        """
        self._w = words
        self._gpu = gpu
        self._history = history
        self.timing = GraphTiming(2, 90)

    def all(self, live_reason):
        """Build all six tiles.

        Arguments:
        live_reason -- a words key when live figures aren't available
                       (switched off, or no driver); every tile then
                       shows that reason

        Returns:
        A tuple of six Tiles, in TILE_TITLES order.
        """
        if live_reason:
            return tuple(self._missing(key, live_reason)
                         for key, _ in TILE_TITLES)
        return (self.temperature(), self.load(), self.memory(),
                self.power(), self.clock(), self.fan())

    def temperature(self):
        """Build the temperature tile.

        Returns:
        The Tile, with a level (Normal/Warm/Hot/Critical) and the
        hottest-spot reading in the caption when the card has one.
        """
        gpu = self._gpu
        if gpu.temp is None:
            return self._missing("temp")
        if gpu.temp_note:
            limit = PROCESSOR_LIMIT_C
            caption = self._w.t(gpu.temp_note)
        else:
            limit = temperature_limit(gpu.thresholds)
            caption = joined(self._w, (
                self._limit_caption(),
                gpu.temp_hotspot is not None and self._w.t(
                    "tile.temp.hotspot", value=gpu.temp_hotspot)))
        return Tile("temp", self._title("temp"), number(self._w, gpu.temp),
                    self._w.t("unit.celsius"), caption,
                    self._graph("temp", (TEMP_GRAPH_FLOOR_C,
                                         limit + TEMP_GRAPH_HEADROOM_C)),
                    status=temperature_status(self._w, gpu.temp, limit))

    def load(self):
        """Build the GPU load tile.

        Returns:
        The Tile, with memory-controller and video load in the caption
        when the card reports them.
        """
        gpu = self._gpu
        if gpu.util_gpu is None:
            return self._missing("util")
        caption = joined(self._w, (
            gpu.util_mem is not None and self._w.t(
                "tile.load.memory", value=gpu.util_mem),
            gpu.util_enc is not None and self._w.t(
                "tile.load.video", encode=gpu.util_enc,
                decode=gpu.util_dec)))
        return Tile("util", self._title("util"),
                    number(self._w, gpu.util_gpu),
                    self._w.t("unit.percent"),
                    caption or self._w.t(gpu.util_note
                                         or "tile.load.caption"),
                    self._graph("util", (0, PERCENT)))

    def memory(self):
        """Build the video memory tile.

        Returns:
        The Tile with a fill bar; muted for built-in chips, which use
        the computer's own memory.
        """
        gpu = self._gpu
        if gpu.shared_memory:
            return self._missing("memory", "tile.memory.shared")
        if gpu.mem_used is None or not gpu.mem_total:
            return self._missing("memory")
        caption = self._w.t("tile.memory.caption",
                            total=number(self._w, gpu.mem_total),
                            free=number(self._w, gpu.mem_free))
        return Tile("memory", self._title("memory"),
                    number(self._w, gpu.mem_used), self._w.t("unit.mib"),
                    caption, self._graph("memory", (0, gpu.mem_total)),
                    progress=gpu.mem_used / gpu.mem_total)

    def power(self):
        """Build the power draw tile.

        Returns:
        The Tile. The graph is scaled to the card's power limit, or to
        the highest reading so far when the card has no limit.
        """
        gpu = self._gpu
        if gpu.power is None:
            return self._missing("power")
        limit = gpu.power_limit or gpu.power_max
        caption = (self._w.t("tile.power.limit",
                             value=number(self._w, limit))
                   if limit else self._w.t("tile.power.no_limit"))
        top = limit or max([v for v in self._history["power"] if v] or [1])
        return Tile("power", self._title("power"),
                    number(self._w, gpu.power, 1), self._w.t("unit.watt"),
                    caption, self._graph("power", (0, top)))

    def clock(self):
        """Build the graphics clock tile.

        Returns:
        The Tile, scaled to the card's highest clock.
        """
        gpu = self._gpu
        if gpu.clk_gr is None:
            return self._missing("clock")
        caption = joined(self._w, (
            gpu.clk_gr_max and self._w.t(
                "tile.clock.max", value=number(self._w, gpu.clk_gr_max)),
            gpu.clk_mem and self._w.t(
                "tile.clock.memory", value=number(self._w, gpu.clk_mem))))
        top = gpu.clk_gr_max or max(gpu.clk_gr, 1)
        return Tile("clock", self._title("clock"),
                    number(self._w, gpu.clk_gr), self._w.t("unit.mhz"),
                    caption, self._graph("clock", (0, top)))

    def fan(self):
        """Build the fan tile.

        Returns:
        The Tile in percent of full speed; in RPM (turns per minute)
        when that is all the card reports; muted when it has neither.
        """
        gpu = self._gpu
        if gpu.fan is not None:
            return Tile("fan", self._title("fan"), number(self._w, gpu.fan),
                        self._w.t("unit.percent"),
                        self._w.t("tile.fan.caption"),
                        self._graph("fan", (0, PERCENT)))
        if gpu.fan_rpm is not None:
            return Tile("fan", self._title("fan"),
                        number(self._w, gpu.fan_rpm),
                        self._w.t("unit.rpm"), self._w.t("tile.fan.rpm"))
        return self._missing("fan")

    def _limit_caption(self):
        """Write the caption naming the card's temperature limit.

        Returns:
        "Slows down at 97 °C", "Critical at …", or "no limit" words.
        """
        limits = self._gpu.thresholds
        if limits.slowdown_c:
            return self._w.t("tile.temp.slows_at", value=limits.slowdown_c)
        if limits.shutdown_c:
            return self._w.t("tile.temp.critical_at",
                             value=limits.shutdown_c)
        return self._w.t("tile.temp.no_limit")

    def _graph(self, figure, scale):
        """Make the history graph for one figure.

        The scale is fixed (not stretched to the readings), so a flat
        line really means steady and a small wobble looks small.

        Arguments:
        figure -- e.g. "temp"
        scale -- (bottom, top) of the graph

        Returns:
        The Graph.
        """
        low, high = scale
        unit_keys = {"temp": "unit.celsius", "util": "unit.percent",
                     "memory": "unit.mib", "power": "unit.watt",
                     "clock": "unit.mhz", "fan": "unit.percent"}
        return Graph(tuple(self._history[figure]), low, max(high, low + 1),
                     self._w.t(unit_keys[figure]),
                     self.timing.seconds_per_point, self.timing.capacity)

    def _missing(self, figure, reason_key=""):
        """Make a muted tile for a figure that isn't available.

        Arguments:
        figure -- e.g. "fan"
        reason_key -- the words key saying why; if empty, the reader's
                      own reason, then the general one

        Returns:
        The Tile, showing a dash and the reason.
        """
        key = (reason_key or self._gpu.reason(figure)
               or DEFAULT_REASONS[figure])
        return Tile(figure, self._title(figure), self._w.t("value.none"),
                    "", self._w.t(key), available=False)

    def _title(self, figure):
        """Look up a tile's title.

        Arguments:
        figure -- e.g. "temp"

        Returns:
        The title, e.g. "Temperature".
        """
        return self._w.t(dict(TILE_TITLES)[figure])
