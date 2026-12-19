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

# The property that names a part of the window for "Report a problem";
# set with mark_area().
AREA_PROPERTY = "report_area"
# Qt progress bars count in whole steps; 1000 steps gives a smooth bar
# for a 0-1 share.
PROGRESS_STEPS = 1000
SECONDS_PER_MINUTE = 60


def label(text="", name=None):
    """Make a one-line label.

    Arguments:
    text -- what it says
    name -- its style name in app.qss (e.g. "secondary" for grey text),
            or None for plain text

    Returns:
    The QLabel.
    """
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
        """Give the height needed at the width actually used.

        Arguments:
        width -- the width the layout offers

        Returns:
        The height for that width or the cap, whichever is narrower.
        """
        return super().heightForWidth(min(width, self.maximumWidth()))

    def sizeHint(self):
        """Ask for the full readable line length.

        Returns:
        The capped width and the height needed at it.
        """
        width = self.maximumWidth()
        return QSize(width, self.heightForWidth(width))


def paragraph(ui, name=None):
    """Make a label for a sentence or more.

    Lines are capped at about 60 characters: the GUI guidelines say
    longer lines are hard to read.

    Arguments:
    ui -- the UiContext (for the theme)
    name -- its style name in app.qss, or None

    Returns:
    The Paragraph.
    """
    widget = Paragraph()
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(True)
    chars = ui.theme.size("max_line_chars")
    widget.setMaximumWidth(widget.fontMetrics().averageCharWidth() * chars)
    return widget


def value_label():
    """Make the value side of a form row.

    It wraps, uses the full width, and can be selected with the mouse
    to copy it.

    Returns:
    The QLabel.
    """
    widget = QLabel()
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse)
    widget.setSizePolicy(QSizePolicy.Policy.Expanding,
                         QSizePolicy.Policy.Preferred)
    return widget


def link_label(ui):
    """Make a paragraph whose links open in the web browser.

    Arguments:
    ui -- the UiContext

    Returns:
    The Paragraph.
    """
    widget = paragraph(ui, "secondary")
    widget.setOpenExternalLinks(True)
    widget.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextBrowserInteraction)
    return widget


def mark_area(widget, key):
    """Name a part of the window, so "point at it" can find it.

    Arguments:
    widget -- the part (a card, a page, a list ...); everything inside
              it counts as the same part unless marked itself
    key -- the area key, which is also the words key of its name,
           e.g. "area.tile.temp"
    """
    widget.setProperty(AREA_PROPERTY, key)


