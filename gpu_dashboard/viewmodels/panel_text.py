"""VIEWMODEL: the words and level the panel shows.

The panel can show the graphics card's figures and the processor's
and memory's. No Qt here: the Plasma widget runs this every few
seconds through panel_cli.py, and the tray icon uses it from inside
the app.
"""

from dataclasses import dataclass

from ..models.panel import SYSTEM_FIGURES
from .details import display_name
from .system_tiles import SystemTileBuilder
from .tiles import TileBuilder

# The panel shows no graphs, so the tile builder gets empty histories.
EMPTY_HISTORY = {"temp": (), "util": (), "memory": (), "power": (),
                 "clock": (), "fan": ()}
LEVEL_GOOD = "good"
# Words keys that put a short name before a processor or memory
# figure on the panel: "CPU 52 °C", "RAM 7.2 GiB".
SHORT_NAMES = {"cpu_temp": "panel.cpu_figure", "cpu_load": "panel.cpu_figure",
               "ram": "panel.ram_figure"}


@dataclass(frozen=True)
class PanelReading:
    """What the panel shows: short text, its level and the tooltip."""

    text: str      # on the panel, e.g. "46 °C · 37 %"
    level: str     # "good", "warning" or "critical": colours the text
    title: str     # the card's name, the tooltip's heading
    tooltip: str   # one line per chosen figure


def pick_card(gpus, slot):
    """Find the card chosen for the panel.

    Arguments:
    gpus -- the GpuInfo of every card
    slot -- the chosen card's PCI slot; '' means "the first card"

    Returns:
    That card; the first card when the chosen one isn't there (for
    example removed); None when there are no cards.
    """
    for gpu in gpus:
        if gpu.slot == slot:
            return gpu
    return gpus[0] if gpus else None


@dataclass(frozen=True)
class PanelSources:
    """The readings the panel's figures come from."""

    gpus: tuple = ()        # GpuInfo of every card
    system: object = None   # SystemSnapshot, or None when no processor
    #                         or memory figure is chosen


def panel_reading(words, sources, config):
    """Build what the panel shows.

    The figures are made by the same tile builders as the app's
    pages, so the panel and the window always agree.

    Arguments:
    words -- the Words service
    sources -- the PanelSources (cards, and processor and memory)
    config -- the PanelConfig (chosen figures and card)

    Returns:
    A PanelReading. Figures that can't be read are left off the panel
    text but shown as a dash in the tooltip.
    """
    gpu = pick_card(sources.gpus, config.card)
    system = sources.system
    if gpu is None and system is None:
        none = words.t("panel.no_card")
        return PanelReading(none, LEVEL_GOOD, words.t("app.name"), none)
    tiles = []
    gpu_builder = gpu and TileBuilder(words, gpu, EMPTY_HISTORY)
    system_builder = system and SystemTileBuilder(words, system, {})
    for key in config.figures:
        if key in SYSTEM_FIGURES and system_builder:
            tiles.append(system_builder.by_key(key))
        elif key not in SYSTEM_FIGURES and gpu_builder:
            tiles.append(_tile(gpu_builder, key))
    shown = [_short(words, t) for t in tiles if t.available]
    # The tooltip already names each figure, so it gets the plain value.
    lines = [words.t("panel.tooltip_line", title=t.title,
                     value=_plain(words, t)) for t in tiles]
    return PanelReading(
        words.t("panel.separator").join(shown) or words.t("app.name"),
        _level(gpu_builder, system_builder),
        display_name(words, gpu) if gpu else words.t("app.name"),
        "\n".join(lines) or words.t("panel.no_figures"))


def _level(gpu_builder, system_builder):
    """Choose the colour of the panel text.

    It follows the hotter news: the graphics card's or the
    processor's temperature level, whichever is worse, whether or not
    temperature is one of the chosen figures.

    Arguments:
    gpu_builder -- the card's TileBuilder, or None
    system_builder -- the SystemTileBuilder, or None

    Returns:
    "good", "warning" or "critical".
    """
    order = (LEVEL_GOOD, "warning", "critical")
    levels = [LEVEL_GOOD]
    for builder in (gpu_builder, system_builder):
        status = builder and builder.temperature().status
        if status:
            levels.append(status.level)
    return max(levels, key=order.index)


def _tile(builder, key):
    """Make the Overview tile for one figure.

    Arguments:
    builder -- the TileBuilder for the card
    key -- the figure, e.g. "temp"

    Returns:
    The Tile.
    """
    makers = {"temp": builder.temperature, "util": builder.load,
              "memory": builder.memory, "power": builder.power,
              "clock": builder.clock, "fan": builder.fan}
    return makers[key]()


def _plain(words, tile):
    """Write a tile's figure with its unit and nothing else.

    Arguments:
    words -- the Words service
    tile -- the Tile

    Returns:
    e.g. "52 °C", or a dash for a figure that can't be read.
    """
    if not tile.available:
        return words.t("value.none")
    return words.t("value.with_unit", value=tile.value, unit=tile.unit)


def _short(words, tile):
    """Write a tile's figure briefly.

    Arguments:
    words -- the Words service
    tile -- the Tile

    Returns:
    e.g. "46 °C", or a dash for a figure the card can't report.
    """
    figure = _plain(words, tile)
    if not tile.available:
        return figure
    # Processor and memory figures carry a short name, so "52 °C" for
    # the processor isn't mistaken for the graphics card's.
    if tile.key in SHORT_NAMES:
        return words.t(SHORT_NAMES[tile.key], value=figure)
    return figure
