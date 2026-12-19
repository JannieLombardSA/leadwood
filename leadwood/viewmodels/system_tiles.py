"""VIEWMODEL: building the CPU & RAM tiles.

The same Tile, Graph and Status types as the graphics card's tiles
(tiles.py), so both pages look and behave alike. A figure the computer
can't report becomes a muted tile whose caption says why.
"""

from dataclasses import dataclass

from .format import joined, number
from .tiles import (
    PROCESSOR_LIMIT_C, Graph, GraphTiming, Tile, temperature_status,
)

MIB_PER_GIB = 1024
PERCENT = 100
# Most desktop and laptop processors slow themselves down at about
# 95-100 °C. Measured against 95 °C, the tile turns Warm from 80 °C
# and Hot from 90 °C, in time to notice.
CPU_LIMIT_C = PROCESSOR_LIMIT_C
TEMP_GRAPH_FLOOR_C = 20
TEMP_GRAPH_TOP_C = 100
# The tiles, in page order: (figure, words key of its title).
SYSTEM_TILES = (
    ("cpu_temp", "cpu.temp.title"), ("cpu_load", "cpu.load.title"),
    ("cpu_clock", "cpu.clock.title"), ("cpu_power", "cpu.power.title"),
    ("ram", "ram.title"), ("swap", "swap.title"),
)
# The words key of each graph's unit.
GRAPH_UNITS = {"cpu_temp": "unit.celsius", "cpu_load": "unit.percent",
               "cpu_clock": "unit.mhz", "cpu_power": "unit.watt",
               "ram": "unit.gib", "swap": "unit.gib"}


@dataclass(frozen=True)
class PowerView:
    """Where the processor power figure stands, for its tile."""

    watts: float = None      # the latest reading, when running
    reason: str = ""         # words key saying why there's no figure


@dataclass(frozen=True)
class SystemSnapshot:
    """One reading of the processor and memory."""

    cpu: object              # CpuReading
    memory: object           # MemoryReading, or None
    power: PowerView = PowerView(reason="cpu.power.off")


def gib(mib):
    """Turn MiB into GiB.

    Arguments:
    mib -- the amount in MiB

    Returns:
    The amount in GiB.
    """
    return mib / MIB_PER_GIB


