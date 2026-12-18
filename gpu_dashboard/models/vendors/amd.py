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
PWM_FULL = 255
_DPM_LINE = re.compile(r"\d+:\s*(\d+)\s*Mhz", re.IGNORECASE)   # "2: 2589Mhz"


class AmdReader:
    """Reads AMD cards (amdgpu) from /sys."""

    def __init__(self, sys_root):
        """Read PCI devices under `sys_root`/bus/pci/devices."""
        self._pci = sys_root / "bus" / "pci" / "devices"

    def read(self, card, live):
        """Return the GpuInfo for one AMD card."""
        device = self._pci / card.slot
        base = {"slot": card.slot, "vendor": "amd", "name": card.name,
                "kernel_driver": bound_driver(device),
                "vbios": read_text(device / "vbios_version")}
        if not live:
            return GpuInfo(**base)
        return GpuInfo(**base, live=True, **_live_figures(device))


def _live_figures(device):
    """Return the live figures of an AMD card as GpuInfo fields."""
    hwmon = find_hwmon(device)
    temps = hwmon_temperatures(hwmon)
    gen, width, gen_max, width_max = pcie_link(device)
    figures = {
        "mem_total": _whole(device / "mem_info_vram_total", MIB),
        "mem_used": _whole(device / "mem_info_vram_used", MIB),
        "util_gpu": _whole(device / "gpu_busy_percent"),
        "util_mem": _whole(device / "mem_busy_percent"),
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
    """Return power, fan, clock and limit figures from amdgpu's hwmon."""
    if hwmon is None:
        return {"unavailable": (("fan", "tile.fan.laptop"),)}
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
    """Return the number in a file divided by `scale`, rounded, or None."""
    value = read_number(path, scale)
    return round(value) if value is not None else None


def _max_clock(path):
    """Return the highest clock (MHz) in a pp_dpm_* file, or None."""
    clocks = [int(m) for m in _DPM_LINE.findall(read_text(path))]
    return max(clocks) if clocks else None
