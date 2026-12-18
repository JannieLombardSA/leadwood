"""VIEW – colours and style sheet.

Surfaces and text follow the desktop theme (light or dark Breeze, or anything
else), so the app feels native. Chart and status colours come from a
colour-blind-checked palette, with separate steps chosen for light and dark.
"""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication


@dataclass(frozen=True)
class Colours:
    dark: bool
    series: str          # chart line
    secondary: str       # secondary text
    hairline: str        # borders, baselines
    good: str = "#0aac23"
    warning: str = "#fbb315"
    serious: str = "#f18a59"
    critical: str = "#dc3c3d"

    def status(self, level: str) -> str:
        return {"good": self.good, "warning": self.warning, "serious": self.serious,
                "critical": self.critical}.get(level, self.series)


def current_colours() -> Colours:
    window = QApplication.palette().color(QPalette.ColorRole.Window)
    if window.lightness() < 128:
        return Colours(True, series="#338ced", secondary="#9c9c9c", hairline="#303030")
    return Colours(False, series="#257de0", secondary="#666666", hairline="#e7e7e7")


def rgba(hex_colour: str, alpha: float) -> str:
    c = QColor(hex_colour)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


def style_sheet(c: Colours) -> str:
    return f"""
    QFrame#card {{
        background: palette(base);
        border: 1px solid {c.hairline};
        border-radius: 12px;
    }}
    QFrame#card[muted="true"] QLabel#tileValue {{ color: {c.secondary}; }}
    QLabel#pageTitle {{ font-size: 20pt; font-weight: 600; }}
    QLabel#sectionTitle {{ font-size: 12pt; font-weight: 600; }}
    QLabel#tileTitle {{ color: {c.secondary}; font-weight: 600; }}
    QLabel#tileValue {{ font-size: 26pt; font-weight: 600; }}
    QLabel#tileUnit {{ color: {c.secondary}; font-size: 12pt; }}
    QLabel#secondary {{ color: {c.secondary}; }}
    QLabel#pill {{
        border: 1px solid {c.hairline};
        border-radius: 10px;
        padding: 2px 9px;
    }}
    QListWidget#nav {{
        border: none;
        background: transparent;
        outline: 0;
        font-size: 11pt;
    }}
    QListWidget#nav::item {{
        padding: 9px 10px;
        border-radius: 8px;
        margin: 1px 6px;
    }}
    QListWidget#nav::item:selected {{
        background: {rgba(c.series, 0.18)};
        color: palette(text);
    }}
    QListWidget#nav::item:hover:!selected {{ background: {rgba(c.series, 0.08)}; }}
    QPushButton#primary {{
        background: {c.series};
        color: white;
        border: none;
        border-radius: 7px;
        padding: 7px 16px;
        font-weight: 600;
    }}
    QPushButton#primary:hover {{ background: {QColor(c.series).darker(110).name()}; }}
    QPushButton#primary:disabled {{ background: {c.hairline}; color: {c.secondary}; }}
    QFrame#banner {{
        background: {rgba(c.warning, 0.16)};
        border: 1px solid {rgba(c.warning, 0.8)};
        border-radius: 10px;
    }}
    QProgressBar#thin {{
        max-height: 6px;
        min-height: 6px;
        border: none;
        border-radius: 3px;
        background: {c.hairline};
    }}
    QProgressBar#thin::chunk {{ background: {c.series}; border-radius: 3px; }}
    QTableWidget {{ border: none; background: transparent; }}
    """
