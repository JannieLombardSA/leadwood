"""VIEWMODEL: the Details page groups and the header for one card.

Only figures the card actually reports are listed, so an Intel chip
doesn't show a page of empty rows.
"""

from dataclasses import dataclass

from .format import joined, number, with_unit

GIB_IN_MIB = 1024
# prime-select's answer (Ubuntu's hybrid-graphics tool) to badge words.
HYBRID_MODES = {
    "on-demand": "badge.hybrid.on_demand",
    "nvidia": "badge.hybrid.nvidia",
    "intel": "badge.hybrid.off",
}
# Kernel driver names to how they are described; any other driver
# ("amdgpu", "i915") is shown by its own name.
DRIVER_NAMES = {
    "nvidia": "driver.name.nvidia", "nouveau": "driver.name.nouveau",
    "none": "driver.name.none",
}


@dataclass(frozen=True)
class Header:
    """The page title, subtitle and badges for the selected card."""

    title: str      # the card's name
    subtitle: str   # memory, PCIe link and system, joined
    badges: tuple   # short labels: driver, CUDA or Mesa, hybrid mode


@dataclass(frozen=True)
class DetailGroup:
    """One card on the Details page: a title and (label, value) rows."""

    title: str
    rows: tuple     # ((label, value), ...); rows without a value removed


def display_name(words, gpu):
    """Write the card's name with its make in front, once.

    lspci gives "GeForce GTX 1650" (no make) but nvidia-smi gives
    "NVIDIA GeForce GTX 1650"; this makes both read the same.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo

    Returns:
    e.g. "NVIDIA GeForce GTX 1650".
    """
    vendor = words.t("vendor." + gpu.vendor)
    if gpu.name.lower().startswith(vendor.lower()):
        return gpu.name
    return words.t("card.name", vendor=vendor, name=gpu.name)


def build_header(words, gpu, context):
    """Build the page header for the selected card.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo
    context -- (system name, hybrid-graphics mode), passed together to
               keep to three arguments

    Returns:
    The Header.
    """
    os_name, hybrid = context
    # Each part is either words or a false value; joined() skips the
    # false ones, so unknown parts simply don't appear.
    memory = (words.t("header.shared") if gpu.shared_memory else
              gpu.mem_total and words.t(
                  "header.memory", value=round(gpu.mem_total / GIB_IN_MIB)))
    pcie = (gpu.pcie_gen_max and gpu.pcie_width_max and words.t(
        "header.pcie", gen=gpu.pcie_gen_max, width=gpu.pcie_width_max))
    subtitle = joined(words, (memory, pcie, os_name))
    return Header(display_name(words, gpu), subtitle,
                  _badges(words, gpu, hybrid))


def _badges(words, gpu, hybrid):
    """Make the header's badges.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo
    hybrid -- the hybrid-graphics mode, or ''

    Returns:
    A tuple of labels. AMD and Intel: kernel driver and Mesa version.
    NVIDIA: driver version, CUDA version and hybrid mode.
    """
    if gpu.vendor != "nvidia":
        return tuple(b for b in (
            words.t("badge.kernel_driver", driver=gpu.kernel_driver),
            gpu.mesa_version and words.t("badge.mesa",
                                         version=gpu.mesa_version)) if b)
    badges = [_nvidia_driver_badge(words, gpu)]
    if gpu.cuda_version:
        badges.append(words.t("badge.cuda", version=gpu.cuda_version))
    if hybrid in HYBRID_MODES:
        badges.append(words.t(HYBRID_MODES[hybrid]))
    return tuple(badges)


def _nvidia_driver_badge(words, gpu):
    """Describe which driver runs an NVIDIA card.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo

    Returns:
    "Driver 580.95.05"; a note that the free nouveau driver is in use
    (no live figures with it); or "no driver".
    """
    if gpu.kernel_driver == "nvidia" and gpu.driver_version:
        return words.t("badge.driver", version=gpu.driver_version)
    if gpu.kernel_driver == "nouveau":
        return words.t("badge.nouveau")
    return words.t("badge.no_driver")