def repolish(widget):
    """Re-apply the style sheet after a style property changed.

    Qt applies style sheets once; a rule that depends on a property
    (e.g. [level="warning"]) only takes effect after this.

    Arguments:
    widget -- the widget whose property changed
    """
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Card(QFrame):
    """A rounded panel."""

    def __init__(self, ui):
        """Build an empty card; add content to `self.body`.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        pad = ui.theme.size("card_padding")
        self.body.setContentsMargins(pad, pad, pad, pad)
        self.body.setSpacing(ui.theme.size("small_gap"))


class StatusPill(QFrame):
    """A coloured dot plus a word, so meaning never rests on colour."""

    def __init__(self, ui):
        """Build a hidden pill.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self.setObjectName("pill")
        row = QHBoxLayout(self)
        gap = ui.theme.size("small_gap")
        # Thinner at top and bottom than at the sides, like a pill.
        row.setContentsMargins(gap, gap // 3, gap, gap // 3)
        self.dot = label("", "dot")
        dot = ui.theme.size("dot")
        self.dot.setFixedSize(dot, dot)
        self.text = label()
        row.addWidget(self.dot)
        row.addWidget(self.text)
        self.hide()

    def show_status(self, status):
        """Show a status.

        Arguments:
        status -- a Status, or None to hide the pill
        """
        self.setVisible(status is not None)
        if status is not None:
            self.dot.setProperty("level", status.level)
            repolish(self.dot)
            self.text.setText(status.label)


class StatusIcon(QLabel):
    """A round icon for a status card: tick, !, i, cross or dots."""

    def __init__(self, ui):
        """Build the icon at the theme's size.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self._w = ui.words
        self.setObjectName("statusIcon")
        size = ui.theme.size("status_icon")
        self.setFixedSize(size, size)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def show_level(self, level):
        """Show the icon for a level.

        The symbol comes from the words file and the colour from the
        style sheet, so the two always agree.

        Arguments:
        level -- good, warning, info, critical or busy
        """
        self.setText(self._w.t("glyph." + level))
        self.setProperty("level", level)
        repolish(self)


class Sparkline(QWidget):
    """A small history graph on a fixed scale, so a flat line really
    means "steady". Hover to read any point."""

    def __init__(self, ui):
        """Build an empty graph.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self._ui = ui
        self._graph = None
        self._hover = None    # index of the point under the mouse
        self.setMinimumHeight(ui.theme.size("graph_height"))
        # Mouse moves arrive even without a button pressed (for hover).
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)

    def set_graph(self, graph):
        """Show a Graph from the ViewModel.

        Arguments:
        graph -- the Graph
        """
        self._graph = graph
        self.update()

    def _plot(self):
        """Give the drawing area: the widget less a small margin, so
        dots at the edges aren't cut off.

        Returns:
        The area as a QRectF.
        """
        inset = self._ui.theme.size("graph_inset")
        return QRectF(inset, inset, self.width() - 2 * inset,
                      self.height() - 2 * inset)

    def _point(self, index, value):
        """Work out where a point is drawn.

        Arguments:
        index -- the point's position in the values (0 is oldest)
        value -- its value

        Returns:
        The QPointF in the widget.
        """
        g = self._graph
        rect = self._plot()
        # The x axis has room for `capacity` points. While the history
        # is still filling up, the points sit at the right, so the
        # newest is always at the right edge.
        capacity = max(g.capacity, len(g.values), 2)
        offset = capacity - len(g.values)
        x = rect.left() + rect.width() * (offset + index) / (capacity - 1)
        # Values beyond the scale are drawn at its edge.
        clamped = min(max(value, g.y_min), g.y_max)
        share = (clamped - g.y_min) / (g.y_max - g.y_min)
        return QPointF(x, rect.bottom() - share * rect.height())

    def _segments(self):
        """Split the points into runs, broken where readings are missing.

        A missing reading is drawn as a gap, not as a drop to zero,
        which would look like a real reading.

        Returns:
        A list of runs, each a list of QPointF.
        """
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
        """Draw the baseline, the filled line and the newest point.

        Called by Qt whenever the graph needs drawing.

        Arguments:
        _event -- not used
        """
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
        """Draw one run of points as a line with a faint fill below.

        Arguments:
        painter -- the QPainter
        points -- the run's QPointFs
        """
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
        """Draw a dashed line and a dot at the point under the mouse.

        Arguments:
        painter -- the QPainter
        """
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
        """Draw a data dot with a ring of background colour around it.

        The ring keeps the dot visible where it sits on the line.

        Arguments:
        painter -- the QPainter
        point -- where to draw it
        """
        surface = self.palette().color(QPalette.ColorRole.Base)
        radius = self._ui.theme.size("graph_dot")
        painter.setPen(QPen(surface, 2))
        painter.setBrush(self._ui.theme.colour("data"))
        painter.drawEllipse(point, radius, radius)

    def mouseMoveEvent(self, event):
        """Show the value and time of the point under the mouse.

        Arguments:
        event -- the mouse event (for its position)
        """
        g = self._graph
        if g is None or not g.values:
            return
        rect = self._plot()
        capacity = max(g.capacity, len(g.values), 2)
        offset = capacity - len(g.values)
        share = (event.position().x() - rect.left()) / rect.width()
        # The reverse of _point(): from x position to point index.
        index = round(share * (capacity - 1)) - offset
        self._hover = max(0, min(len(g.values) - 1, index))
        self.update()
        QToolTip.showText(event.globalPosition().toPoint(),
                          self._hover_text(), self)

    def _hover_text(self):
        """Write the hover text for the point under the mouse.

        Returns:
        e.g. "46 °C · 12 s ago", or "no reading" for a gap.
        """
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
        # One decimal, without a useless ".0": 46.0 -> "46", 7.5 -> "7.5"
        digits = 0 if float(value).is_integer() else 1
        shown = w.number(value, digits)
        return w.t("graph.tooltip", value=shown, unit=g.unit, when=when)

    def leaveEvent(self, _event):
        """Hide the crosshair when the mouse leaves.

        Arguments:
        _event -- not used
        """
        self._hover = None
        QToolTip.hideText()
        self.update()


