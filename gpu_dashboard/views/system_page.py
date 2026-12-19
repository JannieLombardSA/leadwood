"""VIEW: the CPU & RAM page.

Six tiles (processor temperature, load, clock, power, memory, swap),
a bar per logical core, and the busiest programs by processor and by
memory. It only shows SystemState and passes clicks back.
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QProgressBar,
    QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .pages import page_layout, scrolling
from .widgets import Card, StatTile, label, mark_area, paragraph

TILE_COLUMNS = 3
TILE_COUNT = 6
# Per-core bars: how many to a row. Eight fits a laptop window and
# keeps 16 threads to two rows.
CORE_COLUMNS = 8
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
    """A small labelled bar per logical core."""

    def __init__(self, ui):
        """Start with no bars; they appear with the first reading.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        self._ui = ui
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(ui.theme.size("small_gap"))
        self._grid.setVerticalSpacing(ui.theme.size("small_gap"))
        self._bars = []         # (name label, bar, value label) per core

    def show_cores(self, cores):
        """Show each core's load, adding bars the first time.

        Arguments:
        cores -- CoreLoads from the SystemState
        """
        while len(self._bars) < len(cores):
            self._add_bar(len(self._bars))
        for (name, bar, value), core in zip(self._bars, cores):
            name.setText(core.label)
            bar.setValue(round(core.percent))
            value.setText(core.text)

    def _add_bar(self, index):
        """Add one core's bar to the grid.

        Arguments:
        index -- the core's position
        """
        cell = QVBoxLayout()
        cell.setSpacing(0)
        name = label("", "secondary")
        bar = QProgressBar()
        bar.setObjectName("thin")
        bar.setRange(0, PERCENT_STEPS)
        bar.setTextVisible(False)
        # Bars may shrink well below their natural width, so eight to
        # a row fit a laptop window without a sideways scroll bar.
        bar.setMinimumWidth(self._ui.theme.size("core_bar_min_width"))
        value = label("", "secondary")
        for widget in (name, bar, value):
            cell.addWidget(widget)
        self._grid.addLayout(cell, index // CORE_COLUMNS,
                             index % CORE_COLUMNS)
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
        grid = QGridLayout()
        grid.setSpacing(ui.theme.size("gap"))
        self.tiles = []
        for index in range(TILE_COUNT):
            tile = StatTile(ui)
            grid.addWidget(tile, index // TILE_COLUMNS, index % TILE_COLUMNS)
            self.tiles.append(tile)
        # Equal columns, whatever each tile's words happen to be.
        for column in range(TILE_COLUMNS):
            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)
        layout.addWidget(self._power_card(ui))
        cores = Card(ui)
        mark_area(cores, "area.cpu")
        cores.body.addWidget(label(w.t("cores.title"), "sectionTitle"))
        self.cores = CoreBars(ui)
        cores.body.addWidget(self.cores)
        layout.addWidget(cores)
        layout.addLayout(self._tables(ui))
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
        row = QHBoxLayout()
        text = paragraph(ui, "secondary")
        text.setText(w.t("cpu.power.offer"))
        row.addWidget(text)
        row.addStretch()
        button = QPushButton(w.t("cpu.power.show"))
        button.setObjectName("primary")
        button.clicked.connect(self.powerRequested)
        row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.power_card.body.addLayout(row)
        self.power_card.hide()
        return self.power_card

    def _tables(self, ui):
        """Build the two "busiest programs" cards side by side.

        Arguments:
        ui -- the UiContext

        Returns:
        Their layout.
        """
        w = ui.words
        row = QHBoxLayout()
        row.setSpacing(ui.theme.size("gap"))
        self.by_cpu = programs_table(w, CPU_COLUMNS)
        self.by_memory = programs_table(w, MEMORY_COLUMNS)
        for title, table in (("busiest.cpu", self.by_cpu),
                             ("busiest.memory", self.by_memory)):
            card = Card(ui)
            mark_area(card, "area.cpu")
            card.body.addWidget(label(w.t(title), "sectionTitle"))
            card.body.addWidget(table)
            row.addWidget(card)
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
