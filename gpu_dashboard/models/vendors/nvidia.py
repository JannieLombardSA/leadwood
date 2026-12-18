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

# (our name, nvidia-smi field names to try in order, newest first).
# Where NVIDIA renamed a field, the new name is tried before the old one
# (for example "clocks_throttle_reasons" became "clocks_event_reasons").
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

# How each figure is converted from nvidia-smi's text: whole numbers,
# decimals (watts), or text kept as it is.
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
# nvidia-smi reports them as one number in which each bit is a reason,
# e.g. 0x24 = 0x20 + 0x04 = too hot (software) and power limit.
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

# nvidia-smi's "Type" column: G = graphics, C = compute (CUDA).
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
    """Read which fields this nvidia-smi can report.

    Arguments:
    help_text -- the output of `nvidia-smi --help-query-gpu`, which
                 lists each field on a line like
                 "temperature.gpu" or "power.draw" or "power.draw.instant"

    Returns:
    A set of field names.
    """
    names = set()
    for line in help_text.splitlines():
        if line.startswith('"'):
            # Every quoted name on the line: "power.draw" "clocks.gr"
            names.update(re.findall(r'"([A-Za-z0-9_.]+)"', line))
    return names


def choose_fields(supported):
    """Pick which nvidia-smi fields to ask for.

    Arguments:
    supported -- the field names this nvidia-smi knows; when empty
                 (very old drivers can't list them) SAFE_FIELDS is used

    Returns:
    A list of (our name, nvidia-smi field), in WANTED_FIELDS order,
    for every figure this driver can report.
    """
    available = supported or SAFE_FIELDS
    chosen = []
    for key, candidates in WANTED_FIELDS:
        match = next((c for c in candidates if c in available), None)
        if match is not None:
            chosen.append((key, match))
    return chosen


def parse_query(text, keys):
    """Read nvidia-smi's answer to a --query-gpu request.

    Arguments:
    text -- one line per card, values separated by ", " in the order
            they were asked for (csv,noheader,nounits)
    keys -- our names for those values, in the same order

    Returns:
    A dict {PCI slot: {our name: value as text}}.
    """
    rows = {}
    for line in text.splitlines():
        values = [v.strip() for v in line.split(", ")]
        # A line with the wrong number of values is an error message,
        # not a card; it is skipped.
        if len(values) == len(keys):
            row = dict(zip(keys, values))
            rows[_slot(row["slot"])] = row
    return rows


def decode_clock_reasons(value):
    """Turn the clock-reason number into reasons a person can read.

    Arguments:
    value -- the number as nvidia-smi prints it, e.g. "0x0000000000000024"

    Returns:
    A tuple of words keys, one per reason set in the number; empty if
    the value isn't a number.
    """
    try:
        bits = int(value, 16)
    except (TypeError, ValueError):
        return ()
    return tuple(key for bit, key in CLOCK_REASONS if bits & bit)


def parse_thresholds(text):
    """Read the card's own temperature limits.

    Arguments:
    text -- the output of `nvidia-smi -q -d TEMPERATURE`

    Returns:
    A Thresholds; limits the card doesn't report are None.
    """
    return Thresholds(
        slowdown_c=_temp(text, "GPU Slowdown Temp"),
        shutdown_c=_temp(text, "GPU Shutdown Temp"),
        max_operating_c=_temp(text, "GPU Max Operating Temp"),
        target_c=_temp(text, "GPU Target Temperature"))


def parse_summary(text):
    """Read the CUDA version and the program list from nvidia-smi.

    These two only appear in nvidia-smi's plain table, not in the
    --query-gpu answer, so the table is read for them.

    Arguments:
    text -- the output of plain `nvidia-smi`

    Returns:
    (CUDA version or '', {card index: [GpuProcess, ...]}).
    """
    cuda = _CUDA.search(text)
    processes = {}
    in_table = False
    for line in text.splitlines():
        # Program rows only count below the "Processes:" heading; the
        # card table above it has similar-looking rows.
        in_table = in_table or "Processes:" in line
        match = _PROCESS_ROW.match(line.strip()) if in_table else None
        if match:
            index, pid, kind, path, mem = match.groups()
            processes.setdefault(int(index), []).append(GpuProcess(
                int(pid), PROCESS_KINDS[kind], path.strip(),
                int(mem) if mem else None))
    return (cuda.group(1) if cuda else ""), processes


