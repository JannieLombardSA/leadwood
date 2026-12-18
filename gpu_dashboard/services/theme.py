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
DARK_BELOW_LIGHTNESS = 128


class Theme:
    """Gives the views their colours, sizes and style sheet."""

    def __init__(self):
        """Load the tokens and choose light or dark for the desktop."""
        with open(STYLE_DIR / "tokens.json", encoding="utf-8") as handle:
            tokens = json.load(handle)
        window = QApplication.palette().color(QPalette.ColorRole.Window)
        self.dark = window.lightness() < DARK_BELOW_LIGHTNESS
        self._colours = tokens["dark" if self.dark else "light"]
        self._sizes = tokens["sizes"]

    def colour(self, name):
        """Return the QColor for a colour token such as "data"."""
        return QColor(self._colours[name])

    def size(self, name):
        """Return the number for a size token such as "graph_height"."""
        return self._sizes[name]

    def apply(self, app):
        """Give `app` the style sheet and the link colour."""
        palette = app.palette()
        text = palette.color(QPalette.ColorRole.WindowText)
        palette.setColor(QPalette.ColorRole.Link, text)   # no blue text
        app.setPalette(palette)
        app.setStyleSheet(self.style_sheet())

    def style_sheet(self):
        """Return the style sheet with every token filled in."""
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
    """Return a see-through version of a colour for the style sheet."""
    colour = QColor(hex_colour)
    colour.setAlphaF(alpha)
    return colour.name(QColor.NameFormat.HexArgb)
