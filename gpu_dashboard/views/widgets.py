"""VIEW – reusable pieces: cards, the history graph, stat tiles, banners, pills."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QToolTip,
    QVBoxLayout, QWidget,
)

from ..viewmodels.dashboard_viewmodel import Status, Tile
from .theme import Colours


def label(text: str = "", name: str | None = None, wrap: bool = False,
          selectable: bool = False, expand: bool = False) -> QLabel:
    widget = QLabel(text)
    if expand:      # form values: take the full width so long text is never cut off
        widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


class Card(QFrame):
    """A rounded panel."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(8)


class StatusPill(QLabel):
    """Coloured dot plus a word, so the meaning never relies on colour alone."""

    def __init__(self, colours: Colours):
        super().__init__()
        self.setObjectName("pill")
        self._colours = colours
        self.hide()

    def show_status(self, status: Status | None):
        if status is None:
            self.hide()
            return
        colour = self._colours.status(status.level)
        self.setText(f'<span style="color:{colour}">●</span>&nbsp;{status.label}')
        self.show()


class Sparkline(QWidget):
    """A small history graph with a fixed scale, so a flat line really means
    "steady". Hover to read any point."""

    def __init__(self, colours: Colours, seconds_per_point: int = 2):
        super().__init__()
        self._c = colours
        self._values: tuple[float | None, ...] = ()
        self._lo, self._hi = 0.0, 100.0
        self._unit = ""
        self._step = seconds_per_point
        self._capacity = 90
        self._hover: int | None = None
        self.setMinimumHeight(58)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, values, lo, hi, unit, seconds_per_point, capacity):
        self._values = tuple(values)
        self._lo, self._hi = float(lo), float(max(hi, lo + 1))
        self._unit = unit
        self._step = seconds_per_point
        self._capacity = max(capacity, len(self._values), 2)
        self.update()

    # geometry helpers
    def _plot(self) -> QRectF:
        return QRectF(4, 6, self.width() - 8, self.height() - 10)

    def _point(self, i: int, value: float, rect: QRectF) -> QPointF:
        offset = self._capacity - len(self._values)        # newest point sits at the right
        x = rect.left() + rect.width() * (offset + i) / (self._capacity - 1)
        frac = (min(max(value, self._lo), self._hi) - self._lo) / (self._hi - self._lo)
        return QPointF(x, rect.bottom() - frac * rect.height())

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._plot()
        p.setPen(QPen(QColor(self._c.hairline), 1))
        p.drawLine(QPointF(rect.left(), rect.bottom()), QPointF(rect.right(), rect.bottom()))

        series = QColor(self._c.series)
        segments, current = [], []
        for i, v in enumerate(self._values):
            if v is None:
                if current:
                    segments.append(current)
                current = []
            else:
                current.append(self._point(i, v, rect))
        if current:
            segments.append(current)

        for seg in segments:
            line = QPainterPath(seg[0])
            for pt in seg[1:]:
                line.lineTo(pt)
            area = QPainterPath(line)
            area.lineTo(seg[-1].x(), rect.bottom())
            area.lineTo(seg[0].x(), rect.bottom())
            area.closeSubpath()
            fill = QColor(series)
            fill.setAlphaF(0.12)
            p.fillPath(area, fill)
            pen = QPen(series, 2)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawPath(line)

        surface = self.palette().color(QPalette.ColorRole.Base)
        last = segments[-1][-1] if segments and self._values and self._values[-1] is not None else None
        if last is not None:
            self._dot(p, last, series, surface)

        if self._hover is not None and 0 <= self._hover < len(self._values):
            v = self._values[self._hover]
            if v is not None:
                pt = self._point(self._hover, v, rect)
                p.setPen(QPen(QColor(self._c.secondary), 1, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(pt.x(), rect.top()), QPointF(pt.x(), rect.bottom()))
                self._dot(p, pt, series, surface)
        p.end()

    @staticmethod
    def _dot(p: QPainter, pt: QPointF, colour: QColor, surface: QColor):
        p.setPen(QPen(surface, 2))       # ring of surface colour keeps the dot crisp
        p.setBrush(colour)
        p.drawEllipse(pt, 4.5, 4.5)

    def mouseMoveEvent(self, event):
        if not self._values:
            return
        rect = self._plot()
        offset = self._capacity - len(self._values)
        i = round((event.position().x() - rect.left()) / rect.width() * (self._capacity - 1)) - offset
        i = max(0, min(len(self._values) - 1, i))
        self._hover = i
        self.update()
        v = self._values[i]
        ago = (len(self._values) - 1 - i) * self._step
        when = "now" if ago == 0 else f"{ago} s ago" if ago < 60 else f"{ago // 60} min {ago % 60} s ago"
        text = "no reading" if v is None else f"{v:,.1f}".rstrip("0").rstrip(".") + f" {self._unit}"
        QToolTip.showText(event.globalPosition().toPoint(), f"{text}  ·  {when}", self)

    def leaveEvent(self, _event):
        self._hover = None
        QToolTip.hideText()
        self.update()


class StatTile(Card):
    def __init__(self, colours: Colours):
        super().__init__()
        top = QHBoxLayout()
        self.title = label(name="tileTitle")
        self.pill = StatusPill(colours)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.pill)
        self.body.addLayout(top)

        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        self.value = label(name="tileValue")
        self.unit = label(name="tileUnit")
        value_row.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBaseline)
        value_row.addStretch()
        self.body.addLayout(value_row)

        self.caption = label(name="secondary", wrap=True)
        self.body.addWidget(self.caption)
        self.bar = QProgressBar()
        self.bar.setObjectName("thin")
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 1000)
        self.body.addWidget(self.bar)
        self.graph = Sparkline(colours)
        self.body.addWidget(self.graph)
        self.window_label = label("Last 3 minutes – hover for values", "secondary")
        font = self.window_label.font()
        font.setPointSizeF(font.pointSizeF() * 0.85)
        self.window_label.setFont(font)
        self.body.addWidget(self.window_label)

    def show_tile(self, tile: Tile, seconds_per_point: int, capacity: int):
        self.title.setText(tile.title.upper())
        self.value.setText(tile.value)
        self.unit.setText(tile.unit)
        self.caption.setText(tile.caption)
        self.pill.show_status(tile.status)
        self.setProperty("muted", not tile.available)
        self.style().unpolish(self)
        self.style().polish(self)
        self.bar.setVisible(tile.progress is not None)
        if tile.progress is not None:
            self.bar.setValue(int(tile.progress * 1000))
        has_graph = tile.available and bool(tile.history)
        self.graph.setVisible(has_graph)
        self.window_label.setVisible(has_graph)
        if has_graph:
            self.graph.set_data(tile.history, tile.y_min, tile.y_max, tile.tooltip_unit,
                                seconds_per_point, capacity)


class Banner(QFrame):
    """A slim notice at the top with one action button."""
    clicked = pyqtSignal()

    def __init__(self, button_text: str):
        super().__init__()
        self.setObjectName("banner")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 10, 8)
        self.text = label(wrap=True)
        row.addWidget(label("⬆"))
        row.addWidget(self.text, 1)
        self.button = QPushButton(button_text)
        self.button.clicked.connect(self.clicked)
        row.addWidget(self.button)
        self.hide()

    def show_text(self, text: str):
        self.text.setText(text)
        self.setVisible(bool(text))


class StatusIcon(QLabel):
    """Big round icon for a status card: ✓ ! i ✕ …"""
    GLYPHS = {"good": "✓", "warning": "!", "info": "i", "critical": "✕", "busy": "…"}

    def __init__(self, colours: Colours):
        super().__init__()
        self._c = colours
        self.setFixedSize(48, 48)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def show_level(self, level: str):
        colour = self._c.status(level) if level in ("good", "warning", "critical") else self._c.series
        ink = "#0b0b0b" if level == "warning" else "white"
        self.setText(self.GLYPHS.get(level, "i"))
        self.setStyleSheet(f"background:{colour}; color:{ink}; border-radius:24px;"
                           "font-size:20pt; font-weight:700;")
