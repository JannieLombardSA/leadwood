"""Tests for the processor, memory, process and power readers."""

import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models import cpu_power
from gpu_dashboard.models.cpu import (
    CpuIdentity, CpuReading, CpuTimes, MemoryReading, busy_percent,
    loads_between, read_cpu_times, read_identity, read_memory,
    read_temperature,
)
from gpu_dashboard.models.panel import PanelConfig
from gpu_dashboard.models.processes import (
    ProcessUse, busiest, parse_stat,
)
from gpu_dashboard.viewmodels.panel_text import PanelSources, panel_reading
from gpu_dashboard.viewmodels.system_tiles import (
    PowerView, SystemSnapshot, SystemTileBuilder,
)
from tests.test_viewmodels import WORDS

STAT = """cpu  100 0 100 700 100 0 0 0 0 0
cpu0 50 0 50 350 50 0 0 0 0 0
cpu1 50 0 50 350 50 0 0 0 0 0
intr 12345
"""
STAT_LATER = """cpu  200 0 200 800 100 0 0 0 0 0
cpu0 150 0 150 350 50 0 0 0 0 0
cpu1 50 0 50 450 50 0 0 0 0 0
"""
CPUINFO = """processor\t: 0
model name\t: AMD Ryzen 7 5800H with Radeon Graphics
physical id\t: 0
core id\t\t: 0
cpu MHz\t\t: 3000.000

processor\t: 1
model name\t: AMD Ryzen 7 5800H with Radeon Graphics
physical id\t: 0
core id\t\t: 0
cpu MHz\t\t: 4000.000
"""
MEMINFO = """MemTotal:       16777216 kB
MemFree:         1048576 kB
MemAvailable:    8388608 kB
Buffers:          102400 kB
Cached:          2097152 kB
SReclaimable:     102400 kB
SwapTotal:       2097152 kB
SwapFree:        1048576 kB
"""
IDENTITY = CpuIdentity("Test CPU", 4, 8)


def write(folder, name, text):
    """Write a test file.

    Arguments:
    folder -- the folder
    name -- the file name (may include sub-folders)
    text -- its contents

    Returns:
    Its path.
    """
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def load_reader():
    """Load the root power reader script as a module, to test it.

    Returns:
    The module (its main() is not run).
    """
    path = str(cpu_power.BUNDLED_READER)
    loader = importlib.machinery.SourceFileLoader("power_reader", path)
    module = importlib.util.module_from_spec(
        importlib.util.spec_from_loader("power_reader", loader))
    loader.exec_module(module)
    return module


class CpuTests(unittest.TestCase):
    """Reading the processor from the kernel's files."""

    def test_load_from_two_readings(self):
        """Load is the busy share of the time between two readings."""
        with tempfile.TemporaryDirectory() as folder:
            before = read_cpu_times(write(folder, "a", STAT))
            after = read_cpu_times(write(folder, "b", STAT_LATER))
        overall, cores = loads_between(before, after)
        self.assertAlmostEqual(overall, 2 / 3 * 100)
        self.assertEqual(cores, (100.0, 0.0))

    def test_first_reading_has_no_load(self):
        """Without an earlier reading there's nothing to compare."""
        self.assertEqual(loads_between({}, {"cpu": CpuTimes(1, 1)}),
                         (None, ()))
        self.assertIsNone(busy_percent(CpuTimes(5, 1), CpuTimes(5, 1)))

    def test_identity(self):
        """The model name and physical cores come from cpuinfo."""
        with tempfile.TemporaryDirectory() as folder:
            identity = read_identity(write(folder, "cpuinfo", CPUINFO))
        self.assertEqual(identity.model,
                         "AMD Ryzen 7 5800H with Radeon Graphics")
        self.assertEqual(identity.cores, 1)

    def test_memory(self):
        """Used is total minus available; cache adds its parts."""
        with tempfile.TemporaryDirectory() as folder:
            memory = read_memory(write(folder, "meminfo", MEMINFO))
        self.assertEqual(memory.total, 16384)
        self.assertEqual(memory.used, 8192)
        self.assertEqual(memory.cached, 2248)
        self.assertEqual(memory.swap_used, 1024)

    def test_temperature_prefers_whole_chip_sensor(self):
        """AMD's Tdie wins over its other readings and other sensors."""
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "class/hwmon/hwmon0/name", "acpitz")
            write(folder, "class/hwmon/hwmon0/temp1_input", "30000")
            write(folder, "class/hwmon/hwmon1/name", "k10temp")
            write(folder, "class/hwmon/hwmon1/temp1_input", "70000")
            write(folder, "class/hwmon/hwmon1/temp1_label", "Tctl")
            write(folder, "class/hwmon/hwmon1/temp2_input", "61000")
            write(folder, "class/hwmon/hwmon1/temp2_label", "Tdie")
            self.assertEqual(read_temperature(folder), 61)

    def test_no_sensor(self):
        """No processor sensor gives None, not a wrong figure."""
        with tempfile.TemporaryDirectory() as folder:
            write(folder, "class/hwmon/hwmon0/name", "nvme")
            self.assertIsNone(read_temperature(folder))


