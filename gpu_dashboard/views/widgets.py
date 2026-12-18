"""VIEW: the reusable pieces: labels, cards, the history graph, stat
tiles, status pills and icons, banners and the card selector.

No colour, size or sentence is written here: colours and sizes come from
the theme (tokens.json), the look from app.qss, words from the words
file.
"""

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPainterPath, QPalette, QPen
from PyQt6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QSizePolicy, QToolTip, QVBoxLayout, QWidget,
)

PROGRESS_STEPS = 1000
SECONDS_PER_MINUTE = 60


def label(text="", name=None):
    """Return a QLabel with an optional style name."""
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    return widget


class Paragraph(QLabel):
    """A wrapping label whose height matches its capped width.

    Qt asks a label how tall it is for the width the layout offers, even
    when the label is narrower; that cut off the last line of text.
    """

    def heightForWidth(self, width):
        """Return the height needed at the width actually used."""
        return super().heightForWidth(min(width, self.maximumWidth()))

    def sizeHint(self):
        """Ask for the full readable line length."""
        width = self.maximumWidth()
        return QSize(width, self.heightForWidth(width))


def paragraph(ui, name=None):
    """Return a wrapping label capped at the readable line length."""
    widget = Paragraph()
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(True)
    chars = ui.theme.size("max_line_chars")
    widget.setMaximumWidth(widget.fontMetrics().averageCharWidth() * chars)
    return widget


def value_label():
    """Return a form value: selectable, wrapping, full width."""
    widget = QLabel()
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse)
    widget.setSizePolicy(QSizePolicy.Policy.Expanding,
                         QSizePolicy.Policy.Preferred)
    return widget


def link_label(ui):
    """Return a wrapping label whose links open in the web browser."""
    widget = paragraph(ui, "secondary")
    widget.setOpenExternalLinks(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextBrowserInteraction)
    return widget


def repolish(widget):
    """Re-apply the style sheet after a style property changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Card(QFrame):
    """A rounded panel."""

    def __init__(self, ui):
        """Build an empty card with the theme's padding."""
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        pad = ui.theme.size("card_padding")
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(ui.theme.size("small_gap"))


