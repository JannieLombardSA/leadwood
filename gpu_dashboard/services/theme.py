"""SERVICE: the one style file.

Colours, sizes and spacing live in resources/style/tokens.json and the
look lives in resources/style/app.qss. No colour or size is written
anywhere else, so a new look is a change of values in those two files.
Surfaces and text follow the desktop theme, so the app looks native.
"""

import json
from pathlib import Path
from string import Template

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

STYLE_DIR = Path(__file__).resolve().parent.parent / "resources" / "style"
# A window background darker than half brightness (0-255) means the
# desktop uses a dark theme, so the dark colour tokens are used.
DARK_BELOW_LIGHTNESS = 128


class Theme:
    """Gives the views their colours, sizes and style sheet."""

    def __init__(self):
        """Load the tokens and choose light or dark to match the desktop.

        Needs the QApplication to exist already, to read its palette.
        """
        with open(STYLE_DIR / "tokens.json", encoding="utf-8") as handle:
            tokens = json.load(handle)
        window = QApplication.palette().color(QPalette.ColorRole.Window)
        self.dark = window.lightness() < DARK_BELOW_LIGHTNESS
        self._colours = tokens["dark" if self.dark else "light"]
        self._sizes = tokens["sizes"]

    def colour(self, name):
        """Look up a colour token.

        Arguments:
        name -- e.g. "data" (the graph colour) or "critical"

        Returns:
        A QColor in the light or dark version, whichever is in use.
        """
        return QColor(self._colours[name])

    def size(self, name):
        """Look up a size token.

        Arguments:
        name -- e.g. "graph_height" or "gap"

        Returns:
        The number (pixels, or a scale factor for "*_scale" tokens).
        """
        return self._sizes[name]

    def apply(self, app):
        """Style the whole app.

        Arguments:
        app -- the QApplication
        """
        palette = app.palette()
        text = palette.color(QPalette.ColorRole.WindowText)
        # Links use the text colour: the GUI guidelines say no blue
        # text (it is hard to read, especially on dark backgrounds).
        palette.setColor(QPalette.ColorRole.Link, text)
        app.setPalette(palette)
        app.setStyleSheet(self.style_sheet())

    def style_sheet(self):
        """Build the style sheet from app.qss and the tokens.

        Returns:
        The finished style sheet. app.qss writes tokens as $name; this
        fills them in (string.Template), and fails loudly if one is
        missing, so a typo can't slip through.
        """
        # Text sizes are scaled from the desktop's own font size, so a
        # person who chose larger text gets larger text here too.
        base = QApplication.font().pointSizeF()
        values = dict(self._colours)
        values.update({k: str(v) for k, v in self._sizes.items()})
        values["body_pt"] = f"{base:.1f}"
        values["heading_pt"] = f"{base * self._sizes['heading_scale']:.1f}"
        values["display_pt"] = f"{base * self._sizes['display_scale']:.1f}"
        values["status_radius"] = str(self._sizes["status_icon"] // 2)
        values["warning_tint"] = _tint(self._colours["warning"],
                                       self._sizes["tint_alpha"])
        template = (STYLE_DIR / "app.qss").read_text(encoding="utf-8")
        return Template(template).substitute(values)


def _tint(hex_colour, alpha):
    """Make a see-through version of a colour (for banner backgrounds).

    Arguments:
    hex_colour -- e.g. "#fbb315"
    alpha -- how solid, from 0 (invisible) to 1 (solid)

    Returns:
    The colour as "#AARRGGBB", which Qt style sheets understand.
    """
    colour = QColor(hex_colour)
    colour.setAlphaF(alpha)
    return colour.name(QColor.NameFormat.HexArgb)
