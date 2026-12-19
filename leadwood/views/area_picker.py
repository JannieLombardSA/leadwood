"""VIEW: "point at it": the person clicks the part of the window that
has the problem.

While picking, every part the mouse moves over is outlined and named
("Temperature tile", "Driver page"). A click chooses it; Esc cancels.
The parts are named by the views themselves with mark_area(), so a new
page only has to mark its parts to work here.

How it works: the picker installs an event filter on the whole app,
so it sees every mouse move and click before the widget under the
mouse does. Moves pass through (pages still scroll); clicks are kept
from the widget, so pointing at a button doesn't press it.
"""

from PyQt6.QtCore import QEvent, QPoint, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from .widgets import AREA_PROPERTY

# Mouse events kept from the widgets while picking.
CLICK_EVENTS = (QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseButtonRelease,
                QEvent.Type.MouseButtonDblClick)
# How see-through the fill over the pointed part is (0 to 1).
FILL_ALPHA = 0.18
OUTLINE_WIDTH = 2


def find_area(widget, window):
    """Find the named part a widget belongs to.

    Arguments:
    widget -- the widget under the mouse
    window -- the main window; the search stops there

    Returns:
    (the widget that carries the name, its area key), or (None, '')
    when the widget isn't inside a named part of the window.
    """
    current = widget
    while current is not None and current is not window:
        key = current.property(AREA_PROPERTY)
        if key:
            return current, key
        current = current.parentWidget()
    return None, ""


class AreaPicker(QWidget):
    """A see-through layer over the window that shows what is pointed at.

    The layer itself ignores the mouse (the event filter does the
    work), so it never gets in the way of finding the widget below.
    """

    picked = pyqtSignal(str)          # the chosen area's key
    cancelled = pyqtSignal()

    def __init__(self, ui, window):
        """Build the hidden layer.

        Arguments:
        ui -- the UiContext (words and theme)
        window -- the main window it covers
        """
        super().__init__(window)
        self._ui = ui
        self._window = window
        self._target = None       # the named widget under the mouse
        self._key = ""            # its area key
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def start(self):
        """Start picking: cover the window and watch the mouse."""
        self._target, self._key = None, ""
        self.setGeometry(self._window.rect())
        self.show()
        self.raise_()
        self._window.activateWindow()
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event):
        """See every event in the app while picking.

        Arguments:
        watched -- the object the event is for
        event -- the event

        Returns:
        True to keep the event from its widget (clicks, Esc); False to
        let it through (moves, scrolling, everything else).
        """
        kind = event.type()
        if kind == QEvent.Type.MouseMove and isinstance(watched, QWidget):
            self._point_at(watched)
            return False
        if kind in CLICK_EVENTS:
            if kind == QEvent.Type.MouseButtonPress:
                self._finish(self._key)
            return True
        if kind == QEvent.Type.KeyPress and \
                event.key() == Qt.Key.Key_Escape:
            self._finish("")
            return True
        return False

    def _point_at(self, widget):
        """Outline the named part under the mouse.

        Arguments:
        widget -- the widget under the mouse
        """
        target, key = find_area(widget, self._window)
        if target is not self._target:
            self._target, self._key = target, key
            self.update()

    def _finish(self, key):
        """Stop picking and say what was chosen.

        Arguments:
        key -- the chosen area's key, or '' when cancelled (Esc, or a
               click outside any named part)
        """
        QApplication.instance().removeEventFilter(self)
        self.hide()
        if key:
            self.picked.emit(key)
        else:
            self.cancelled.emit()

    def paintEvent(self, _event):
        """Draw the hint at the top and the outline around the target.

        Arguments:
        _event -- not used
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._draw_hint(painter)
        if self._target is not None and self._target.isVisible():
            self._draw_target(painter)
        painter.end()

    def _draw_hint(self, painter):
        """Draw the instruction bar at the top of the window.

        Arguments:
        painter -- the QPainter
        """
        theme = self._ui.theme
        pad = theme.size("small_gap")
        text = self._ui.words.t("picker.hint")
        metrics = painter.fontMetrics()
        width = metrics.horizontalAdvance(text) + 4 * pad
        box = QRectF((self.width() - width) / 2, pad, width,
                     metrics.height() + 2 * pad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.colour("data"))
        painter.drawRoundedRect(box, theme.size("button_radius"),
                                theme.size("button_radius"))
        painter.setPen(theme.colour("on_status"))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_target(self, painter):
        """Fill and outline the pointed part, and name it.

        Arguments:
        painter -- the QPainter
        """
        theme = self._ui.theme
        corner = self._target.mapTo(self._window, QPoint(0, 0))
        box = QRectF(corner.x(), corner.y(), self._target.width(),
                     self._target.height())
        fill = theme.colour("data")
        fill.setAlphaF(FILL_ALPHA)
        painter.setBrush(fill)
        painter.setPen(QPen(theme.colour("data"), OUTLINE_WIDTH))
        radius = theme.size("card_radius")
        painter.drawRoundedRect(box, radius, radius)
        name = self._ui.words.t(self._key)
        pad = theme.size("small_gap")
        metrics = painter.fontMetrics()
        tag = QRectF(box.left(), max(0, box.top() - metrics.height()
                                     - 2 * pad),
                     metrics.horizontalAdvance(name) + 2 * pad,
                     metrics.height() + pad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.colour("data"))
        painter.drawRoundedRect(tag, pad, pad)
        painter.setPen(theme.colour("on_status"))
        painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, name)
