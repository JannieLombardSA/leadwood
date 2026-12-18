"""MODEL – what we know about each NVIDIA card, and how we find it out.

Figures come from three places:
  * lspci            – which NVIDIA cards exist (works even with no NVIDIA driver)
  * nvidia-smi       – live figures, temperature limits, running programs, CUDA version
  * /sys             – which kernel driver is bound to each card

Different driver versions support different nvidia-smi fields, and asking for
an unknown field makes the whole query fail. So we first ask nvidia-smi which
fields it supports (--help-query-gpu), then only request those.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .system import CommandResult, read_text, run

NVIDIA_PCI_VENDOR = "10de"
DISPLAY_CLASSES = {"VGA compatible controller", "3D controller", "Display controller"}

# (our name, nvidia-smi field names to try in order – newest first)
WANTED_FIELDS: list[tuple[str, list[str]]] = [
    ("slot", ["pci.bus_id"]),
    ("index", ["index"]),
    ("name", ["name"]),
    ("driver_version", ["driver_version"]),
    ("vbios", ["vbios_version"]),
    ("compute_cap", ["compute_cap"]),
    ("mem_total", ["memory.total"]),
    ("mem_used", ["memory.used"]),
    ("mem_free", ["memory.free"]),
    ("mem_reserved", ["memory.reserved"]),
    ("temp", ["temperature.gpu"]),
    ("fan", ["fan.speed"]),
    ("util_gpu", ["utilization.gpu"]),
    ("util_mem", ["utilization.memory"]),
    ("util_enc", ["utilization.encoder"]),
    ("util_dec", ["utilization.decoder"]),
    ("power", ["power.draw.instant", "power.draw"]),
    ("power_limit", ["power.limit"]),
    ("power_default", ["power.default_limit"]),
    ("power_max", ["power.max_limit"]),
    ("clk_gr", ["clocks.gr"]),
    ("clk_sm", ["clocks.sm"]),
    ("clk_mem", ["clocks.mem"]),
    ("clk_video", ["clocks.video"]),
    ("clk_gr_max", ["clocks.max.gr"]),
    ("clk_mem_max", ["clocks.max.mem"]),
    ("pstate", ["pstate"]),
    ("pcie_gen", ["pcie.link.gen.gpucurrent", "pcie.link.gen.current"]),
    ("pcie_gen_max", ["pcie.link.gen.max"]),
    ("pcie_width", ["pcie.link.width.current"]),
    ("pcie_width_max", ["pcie.link.width.max"]),
    ("clock_reasons", ["clocks_event_reasons.active", "clocks_throttle_reasons.active"]),
    ("display_active", ["display_active"]),
    ("persistence", ["persistence_mode"]),
]

# Used when nvidia-smi can't tell us what it supports (very old drivers).
SAFE_FIELDS = {"pci.bus_id", "index", "name", "driver_version", "vbios_version",
               "memory.total", "memory.used", "memory.free", "temperature.gpu",
               "fan.speed", "utilization.gpu", "utilization.memory", "power.draw",
               "power.limit", "clocks.gr", "clocks.mem", "pstate"}

# NVML "clock event reasons" bit flags: why the GPU isn't running at full speed.
CLOCK_REASONS = [
    (0x001, "Idle – nothing needs the GPU right now"),
    (0x002, "Held by an application clock setting"),
    (0x004, "Power limit reached"),
    (0x008, "Hardware slowdown (temperature or power)"),
    (0x010, "Sync boost"),
    (0x020, "Too hot – software thermal limit"),
    (0x040, "Too hot – hardware thermal limit"),
    (0x080, "Power brake from the power supply"),
    (0x100, "Display clock setting"),
]


@dataclass(frozen=True)
class GpuProcess:
    pid: int
    kind: str          # "Graphics", "Compute" or "Graphics + compute"
    path: str
    memory_mib: int | None

    @property
    def name(self) -> str:
        return os.path.basename(self.path.rstrip("/")) or self.path or "?"


@dataclass(frozen=True)
class Thresholds:
    slowdown_c: int | None = None
    shutdown_c: int | None = None
    max_operating_c: int | None = None
    target_c: int | None = None


@dataclass(frozen=True)
class GpuInfo:
    slot: str                          # PCI address, e.g. 0000:01:00.0
    name: str
    kernel_driver: str                 # nvidia, nouveau or none
    live: bool = False                 # True when figures came from nvidia-smi
    index: int | None = None
    driver_version: str = ""
    cuda_version: str = ""
    vbios: str = ""
    compute_cap: str = ""
    mem_total: int | None = None       # MiB
    mem_used: int | None = None
    mem_free: int | None = None
    mem_reserved: int | None = None
    temp: int | None = None            # °C
    fan: int | None = None             # %
    util_gpu: int | None = None        # %
    util_mem: int | None = None
    util_enc: int | None = None
    util_dec: int | None = None
    power: float | None = None         # W
    power_limit: float | None = None
    power_default: float | None = None
    power_max: float | None = None
    clk_gr: int | None = None          # MHz
    clk_sm: int | None = None
    clk_mem: int | None = None
    clk_video: int | None = None
    clk_gr_max: int | None = None
    clk_mem_max: int | None = None
    pstate: str = ""
    pcie_gen: int | None = None
    pcie_gen_max: int | None = None
    pcie_width: int | None = None
    pcie_width_max: int | None = None
    clock_reasons: tuple[str, ...] = ()
    display_active: str = ""
    persistence: str = ""
    thresholds: Thresholds = Thresholds()
    processes: tuple[GpuProcess, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------- parsers ---

def _int(value: str | None):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _float(value: str | None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: str | None) -> str:
    if not value or value.startswith("[") or value in ("N/A", "Not Supported"):
        return ""
    return value


def normalise_slot(slot: str) -> str:
    """nvidia-smi says 00000000:01:00.0, the kernel says 0000:01:00.0 – make them match."""
    slot = slot.strip().lower()
    if slot.count(":") == 1:
        slot = "0000:" + slot
    return slot[-12:]


def parse_supported_fields(help_text: str) -> set[str]:
    """Pull the field names out of `nvidia-smi --help-query-gpu`."""
    names = set()
    for line in help_text.splitlines():
        if line.startswith('"'):
            names.update(re.findall(r'"([A-Za-z0-9_.]+)"', line))
    return names


def choose_fields(supported: set[str]) -> list[tuple[str, str]]:
    """Return [(our name, nvidia-smi field)] for every wanted field the driver supports."""
    supported = supported or SAFE_FIELDS
    chosen = []
    for key, candidates in WANTED_FIELDS:
        for candidate in candidates:
            if candidate in supported:
                chosen.append((key, candidate))
                break
    return chosen


def parse_query(text: str, keys: list[str]) -> dict[str, dict[str, str]]:
    """Parse `--query-gpu=... --format=csv,noheader,nounits` into {slot: {key: value}}."""
    rows = {}
    for line in text.splitlines():
        values = [v.strip() for v in line.split(", ")]
        if len(values) == len(keys):
            row = dict(zip(keys, values))
            rows[normalise_slot(row["slot"])] = row
    return rows


def decode_clock_reasons(value: str) -> tuple[str, ...]:
    try:
        bits = int(value, 16)
    except (TypeError, ValueError):
        return ()
    return tuple(text for bit, text in CLOCK_REASONS if bits & bit)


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


def parse_thresholds(text: str) -> Thresholds:
    """Parse `nvidia-smi -q -d TEMPERATURE` for the card's temperature limits."""
    def find(label):
        match = re.search(rf"{label}\s*:\s*(\d+)\s*C", text)
        return int(match.group(1)) if match else None

    return Thresholds(slowdown_c=find("GPU Slowdown Temp"),
                      shutdown_c=find("GPU Shutdown Temp"),
                      max_operating_c=find("GPU Max Operating Temp"),
                      target_c=find("GPU Target Temperature"))


