"""VIEWMODEL: the words and level the panel shows for one card.

No Qt here: the Plasma widget runs this every few seconds through
panel_cli.py, and the tray icon uses it from inside the app.
"""

from dataclasses import dataclass

from .details import display_name
from .tiles import TileBuilder

# The panel shows no graphs, so the tile builder gets empty histories.
EMPTY_HISTORY = {"temp": (), "util": (), "memory": (), "power": (),
                 "clock": (), "fan": ()}
LEVEL_GOOD = "good"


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


def panel_reading(words, gpus, config):
    """Build what the panel shows.

    The figures are made by the same TileBuilder as the Overview
    tiles, so the panel and the window always agree.

    Arguments:
    words -- the Words service
    gpus -- the GpuInfo of every card
    config -- the PanelConfig (chosen figures and card)

    Returns:
    A PanelReading. Figures the card can't report are left off the
    panel text but shown as a dash in the tooltip.
    """
    gpu = pick_card(gpus, config.card)
    if gpu is None:
        none = words.t("panel.no_card")
        return PanelReading(none, LEVEL_GOOD, words.t("app.name"), none)
    builder = TileBuilder(words, gpu, EMPTY_HISTORY)
    tiles = [_tile(builder, key) for key in config.figures]
    shown = [_short(words, t) for t in tiles if t.available]
    lines = [words.t("panel.tooltip_line", title=t.title,
                     value=_short(words, t)) for t in tiles]
    # The panel text is coloured by the temperature's level, whether
    # or not temperature is one of the chosen figures.
    status = builder.temperature().status
    return PanelReading(
        words.t("panel.separator").join(shown) or words.t("app.name"),
        status.level if status else LEVEL_GOOD,
        display_name(words, gpu),
        "\n".join(lines) or words.t("panel.no_figures"))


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


def _short(words, tile):
    """Write a tile's figure briefly.

    Arguments:
    words -- the Words service
    tile -- the Tile

    Returns:
    e.g. "46 °C", or a dash for a figure the card can't report.
    """
    if not tile.available:
        return words.t("value.none")
    return words.t("value.with_unit", value=tile.value, unit=tile.unit)
