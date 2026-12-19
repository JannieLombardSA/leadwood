"""VIEWMODEL: the CPU & RAM page and the Overview's summary of it.

Reads the processor, memory and busiest programs on the same timer as
the graphics card, keeps the history for the graphs, and publishes a
ready-to-show SystemState. The power figure comes from the
PowerViewModel, which runs separately because it needs a password.
"""

import logging
from collections import deque
from dataclasses import dataclass

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..models.cpu import CpuReader, read_memory
from ..models.processes import ProcessSampler, busiest
from .format import joined, number
from .jobs import Background
from .system_tiles import (
    SystemSnapshot, SystemTileBuilder, gib, history_values,
)
from .tiles import GraphTiming

LOG = logging.getLogger(__name__)
# Same span as the graphics card's graphs: the last 3 minutes.
HISTORY_SECONDS = 180
MIN_POINTS = 10
FIGURES = ("cpu_temp", "cpu_load", "cpu_clock", "cpu_power", "ram",
           "swap")
# How many programs each "busiest" table lists.
TOP_PROGRAMS = 8


@dataclass(frozen=True)
class CoreLoad:
    """One logical core's load, for the per-core bars."""

    label: str        # e.g. "1" (people count from 1)
    percent: float    # 0-100
    text: str         # e.g. "23 %"


@dataclass(frozen=True)
class ProgramRow:
    """One line of a "busiest programs" table, ready to show."""

    name: str
    amount: str       # e.g. "12 %" or "1.4 GiB"
    count: str        # how many processes, e.g. "3"


@dataclass(frozen=True)
class SystemState:
    """Everything the CPU & RAM page and the Overview summary show."""

    title: str              # the processor's name
    subtitle: str           # cores, threads and total memory
    tiles: tuple            # the six Tiles
    cores: tuple            # CoreLoad per logical core
    by_cpu: tuple           # ProgramRows, busiest processor users
    by_memory: tuple        # ProgramRows, biggest memory users
    summary: str            # the one-line Overview summary
    can_show_power: bool    # offer the "Show power draw" button
    timing: GraphTiming


