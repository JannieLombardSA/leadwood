"""MODEL: reading the processor (CPU) and memory (RAM) from Linux.

Everything comes from the kernel's own text files, so no extra
programs are needed and nothing runs as root:

- /proc/cpuinfo: the processor's name and how its cores are arranged
- /proc/stat: how busy each core has been since start-up
- /sys/devices/system/cpu/cpu*/cpufreq: each core's clock speed
- /sys/class/hwmon and /sys/class/thermal: temperature sensors
- /proc/meminfo: memory and swap use

Load can't be read directly: /proc/stat only counts time since the
computer started, so load is worked out from two readings, as the
share of the time between them that the cores were busy.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .sysfs import hwmon_temperatures, read_number
from .system import read_text

PROC = Path("/proc")
SYS = Path("/sys")
KHZ_PER_MHZ = 1000
KIB_PER_MIB = 1024
PERCENT = 100
# The temperature sensors that measure the processor itself, by the
# name of the kernel driver that provides them, best first:
# k10temp and zenpower are AMD, coretemp is Intel, cpu_thermal and
# soc_thermal are ARM boards.
CPU_SENSORS = ("k10temp", "zenpower", "coretemp", "cpu_thermal",
               "soc_thermal")
# Within those drivers, the reading that stands for the whole chip,
# best first (all lower case, as hwmon_temperatures() gives them).
# AMD's "Tdie" is the real die temperature; "Tctl" can carry an offset
# on some older Ryzen chips, so it comes second.
CPU_SENSOR_LABELS = ("tdie", "tctl", "package id 0", "temp1")
# The thermal zone Intel chips report their package temperature in,
# used when no hwmon driver above is loaded.
INTEL_PACKAGE_ZONE = "x86_pkg_temp"
# The /proc/stat columns that count idle time: "idle" and "iowait"
# (waiting for the disk is not work).
IDLE_COLUMNS = (3, 4)
# /proc/stat time columns used for "total": user, nice, system, idle,
# iowait, irq, softirq, steal. The guest columns that follow are
# already counted inside user and nice.
TIME_COLUMNS = 8
# A clock speed line in /proc/cpuinfo: "cpu MHz		: 3400.012"
CPUINFO_MHZ = re.compile(r"^cpu MHz\s*:\s*([\d.]+)", re.MULTILINE)
# The /proc/cpuinfo fields that hold the processor's name: x86 calls
# it "model name"; ARM boards use "Model" or "Hardware".
MODEL_FIELDS = ("model name", "Model", "Hardware")


@dataclass(frozen=True)
class CpuTimes:
    """How long one core (or all of them) has spent busy and idle.

    Counted in "ticks" (usually hundredths of a second) since start-up.
    """

    total: int
    idle: int


@dataclass(frozen=True)
class CpuIdentity:
    """What the processor is: fixed while the computer runs."""

    model: str              # e.g. "AMD Ryzen 7 5800H with Radeon Graphics"
    cores: int              # physical cores
    threads: int            # logical processors (2 per core with SMT)


@dataclass(frozen=True)
class CpuReading:
    """One reading of the processor."""

    identity: CpuIdentity
    temp: float = None              # °C, or None when there's no sensor
    load: float = None              # % of the whole processor busy
    core_loads: tuple = ()          # % busy per logical processor
    clock_mhz: float = None         # average clock now
    clock_max_mhz: float = None     # highest clock the chip can reach


@dataclass(frozen=True)
class MemoryReading:
    """One reading of memory and swap, in MiB."""

    total: float
    available: float        # free, plus memory that can be freed now
    cached: float           # file cache: used, but given back when needed
    swap_total: float = 0.0
    swap_free: float = 0.0

    @property
    def used(self):
        """Give the memory programs really use.

        Returns:
        Total minus available, the same figure KDE and GNOME show.
        """
        return self.total - self.available

    @property
    def swap_used(self):
        """Give the swap in use.

        Returns:
        Swap total minus swap free.
        """
        return self.swap_total - self.swap_free


def read_cpu_times(stat_path=PROC / "stat"):
    """Read the busy and idle time of every core.

    Arguments:
    stat_path -- the file to read (tests pass their own)

    Returns:
    {"cpu": CpuTimes for all cores together, "cpu0": ..., ...}, or
    an empty dict when the file can't be read.
    """
    times = {}
    for line in read_text(stat_path).splitlines():
        parts = line.split()
        if not parts or not parts[0].startswith("cpu"):
            continue
        numbers = [int(value) for value in parts[1:TIME_COLUMNS + 1]]
        idle = sum(numbers[i] for i in IDLE_COLUMNS if i < len(numbers))
        times[parts[0]] = CpuTimes(sum(numbers), idle)
    return times


def busy_percent(before, after):
    """Work out how busy a core was between two readings.

    Arguments:
    before -- the earlier CpuTimes
    after -- the later CpuTimes

    Returns:
    The share of the time it was busy, 0 to 100, or None when no time
    passed (the two readings are the same).
    """
    total = after.total - before.total
    if total <= 0:
        return None
    idle = after.idle - before.idle
    return max(0.0, min(PERCENT, PERCENT * (total - idle) / total))


def loads_between(before, after):
    """Work out the overall and per-core load between two readings.

    Arguments:
    before -- read_cpu_times() from earlier
    after -- read_cpu_times() from now

    Returns:
    (overall %, (core 0 %, core 1 %, ...)); the overall figure is
    None when there is no earlier reading yet.
    """
    if "cpu" not in before or "cpu" not in after:
        return None, ()
    cores = sorted((name for name in after if name != "cpu"),
                   key=lambda name: int(name[len("cpu"):]))
    per_core = tuple(busy_percent(before[name], after[name])
                     for name in cores if name in before)
    return busy_percent(before["cpu"], after["cpu"]), per_core


def read_identity(cpuinfo_path=PROC / "cpuinfo"):
    """Read the processor's name and how many cores it has.

    Arguments:
    cpuinfo_path -- the file to read (tests pass their own)

    Returns:
    A CpuIdentity. Physical cores are counted from the distinct
    (physical id, core id) pairs; chips that don't list those (many
    ARM boards) count every logical processor as a core.
    """
    fields = [(key.strip(), value.strip()) for key, _, value in
              (line.partition(":") for line in
               read_text(cpuinfo_path).splitlines())]
    models = [value for key, value in fields if key in MODEL_FIELDS]
    # Each processor's block lists its "physical id" (the chip) and
    # "core id"; pairing them in order gives one pair per real core.
    pairs = set(zip((v for k, v in fields if k == "physical id"),
                    (v for k, v in fields if k == "core id")))
    model = models[0] if models else ""
    threads = os.cpu_count() or 1
    return CpuIdentity(model or "-", len(pairs) or threads, threads)


def read_clocks(cpu_dir=SYS / "devices/system/cpu"):
    """Read the processor's clock speed now and its highest speed.

    Arguments:
    cpu_dir -- the kernel's processor folder (tests pass their own)

    Returns:
    (average MHz now, highest MHz the chip can reach); either part is
    None when the kernel doesn't report clock speeds (common in
    virtual machines).
    """
    now, highest = [], []
    for folder in sorted(Path(cpu_dir).glob("cpu[0-9]*/cpufreq")):
        # The kernel reports clock speeds in kHz.
        current = read_number(folder / "scaling_cur_freq", KHZ_PER_MHZ)
        top = read_number(folder / "cpuinfo_max_freq", KHZ_PER_MHZ)
        if current is not None:
            now.append(current)
        if top is not None:
            highest.append(top)
    return (sum(now) / len(now) if now else None,
            max(highest) if highest else None)


def read_cpuinfo_mhz(cpuinfo_path=PROC / "cpuinfo"):
    """Read the clock speed from /proc/cpuinfo.

    Used when the kernel has no cpufreq folders (some virtual machines
    and older systems); x86 processors list "cpu MHz" for every core.

    Arguments:
    cpuinfo_path -- the file to read (tests pass their own)

    Returns:
    The average MHz, or None when the file doesn't list it.
    """
    speeds = [float(value)
              for value in CPUINFO_MHZ.findall(read_text(cpuinfo_path))]
    return sum(speeds) / len(speeds) if speeds else None


def read_temperature(sys_dir=SYS):
    """Read the processor's temperature.

    Arguments:
    sys_dir -- the kernel's /sys folder (tests pass their own)

    Returns:
    °C, or None when no processor sensor is found. The best sensor
    driver is chosen by CPU_SENSORS order, then the reading that
    stands for the whole chip by CPU_SENSOR_LABELS order; Intel's
    package thermal zone is the last resort.
    """
    drivers = {read_text(path): path.parent
               for path in Path(sys_dir).glob("class/hwmon/hwmon*/name")}
    for driver in CPU_SENSORS:
        temp = _chip_temperature(drivers.get(driver))
        if temp is not None:
            return temp
    for zone in Path(sys_dir).glob("class/thermal/thermal_zone*"):
        if read_text(zone / "type") == INTEL_PACKAGE_ZONE:
            # Thermal zones report thousandths of a degree.
            return read_number(zone / "temp", 1000)
    return None


def _chip_temperature(hwmon):
    """Pick the whole-chip reading from a processor sensor driver.

    Arguments:
    hwmon -- the driver's hwmon folder, or None when it isn't loaded

    Returns:
    °C by CPU_SENSOR_LABELS order, else the hottest of its readings,
    or None.
    """
    if hwmon is None:
        return None
    temps = hwmon_temperatures(hwmon)
    for name in CPU_SENSOR_LABELS:
        if name in temps:
            return temps[name]
    return max(temps.values()) if temps else None


def read_memory(meminfo_path=PROC / "meminfo"):
    """Read memory and swap use.

    Arguments:
    meminfo_path -- the file to read (tests pass their own)

    Returns:
    A MemoryReading in MiB, or None when the file can't be read.
    """
    values = {}
    # Lines look like "MemTotal:       16314880 kB".
    for match in re.finditer(r"^(\w+):\s+(\d+)", read_text(meminfo_path),
                             re.MULTILINE):
        values[match.group(1)] = int(match.group(2)) / KIB_PER_MIB
    if "MemTotal" not in values:
        return None
    # "Cached" plus the kernel's own reclaimable caches is what the
    # desktop monitors call "cache".
    cached = (values.get("Cached", 0) + values.get("Buffers", 0)
              + values.get("SReclaimable", 0))
    return MemoryReading(values["MemTotal"],
                         values.get("MemAvailable", values.get("MemFree", 0)),
                         cached, values.get("SwapTotal", 0.0),
                         values.get("SwapFree", 0.0))


@dataclass
class CpuReader:
    """Reads the processor, remembering the last reading for the load.

    The first reading has no load yet (there's nothing to compare
    with); every later one does.
    """

    identity: CpuIdentity = None
    _last_times: dict = field(default_factory=dict)

    def read(self):
        """Read the processor now.

        Returns:
        A CpuReading.
        """
        if self.identity is None:
            self.identity = read_identity()
        times = read_cpu_times()
        load, core_loads = loads_between(self._last_times, times)
        self._last_times = times
        clock, clock_max = read_clocks()
        if clock is None:
            clock = read_cpuinfo_mhz()
        return CpuReading(self.identity, read_temperature(), load,
                          core_loads, clock, clock_max)

    def ticks(self):
        """Give the total time counted so far across all cores.

        The process list measures each program's share against this.

        Returns:
        The "cpu" total from the last reading, or 0 before the first.
        """
        times = self._last_times.get("cpu")
        return times.total if times else 0
