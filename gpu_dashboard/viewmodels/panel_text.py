"""VIEWMODEL: the words and level the panel shows for one card.

No Qt here: the Plasma widget runs this every few seconds through
panel_cli.py, and the tray icon uses it from inside the app.
"""

from dataclasses import dataclass

from .details import display_name
from .tiles import TileBuilder

EMPTY_HISTORY = {"temp": (), "util": (), "memory": (), "power": (),
                 "clock": (), "fan": ()}
LEVEL_GOOD = "good"


@dataclass(frozen=True)
class PanelReading:
    """What the panel shows: short text, its level and the tooltip."""

    text: str
    level: str
    title: str
    tooltip: str


def pick_card(gpus, slot):
    """Return the card at PCI `slot`, or the first card."""
    for gpu in gpus:
        if gpu.slot == slot:
            return gpu
    return gpus[0] if gpus else None


def panel_reading(words, gpus, config):
    """Return the PanelReading for the chosen card and figures."""
    gpu = pick_card(gpus, config.card)
    if gpu is None:
        none = words.t("panel.no_card")
        return PanelReading(none, LEVEL_GOOD, words.t("app.name"), none)
    builder = TileBuilder(words, gpu, EMPTY_HISTORY)
    tiles = [_tile(builder, key) for key in config.figures]
    shown = [_short(words, t) for t in tiles if t.available]
    lines = [words.t("panel.tooltip_line", title=t.title,
                     value=_short(words, t)) for t in tiles]
    status = builder.temperature().status
    return PanelReading(
        words.t("panel.separator").join(shown) or words.t("app.name"),
        status.level if status else LEVEL_GOOD,
        display_name(words, gpu),
        "\n".join(lines) or words.t("panel.no_figures"))


def _tile(builder, key):
    """Return the Overview tile for figure `key`."""
    makers = {"temp": builder.temperature, "util": builder.load,
              "memory": builder.memory, "power": builder.power,
              "clock": builder.clock, "fan": builder.fan}
    return makers[key]()


def _short(words, tile):
    """Return a tile's figure and unit, e.g. "46 °C"."""
    if not tile.available:
        return words.t("value.none")
    return words.t("value.with_unit", value=tile.value, unit=tile.unit)
