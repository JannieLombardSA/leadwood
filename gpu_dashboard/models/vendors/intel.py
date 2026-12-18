"""MODEL: reading Intel graphics from the i915 and xe kernel drivers.

Clock speeds are readable for every Intel chip. Discrete Intel Arc
cards also report temperature and energy through hwmon; power is worked
out from how much energy was used between two readings. How busy the
chip is can only be read with extra system permissions, so it is shown
as not available rather than asking for a password every few seconds.
"""

import time

from ..gpu_types import GpuInfo
from ..sysfs import (
    bound_driver, find_hwmon, hwmon_temperatures, pcie_link, read_number,
)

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


class IntelReader:
    """Reads Intel graphics (i915 or xe) from /sys."""

    def __init__(self, sys_root):
        """Set up the reader.

        Arguments:
        sys_root -- the folder of the kernel's /sys files
        """
        self._pci = sys_root / "bus" / "pci" / "devices"
        # The previous energy reading per chip, for working out power:
        # {slot: (microjoules, seconds)}.
        self._energy = {}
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
        gen, width, gen_max, width_max = pcie_link(device)
        if hwmon is not None:
            figures.update({"pcie_gen": gen, "pcie_width": width,
                            "pcie_gen_max": gen_max,
                            "pcie_width_max": width_max})
        return GpuInfo(**base, live=True, unavailable=_reasons(hwmon),
                       **figures)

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


def _reasons(hwmon):
    """Say why figures are missing for an Intel chip.

    Arguments:
    hwmon -- the hardware-monitor folder, or None for built-in chips

    Returns:
    A tuple of (figure, words key) pairs for GpuInfo.unavailable.
    """
    reasons = [("util", "tile.load.intel"), ("fan", "tile.fan.laptop")]
    if hwmon is None:
        reasons += [("temp", "tile.temp.intel_integrated"),
                    ("power", "tile.power.intel_integrated")]
    else:
        reasons.append(("memory", "tile.memory.intel_arc"))
    return tuple(reasons)
