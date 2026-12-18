"""MODEL: reading NVIDIA cards with nvidia-smi.

Different driver versions support different nvidia-smi fields, and
asking for an unknown one makes the whole query fail. So the reader
first asks nvidia-smi which fields it supports (--help-query-gpu) and
only requests those.
"""

import re

from ..gpu_types import GpuInfo, GpuProcess, Thresholds
from ..sysfs import bound_driver
from ..system import read_text

# (our name, nvidia-smi field names to try in order, newest first)
WANTED_FIELDS = (
    ("slot", ("pci.bus_id",)),
    ("index", ("index",)),
    ("name", ("name",)),
    ("driver_version", ("driver_version",)),
    ("vbios", ("vbios_version",)),
    ("compute_cap", ("compute_cap",)),
    ("mem_total", ("memory.total",)),
    ("mem_used", ("memory.used",)),
    ("mem_free", ("memory.free",)),
    ("mem_reserved", ("memory.reserved",)),
    ("temp", ("temperature.gpu",)),
    ("fan", ("fan.speed",)),
    ("util_gpu", ("utilization.gpu",)),
    ("util_mem", ("utilization.memory",)),
    ("util_enc", ("utilization.encoder",)),
    ("util_dec", ("utilization.decoder",)),
    ("power", ("power.draw.instant", "power.draw")),
    ("power_limit", ("power.limit",)),
    ("power_default", ("power.default_limit",)),
    ("power_max", ("power.max_limit",)),
    ("clk_gr", ("clocks.gr",)),
    ("clk_sm", ("clocks.sm",)),
    ("clk_mem", ("clocks.mem",)),
    ("clk_video", ("clocks.video",)),
    ("clk_gr_max", ("clocks.max.gr",)),
    ("clk_mem_max", ("clocks.max.mem",)),
    ("pstate", ("pstate",)),
    ("pcie_gen", ("pcie.link.gen.gpucurrent", "pcie.link.gen.current")),
    ("pcie_gen_max", ("pcie.link.gen.max",)),
    ("pcie_width", ("pcie.link.width.current",)),
    ("pcie_width_max", ("pcie.link.width.max",)),
    ("clock_reasons", ("clocks_event_reasons.active",
                       "clocks_throttle_reasons.active")),
    ("display_active", ("display_active",)),
    ("persistence", ("persistence_mode",)),
)

# Used when nvidia-smi can't say what it supports (very old drivers).
SAFE_FIELDS = frozenset({
    "pci.bus_id", "index", "name", "driver_version", "vbios_version",
    "memory.total", "memory.used", "memory.free", "temperature.gpu",
    "fan.speed", "utilization.gpu", "utilization.memory", "power.draw",
    "power.limit", "clocks.gr", "clocks.mem", "pstate",
})

INT_FIELDS = frozenset({
    "index", "mem_total", "mem_used", "mem_free", "mem_reserved", "temp",
    "fan", "util_gpu", "util_mem", "util_enc", "util_dec", "clk_gr",
    "clk_sm", "clk_mem", "clk_video", "clk_gr_max", "clk_mem_max",
    "pcie_gen", "pcie_gen_max", "pcie_width", "pcie_width_max",
})
FLOAT_FIELDS = frozenset({
    "power", "power_limit", "power_default", "power_max",
})
TEXT_FIELDS = frozenset({
    "name", "driver_version", "vbios", "compute_cap", "pstate",
    "display_active", "persistence",
})

# NVML clock event reasons: why the GPU isn't running at full speed.
CLOCK_REASONS = (
    (0x001, "reason.idle"),
    (0x002, "reason.app_clocks"),
    (0x004, "reason.power_cap"),
    (0x008, "reason.hw_slowdown"),
    (0x010, "reason.sync_boost"),
    (0x020, "reason.sw_thermal"),
    (0x040, "reason.hw_thermal"),
    (0x080, "reason.power_brake"),
    (0x100, "reason.display_clock"),
)

PROCESS_KINDS = {
    "G": "process.graphics", "C": "process.compute",
    "C+G": "process.both",
}

# A program row in plain nvidia-smi output, old and new layouts:
# "|  0   N/A  N/A   2187   G   /usr/lib/xorg/Xorg   4MiB |"
_PROCESS_ROW = re.compile(
    r"^\|\s+(\d+)\s+(?:\S+\s+\S+\s+)?(\d+)\s+(C\+G|C|G)\s+(.+?)\s+"
    r"(\d+)?(?:MiB|N/A)\s*\|$")
# The CUDA version in the nvidia-smi header, old and new wording.
_CUDA = re.compile(r"CUDA(?: Driver)? Version\s*:\s*([\d.]+)")


def parse_supported_fields(help_text):
    """Return the field names listed by `nvidia-smi --help-query-gpu`."""
    names = set()
    for line in help_text.splitlines():
        if line.startswith('"'):
            names.update(re.findall(r'"([A-Za-z0-9_.]+)"', line))
    return names


def choose_fields(supported):
    """Return [(our name, field)] for every wanted, supported field."""
    available = supported or SAFE_FIELDS
    chosen = []
    for key, candidates in WANTED_FIELDS:
        match = next((c for c in candidates if c in available), None)
        if match is not None:
            chosen.append((key, match))
    return chosen