class StatusPill(QFrame):
    """A coloured dot plus a word, so meaning never rests on colour."""

    def __init__(self, ui):
        """Build a hidden pill."""
        super().__init__()
        self.setObjectName("pill")
        row = QHBoxLayout(self)
        gap = ui.theme.size("small_gap")
        row.setContentsMargins(gap, gap // 3, gap, gap // 3)
        self.dot = label("", "dot")
        dot = ui.theme.size("dot")
        self.dot.setFixedSize(dot, dot)
        self.text = label()
        row.addWidget(self.dot)
        row.addWidget(self.text)
        self.hide()

    def show_status(self, status):
        """Show a Status, or hide the pill for None."""
        self.setVisible(status is not None)
        if status is not None:
            self.dot.setProperty("level", status.level)
            repolish(self.dot)
            self.text.setText(status.label)


class StatusIcon(QLabel):
    """A round icon for a status card: tick, !, i, cross or dots."""

    def __init__(self, ui):
        """Build the icon at the theme's size."""
        super().__init__()
        self._w = ui.words
        self.setObjectName("statusIcon")
        size = ui.theme.size("status_icon")
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def show_level(self, level):
        """Show the icon for `level` (good, warning, info, ...)."""
        self.setText(self._w.t("glyph." + level))
        self.setProperty("level", level)
        repolish(self)


class Sparkline(QWidget):
    """A small history graph on a fixed scale, so a flat line really
    means "steady". Hover to read any point."""

    def __init__(self, ui):
        """Build an empty graph."""
        super().__init__()
        self._ui = ui
        self._graph = None
        self._hover = None
        self.setMinimumHeight(ui.theme.size("graph_height"))
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)

    def set_graph(self, graph):
        """Show a Graph from the ViewModel."""
        self._graph = graph
        self.update()

    def _plot(self):
        """Return the drawing area inside the widget."""
        inset = self._ui.theme.size("graph_inset")
        return QRectF(inset, inset, self.width() - 2 * inset,
                      self.height() - 2 * inset)

    def _point(self, index, value):
        """Return where point number `index` with `value` is drawn."""
        g = self._graph
        rect = self._plot()
        capacity = max(g.capacity, len(g.values), 2)
        offset = capacity - len(g.values)        # newest on the right
        x = rect.left() + rect.width() * (offset + index) / (capacity - 1)
        clamped = min(max(value, g.y_min), g.y_max)
        share = (clamped - g.y_min) / (g.y_max - g.y_min)
        return QPointF(x, rect.bottom() - share * rect.height())

    def _segments(self):
        """Return the runs of points between gaps (missing readings)."""
        segments, current = [], []
        for index, value in enumerate(self._graph.values):
            if value is None:
                segments.append(current)
                current = []
            else:
                current.append(self._point(index, value))
        segments.append(current)
        return [s for s in segments if s]

    def paintEvent(self, _event):
        """Draw the baseline, the filled line and the newest point."""
        if self._graph is None:
            return
        theme = self._ui.theme
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._plot()
        painter.setPen(QPen(theme.colour("hairline"), 1))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        segments = self._segments()
        for segment in segments:
            self._draw_segment(painter, segment)
        if segments and self._graph.values[-1] is not None:
            self._dot(painter, segments[-1][-1])
        self._draw_hover(painter)
        painter.end()

    def _draw_segment(self, painter, points):
        """Draw one run of points as a filled line."""
        theme = self._ui.theme
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        area = QPainterPath(line)
        bottom = self._plot().bottom()
        area.lineTo(points[-1].x(), bottom)
        area.lineTo(points[0].x(), bottom)
        area.closeSubpath()
        fill = theme.colour("data")
        fill.setAlphaF(theme.size("graph_fill_alpha"))
        painter.fillPath(area, fill)
        pen = QPen(theme.colour("data"), theme.size("graph_line"))
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(line)

    def _draw_hover(self, painter):
        """Draw the crosshair and dot at the point under the mouse."""
        values = self._graph.values
        if self._hover is None or not 0 <= self._hover < len(values):
            return
        if values[self._hover] is None:
            return
        point = self._point(self._hover, values[self._hover])
        rect = self._plot()
        painter.setPen(QPen(self._ui.theme.colour("secondary"), 1,
                            Qt.PenStyle.DashLine))
        painter.drawLine(QPointF(point.x(), rect.top()),
                         QPointF(point.x(), rect.bottom()))
        self._dot(painter, point)

    def _dot(self, painter, point):
        """Draw a data dot with a ring of surface colour around it."""
        surface = self.palette().color(QPalette.ColorRole.Base)
        radius = self._ui.theme.size("graph_dot")
        painter.setPen(QPen(surface, 2))
        painter.setBrush(self._ui.theme.colour("data"))
        painter.drawEllipse(point, radius, radius)

    def mouseMoveEvent(self, event):
        """Show the value and time of the point under the mouse."""
        g = self._graph
        if g is None or not g.values:
            return
        rect = self._plot()
        capacity = max(g.capacity, len(g.values), 2)
        offset = capacity - len(g.values)
        share = (event.position().x() - rect.left()) / rect.width()
        index = round(share * (capacity - 1)) - offset
        self._hover = max(0, min(len(g.values) - 1, index))
        self.update()
        QToolTip.showText(event.globalPosition().toPoint(),
                          self._hover_text(), self)

    def _hover_text(self):
        """Return "46 °C · 12 s ago" for the hovered point."""
        w = self._ui.words
        g = self._graph
        value = g.values[self._hover]
        ago = (len(g.values) - 1 - self._hover) * g.seconds_per_point
        if ago == 0:
            when = w.t("graph.now")
        elif ago < SECONDS_PER_MINUTE:
            when = w.t("graph.seconds_ago", seconds=ago)
        else:
            when = w.t("graph.minutes_ago", minutes=ago // SECONDS_PER_MINUTE,
                       seconds=ago % SECONDS_PER_MINUTE)
        if value is None:
            return w.t("graph.no_reading", when=when)
        shown = f"{value:,.1f}".rstrip("0").rstrip(".")
        return w.t("graph.tooltip", value=shown, unit=g.unit, when=when)

    def leaveEvent(self, _event):
        """Hide the crosshair when the mouse leaves."""
        self._hover = None
        QToolTip.hideText()
        self.update()


