"""MODEL – what we know about each NVIDIA card, and how we find it out."""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .system import CommandResult, read_text, run

NVIDIA_PCI_VENDOR = "10de"
DISPLAY_CLASSES = {"VGA compatible controller", "3D controller", "Display controller"}

SMI_FIELDS = [
    "pci.bus_id", "name", "driver_version", "vbios_version",
    "memory.total", "memory.used", "temperature.gpu", "utilization.gpu",
    "power.draw", "power.limit", "clocks.gr", "clocks.mem", "pstate",
]


@dataclass(frozen=True)
class GpuInfo:
    slot: str                         # PCI address, e.g. 0000:01:00.0
    name: str
    kernel_driver: str                # nvidia, nouveau or none
    driver_version: str = ""
    vbios: str = ""
    memory_total_mib: int | None = None
    memory_used_mib: int | None = None
    temperature_c: int | None = None
    utilisation_pct: int | None = None
    power_w: float | None = None
    power_limit_w: float | None = None
    core_clock_mhz: int | None = None
    memory_clock_mhz: int | None = None
    pstate: str = ""
    live: bool = False                # True when the figures came from nvidia-smi


# ---------------------------------------------------------------- parsers ---

def _number(value: str, kind=int):
    """nvidia-smi prints '[N/A]' or '[Not Supported]' for figures a card can't report."""
    try:
        return kind(float(value))
    except (TypeError, ValueError):
        return None


def _text(value: str) -> str:
    return "" if not value or value.startswith("[") or value == "N/A" else value


def normalise_slot(slot: str) -> str:
    """nvidia-smi says 00000000:01:00.0, the kernel says 0000:01:00.0 – make them match."""
    slot = slot.strip().lower()
    if slot.count(":") == 1:
        slot = "0000:" + slot
    return slot[-12:]


def parse_nvidia_smi(text: str) -> dict[str, dict[str, str]]:
    """Parse `nvidia-smi --query-gpu=<SMI_FIELDS> --format=csv,noheader,nounits`."""
    rows = {}
    for line in text.splitlines():
        values = [v.strip() for v in line.split(",")]
        if len(values) == len(SMI_FIELDS):
            row = dict(zip(SMI_FIELDS, values))
            rows[normalise_slot(row["pci.bus_id"])] = row
    return rows


def parse_lspci(text: str) -> list[tuple[str, str]]:
    """Parse `lspci -D -mm -d 10de:` into [(slot, name)] for display devices only."""
    cards = []
    for line in text.splitlines():
        try:
            parts = shlex.split(line)
        except ValueError:
            continue
        if len(parts) < 4 or parts[1] not in DISPLAY_CLASSES:
            continue
        device = parts[3]
        bracket = re.search(r"\[(.+)\]", device)      # "TU117M [GeForce GTX 1650 Mobile]"
        cards.append((normalise_slot(parts[0]), bracket.group(1) if bracket else device))
    return cards


# ---------------------------------------------------------------- service ---

class GpuService:
    """Finds NVIDIA cards and reads their figures."""

    def __init__(self, runner: Callable[[list[str]], CommandResult] = run,
                 pci_root: str = "/sys/bus/pci/devices",
                 module_version_file: str = "/sys/module/nvidia/version"):
        self._run = runner
        self._pci_root = Path(pci_root)
        self._module_version_file = module_version_file

    def read(self, live: bool = True) -> list[GpuInfo]:
        """Return one GpuInfo per NVIDIA card.

        live=False skips nvidia-smi. On laptops, nvidia-smi wakes a sleeping
        NVIDIA chip, so leaving live figures off saves battery.
        """
        cards = parse_lspci(self._run(["lspci", "-D", "-mm", "-d", f"{NVIDIA_PCI_VENDOR}:"]).stdout)
        smi = {}
        if live:
            fields = ",".join(SMI_FIELDS)
            smi = parse_nvidia_smi(self._run(
                ["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"]).stdout)
        loaded_version = read_text(self._module_version_file)

        result = []
        for slot, lspci_name in cards:
            driver_link = self._pci_root / slot / "driver"
            kernel_driver = driver_link.resolve().name if driver_link.exists() else "none"
            s = smi.get(slot)
            if s:
                result.append(GpuInfo(
                    slot=slot,
                    name=_text(s["name"]) or lspci_name,
                    kernel_driver=kernel_driver,
                    driver_version=_text(s["driver_version"]) or loaded_version,
                    vbios=_text(s["vbios_version"]),
                    memory_total_mib=_number(s["memory.total"]),
                    memory_used_mib=_number(s["memory.used"]),
                    temperature_c=_number(s["temperature.gpu"]),
                    utilisation_pct=_number(s["utilization.gpu"]),
                    power_w=_number(s["power.draw"], float),
                    power_limit_w=_number(s["power.limit"], float),
                    core_clock_mhz=_number(s["clocks.gr"]),
                    memory_clock_mhz=_number(s["clocks.mem"]),
                    pstate=_text(s["pstate"]),
                    live=True,
                ))
            else:
                result.append(GpuInfo(
                    slot=slot, name=lspci_name, kernel_driver=kernel_driver,
                    driver_version=loaded_version if kernel_driver == "nvidia" else ""))
        return result
