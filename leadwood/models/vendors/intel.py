"""MODEL: reading Intel graphics from the i915 and xe kernel drivers.

Clock speeds are readable for every Intel chip. Discrete Intel Arc
cards also report temperature and energy through hwmon; power is worked
out from how much energy was used between two readings.

Built-in Intel graphics have no sensors of their own, but two figures
can still be shown without extra permissions:

- temperature: the graphics sit on the processor's chip, so the
  processor package's sensor measures them too (shown as shared);
- activity: the driver counts the time the graphics spend in their
  power-saving sleep ("RC6"); the rest of the time they are awake and
  working, which gives a load figure from two readings.

The exact load from Intel's performance counters needs extra system
permissions, so it is only used where nothing else is available.
"""

import time

from ..cpu import read_temperature
from ..gpu_types import GpuInfo
from ..sysfs import (
    bound_driver, find_hwmon, hwmon_temperatures, pcie_link, read_number,
)
from ..system import read_text

MICRO = 1_000_000
# (current clock, highest clock) files, newest driver (xe) first. "act"
# is the actual speed; older kernels only have "cur", the requested one.
# RP0 is the chip's highest speed.
CLOCK_FILES = (
    ("tile0/gt0/freq0/act_freq", "tile0/gt0/freq0/rp0_freq"),
    ("tile0/gt0/freq0/cur_freq", "tile0/gt0/freq0/rp0_freq"),
    ("drm/{card}/gt_act_freq_mhz", "drm/{card}/gt_RP0_freq_mhz"),
    ("drm/{card}/gt_cur_freq_mhz", "drm/{card}/gt_RP0_freq_mhz"),
)
# The power-saving sleep (RC6) counters, in milliseconds since start-up,
# newest layout first; each sits beside an rc6_enable file. Both are
# readable by every user.
RC6_FOLDERS = ("drm/{card}/gt/gt0", "drm/{card}/power")
PERCENT = 100
MS_PER_SECOND = 1000


class IntelReader:
    """Reads Intel graphics (i915 or xe) from /sys."""

    def __init__(self, sys_root):
        """Set up the reader.

        Arguments:
        sys_root -- the folder of the kernel's /sys files
        """
        self._sys = sys_root
        self._pci = sys_root / "bus" / "pci" / "devices"
        # The previous energy reading per chip, for working out power:
        # {slot: (microjoules, seconds)}.
        self._energy = {}
        # The previous sleep (RC6) reading per chip, for working out
        # activity: {slot: (milliseconds asleep, seconds)}.
        self._sleep = {}
        # A clock that never jumps back (unlike the time of day); the
        # tests replace it to pretend time has passed.
        self.clock = time.monotonic

    def read(self, card, live):
        """Read one Intel chip.

        Arguments:
        card -- the PciCard
        live -- False reads only the name and driver

        Returns:
        The GpuInfo.
        """
        device = self._pci / card.slot
        hwmon = find_hwmon(device)
        base = {"slot": card.slot, "vendor": "intel", "name": card.name,
                "kernel_driver": bound_driver(device),
                # Built-in chips have no sensors folder and use the
                # computer's memory; Arc cards have both of their own.
                "shared_memory": hwmon is None}
        if not live:
            return GpuInfo(**base)
        figures = _clock_figures(device)
        figures.update(self._hwmon_figures(card.slot, hwmon))
        if hwmon is None:
            figures.update(self._built_in_figures(card.slot, device))
        gen, width, gen_max, width_max = pcie_link(device)
        if hwmon is not None:
            figures.update({"pcie_gen": gen, "pcie_width": width,
                            "pcie_gen_max": gen_max,
                            "pcie_width_max": width_max})
        return GpuInfo(**base, live=True,
                       unavailable=_reasons(hwmon, figures), **figures)

    def _built_in_figures(self, slot, device):
        """Read temperature and activity for built-in graphics.

        Arguments:
        slot -- the chip's PCI slot (to remember its sleep reading)
        device -- the chip's folder under /sys/bus/pci/devices

        Returns:
        A dict of GpuInfo field names and values, with notes saying
        how each was measured; figures that can't be read are left
        out.
        """
        figures = {}
        temp = read_temperature(self._sys)
        if temp is not None:
            figures.update(temp=round(temp), temp_note="tile.temp.shared")
        folder = _rc6_folder(device)
        if folder is not None:
            figures.update(util_gpu=self._activity(slot, folder),
                           util_note="tile.load.awake")
        return figures

    def _activity(self, slot, folder):
        """Work out how much of the time the graphics were awake.

        The counter only grows while the graphics sleep, so the share
        of the time between two readings that it didn't grow is the
        time they were awake and working.

        Arguments:
        slot -- the chip's PCI slot
        folder -- the folder holding rc6_residency_ms

        Returns:
        The percentage awake, or None on the first reading.
        """
        asleep_ms = read_number(folder / "rc6_residency_ms")
        if asleep_ms is None:
            return None
        now = self.clock()
        previous = self._sleep.get(slot)
        self._sleep[slot] = (asleep_ms, now)
        if previous is None or now <= previous[1]:
            return None
        elapsed_ms = (now - previous[1]) * MS_PER_SECOND
        asleep = max(0.0, asleep_ms - previous[0])
        return round(max(0.0, min(PERCENT,
                                  PERCENT * (1 - asleep / elapsed_ms))))

    def _hwmon_figures(self, slot, hwmon):
        """Read temperature and power from an Arc card's sensors.

        Arguments:
        slot -- the card's PCI slot (to remember its energy reading)
        hwmon -- the hardware-monitor folder, or None

        Returns:
        A dict of GpuInfo field names and values; empty for built-in
        chips, which have no sensors.
        """
        if hwmon is None:
            return {}
        temps = hwmon_temperatures(hwmon)
        return {
            "temp": temps.get("pkg", next(iter(temps.values()), None)),
            "temp_hotspot": temps.get("vram"),
            "power": self._power(slot, hwmon),
            "power_limit": read_number(hwmon / "power1_max", MICRO),
        }

    def _power(self, slot, hwmon):
        """Work out the power draw from the energy counter.

        Intel reports a running total of energy used, not power. Power
        (watts) is energy (joules) per second, so it comes from how much
        the total grew since the last reading, divided by the seconds
        between them. The first reading therefore has no power yet.

        Arguments:
        slot -- the card's PCI slot
        hwmon -- the hardware-monitor folder

        Returns:
        The power in watts, or None.
        """
        energy = read_number(hwmon / "energy1_input")
        if energy is None:
            return None
        now = self.clock()
        previous = self._energy.get(slot)
        self._energy[slot] = (energy, now)
        if previous is None or now <= previous[1]:
            return None
        return (energy - previous[0]) / MICRO / (now - previous[1])