class StatTile(Card):
    """One Overview tile: title, status, big figure, caption, graph."""

    def __init__(self, ui):
        """Build an empty tile."""
        super().__init__(ui)
        self._w = ui.words
        top = QHBoxLayout()
        self.title = label("", "tileTitle")
        self.pill = StatusPill(ui)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.pill)
        self.body.addLayout(top)
        figures = QHBoxLayout()
        self.value = label("", "tileValue")
        self.unit = label("", "tileUnit")
        figures.addWidget(self.value, 0, Qt.AlignmentFlag.AlignBaseline)
        figures.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBaseline)
        figures.addStretch()
        self.body.addLayout(figures)
        self.caption = paragraph(ui, "secondary")
        self.body.addWidget(self.caption)
        self.bar = QProgressBar()
        self.bar.setObjectName("thin")
        self.bar.setTextVisible(False)
        self.bar.setRange(0, PROGRESS_STEPS)
        self.body.addWidget(self.bar)
        self.graph = Sparkline(ui)
        self.body.addWidget(self.graph)
        self.window = label("", "secondary")
        self.body.addWidget(self.window)

    def show_tile(self, tile):
        """Show a Tile from the ViewModel."""
        self.title.setText(tile.title)
        self.value.setText(tile.value)
        self.unit.setText(tile.unit)
        self.caption.setText(tile.caption)
        self.pill.show_status(tile.status)
        self.setProperty("muted", not tile.available)
        repolish(self)
        self.bar.setVisible(tile.progress is not None)
        if tile.progress is not None:
            self.bar.setValue(int(tile.progress * PROGRESS_STEPS))
        has_graph = tile.graph is not None
        self.graph.setVisible(has_graph)
        self.window.setVisible(has_graph)
        if has_graph:
            self.graph.set_graph(tile.graph)
            minutes = (tile.graph.capacity * tile.graph.seconds_per_point
                       // SECONDS_PER_MINUTE)
            self.window.setText(self._w.t("tile.graph_window",
                                          minutes=minutes))


class Banner(QFrame):
    """A slim notice at the top with one action button."""

    clicked = pyqtSignal()

    def __init__(self, ui, button_key):
        """Build a hidden banner whose button reads `button_key`."""
        super().__init__()
        self.setObjectName("banner")
        row = QHBoxLayout(self)
        gap = ui.theme.size("small_gap")
        row.setContentsMargins(ui.theme.size("card_padding"), gap, gap, gap)
        row.addWidget(label(ui.words.t("glyph.banner")))
        self.text = label()
        self.text.setWordWrap(True)
        row.addWidget(self.text, 1)
        self.button = QPushButton(ui.words.t(button_key))
        self.button.clicked.connect(self.clicked)
        row.addWidget(self.button)
        self.hide()

    def show_text(self, text):
        """Show `text`, or hide the banner when it's empty."""
        self.text.setText(text)
        self.setVisible(bool(text))


class CardSelector(QWidget):
    """Buttons to switch between graphics cards (shown for two or more)."""

    chosen = pyqtSignal(int)

    def __init__(self):
        """Build an empty, hidden selector."""
        super().__init__()
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self.chosen)
        self._names = ()
        self.hide()

    def show_choices(self, names, selected):
        """Show one button per card name, with `selected` pressed."""
        if names != self._names:
            self._rebuild(names)
        button = self._group.button(selected)
        if button is not None:
            button.setChecked(True)
        self.setVisible(len(names) > 1)

    def _rebuild(self, names):
        """Replace the buttons with one per name."""
        for button in self._group.buttons():
            self._group.removeButton(button)
            button.deleteLater()
        for index, name in enumerate(names):
            button = QPushButton(name)
            button.setObjectName("segment")
            button.setCheckable(True)
            self._group.addButton(button, index)
            self._row.addWidget(button)
        self._names = names