class SystemTileBuilder:
    """Builds the six CPU & RAM tiles from one snapshot and history."""

    def __init__(self, words, snapshot, history):
        """Set up the builder.

        Arguments:
        words -- the Words service
        snapshot -- the SystemSnapshot
        history -- {figure: recent values}, for the graphs (the panel
                   passes empty ones)
        """
        self._w = words
        self._s = snapshot
        self._history = history
        self.timing = GraphTiming(2, 90)

    def all(self):
        """Build all six tiles.

        Returns:
        A tuple of Tiles, in SYSTEM_TILES order.
        """
        return (self.temperature(), self.load(), self.clock(),
                self.power(), self.ram(), self.swap())

    def by_key(self, key):
        """Build one tile by its figure name (for the panel).

        Arguments:
        key -- e.g. "cpu_temp"

        Returns:
        The Tile.
        """
        makers = {"cpu_temp": self.temperature, "cpu_load": self.load,
                  "cpu_clock": self.clock, "cpu_power": self.power,
                  "ram": self.ram, "swap": self.swap}
        return makers[key]()

    def temperature(self):
        """Build the processor temperature tile.

        Returns:
        The Tile, with a level (Normal/Warm/Hot/Critical).
        """
        temp = self._s.cpu.temp
        if temp is None:
            return self._missing("cpu_temp", "cpu.temp.none")
        return Tile("cpu_temp", self._title("cpu_temp"),
                    number(self._w, temp), self._w.t("unit.celsius"),
                    self._w.t("cpu.temp.caption", value=CPU_LIMIT_C),
                    self._graph("cpu_temp", (TEMP_GRAPH_FLOOR_C,
                                             TEMP_GRAPH_TOP_C)),
                    status=temperature_status(self._w, temp, CPU_LIMIT_C))

    def load(self):
        """Build the processor load tile.

        Returns:
        The Tile; shows a dash on the very first reading, before
        there is anything to compare with.
        """
        cpu = self._s.cpu
        caption = self._w.t("cpu.load.caption", cores=cpu.identity.cores,
                            threads=cpu.identity.threads)
        if cpu.load is None:
            return Tile("cpu_load", self._title("cpu_load"),
                        self._w.t("value.none"), "", caption)
        return Tile("cpu_load", self._title("cpu_load"),
                    number(self._w, cpu.load), self._w.t("unit.percent"),
                    caption, self._graph("cpu_load", (0, PERCENT)))

    def clock(self):
        """Build the processor clock tile.

        Returns:
        The Tile, scaled to the chip's highest clock.
        """
        cpu = self._s.cpu
        if cpu.clock_mhz is None:
            return self._missing("cpu_clock", "cpu.clock.none")
        caption = (self._w.t("cpu.clock.max", value=number(
            self._w, cpu.clock_max_mhz)) if cpu.clock_max_mhz
            else self._w.t("cpu.clock.caption"))
        top = cpu.clock_max_mhz or max(cpu.clock_mhz, 1)
        return Tile("cpu_clock", self._title("cpu_clock"),
                    number(self._w, cpu.clock_mhz), self._w.t("unit.mhz"),
                    caption, self._graph("cpu_clock", (0, top)))

    def power(self):
        """Build the processor power tile.

        Returns:
        The Tile; muted with the reason (password not given yet, no
        counter ...) when there's no figure.
        """
        power = self._s.power
        if power.watts is None:
            return self._missing("cpu_power", power.reason)
        top = max([v for v in self._history.get("cpu_power", ()) if v]
                  or [power.watts, 1])
        return Tile("cpu_power", self._title("cpu_power"),
                    number(self._w, power.watts, 1), self._w.t("unit.watt"),
                    self._w.t("cpu.power.caption"),
                    self._graph("cpu_power", (0, top)))

    def ram(self):
        """Build the memory (RAM) tile.

        Returns:
        The Tile with a fill bar; "used" leaves out the file cache,
        which the system gives back as soon as programs need it.
        """
        memory = self._s.memory
        if memory is None or not memory.total:
            return self._missing("ram", "ram.none")
        caption = joined(self._w, (
            self._w.t("ram.of", total=number(self._w, gib(memory.total), 1)),
            self._w.t("ram.cache", value=number(self._w,
                                                gib(memory.cached), 1))))
        return Tile("ram", self._title("ram"),
                    number(self._w, gib(memory.used), 1),
                    self._w.t("unit.gib"), caption,
                    self._graph("ram", (0, gib(memory.total))),
                    progress=memory.used / memory.total)

    def swap(self):
        """Build the swap tile.

        Swap is disk space used as overflow when memory runs short;
        some computers have none.

        Returns:
        The Tile with a fill bar, or muted when there is no swap.
        """
        memory = self._s.memory
        if memory is None or not memory.swap_total:
            return self._missing("swap", "swap.none")
        return Tile("swap", self._title("swap"),
                    number(self._w, gib(memory.swap_used), 1),
                    self._w.t("unit.gib"),
                    self._w.t("ram.of", total=number(
                        self._w, gib(memory.swap_total), 1)),
                    self._graph("swap", (0, gib(memory.swap_total))),
                    progress=memory.swap_used / memory.swap_total)

    def _graph(self, figure, scale):
        """Make the history graph for one figure.

        Arguments:
        figure -- e.g. "cpu_temp"
        scale -- (bottom, top) of the graph

        Returns:
        The Graph.
        """
        low, high = scale
        return Graph(tuple(self._history.get(figure, ())), low,
                     max(high, low + 1), self._w.t(GRAPH_UNITS[figure]),
                     self.timing.seconds_per_point, self.timing.capacity)

    def _missing(self, figure, reason_key):
        """Make a muted tile for a figure that isn't available.

        Arguments:
        figure -- e.g. "swap"
        reason_key -- the words key saying why

        Returns:
        The Tile, showing a dash and the reason.
        """
        return Tile(figure, self._title(figure), self._w.t("value.none"),
                    "", self._w.t(reason_key), available=False)

    def _title(self, figure):
        """Look up a tile's title.

        Arguments:
        figure -- e.g. "ram"

        Returns:
        The title, e.g. "Memory (RAM)".
        """
        return self._w.t(dict(SYSTEM_TILES)[figure])


def history_values(snapshot):
    """Pick the figures the history graphs record.

    Arguments:
    snapshot -- the SystemSnapshot

    Returns:
    {figure: value or None}; memory and swap in GiB, matching their
    tiles.
    """
    memory = snapshot.memory
    return {"cpu_temp": snapshot.cpu.temp, "cpu_load": snapshot.cpu.load,
            "cpu_clock": snapshot.cpu.clock_mhz,
            "cpu_power": snapshot.power.watts,
            "ram": gib(memory.used) if memory else None,
            "swap": gib(memory.swap_used) if memory else None}
