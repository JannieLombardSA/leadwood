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
    """Read a number from a kernel file and convert its unit.

    The kernel writes whole numbers in small units (thousandths of a
    degree, microwatts), so `scale` turns them into everyday units.

    Arguments:
    path -- the file to read
    scale -- what to divide by, e.g. 1000 for millidegrees to °C

    Returns:
    The number divided by `scale`, or None if the file is missing or
    doesn't hold a whole number.
    """
    text = read_text(path)
    try:
        return int(text) / scale
    except ValueError:
        return None


def find_hwmon(device_dir):
    """Find a device's hardware-monitor folder.

    "hwmon" (hardware monitoring) is where the kernel puts a device's
    sensors: temperatures, fans and power.

    Arguments:
    device_dir -- the device's folder under /sys/bus/pci/devices

    Returns:
    The first hwmon folder, or None if the device has no sensors.
    """
    folders = sorted(Path(device_dir).glob("hwmon/hwmon*"))
    return folders[0] if folders else None


def hwmon_temperatures(hwmon):
    """Read every temperature sensor in a hardware-monitor folder.

    Arguments:
    hwmon -- the folder from find_hwmon(), or None

    Returns:
    A dict of {sensor name: °C}, e.g. {"edge": 46, "junction": 52}.
    Sensors without a label are named temp1, temp2 and so on.
    """
    temps = {}
    if hwmon is None:
        return temps
    # Each sensor N has tempN_input (the reading) and, often,
    # tempN_label (its name).
    for path in sorted(Path(hwmon).glob("temp*_input")):
        prefix = path.name[:-len("_input")]
        name = read_text(path.with_name(prefix + "_label")) or prefix
        value = read_number(path, 1000)
        if value is not None:
            temps[name.lower()] = round(value)
    return temps


def bound_driver(device_dir):
    """Name the kernel driver that runs a PCI device.

    Arguments:
    device_dir -- the device's folder under /sys/bus/pci/devices

    Returns:
    The driver's name, e.g. "nvidia", "amdgpu" or "i915", or "none".
    """
    # "driver" is a link to the driver's own folder; its name is the
    # driver's name.
    link = Path(device_dir) / "driver"
    return link.resolve().name if link.exists() else "none"


def pcie_link(device_dir):
    """Read how a device is connected to the motherboard.

    Arguments:
    device_dir -- the device's folder under /sys/bus/pci/devices

    Returns:
    (generation now, lanes now, highest generation, most lanes); any
    part can be None. Cards drop to a slower link when idle to save
    power, so "now" is often lower than "highest".
    """
    device = Path(device_dir)
    return (_pcie_gen(device / "current_link_speed"),
            _int_or_none(device / "current_link_width"),
            _pcie_gen(device / "max_link_speed"),
            _int_or_none(device / "max_link_width"))


def _pcie_gen(path):
    """Turn a link-speed file into a PCIe generation.

    Arguments:
    path -- e.g. current_link_speed, which holds "8.0 GT/s PCIe"

    Returns:
    The generation (3 for 8.0 GT/s), or None.
    """
    # The leading number of "8.0 GT/s PCIe" -> "8.0"
    match = re.match(r"([\d.]+)", read_text(path))
    return PCIE_GENERATIONS.get(match.group(1)) if match else None


def _int_or_none(path):
    """Read a whole number from a file.

    Arguments:
    path -- the file to read

    Returns:
    The number, or None.
    """
    value = read_number(path)
    return int(value) if value is not None else None