_PROCESS_ROW = re.compile(
    r"^\|\s+(\d+)\s+(?:\S+\s+\S+\s+)?(\d+)\s+(C\+G|C|G)\s+(.+?)\s+(\d+)?(?:MiB|N/A)\s*\|$")
_KINDS = {"G": "Graphics", "C": "Compute", "C+G": "Graphics + compute"}


def parse_smi_summary(text: str) -> tuple[str, dict[int, list[GpuProcess]]]:
    """From plain `nvidia-smi` output, get the CUDA version and programs per GPU index."""
    cuda = re.search(r"CUDA(?: Driver)? Version\s*:\s*([\d.]+)", text)
    processes: dict[int, list[GpuProcess]] = {}
    in_processes = False
    for line in text.splitlines():
        if "Processes:" in line:
            in_processes = True
            continue
        if not in_processes:
            continue
        match = _PROCESS_ROW.match(line.strip())
        if match:
            index, pid, kind, path, mem = match.groups()
            processes.setdefault(int(index), []).append(
                GpuProcess(int(pid), _KINDS[kind], path.strip(), _int(mem)))
    return (cuda.group(1) if cuda else ""), processes


# ---------------------------------------------------------------- service ---

class GpuService:
    """Finds NVIDIA cards and reads their figures."""

    def __init__(self, runner: Callable[[list[str]], CommandResult] = run,
                 pci_root: str = "/sys/bus/pci/devices",
                 module_version_file: str = "/sys/module/nvidia/version"):
        self._run = runner
        self._pci_root = Path(pci_root)
        self._module_version_file = module_version_file
        self._fields: list[tuple[str, str]] | None = None
        self._thresholds: dict[str, Thresholds] = {}

    def _query_fields(self) -> list[tuple[str, str]]:
        if self._fields is None:
            help_text = self._run(["nvidia-smi", "--help-query-gpu"]).stdout
            self._fields = choose_fields(parse_supported_fields(help_text))
        return self._fields

    def _card_thresholds(self, slot: str) -> Thresholds:
        if slot not in self._thresholds:
            text = self._run(["nvidia-smi", "-q", "-d", "TEMPERATURE", "-i", slot]).stdout
            self._thresholds[slot] = parse_thresholds(text)
        return self._thresholds[slot]

    def read(self, live: bool = True) -> list[GpuInfo]:
        """Return one GpuInfo per NVIDIA card.

        live=False skips nvidia-smi. On laptops, nvidia-smi wakes a sleeping
        NVIDIA chip, so leaving live figures off saves battery.
        """
        cards = parse_lspci(self._run(["lspci", "-D", "-mm", "-d", f"{NVIDIA_PCI_VENDOR}:"]).stdout)
        loaded_version = read_text(self._module_version_file)
        rows: dict[str, dict[str, str]] = {}
        cuda, processes = "", {}

        if live and cards:
            fields = self._query_fields()
            keys = [k for k, _ in fields]
            query = self._run(["nvidia-smi", "--query-gpu=" + ",".join(f for _, f in fields),
                               "--format=csv,noheader,nounits"])
            rows = parse_query(query.stdout, keys) if query.returncode == 0 else {}
            if rows:
                cuda, processes = parse_smi_summary(self._run(["nvidia-smi"]).stdout)

        result = []
        for slot, lspci_name in cards:
            driver_link = self._pci_root / slot / "driver"
            kernel_driver = driver_link.resolve().name if driver_link.exists() else "none"
            r = rows.get(slot)
            if not r:
                result.append(GpuInfo(
                    slot=slot, name=lspci_name, kernel_driver=kernel_driver,
                    driver_version=loaded_version if kernel_driver == "nvidia" else "",
                    thresholds=self._thresholds.get(slot, Thresholds())))
                continue
            index = _int(r.get("index"))
            result.append(GpuInfo(
                slot=slot,
                name=_text(r.get("name")) or lspci_name,
                kernel_driver=kernel_driver,
                live=True,
                index=index,
                driver_version=_text(r.get("driver_version")) or loaded_version,
                cuda_version=cuda,
                vbios=_text(r.get("vbios")),
                compute_cap=_text(r.get("compute_cap")),
                mem_total=_int(r.get("mem_total")),
                mem_used=_int(r.get("mem_used")),
                mem_free=_int(r.get("mem_free")),
                mem_reserved=_int(r.get("mem_reserved")),
                temp=_int(r.get("temp")),
                fan=_int(r.get("fan")),
                util_gpu=_int(r.get("util_gpu")),
                util_mem=_int(r.get("util_mem")),
                util_enc=_int(r.get("util_enc")),
                util_dec=_int(r.get("util_dec")),
                power=_float(r.get("power")),
                power_limit=_float(r.get("power_limit")),
                power_default=_float(r.get("power_default")),
                power_max=_float(r.get("power_max")),
                clk_gr=_int(r.get("clk_gr")),
                clk_sm=_int(r.get("clk_sm")),
                clk_mem=_int(r.get("clk_mem")),
                clk_video=_int(r.get("clk_video")),
                clk_gr_max=_int(r.get("clk_gr_max")),
                clk_mem_max=_int(r.get("clk_mem_max")),
                pstate=_text(r.get("pstate")),
                pcie_gen=_int(r.get("pcie_gen")),
                pcie_gen_max=_int(r.get("pcie_gen_max")),
                pcie_width=_int(r.get("pcie_width")),
                pcie_width_max=_int(r.get("pcie_width_max")),
                clock_reasons=decode_clock_reasons(r.get("clock_reasons", "")),
                display_active=_text(r.get("display_active")),
                persistence=_text(r.get("persistence")),
                thresholds=self._card_thresholds(slot),
                processes=tuple(processes.get(index, [])) if index is not None else (),
            ))
        return result
