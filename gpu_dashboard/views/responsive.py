"""VIEW: layouts that adapt to the window's width.

The window can be anything from half a laptop screen to a wide monitor,
so pages don't use fixed column counts:

- ResponsiveGrid puts its widgets in as many equal columns as fit
  (three tiles on a wide window, two or one on a narrow one);
- ResponsiveRow keeps widgets side by side while they fit, and stacks
  them when they don't (a sentence and its button, a row of buttons).

Both re-arrange on every resize, and both report a small minimum
width (one column, or one widget), so a narrow window rearranges the
page instead of cutting it off or scrolling sideways.
"""

from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtWidgets import (
    QBoxLayout, QGridLayout, QLayout, QSizePolicy, QWidget,
)


class ResponsiveGrid(QWidget):
    """Equal columns: as many as fit, up to a limit."""

    def __init__(self, ui, cell_key, max_columns):
        """Start an empty grid.

        Arguments:
        ui -- the UiContext
        cell_key -- the style token for the narrowest a column may be,
                    e.g. "tile_min_width"
        max_columns -- the most columns, however wide the window
        """
        super().__init__()
        self._cell = ui.theme.size(cell_key)
        self._spacing = ui.theme.size("gap")
        self._max = max_columns
        self._widgets = []
        self._columns = 0
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(self._spacing)
        # The layout must not hold the widget at the width of all its
        # columns: the grid decides the columns from the width it gets.
        self._grid.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setSizePolicy(QSizePolicy.Policy.Preferred,
                           QSizePolicy.Policy.Minimum)

    def add(self, widget):
        """Add a widget at the end.

        Arguments:
        widget -- the widget
        """
        self._widgets.append(widget)
        self._arrange(self._columns or self._max)

    def clear(self):
        """Remove and delete every widget."""
        for widget in self._widgets:
            self._grid.removeWidget(widget)
            widget.deleteLater()
        self._widgets = []

    def columns_for(self, width):
        """Work out how many columns fit a width.

        Arguments:
        width -- the width in pixels

        Returns:
        From 1 to the grid's maximum.
        """
        fit = (width + self._spacing) // (self._cell + self._spacing)
        return max(1, min(self._max, fit))

    def minimumSizeHint(self):
        """Report the size of the narrowest arrangement (one column).

        Returns:
        The widest widget's own minimum width, and the height of the
        current arrangement.
        """
        widest = max([w.minimumSizeHint().width() for w in self._widgets]
                     or [0])
        return QSize(min(widest, self._cell),
                     self._grid.minimumSize().height())

    def resizeEvent(self, event):
        """Re-arrange the columns for the new width.

        Arguments:
        event -- the resize event
        """
        super().resizeEvent(event)
        columns = self.columns_for(event.size().width())
        if columns != self._columns:
            self._arrange(columns)

    def _arrange(self, columns):
        """Place the widgets in a number of columns.

        Arguments:
        columns -- how many
        """
        self._columns = columns
        for widget in self._widgets:
            self._grid.removeWidget(widget)
        for index, widget in enumerate(self._widgets):
            self._grid.addWidget(widget, index // columns, index % columns)
        # Equal columns; columns no longer used take no space.
        for column in range(self._max):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        self.updateGeometry()


class ResponsiveRow(QWidget):
    """Widgets side by side while they fit, stacked when they don't."""

    # Where the free space goes when the widgets are side by side.
    SPACE_NONE = "none"
    SPACE_BEFORE_LAST = "before_last"   # sentence left, button right
    SPACE_FIRST = "first"               # a row of buttons on the right

    def __init__(self, ui, space=SPACE_NONE):
        """Start an empty row.

        Arguments:
        ui -- the UiContext
        space -- one of the SPACE_ choices above
        """
        super().__init__()
        self._spacing = ui.theme.size("gap")
        self._widgets = []
        self._space = space
        self._box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(self._spacing)
        self._box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)

    def add(self, widget):
        """Add a widget at the end.

        Arguments:
        widget -- the widget
        """
        self._widgets.append(widget)
        self._rebuild()

    def wanted_width(self):
        """Work out the width needed to keep everything on one line.

        Returns:
        The widgets' natural widths plus the gaps between them.
        """
        widths = [w.sizeHint().width() for w in self._widgets
                  if not w.isHidden()]
        return sum(widths) + self._spacing * max(0, len(widths) - 1)

    def minimumSizeHint(self):
        """Report the size when stacked (the narrowest it can be).

        Returns:
        The widest widget's minimum width, and the current height.
        """
        widest = max([w.minimumSizeHint().width() for w in self._widgets]
                     or [0])
        return QSize(widest, self._box.minimumSize().height())

    def resizeEvent(self, event):
        """Stack or line up the widgets for the new width.

        Arguments:
        event -- the resize event
        """
        super().resizeEvent(event)
        self._fit(event.size().width())

    def event(self, event):
        """Fit again when a widget in the row is shown, hidden or
        changes its text (Qt then asks the row to lay out again).

        Arguments:
        event -- any event

        Returns:
        Whether the event was handled.
        """
        if event.type() == QEvent.Type.LayoutRequest:
            self._fit(self.width())
        return super().event(event)

    def _fit(self, width):
        """Choose side by side or stacked for a width.

        Arguments:
        width -- the row's width
        """
        stacked = width < self.wanted_width()
        direction = (QBoxLayout.Direction.TopToBottom if stacked
                     else QBoxLayout.Direction.LeftToRight)
        if direction != self._box.direction():
            self._box.setDirection(direction)
            self._rebuild()
            self.updateGeometry()

    def _rebuild(self):
        """Put the widgets back in the box in the current direction."""
        while self._box.count():
            self._box.takeAt(0)
        horizontal = (self._box.direction()
                      == QBoxLayout.Direction.LeftToRight)
        last = len(self._widgets) - 1
        for index, widget in enumerate(self._widgets):
            if horizontal and (
                    (index == 0 and self._space == self.SPACE_FIRST)
                    or (index == last
                        and self._space == self.SPACE_BEFORE_LAST)):
                self._box.addStretch(1)
            # Side by side, items sit on the row's middle line; stacked,
            # they line up on the left.
            align = (Qt.AlignmentFlag.AlignVCenter if horizontal
                     else Qt.AlignmentFlag.AlignLeft)
            self._box.addWidget(widget, 0, align)
