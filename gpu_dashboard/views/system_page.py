"""VIEW: the CPU & RAM page.

Six tiles (processor temperature, load, clock, power, memory, swap),
a bar per logical core, and the busiest programs by processor and by
memory. It only shows SystemState and passes clicks back.
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QHeaderView, QProgressBar,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .pages import page_layout, scrolling
from .responsive import ResponsiveGrid, ResponsiveRow
from .widgets import Card, StatTile, label, mark_area, paragraph

# The most tiles, core bars and tables to a row, on a wide window;
# narrower windows get fewer (see responsive.py).
TILE_COLUMNS = 3
TILE_COUNT = 6
CORE_COLUMNS = 16
TABLE_COLUMNS = 2
PERCENT_STEPS = 100
# Busiest-programs tables: (words key of the column title, ...).
CPU_COLUMNS = ("busiest.column.name", "busiest.column.cpu",
               "busiest.column.count")
MEMORY_COLUMNS = ("busiest.column.name", "busiest.column.memory",
                  "busiest.column.count")
# The amount and count columns hold numbers, which the GUI guidelines
# say to right-align so they compare easily.
NUMBER_COLUMNS = (1, 2)


class CoreBars(QWidget):
    """A small labelled bar per logical core, as many to a row as fit."""

    def __init__(self, ui):
        """Start with no bars; they appear with the first reading.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self._ui = ui
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._grid = ResponsiveGrid(ui, "core_cell_width", CORE_COLUMNS)
        layout.addWidget(self._grid)
        self._bars = []         # (name label, bar, value label) per core

    def show_cores(self, cores):
        """Show each core's load, adding bars the first time.

        Arguments:
        cores -- CoreLoads from the SystemState
        """
        while len(self._bars) < len(cores):
            self._add_bar()
        for (name, bar, value), core in zip(self._bars, cores):
            name.setText(core.label)
            bar.setValue(round(core.percent))
            value.setText(core.text)

    def _add_bar(self):
        """Add one core's bar to the grid."""
        cell = QWidget()
        column = QVBoxLayout(cell)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        name = label("", "secondary")
        bar = QProgressBar()
        bar.setObjectName("thin")
        bar.setRange(0, PERCENT_STEPS)
        bar.setTextVisible(False)
        # Bars may shrink well below their natural width; the grid
        # decides how many fit a row.
        bar.setMinimumWidth(self._ui.theme.size("core_bar_min_width"))
        value = label("", "secondary")
        for widget in (name, bar, value):
            column.addWidget(widget)
        self._grid.add(cell)
        self._bars.append((name, bar, value))


def programs_table(words, columns):
    """Make a read-only "busiest programs" table.

    Arguments:
    words -- the Words service
    columns -- words keys of the column titles

    Returns:
    The QTableWidget.
    """
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels([words.t(key) for key in columns])
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    header = table.horizontalHeader()
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for column in NUMBER_COLUMNS:
        header.setSectionResizeMode(
            column, QHeaderView.ResizeMode.ResizeToContents)
    return table


def fill_table(table, rows):
    """Put ProgramRows into a table.

    Arguments:
    table -- the QTableWidget
    rows -- the ProgramRows
    """
    table.setRowCount(len(rows))
    for row, program in enumerate(rows):
        for column, text in enumerate((program.name, program.amount,
                                       program.count)):
            item = QTableWidgetItem(text)
            if column in NUMBER_COLUMNS:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight
                                      | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(row, column, item)


class SystemPage(QWidget):
    """The CPU & RAM page."""

    # The person asked to see the power figure.
    powerRequested = pyqtSignal()

    def __init__(self, ui):
        """Build the page.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        w = ui.words
        content = QWidget()
        layout = page_layout(ui, content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(content))
        grid = ResponsiveGrid(ui, "tile_min_width", TILE_COLUMNS)
        self.tiles = []
        for _ in range(TILE_COUNT):
            tile = StatTile(ui)
            grid.add(tile)
            self.tiles.append(tile)
        layout.addWidget(grid)
        layout.addWidget(self._power_card(ui))
        cores = Card(ui)
        mark_area(cores, "area.cpu")
        cores.body.addWidget(label(w.t("cores.title"), "sectionTitle"))
        self.cores = CoreBars(ui)
        cores.body.addWidget(self.cores)
        layout.addWidget(cores)
        layout.addWidget(self._tables(ui))
        layout.addStretch()

    def _power_card(self, ui):
        """Build the strip offering to show the power figure.

        Arguments:
        ui -- the UiContext

        Returns:
        The Card (hidden while the figure is shown or can't be).
        """
        w = ui.words
        self.power_card = Card(ui)
        mark_area(self.power_card, "area.tile.cpu_power")
        row = ResponsiveRow(ui, ResponsiveRow.SPACE_BEFORE_LAST)
        text = paragraph(ui, "secondary")
        text.setText(w.t("cpu.power.offer"))
        row.add(text)
        button = QPushButton(w.t("cpu.power.show"))
        button.setObjectName("primary")
        button.clicked.connect(self.powerRequested)
        row.add(button)
        self.power_card.body.addWidget(row)
        self.power_card.hide()
        return self.power_card

    def _tables(self, ui):
        """Build the two "busiest programs" cards: side by side on a wide
        window, one above the other on a narrow one.

        Arguments:
        ui -- the UiContext

        Returns:
        Their grid.
        """
        w = ui.words
        row = ResponsiveGrid(ui, "table_min_width", TABLE_COLUMNS)
        self.by_cpu = programs_table(w, CPU_COLUMNS)
        self.by_memory = programs_table(w, MEMORY_COLUMNS)
        for title, table in (("busiest.cpu", self.by_cpu),
                             ("busiest.memory", self.by_memory)):
            card = Card(ui)
            mark_area(card, "area.cpu")
            card.body.addWidget(label(w.t(title), "sectionTitle"))
            card.body.addWidget(table)
            row.add(card)
        return row

    def show_state(self, state):
        """Show a SystemState.

        Arguments:
        state -- the SystemState
        """
        for widget, tile in zip(self.tiles, state.tiles):
            widget.show_tile(tile)
        self.power_card.setVisible(state.can_show_power)
        self.cores.show_cores(state.cores)
        fill_table(self.by_cpu, state.by_cpu)
        fill_table(self.by_memory, state.by_memory)
