"""MODEL: reading the kernel's hardware files under /sys.

The kernel publishes temperatures, clocks and power for every graphics
card as small text files. These helpers read them safely: a missing or
unreadable file simply gives None.
"""

import re
from pathlib import Path

from .system import read_text

# PCIe transfer speed (GT/s) to PCIe generation.
PCIE_GENERATIONS = {
    "2.5": 1, "5.0": 2, "8.0": 3, "16.0": 4, "32.0": 5, "64.0": 6,
}


def read_number(path, scale=1.0):
    """Return the number in a file divided by `scale`, or None."""
    text = read_text(path)
    try:
        return int(text) / scale
    except ValueError:
        return None


def find_hwmon(device_dir):
    """Return the device's first hwmon folder, or None."""
    folders = sorted(Path(device_dir).glob("hwmon/hwmon*"))
    return folders[0] if folders else None


def hwmon_temperatures(hwmon):
    """Return {label: °C} for every temperature sensor in `hwmon`.

    Sensors without a label are named temp1, temp2 and so on.
    """
    temps = {}
    if hwmon is None:
        return temps
    for path in sorted(Path(hwmon).glob("temp*_input")):
        prefix = path.name[:-len("_input")]
        name = read_text(path.with_name(prefix + "_label")) or prefix
        value = read_number(path, 1000)
        if value is not None:
            temps[name.lower()] = round(value)
    return temps


def bound_driver(device_dir):
    """Return the name of the kernel driver bound to a PCI device."""
    link = Path(device_dir) / "driver"
    return link.resolve().name if link.exists() else "none"


def pcie_link(device_dir):
    """Return (gen now, width now, gen max, width max) for a device."""
    device = Path(device_dir)
    return (_pcie_gen(device / "current_link_speed"),
            _int_or_none(device / "current_link_width"),
            _pcie_gen(device / "max_link_speed"),
            _int_or_none(device / "max_link_width"))


def _pcie_gen(path):
    """Return the PCIe generation for a link-speed file, or None."""
    match = re.match(r"([\d.]+)", read_text(path))   # "8.0 GT/s PCIe"
    return PCIE_GENERATIONS.get(match.group(1)) if match else None


def _int_or_none(path):
    """Return the whole number in a file, or None."""
    value = read_number(path)
    return int(value) if value is not None else None
