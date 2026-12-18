"""MODEL: finding every graphics card and reading its figures.

Every NVIDIA, AMD and Intel graphics card is found with lspci, so the
app picks them up by itself. Each make then has its own reader in
models/vendors/, because each driver reports its figures differently.
"""

import re
import shlex
from dataclasses import replace
from pathlib import Path

from .gpu_types import PciCard
from .system import kernel_release, mesa_version, run
from .vendors.amd import AmdReader
from .vendors.intel import IntelReader
from .vendors.nvidia import NvidiaReader

# PCI vendor numbers of the three makes the app supports.
VENDOR_IDS = {"10de": "nvidia", "1002": "amd", "8086": "intel"}
# Cards are listed in this order, so a laptop's NVIDIA card comes first.
VENDOR_ORDER = ("nvidia", "amd", "intel", "other")
# PCI device classes that are graphics: VGA (0300), 3D controller (0302,
# the NVIDIA chip in most laptops) and other display controller (0380).
DISPLAY_CLASSES = {"0300", "0302", "0380"}
# A 4-digit hex number in brackets at the end: "Intel Corporation [8086]"
_TRAILING_ID = re.compile(r"\s*\[([0-9a-f]{4})\]$")
# The marketing name in brackets: "TU117M [GeForce GTX 1650]"
_BRACKETED = re.compile(r"\[(.+)\]")


def normalise_slot(slot):
    """Write a PCI address the way the kernel's /sys folders name it.

    Arguments:
    slot -- an address as lspci or nvidia-smi prints it: "01:00.0",
            "0000:01:00.0" or nvidia-smi's "00000000:01:00.0"

    Returns:
    The address as "0000:01:00.0", so cards found by different tools
    can be matched up.
    """
    clean = slot.strip().lower()
    if clean.count(":") == 1:
        return "0000:" + clean
    # nvidia-smi pads the first part to 8 digits; the kernel uses 4.
    # The last 12 characters are always "dddd:bb:dd.f".
    return clean[-12:]


def parse_lspci(text):
    """Find the graphics cards in lspci's list of devices.

    Arguments:
    text -- the output of `lspci -D -mm -nn`, where every device is one
            line of quoted fields: slot, class, vendor, device, ...

    Returns:
    A PciCard for every graphics card, in lspci's order.
    """
    cards = []
    for line in text.splitlines():
        try:
            # shlex splits the line like a shell does, so each quoted
            # field (which contains spaces) stays in one piece.
            parts = shlex.split(line)
        except ValueError:
            continue
        card = _card_from(parts)
        if card is not None:
            cards.append(card)
    return cards


def _card_from(parts):
    """Turn one lspci line's fields into a PciCard.

    Arguments:
    parts -- the fields, e.g. ["0000:01:00.0", "3D controller [0302]",
             "NVIDIA Corporation [10de]", "TU117M [GeForce GTX 1650]
             [1f91]", ...]

    Returns:
    The PciCard, or None if the device isn't a graphics card.
    """
    if len(parts) < 4 or _trailing_id(parts[1]) not in DISPLAY_CLASSES:
        return None
    vendor = VENDOR_IDS.get(_trailing_id(parts[2]), "other")
    # Drop the device number, then prefer the name in brackets
    # ("GeForce GTX 1650") over the chip's code name ("TU117M").
    device = _TRAILING_ID.sub("", parts[3])
    inner = _BRACKETED.search(device)
    name = inner.group(1) if inner else device
    return PciCard(normalise_slot(parts[0]), vendor, name)


def _trailing_id(text):
    """Take the number in brackets off the end of an lspci field.

    Arguments:
    text -- e.g. "NVIDIA Corporation [10de]"

    Returns:
    The number, e.g. "10de", or ''.
    """
    match = _TRAILING_ID.search(text)
    return match.group(1) if match else ""


class GpuService:
    """Finds every graphics card and reads its figures."""

    def __init__(self, runner=run, sys_root="/sys"):
        """Set up the readers for each make.

        Arguments:
        runner -- runs commands (tests pass a fake one)
        sys_root -- where the kernel's /sys files are (tests pass a
                    folder of pretend files)
        """
        self._run = runner
        root = Path(sys_root)
        self._nvidia = NvidiaReader(runner, root)
        self._readers = {"amd": AmdReader(root), "intel": IntelReader(root)}
        # (kernel version, Mesa version), read once and kept, because
        # they only change after an update and a restart.
        self._versions = None

    def clear_cache(self):
        """Forget the kernel and Mesa versions so they're read again."""
        self._versions = None

    def read(self, live=True):
        """Read every graphics card.

        Arguments:
        live -- False reads nothing that wakes a sleeping graphics
                chip, which saves battery on laptops

        Returns:
        A list with one GpuInfo per card, NVIDIA first.
        """
        listing = self._run(["lspci", "-D", "-mm", "-nn"]).stdout
        cards = sorted(parse_lspci(listing),
                       key=lambda c: VENDOR_ORDER.index(c.vendor))
        # All NVIDIA cards are read with one nvidia-smi call; the
        # others are read one by one from /sys. Both fill `found`,
        # keyed by PCI slot.
        nvidia = [c for c in cards if c.vendor == "nvidia"]
        found = self._nvidia.read_all(nvidia, live)
        for card in cards:
            reader = self._readers.get(card.vendor)
            if reader is not None:
                found[card.slot] = reader.read(card, live)
        kernel, mesa = self._kernel_and_mesa()
        # GpuInfo is frozen, so replace() makes a copy with the
        # versions filled in.
        return [replace(found[c.slot], kernel_version=kernel,
                        mesa_version=mesa)
                for c in cards if c.slot in found]

    def _kernel_and_mesa(self):
        """Give the kernel and Mesa versions, reading them only once.

        Returns:
        (kernel version, Mesa version).
        """
        if self._versions is None:
            self._versions = (kernel_release(), mesa_version(self._run))
        return self._versions
