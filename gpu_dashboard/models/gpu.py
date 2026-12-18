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

VENDOR_IDS = {"10de": "nvidia", "1002": "amd", "8086": "intel"}
VENDOR_ORDER = ("nvidia", "amd", "intel", "other")
DISPLAY_CLASSES = {"0300", "0302", "0380"}
_TRAILING_ID = re.compile(r"\s*\[([0-9a-f]{4})\]$")   # "Intel [8086]"
_BRACKETED = re.compile(r"\[(.+)\]")                  # "TU117M [GTX]"


def normalise_slot(slot):
    """Return a PCI address in the kernel's form, e.g. 0000:01:00.0."""
    clean = slot.strip().lower()
    if clean.count(":") == 1:
        return "0000:" + clean
    return clean[-12:]


def parse_lspci(text):
    """Return a PciCard for every graphics card in `lspci -D -mm -nn`."""
    cards = []
    for line in text.splitlines():
        try:
            parts = shlex.split(line)
        except ValueError:
            continue
        card = _card_from(parts)
        if card is not None:
            cards.append(card)
    return cards


def _card_from(parts):
    """Return a PciCard for one parsed lspci line, or None."""
    if len(parts) < 4 or _trailing_id(parts[1]) not in DISPLAY_CLASSES:
        return None
    vendor = VENDOR_IDS.get(_trailing_id(parts[2]), "other")
    device = _TRAILING_ID.sub("", parts[3])
    inner = _BRACKETED.search(device)
    name = inner.group(1) if inner else device
    return PciCard(normalise_slot(parts[0]), vendor, name)


def _trailing_id(text):
    """Return the hex ID at the end of an lspci field, or ''."""
    match = _TRAILING_ID.search(text)
    return match.group(1) if match else ""


class GpuService:
    """Finds every graphics card and reads its figures."""

    def __init__(self, runner=run, sys_root="/sys"):
        """Use `runner` for commands and `sys_root` for /sys files."""
        self._run = runner
        root = Path(sys_root)
        self._nvidia = NvidiaReader(runner, root)
        self._readers = {"amd": AmdReader(root), "intel": IntelReader(root)}
        self._versions = None

    def clear_cache(self):
        """Forget the kernel and Mesa versions so they're read again."""
        self._versions = None

    def read(self, live=True):
        """Return one GpuInfo per graphics card, NVIDIA first.

        live=False reads nothing that wakes a sleeping graphics chip,
        which saves battery on laptops.
        """
        listing = self._run(["lspci", "-D", "-mm", "-nn"]).stdout
        cards = sorted(parse_lspci(listing),
                       key=lambda c: VENDOR_ORDER.index(c.vendor))
        nvidia = [c for c in cards if c.vendor == "nvidia"]
        found = self._nvidia.read_all(nvidia, live)
        for card in cards:
            reader = self._readers.get(card.vendor)
            if reader is not None:
                found[card.slot] = reader.read(card, live)
        kernel, mesa = self._kernel_and_mesa()
        return [replace(found[c.slot], kernel_version=kernel,
                        mesa_version=mesa)
                for c in cards if c.slot in found]

    def _kernel_and_mesa(self):
        """Return (kernel version, Mesa version), read once."""
        if self._versions is None:
            self._versions = (kernel_release(), mesa_version(self._run))
        return self._versions