def _clock_figures(device):
    """Read the current and highest graphics clock.

    Arguments:
    device -- the chip's folder under /sys/bus/pci/devices

    Returns:
    {"clk_gr": MHz, "clk_gr_max": MHz}, or {} if no clock file exists.
    """
    # The i915 driver's files sit in drm/cardN, where N depends on the
    # order the graphics chips were found at start-up.
    cards = sorted(p.name for p in (device / "drm").glob("card*"))
    card = cards[0] if cards else "card0"
    for current, highest in CLOCK_FILES:
        now = read_number(device / current.format(card=card))
        if now is not None:
            top = read_number(device / highest.format(card=card))
            return {"clk_gr": round(now),
                    "clk_gr_max": round(top) if top else None}
    return {}


def _rc6_folder(device):
    """Find the chip's sleep (RC6) counter, if it counts sleep at all.

    Arguments:
    device -- the chip's folder under /sys/bus/pci/devices

    Returns:
    The folder holding rc6_residency_ms, or None when there is none or
    power-saving sleep is switched off (then the counter stays still
    and would wrongly read as fully busy).
    """
    cards = sorted(p.name for p in (device / "drm").glob("card*"))
    card = cards[0] if cards else "card0"
    for pattern in RC6_FOLDERS:
        folder = device / pattern.format(card=card)
        enabled = read_text(folder / "rc6_enable")
        if (folder / "rc6_residency_ms").exists() and enabled not in (
                "", "0"):
            return folder
    return None


def _reasons(hwmon, figures):
    """Say why figures are missing for an Intel chip.

    Arguments:
    hwmon -- the hardware-monitor folder, or None for built-in chips
    figures -- what was read, so a figure that was found gets no
               "missing" reason

    Returns:
    A tuple of (figure, words key) pairs for GpuInfo.unavailable.
    """
    reasons = [("fan", "tile.fan.laptop")]
    if "util_note" in figures:
        # The sleep counter is there; the first reading has nothing to
        # compare with yet.
        reasons.append(("util", "tile.load.measuring"))
    else:
        reasons.append(("util", "tile.load.intel"))
    if hwmon is None:
        if "temp" not in figures:
            reasons.append(("temp", "tile.temp.intel_integrated"))
        reasons.append(("power", "tile.power.intel_integrated"))
    else:
        reasons.append(("memory", "tile.memory.intel_arc"))
    return tuple(reasons)
