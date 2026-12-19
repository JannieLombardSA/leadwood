"""MODEL: finding every graphics card and reading its figures.

Every NVIDIA, AMD and Intel graphics card is found with lspci, so the
app picks them up by itself. Each make then has its own reader in
models/vendors/, because each driver reports its figures differently.
"""

import re
import shlex
from dataclasses import dataclass, replace
from pathlib import Path

from .gpu_types import PciCard
from .system import kernel_release, mesa_version, read_text, run
from .vendors.amd import AmdReader
from .vendors.intel import IntelReader
from .vendors.nvidia import NvidiaReader

# Where Linux describes the processor.
CPUINFO = Path("/proc/cpuinfo")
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
# An Intel Core model number and its letters, from the processor's
# name: "i5-9300H" gives ("9300", "H"), "Ultra 7 155H" gives ("155",
# "H"), "Core(TM) 7 150U" gives ("150", "U").
_INTEL_CORE = re.compile(
    r"Core\(TM\) (?:Ultra |i)?[3579][- ](\d{3,5})([A-Z]*)\b")
# Noise in processor names: "(R)", "(TM)", "12th Gen ", the trailing
# " CPU", "@ 2.40GHz" and "with Radeon Graphics" parts.
_NAME_NOISE = re.compile(
    r"\((?:R|TM)\)|\b\d+(?:st|nd|rd|th) Gen |\s+CPU\b|\s*@.*$"
    r"|\s+with Radeon.*$|\s+\d+-Core Processor$")
# Intel Core models without built-in graphics: any with an F ("F",
# "KF"), and the high-end desktop chips ending in exactly "X" or "XE".
# Laptop "HX" chips do have built-in graphics.
NO_GRAPHICS_MARK = "F"
NO_GRAPHICS_ENDINGS = ("X", "XE")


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


@dataclass(frozen=True)
class MissingBuiltIn:
    """Built-in graphics that are switched off."""

    make: str        # "intel" or "amd"
    # The processor's name, e.g. "Intel(R) Core(TM) i5-9300H CPU".
    processor: str


def processor_model(cpuinfo):
    """Read the processor's name, and whether it is a virtual machine's.

    Arguments:
    cpuinfo -- the text of /proc/cpuinfo

    Returns:
    (name, virtual): the first "model name" ('' if none) and True when
    the "hypervisor" flag shows a virtual machine.
    """
    model, virtual = "", False
    for line in cpuinfo.splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "flags" and "hypervisor" in value.split():
            virtual = True
        if key.strip() == "model name" and not model:
            model = value.strip()
    return model, virtual


def plain_processor_name(model):
    """Shorten a processor's name to what people know it by.

    Arguments:
    model -- e.g. "Intel(R) Core(TM) i5-9300H CPU @ 2.40GHz"

    Returns:
    e.g. "Intel Core i5-9300H".
    """
    return " ".join(_NAME_NOISE.sub("", model).split())


def built_in_make(model):
    """Tell whether a processor has graphics built in.

    Only names that clearly say so count, so the app never claims
    built-in graphics a processor doesn't have.

    Arguments:
    model -- the processor's name from /proc/cpuinfo

    Returns:
    "intel" or "amd" when it has built-in graphics; '' when it hasn't
    or it can't be told.
    """
    if "Radeon" in model:
        return "amd"
    match = _INTEL_CORE.search(model)
    if match is None:
        return ""
    letters = match.group(2)
    if NO_GRAPHICS_MARK in letters or letters in NO_GRAPHICS_ENDINGS:
        return ""
    return "intel"


def missing_built_in(vendors, cpuinfo):
    """Find built-in graphics that are switched off.

    A processor with built-in graphics whose chip isn't among the
    graphics cards Linux sees has had them switched off, nearly always
    in the firmware (BIOS or UEFI) settings. Virtual machines are left
    out: they never pass the processor's graphics through.

    Arguments:
    vendors -- the makes of the graphics cards found
    cpuinfo -- the text of /proc/cpuinfo

    Returns:
    A MissingBuiltIn, or None when nothing is missing.
    """
    model, virtual = processor_model(cpuinfo)
    make = "" if virtual else built_in_make(model)
    if not make or make in vendors:
        return None
    return MissingBuiltIn(make, plain_processor_name(model))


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
        # The processor's description; tests point this elsewhere.
        self.cpuinfo_path = CPUINFO
        # The MissingBuiltIn, or None. Worked out with every reading,
        # as cards can come and go.
        self.missing_built_in = None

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
        self.missing_built_in = missing_built_in(
            {c.vendor for c in cards}, read_text(self.cpuinfo_path))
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
