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

    pid: int          # process number, as in the System Monitor
    kind_key: str     # words key: graphics, compute or both
    path: str         # the program's full path
    memory_mib: int = None   # video memory it uses; None if not reported

    @property
    def name(self):
        """Give the program's file name without its folder.

        Returns:
        e.g. "blender" for "/usr/bin/blender"; the whole path if it
        has no folder part.
        """
        return self.path.rstrip("/").rsplit("/", 1)[-1] or self.path


@dataclass(frozen=True)
class Thresholds:
    """Temperatures the card itself says matter (°C)."""

    slowdown_c: int = None        # the card slows itself down to cool
    shutdown_c: int = None        # the card switches off to protect itself
    max_operating_c: int = None   # highest temperature it is made for
    target_c: int = None          # temperature the fan aims to hold


@dataclass(frozen=True)
class GpuInfo:
    """Everything known about one graphics card at one moment.

    A figure the card can't report is None. `unavailable` gives, per
    figure, the words key explaining why.

    Units: temperatures in °C, memory in MiB, power in watts, clocks
    in MHz, fan and load ("util") in percent. The names follow
    nvidia-smi's fields where they exist (clk_gr is the graphics
    clock, util_enc the video encoder's load).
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
    # Words keys of a note on how a figure was measured, when it isn't
    # the card's own reading (built-in Intel graphics): shown as the
    # tile's caption.
    temp_note: str = ""
    util_note: str = ""

    def reason(self, figure):
        """Say why a figure is missing.

        Arguments:
        figure -- the figure's name, e.g. "fan"

        Returns:
        The words key explaining why, or '' if no reason is known.
        """
        return dict(self.unavailable).get(figure, "")