class SystemViewModel(QObject):
    """Reads the processor and memory on a timer; publishes state."""

    stateChanged = pyqtSignal(object)      # SystemState
    snapshotTaken = pyqtSignal(object)     # SystemSnapshot, for the tray

    def __init__(self, context, power, parent=None):
        """Set up the readers; nothing is read until start().

        Arguments:
        context -- the shared AppContext
        power -- the PowerViewModel
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        self._c = context
        self._w = context.words
        self.power = power
        self._cpu = CpuReader()
        self._programs = ProcessSampler()
        self._background = Background()
        self._reading = False
        self._snapshot = None       # the latest SystemSnapshot
        self._uses = []             # the latest ProcessUse list
        self._history = {}
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        power.changed.connect(self._on_power)

    def timing(self):
        """Work out the graphs' timing for the refresh rate.

        Returns:
        A GraphTiming covering about HISTORY_SECONDS.
        """
        seconds = self._c.settings.refresh_seconds
        return GraphTiming(seconds, max(MIN_POINTS,
                                        HISTORY_SECONDS // seconds))

    def start(self):
        """Read now, then on every timer tick; start power if allowed."""
        self.refresh()
        self._timer.start(self._c.settings.refresh_seconds * 1000)
        self.power.start_if_allowed()

    def set_refresh_seconds(self, seconds):
        """Follow a change of the refresh rate.

        Arguments:
        seconds -- the new interval
        """
        self._timer.start(seconds * 1000)

    def refresh(self):
        """Read again, unless a reading is still running."""
        if self._reading:
            return
        self._reading = True
        self._background.run(self._read, self._on_read)

    def show_power(self, never_ask):
        """Ask for the power figure (the person clicked the button).

        Arguments:
        never_ask -- their "Don't ask for my password again" choice
        """
        self.power.show_power(never_ask)

    def _read(self):
        """Read the processor, memory and programs (in the background).

        Returns:
        (CpuReading, MemoryReading, ProcessUse list).
        """
        cpu = self._cpu.read()
        return cpu, read_memory(), self._programs.sample(self._cpu.ticks())

    def _on_read(self, result):
        """Take in a new reading and show it.

        Arguments:
        result -- what _read returned, or the Exception it raised
                  (logged; the last good figures stay on screen)
        """
        self._reading = False
        if isinstance(result, Exception):
            LOG.error("Reading the processor failed: %s", result)
            return
        cpu, memory, uses = result
        self._uses = uses
        self._snapshot = SystemSnapshot(cpu, memory, self.power.view)
        self._record(self._snapshot)
        self.snapshotTaken.emit(self._snapshot)
        self._publish()

    def _on_power(self, view):
        """Show a new power state or figure straight away.

        Arguments:
        view -- the PowerView
        """
        if self._snapshot is None:
            return
        self._snapshot = SystemSnapshot(self._snapshot.cpu,
                                        self._snapshot.memory, view)
        self._publish()

    def _record(self, snapshot):
        """Add one reading to the history graphs.

        Arguments:
        snapshot -- the SystemSnapshot
        """
        keep = self.timing().capacity
        values = history_values(snapshot)
        for figure in FIGURES:
            line = self._history.get(figure)
            # The refresh rate changed: resize, keeping the newest.
            if line is None or line.maxlen != keep:
                line = deque(line or (), maxlen=keep)
                self._history[figure] = line
            line.append(values[figure])

    def _publish(self):
        """Send the current SystemState to the View."""
        self.stateChanged.emit(self._build())

    def _build(self):
        """Build what the CPU & RAM page and summary show.

        Returns:
        The SystemState.
        """
        snapshot = self._snapshot
        builder = SystemTileBuilder(self._w, snapshot, self._history)
        builder.timing = self.timing()
        identity = snapshot.cpu.identity
        memory = snapshot.memory
        subtitle = joined(self._w, (
            self._w.t("cpu.subtitle", cores=identity.cores,
                      threads=identity.threads),
            memory and self._w.t("cpu.subtitle_memory", value=number(
                self._w, gib(memory.total), 1))))
        return SystemState(
            identity.model, subtitle, builder.all(),
            self._cores(snapshot.cpu.core_loads),
            self._rows("cpu"), self._rows("memory_mib"),
            self._summary(builder), self.power.can_show, builder.timing)

    def _cores(self, loads):
        """Make the per-core bars.

        Arguments:
        loads -- % per logical core (None before the second reading)

        Returns:
        CoreLoads, numbered from 1.
        """
        return tuple(CoreLoad(str(index + 1), load or 0.0, self._w.t(
            "value.with_unit", value=number(self._w, load),
            unit=self._w.t("unit.percent")))
            for index, load in enumerate(loads))

    def _rows(self, key):
        """Make one "busiest programs" table.

        Arguments:
        key -- "cpu" or "memory_mib"

        Returns:
        ProgramRows, biggest first.
        """
        rows = []
        for use in busiest(self._uses, key, TOP_PROGRAMS):
            if key == "cpu":
                amount = self._w.t("value.with_unit", value=number(
                    self._w, use.cpu, 1), unit=self._w.t("unit.percent"))
            else:
                amount = self._w.t("value.with_unit", value=number(
                    self._w, gib(use.memory_mib), 2),
                    unit=self._w.t("unit.gib"))
            rows.append(ProgramRow(use.name, amount, str(use.count)))
        return tuple(rows)

    def _summary(self, builder):
        """Write the Overview's one-line summary.

        Arguments:
        builder -- the SystemTileBuilder for this reading

        Returns:
        e.g. "CPU 52 °C · 18 % · 3,412 MHz · RAM 7.2 of 15.5 GiB".
        """
        parts = []
        for tile in (builder.temperature(), builder.load(),
                     builder.clock()):
            if tile.available and tile.unit:
                parts.append(self._w.t("value.with_unit", value=tile.value,
                                       unit=tile.unit))
        memory = self._snapshot.memory
        cpu = self._w.t("summary.cpu", values=joined(self._w, parts)) \
            if parts else ""
        ram = memory and self._w.t(
            "summary.ram", used=number(self._w, gib(memory.used), 1),
            total=number(self._w, gib(memory.total), 1))
        return joined(self._w, (cpu, ram))