def build_details(words, gpu, hybrid):
    """Build the Details page for one card.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo
    hybrid -- the hybrid-graphics mode, or ''

    Returns:
    A tuple of DetailGroups. Rows without a value, and groups with no
    rows at all, are left out.
    """
    w = words
    th = gpu.thresholds
    groups = (
        ("details.card", (
            ("details.model", display_name(w, gpu)),
            ("details.vbios", gpu.vbios),
            ("details.compute", gpu.compute_cap),
            ("details.slot", gpu.slot),
            ("details.pcie_now", _pcie(w, gpu.pcie_gen, gpu.pcie_width)),
            ("details.pcie_max", _pcie(w, gpu.pcie_gen_max,
                                       gpu.pcie_width_max)),
            ("details.display", gpu.display_active))),
        ("details.driver", (
            ("details.kernel_driver", w.t(DRIVER_NAMES.get(
                gpu.kernel_driver, "driver.name.other"),
                name=gpu.kernel_driver)),
            ("details.driver_version", gpu.driver_version),
            ("details.cuda", gpu.cuda_version),
            ("details.mesa", gpu.vendor != "nvidia" and gpu.mesa_version),
            ("details.kernel", gpu.kernel_version),
            ("details.persistence", gpu.persistence),
            ("details.hybrid", gpu.vendor == "nvidia" and hybrid))),
        ("details.temperature", (
            ("details.temp_gpu", _u(w, gpu.temp, "unit.celsius")),
            ("details.temp_hotspot", _u(w, gpu.temp_hotspot,
                                        "unit.celsius")),
            ("details.slowdown", _u(w, th.slowdown_c, "unit.celsius")),
            ("details.shutdown", _u(w, th.shutdown_c, "unit.celsius")),
            ("details.max_operating", _u(w, th.max_operating_c,
                                         "unit.celsius")),
            ("details.target", _u(w, th.target_c, "unit.celsius")),
            ("details.fan", _u(w, gpu.fan, "unit.percent")),
            ("details.fan_rpm", _u(w, gpu.fan_rpm, "unit.rpm")))),
        ("details.memory", _memory_rows(w, gpu)),
        ("details.clocks", (
            ("details.clock_graphics", _of(w, gpu.clk_gr, gpu.clk_gr_max)),
            ("details.clock_sm", _u(w, gpu.clk_sm, "unit.mhz")),
            ("details.clock_memory", _of(w, gpu.clk_mem, gpu.clk_mem_max)),
            ("details.clock_video", _u(w, gpu.clk_video, "unit.mhz")),
            ("details.pstate", gpu.pstate and w.t("details.pstate_value",
                                                  value=gpu.pstate)),
            ("details.reasons", joined(w, (w.t(k)
                                           for k in gpu.clock_reasons))))),
        ("details.power", (
            ("details.power_now", _u(w, gpu.power, "unit.watt")),
            ("details.power_limit", _u(w, gpu.power_limit, "unit.watt")),
            ("details.power_default", _u(w, gpu.power_default,
                                         "unit.watt")),
            ("details.power_max", _u(w, gpu.power_max, "unit.watt")))),
        ("details.activity", (
            ("details.load", _u(w, gpu.util_gpu, "unit.percent")),
            ("details.encoder", _u(w, gpu.util_enc, "unit.percent")),
            ("details.decoder", _u(w, gpu.util_dec, "unit.percent")),
            ("details.programs", gpu.vendor == "nvidia" and gpu.live
             and str(len(gpu.processes))))),
    )
    return tuple(_group(w, title, rows) for title, rows in groups
                 if any(value for _, value in rows))


def _memory_rows(words, gpu):
    """Make the Memory group's rows.

    Arguments:
    words -- the Words service
    gpu -- the GpuInfo

    Returns:
    The rows; a single "shares the computer's memory" row for
    built-in chips.
    """
    if gpu.shared_memory:
        return (("details.memory_total", words.t("tile.memory.shared")),)
    return (
        ("details.memory_total", _u(words, gpu.mem_total, "unit.mib")),
        ("details.memory_used", _u(words, gpu.mem_used, "unit.mib")),
        ("details.memory_free", _u(words, gpu.mem_free, "unit.mib")),
        ("details.memory_reserved", _u(words, gpu.mem_reserved,
                                       "unit.mib")),
        ("details.memory_load", _u(words, gpu.util_mem, "unit.percent")),
    )


def _group(words, title_key, rows):
    """Make one Details group.

    Arguments:
    words -- the Words service
    title_key -- the group title's words key
    rows -- ((label key, value), ...)

    Returns:
    The DetailGroup, with only the rows that have a value.
    """
    return DetailGroup(words.t(title_key), tuple(
        (words.t(label), value) for label, value in rows if value))


def _u(words, value, unit_key):
    """Write a value with its unit for a Details row.

    Arguments:
    words -- the Words service
    value -- the number, or None
    unit_key -- the unit's words key

    Returns:
    e.g. "46 °C", or '' so the row is left out.
    """
    return "" if value is None else with_unit(words, value, unit_key)


def _of(words, value, maximum):
    """Write a clock with its maximum.

    Arguments:
    words -- the Words service
    value -- the clock in MHz, or None
    maximum -- the highest clock in MHz, or None

    Returns:
    "1,234 of 1,785 MHz", just "1,234 MHz", or ''.
    """
    if value is None:
        return ""
    if maximum is None:
        return with_unit(words, value, "unit.mhz")
    return words.t("details.of_max", value=number(words, value),
                   maximum=with_unit(words, maximum, "unit.mhz"))


def _pcie(words, gen, width):
    """Write a PCIe link.

    Arguments:
    words -- the Words service
    gen -- the PCIe generation, or None
    width -- the number of lanes, or None

    Returns:
    e.g. "Gen 3 ×16", or '' when either is unknown.
    """
    if not gen or not width:
        return ""
    return words.t("details.pcie_value", gen=gen, width=width)