class ProcessTests(unittest.TestCase):
    """Reading processes."""

    def test_stat_name_with_brackets(self):
        """A name holding spaces and brackets is read whole."""
        text = "42 (my (odd) prog) S 1 1 1 0 -1 0 0 0 0 0 7 5 0 0"
        self.assertEqual(parse_stat(text), ("my (odd) prog", 12))

    def test_busiest_leaves_out_idle_programs(self):
        """Biggest first, and programs using nothing are left out."""
        uses = [ProcessUse("a", 5, 10, 1), ProcessUse("b", 0, 20, 1),
                ProcessUse("c", 9, 30, 2)]
        self.assertEqual([u.name for u in busiest(uses, "cpu", 5)],
                         ["c", "a"])


class PowerTests(unittest.TestCase):
    """The root power reader and the app's side of it."""

    def test_reader_wraps_and_averages(self):
        """A counter that wrapped around still gives the right watts."""
        reader = load_reader()
        before = [(900_000_000, 1_000_000_000)]
        after = [(100_000_000, 1_000_000_000)]
        self.assertAlmostEqual(reader.watts(before, after, 2), 100.0)

    def test_reader_interval_is_limited(self):
        """No argument can make the reader faster than once a second."""
        reader = load_reader()
        self.assertEqual(reader.interval(["0"]), reader.DEFAULT_SECONDS)
        self.assertEqual(reader.interval(["999"]), reader.DEFAULT_SECONDS)
        self.assertEqual(reader.interval(["5"]), 5)
        self.assertEqual(reader.interval(["-1"]), reader.DEFAULT_SECONDS)

    def test_versions_match(self):
        """The app reads the version the reader declares."""
        self.assertEqual(cpu_power.reader_version(cpu_power.BUNDLED_READER),
                         load_reader().VERSION)

    def test_commands(self):
        """Setup modes and reader seconds are what the scripts accept."""
        self.assertEqual(cpu_power.setup_command(True)[-1], "never-ask")
        self.assertEqual(cpu_power.setup_command(False)[-1], "ask")
        self.assertEqual(cpu_power.reader_command(60)[-1], "10")
        self.assertIsNone(cpu_power.parse_watts("none"))
        self.assertEqual(cpu_power.parse_watts("12.5\n"), 12.5)


class SystemTileTests(unittest.TestCase):
    """The CPU & RAM tiles and the panel's figures."""

    def snapshot(self, **cpu):
        """Make a SystemSnapshot for tests.

        Arguments:
        **cpu -- CpuReading values to set

        Returns:
        The SystemSnapshot.
        """
        values = dict(temp=52, load=18.0, core_loads=(10.0, 26.0),
                      clock_mhz=3400.0, clock_max_mhz=4400.0)
        values.update(cpu)
        memory = MemoryReading(16384, 8192, 2048, 0, 0)
        return SystemSnapshot(CpuReading(IDENTITY, **values), memory,
                              PowerView(watts=21.4))

    def test_tiles(self):
        """Figures are formatted; no swap gives a muted tile."""
        tiles = SystemTileBuilder(WORDS, self.snapshot(), {}).all()
        by_key = {tile.key: tile for tile in tiles}
        self.assertEqual(by_key["cpu_temp"].value, "52")
        self.assertEqual(by_key["ram"].value, "8.0")
        self.assertEqual(by_key["cpu_power"].value, "21.4")
        self.assertFalse(by_key["swap"].available)

    def test_missing_temperature(self):
        """No sensor gives a muted tile saying why."""
        tile = SystemTileBuilder(WORDS, self.snapshot(temp=None),
                                 {}).temperature()
        self.assertFalse(tile.available)
        self.assertEqual(tile.caption, WORDS.t("cpu.temp.none"))

    def test_panel_names_processor_figures(self):
        """Processor and memory figures carry a short name."""
        reading = panel_reading(
            WORDS, PanelSources((), self.snapshot()),
            PanelConfig(("cpu_temp", "ram"), ""))
        self.assertEqual(reading.text, "CPU 52 °C · RAM 8.0 GiB")

    def test_hot_processor_colours_panel(self):
        """A hot processor turns the panel text to a warning."""
        reading = panel_reading(
            WORDS, PanelSources((), self.snapshot(temp=91)),
            PanelConfig(("ram",), ""))
        self.assertEqual(reading.level, "warning")


if __name__ == "__main__":
    unittest.main()