class StatTile(Card):
    """One Overview tile: title, status, big figure, caption, graph."""

    def __init__(self, ui):
        """Build an empty tile.

        Arguments:
        ui -- the UiContext
        """
        super().__init__(ui)
        self._w = ui.words
        # Never squeeze a tile below its natural height: on a short
        # window the page scrolls instead, so the figure, caption and
        # graph can't overlap.
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Minimum)
        top = QHBoxLayout()
        self.title = label("", "tileTitle")
        # Long titles (some languages) wrap beside the status pill
        # instead of widening the tile.
        self.title.setWordWrap(True)
        self.pill = StatusPill(ui)
        top.addWidget(self.title, 1)
        top.addWidget(self.pill)
        self.body.addLayout(top)
        figures = QHBoxLayout()
        self.value = label("", "tileValue")
        self.unit = label("", "tileUnit")
        # The unit sits on the same text baseline as the big number.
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
        # Wraps rather than setting the tile's width: three tiles to a
        # row must fit the narrowest window the app allows.
        self.window.setWordWrap(True)
        self.body.addWidget(self.window)

    def show_tile(self, tile):
        """Show a Tile from the ViewModel.

        Arguments:
        tile -- the Tile
        """
        mark_area(self, "area.tile." + tile.key)
        self.title.setText(tile.title)
        self.value.setText(tile.value)
        self.unit.setText(tile.unit)
        self.caption.setText(tile.caption)
        self.pill.show_status(tile.status)
        # app.qss greys out tiles marked muted.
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

    def __init__(self, ui, button_key, glyph_key="glyph.banner"):
        """Build a hidden banner.

        Arguments:
        ui -- the UiContext
        button_key -- the words key of its button's text
        glyph_key -- the words key of the symbol in front: an arrow for
                     updates, "!" for problems
        """
        super().__init__()
        self.setObjectName("banner")
        row = QHBoxLayout(self)
        gap = ui.theme.size("small_gap")
        row.setContentsMargins(ui.theme.size("card_padding"), gap, gap, gap)
        row.addWidget(label(ui.words.t(glyph_key)))
        self.text = label()
        self.text.setWordWrap(True)
        row.addWidget(self.text, 1)
        self.button = QPushButton(ui.words.t(button_key))
        self.button.clicked.connect(self.clicked)
        row.addWidget(self.button)
        self.hide()

    def show_text(self, text):
        """Show the banner with some text.

        Arguments:
        text -- what it says, or '' to hide it
        """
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
        # Only one button can be pressed at a time, like radio buttons.
        self._group.setExclusive(True)
        self._group.idClicked.connect(self.chosen)
        self._names = ()
        self.hide()

    def show_choices(self, names, selected):
        """Show one button per card, with the shown one pressed.

        The buttons are only rebuilt when the cards change, not on
        every reading.

        Arguments:
        names -- every card's name
        selected -- the index of the card shown
        """
        if names != self._names:
            self._rebuild(names)
        button = self._group.button(selected)
        if button is not None:
            button.setChecked(True)
        self.setVisible(len(names) > 1)

    def _rebuild(self, names):
        """Replace the buttons with one per name.

        Arguments:
        names -- every card's name
        """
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
