"""MODEL: reading AMD cards from the amdgpu kernel driver's files.

amdgpu publishes everything as files: no extra program or password is
needed. Units as the kernel documents them: temperatures in thousandths
of a degree, power in microwatts, clocks in hertz, memory in bytes.
"""

import re

from ..gpu_types import GpuInfo, Thresholds
from ..sysfs import (
    bound_driver, find_hwmon, hwmon_temperatures, pcie_link, read_number,
)
from ..system import read_text

MIB = 1024 * 1024
MICRO = 1_000_000
# Fan speed is set as a "PWM" value from 0 (off) to 255 (full speed).
PWM_FULL = 255
# One clock level in a pp_dpm_* file: "2: 2589Mhz *" -> 2589
_DPM_LINE = re.compile(r"\d+:\s*(\d+)\s*Mhz", re.IGNORECASE)


class AmdReader:
    """Reads AMD cards (amdgpu) from /sys."""

    def __init__(self, sys_root):
        """Set up the reader.

        Arguments:
        sys_root -- the folder of the kernel's /sys files
        """
        self._pci = sys_root / "bus" / "pci" / "devices"

    def read(self, card, live):
        """Read one AMD card.

        Arguments:
        card -- the PciCard
        live -- False reads only what doesn't change (name, driver,
                VBIOS), so a sleeping laptop chip isn't woken

        Returns:
        The GpuInfo.
        """
        device = self._pci / card.slot
        base = {"slot": card.slot, "vendor": "amd", "name": card.name,
                "kernel_driver": bound_driver(device),
                "vbios": read_text(device / "vbios_version")}
        if not live:
            return GpuInfo(**base)
        return GpuInfo(**base, live=True, **_live_figures(device))


def _live_figures(device):
    """Read the figures that change from moment to moment.

    Arguments:
    device -- the card's folder under /sys/bus/pci/devices

    Returns:
    A dict of GpuInfo field names and values.
    """
    hwmon = find_hwmon(device)
    temps = hwmon_temperatures(hwmon)
    gen, width, gen_max, width_max = pcie_link(device)
    figures = {
        "mem_total": _whole(device / "mem_info_vram_total", MIB),
        "mem_used": _whole(device / "mem_info_vram_used", MIB),
        "util_gpu": _whole(device / "gpu_busy_percent"),
        "util_mem": _whole(device / "mem_busy_percent"),
        # amdgpu names its sensors: "edge" is the chip's surface (the
        # usual figure), "junction" its hottest point. Older cards only
        # have one, unnamed sensor, so take whatever comes first.
        "temp": temps.get("edge", next(iter(temps.values()), None)),
        "temp_hotspot": temps.get("junction"),
        "clk_gr_max": _max_clock(device / "pp_dpm_sclk"),
        "clk_mem_max": _max_clock(device / "pp_dpm_mclk"),
        "pcie_gen": gen, "pcie_width": width,
        "pcie_gen_max": gen_max, "pcie_width_max": width_max,
    }
    if figures["mem_total"] is not None and figures["mem_used"] is not None:
        figures["mem_free"] = figures["mem_total"] - figures["mem_used"]
    figures.update(_hwmon_figures(hwmon))
    return figures


def _hwmon_figures(hwmon):
    """Read power, fan, clock and limit figures from amdgpu's sensors.

    Arguments:
    hwmon -- the card's hardware-monitor folder, or None

    Returns:
    A dict of GpuInfo field names and values. Without sensors, only a
    reason for the missing fan figure.
    """
    if hwmon is None:
        return {"unavailable": (("fan", "tile.fan.laptop"),)}
    # Older cards report an average, newer ones (RDNA 3 and later) an
    # instant reading; use whichever this card has.
    power = (read_number(hwmon / "power1_average", MICRO)
             or read_number(hwmon / "power1_input", MICRO))
    pwm = read_number(hwmon / "pwm1")
    figures = {
        "power": power,
        "power_limit": read_number(hwmon / "power1_cap", MICRO),
        "power_default": read_number(hwmon / "power1_cap_default", MICRO),
        "power_max": read_number(hwmon / "power1_cap_max", MICRO),
        "clk_gr": _whole(hwmon / "freq1_input", MICRO),
        "clk_mem": _whole(hwmon / "freq2_input", MICRO),
        "fan_rpm": _whole(hwmon / "fan1_input"),
        "fan": round(pwm * 100 / PWM_FULL) if pwm is not None else None,
        "thresholds": Thresholds(
            shutdown_c=_whole(hwmon / "temp1_crit", 1000)),
    }
    if figures["fan"] is None and figures["fan_rpm"] is None:
        figures["unavailable"] = (("fan", "tile.fan.laptop"),)
    return figures


def _whole(path, scale=1):
    """Read a number from a kernel file as a whole number.

    Arguments:
    path -- the file to read
    scale -- what to divide by to get the everyday unit

    Returns:
    The rounded number, or None if the file can't be read.
    """
    value = read_number(path, scale)
    return round(value) if value is not None else None


def _max_clock(path):
    """Find a card's highest clock speed.

    pp_dpm_sclk (graphics) and pp_dpm_mclk (memory) list every speed
    level the card can run at, one per line; the * marks the current
    one.

    Arguments:
    path -- the pp_dpm_* file

    Returns:
    The highest level in MHz, or None.
    """
    clocks = [int(m) for m in _DPM_LINE.findall(read_text(path))]
    return max(clocks) if clocks else None