def _temp(text, label):
    """Read one temperature from nvidia-smi's detailed report.

    Arguments:
    text -- the output of `nvidia-smi -q -d TEMPERATURE`
    label -- the line's label, e.g. "GPU Slowdown Temp"

    Returns:
    The temperature in °C, or None if the card doesn't report it
    (the line then says "N/A").
    """
    # "GPU Slowdown Temp : 97 C" -> 97
    match = re.search(rf"{label}\s*:\s*(\d+)\s*C", text)
    return int(match.group(1)) if match else None


def _slot(slot):
    """Write nvidia-smi's PCI address the way the kernel does.

    Arguments:
    slot -- nvidia-smi's form, e.g. "00000000:01:00.0"

    Returns:
    The kernel's form, e.g. "0000:01:00.0".
    """
    return slot.strip().lower()[-12:]


def _convert(key, value):
    """Turn one value from nvidia-smi's text into a number or text.

    Arguments:
    key -- our name for the figure (decides the type)
    value -- the text nvidia-smi printed

    Returns:
    An int, a float or text; None (or '' for text figures) when the
    card didn't report it.
    """
    # nvidia-smi writes "[N/A]", "[Not Supported]" or "N/A" when a
    # card can't report a figure; laptops often can't give power.
    if not value or value.startswith("[") or value == "N/A":
        return None if key not in TEXT_FIELDS else ""
    try:
        if key in INT_FIELDS:
            # Through float first, because some versions print "46.00".
            return int(float(value))
        if key in FLOAT_FIELDS:
            return float(value)
    except ValueError:
        return None
    return value


class NvidiaReader:
    """Reads every NVIDIA card through nvidia-smi."""

    def __init__(self, runner, sys_root):
        """Set up the reader.

        Arguments:
        runner -- runs commands (tests pass a fake one)
        sys_root -- the folder of the kernel's /sys files
        """
        self._run = runner
        self._pci = sys_root / "bus" / "pci" / "devices"
        # The version of the NVIDIA kernel module that is loaded; known
        # even when nvidia-smi isn't run (live figures switched off).
        self._module_version = sys_root / "module" / "nvidia" / "version"
        # Worked out once: the fields to ask for, and each card's limits.
        self._fields = None
        self._thresholds = {}

    def read_all(self, cards, live):
        """Read every NVIDIA card.

        Arguments:
        cards -- the NVIDIA PciCards found by lspci
        live -- False skips nvidia-smi, which would wake a sleeping
                laptop chip; only what /sys says is filled in then

        Returns:
        A dict {PCI slot: GpuInfo}.
        """
        rows, cuda, processes = {}, "", {}
        if live and cards:
            rows = self._query()
        # The plain table (for CUDA and programs) is only worth reading
        # when the query worked, i.e. the driver is running.
        if rows:
            cuda, processes = parse_summary(self._run(["nvidia-smi"]).stdout)
        found = {}
        for card in cards:
            found[card.slot] = self._info(card, rows.get(card.slot),
                                          (cuda, processes))
        return found

    def _query(self):
        """Ask nvidia-smi for every chosen figure of every card.

        Returns:
        {PCI slot: {our name: value as text}}, or {} if nvidia-smi
        failed (no driver, or the driver isn't loaded).
        """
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
        """Build the GpuInfo for one card.

        Arguments:
        card -- the PciCard
        row -- its values from _query(), or None when there are none
               (live figures off, or the driver isn't working)
        summary -- (CUDA version, {index: [GpuProcess]}) from the table

        Returns:
        The GpuInfo. Without a row, only what /sys knows is filled in
        and `live` stays False.
        """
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
            # Only shown if the fan figure is missing: on laptops the
            # computer, not the card, runs the fan.
            unavailable=(("fan", "tile.fan.laptop"),),
            **values)

    def _card_thresholds(self, slot):
        """Give a card's temperature limits, asking nvidia-smi only once.

        The limits are built into the card and never change, so they
        are kept after the first reading.

        Arguments:
        slot -- the card's PCI slot

        Returns:
        Its Thresholds.
        """
        if slot not in self._thresholds:
            text = self._run(["nvidia-smi", "-q", "-d", "TEMPERATURE",
                              "-i", slot]).stdout
            self._thresholds[slot] = parse_thresholds(text)
        return self._thresholds[slot]