def parse_query(text, keys):
    """Return {slot: {key: value}} from a csv,noheader,nounits query."""
    rows = {}
    for line in text.splitlines():
        values = [v.strip() for v in line.split(", ")]
        if len(values) == len(keys):
            row = dict(zip(keys, values))
            rows[_slot(row["slot"])] = row
    return rows


def decode_clock_reasons(value):
    """Return the words keys for the reasons in a clock-reason mask."""
    try:
        bits = int(value, 16)
    except (TypeError, ValueError):
        return ()
    return tuple(key for bit, key in CLOCK_REASONS if bits & bit)


def parse_thresholds(text):
    """Return Thresholds from `nvidia-smi -q -d TEMPERATURE`."""
    return Thresholds(
        slowdown_c=_temp(text, "GPU Slowdown Temp"),
        shutdown_c=_temp(text, "GPU Shutdown Temp"),
        max_operating_c=_temp(text, "GPU Max Operating Temp"),
        target_c=_temp(text, "GPU Target Temperature"))


def parse_summary(text):
    """Return (CUDA version, {GPU index: [GpuProcess]}) from nvidia-smi."""
    cuda = _CUDA.search(text)
    processes = {}
    in_table = False
    for line in text.splitlines():
        in_table = in_table or "Processes:" in line
        match = _PROCESS_ROW.match(line.strip()) if in_table else None
        if match:
            index, pid, kind, path, mem = match.groups()
            processes.setdefault(int(index), []).append(GpuProcess(
                int(pid), PROCESS_KINDS[kind], path.strip(),
                int(mem) if mem else None))
    return (cuda.group(1) if cuda else ""), processes


def _temp(text, label):
    """Return the °C value after `label` in nvidia-smi -q output."""
    match = re.search(rf"{label}\s*:\s*(\d+)\s*C", text)
    return int(match.group(1)) if match else None


def _slot(slot):
    """Return nvidia-smi's 00000000:01:00.0 as 0000:01:00.0."""
    return slot.strip().lower()[-12:]


def _convert(key, value):
    """Return one query value as the right Python type, or None."""
    if not value or value.startswith("[") or value == "N/A":
        return None if key not in TEXT_FIELDS else ""
    try:
        if key in INT_FIELDS:
            return int(float(value))
        if key in FLOAT_FIELDS:
            return float(value)
    except ValueError:
        return None
    return value


class NvidiaReader:
    """Reads every NVIDIA card through nvidia-smi."""

    def __init__(self, runner, sys_root):
        """Use `runner` for commands and `sys_root` for /sys files."""
        self._run = runner
        self._pci = sys_root / "bus" / "pci" / "devices"
        self._module_version = sys_root / "module" / "nvidia" / "version"
        self._fields = None
        self._thresholds = {}

    def read_all(self, cards, live):
        """Return {slot: GpuInfo} for the NVIDIA `cards`."""
        rows, cuda, processes = {}, "", {}
        if live and cards:
            rows = self._query()
        if rows:
            cuda, processes = parse_summary(self._run(["nvidia-smi"]).stdout)
        found = {}
        for card in cards:
            found[card.slot] = self._info(card, rows.get(card.slot),
                                          (cuda, processes))
        return found

    def _query(self):
        """Return the parsed nvidia-smi query rows, keyed by slot."""
        if self._fields is None:
            help_text = self._run(["nvidia-smi", "--help-query-gpu"]).stdout
            self._fields = choose_fields(parse_supported_fields(help_text))
        names = ",".join(field for _, field in self._fields)
        result = self._run(["nvidia-smi", "--query-gpu=" + names,
                            "--format=csv,noheader,nounits"])
        if result.returncode != 0:
            return {}
        return parse_query(result.stdout, [k for k, _ in self._fields])

    def _info(self, card, row, summary):
        """Return the GpuInfo for one card from its query row."""
        driver = bound_driver(self._pci / card.slot)
        loaded = read_text(self._module_version)
        if row is None:
            return GpuInfo(
                slot=card.slot, vendor="nvidia", name=card.name,
                kernel_driver=driver,
                driver_version=loaded if driver == "nvidia" else "",
                thresholds=self._thresholds.get(card.slot, Thresholds()))
        values = {k: _convert(k, v) for k, v in row.items() if k != "slot"}
        values["clock_reasons"] = decode_clock_reasons(
            row.get("clock_reasons", ""))
        values["name"] = values.get("name") or card.name
        values["driver_version"] = values.get("driver_version") or loaded
        cuda, processes = summary
        return GpuInfo(
            slot=card.slot, vendor="nvidia", kernel_driver=driver,
            live=True, cuda_version=cuda,
            thresholds=self._card_thresholds(card.slot),
            processes=tuple(processes.get(values.get("index"), [])),
            unavailable=(("fan", "tile.fan.laptop"),),
            **values)

    def _card_thresholds(self, slot):
        """Return the card's temperature limits, read once."""
        if slot not in self._thresholds:
            text = self._run(["nvidia-smi", "-q", "-d", "TEMPERATURE",
                              "-i", slot]).stdout
            self._thresholds[slot] = parse_thresholds(text)
        return self._thresholds[slot]
