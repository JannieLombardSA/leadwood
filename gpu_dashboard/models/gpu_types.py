"""MODEL: the plain data types every graphics card reader fills in."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PciCard:
    """A graphics card as lspci lists it."""

    slot: str        # PCI address, e.g. 0000:01:00.0
    vendor: str      # nvidia, amd, intel or other
    name: str


@dataclass(frozen=True)
class GpuProcess:
    """A program using the graphics card."""

    pid: int
    kind_key: str    # words key: graphics, compute or both
    path: str
    memory_mib: int = None

    @property
    def name(self):
        """Return the program's file name without its folder."""
        return self.path.rstrip("/").rsplit("/", 1)[-1] or self.path


@dataclass(frozen=True)
class Thresholds:
    """Temperatures the card itself says matter (°C)."""

    slowdown_c: int = None
    shutdown_c: int = None
    max_operating_c: int = None
    target_c: int = None


@dataclass(frozen=True)
class GpuInfo:
    """Everything known about one graphics card at one moment.

    A figure the card can't report is None. `unavailable` gives, per
    figure, the words key explaining why.
    """

    slot: str
    vendor: str
    name: str
    kernel_driver: str
    live: bool = False
    index: int = None
    driver_version: str = ""
    cuda_version: str = ""
    kernel_version: str = ""
    mesa_version: str = ""
    vbios: str = ""
    compute_cap: str = ""
    shared_memory: bool = False
    mem_total: int = None
    mem_used: int = None
    mem_free: int = None
    mem_reserved: int = None
    temp: int = None
    temp_hotspot: int = None
    fan: int = None
    fan_rpm: int = None
    util_gpu: int = None
    util_mem: int = None
    util_enc: int = None
    util_dec: int = None
    power: float = None
    power_limit: float = None
    power_default: float = None
    power_max: float = None
    clk_gr: int = None
    clk_sm: int = None
    clk_mem: int = None
    clk_video: int = None
    clk_gr_max: int = None
    clk_mem_max: int = None
    pstate: str = ""
    pcie_gen: int = None
    pcie_gen_max: int = None
    pcie_width: int = None
    pcie_width_max: int = None
    clock_reasons: tuple = ()
    display_active: str = ""
    persistence: str = ""
    thresholds: Thresholds = Thresholds()
    processes: tuple = field(default_factory=tuple)
    unavailable: tuple = ()     # ((figure, words key), ...)

    def reason(self, figure):
        """Return the words key for why `figure` is missing, or ''."""
        return dict(self.unavailable).get(figure, "")
