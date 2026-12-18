"""VIEWMODEL: building the six Overview tiles for one graphics card.

Each tile is ready to show: a title, a big figure, a unit, a caption
and its history graph. A figure the card can't report becomes a muted
tile whose caption says why.
"""

from dataclasses import dataclass

from .format import joined, number, with_unit

DEFAULT_LIMIT_C = 90      # used when the card reports no limit
CRITICAL_MARGIN_C = 10    # below a shutdown limit counts as the limit
HOT_MARGIN_C = 5
WARM_MARGIN_C = 15
TEMP_GRAPH_FLOOR_C = 20
TEMP_GRAPH_HEADROOM_C = 5
PERCENT = 100

DEFAULT_REASONS = {
    "temp": "tile.temp.not_reported",
    "util": "tile.load.not_reported",
    "memory": "tile.memory.not_reported",
    "power": "tile.power.not_reported",
    "clock": "tile.clock.not_reported",
    "fan": "tile.fan.not_reported",
}
TILE_TITLES = (
    ("temp", "tile.temp.title"), ("util", "tile.load.title"),
    ("memory", "tile.memory.title"), ("power", "tile.power.title"),
    ("clock", "tile.clock.title"), ("fan", "tile.fan.title"),
)


@dataclass(frozen=True)
class Status:
    """A level ("good", "warning", "critical") and its word."""

    level: str
    label: str


@dataclass(frozen=True)
class Graph:
    """A history graph: its values, fixed scale and time steps."""

    values: tuple
    y_min: float
    y_max: float
    unit: str
    seconds_per_point: int
    capacity: int


@dataclass(frozen=True)
class Tile:
    """One Overview tile, ready to show."""

    key: str
    title: str
    value: str
    unit: str
    caption: str
    graph: Graph = None
    progress: float = None
    status: Status = None
    available: bool = True


@dataclass(frozen=True)
class GraphTiming:
    """How far apart the graph's points are and how many it holds."""

    seconds_per_point: int
    capacity: int


def temperature_status(words, temp, limit):
    """Return the Status for a temperature against its limit."""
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
    """Return the temperature at which a card is treated as too hot."""
    if thresholds.slowdown_c:
        return thresholds.slowdown_c
    if thresholds.shutdown_c:
        return thresholds.shutdown_c - CRITICAL_MARGIN_C
    return DEFAULT_LIMIT_C


class TileBuilder:
    """Builds the tiles for one card from its figures and history."""

    def __init__(self, words, gpu, history):
        """Use `history` ({figure: values}) for the graphs."""
        self._w = words
        self._gpu = gpu
        self._history = history
        self.timing = GraphTiming(2, 90)

    def all(self, live_reason):
        """Return the six tiles; `live_reason` is set when not live."""
        if live_reason:
            return tuple(self._missing(key, live_reason)
                         for key, _ in TILE_TITLES)
        return (self.temperature(), self.load(), self.memory(),
                self.power(), self.clock(), self.fan())

    def temperature(self):
        """Return the temperature tile."""
        gpu = self._gpu
        if gpu.temp is None:
            return self._missing("temp")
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
        """Return the GPU load tile."""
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
                    caption or self._w.t("tile.load.caption"),
                    self._graph("util", (0, PERCENT)))

    def memory(self):
        """Return the video memory tile."""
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
        """Return the power draw tile."""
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
        """Return the graphics clock tile."""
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
        """Return the fan tile (percentage, or RPM when that's all)."""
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
        """Return the caption naming the card's temperature limit."""
        limits = self._gpu.thresholds
        if limits.slowdown_c:
            return self._w.t("tile.temp.slows_at", value=limits.slowdown_c)
        if limits.shutdown_c:
            return self._w.t("tile.temp.critical_at",
                             value=limits.shutdown_c)
        return self._w.t("tile.temp.no_limit")

    def _graph(self, figure, scale):
        """Return the history Graph for `figure` on a fixed scale."""
        low, high = scale
        unit_keys = {"temp": "unit.celsius", "util": "unit.percent",
                     "memory": "unit.mib", "power": "unit.watt",
                     "clock": "unit.mhz", "fan": "unit.percent"}
        return Graph(tuple(self._history[figure]), low, max(high, low + 1),
                     self._w.t(unit_keys[figure]),
                     self.timing.seconds_per_point, self.timing.capacity)

    def _missing(self, figure, reason_key=""):
        """Return a muted tile saying why `figure` isn't shown."""
        key = (reason_key or self._gpu.reason(figure)
               or DEFAULT_REASONS[figure])
        return Tile(figure, self._title(figure), self._w.t("value.none"),
                    "", self._w.t(key), available=False)

    def _title(self, figure):
        """Return the title of the tile for `figure`."""
        return self._w.t(dict(TILE_TITLES)[figure])
