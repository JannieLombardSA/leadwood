"""VIEW – the five pages in the sidebar. Each page only displays ViewModel state
and forwards clicks."""

from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFormLayout, QGridLayout, QHBoxLayout,
    QHeaderView, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..viewmodels.app_update_viewmodel import AppUpdateState, AppUpdateViewModel
from ..viewmodels.dashboard_viewmodel import (
    HISTORY_SECONDS, DashboardState, DashboardViewModel,
)
from ..viewmodels.driver_viewmodel import DriverState, DriverViewModel
from .theme import Colours
from .widgets import Card, StatTile, StatusIcon, label


def make_form() -> QFormLayout:
    """A two-column form whose values always use the full width. Some styles (KDE's
    Breeze) otherwise keep each value at the size of its first text, which hides
    longer values that arrive later."""
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(6)
    return form


def scrolling(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidget(content)
    return area


def page_layout(widget: QWidget) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(24, 8, 24, 24)
    layout.setSpacing(14)
    return layout


# ---------------------------------------------------------------- overview ---

class OverviewPage(QWidget):
    def __init__(self, vm: DashboardViewModel, colours: Colours):
        super().__init__()
        self.vm = vm
        layout = page_layout(self)
        grid = QGridLayout()
        grid.setSpacing(14)
        self.tiles = []
        for i in range(6):
            tile = StatTile(colours)
            grid.addWidget(tile, i // 3, i % 3)
            self.tiles.append(tile)
        layout.addLayout(grid)

        self.note_card = Card()
        self.note = label(wrap=True)
        self.note_card.body.addWidget(label("Performance", "sectionTitle"))
        self.note_card.body.addWidget(self.note)
        layout.addWidget(self.note_card)
        layout.addStretch()

    def show_state(self, state: DashboardState):
        seconds = self.vm.refresh_seconds
        capacity = HISTORY_SECONDS // seconds
        for tile_widget, tile in zip(self.tiles, state.tiles):
            tile_widget.show_tile(tile, seconds, capacity)
        self.note.setText(state.performance_note or
                          "Start a game or a GPU program to see whether anything holds the GPU back.")
        self.note_card.setVisible(state.live)


# ----------------------------------------------------------------- details ---

class DetailsPage(QWidget):
    def __init__(self, vm: DashboardViewModel):
        super().__init__()
        self.vm = vm
        outer = page_layout(self)
        top = QHBoxLayout()
        top.addWidget(label("Everything the driver reports about this card. "
                            "Select any value to copy it.", "secondary", wrap=True), 1)
        self.copy_button = QPushButton("Copy full report")
        self.copy_button.setToolTip("Copies all details as text – handy for forum posts")
        self.copy_button.clicked.connect(self._copy)
        top.addWidget(self.copy_button)
        outer.addLayout(top)

        content = QWidget()
        self.grid = QGridLayout(content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        outer.addWidget(scrolling(content), 1)
        self._cards: list[tuple[Card, dict[str, object]]] = []
        self._shape = None

    def show_state(self, state: DashboardState):
        shape = tuple((g.title, tuple(r[0] for r in g.rows)) for g in state.details)
        if shape != self._shape:
            self._rebuild(state)
            self._shape = shape
        for (card, labels), group in zip(self._cards, state.details):
            for name, value in group.rows:
                labels[name].setText(value)

    def _rebuild(self, state: DashboardState):
        for card, _ in self._cards:
            card.deleteLater()
        self._cards = []
        for i, group in enumerate(state.details):
            card = Card()
            card.body.addWidget(label(group.title, "sectionTitle"))
            form = make_form()
            labels = {}
            for name, _ in group.rows:
                value = label(selectable=True, wrap=True, expand=True)
                form.addRow(label(name, "secondary"), value)
                labels[name] = value
            card.body.addLayout(form)
            card.body.addStretch()
            self.grid.addWidget(card, i // 2, i % 2)
            self._cards.append((card, labels))
        self.grid.setRowStretch(len(state.details) // 2 + 1, 1)

    def _copy(self):
        QApplication.clipboard().setText(self.vm.report_text())
        self.copy_button.setText("Copied ✓")
        QTimer.singleShot(2000, lambda: self.copy_button.setText("Copy full report"))


# --------------------------------------------------------------- programs ---

class ProgramsPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = page_layout(self)
        self.note = label(name="secondary", wrap=True)
        layout.addWidget(self.note)
        card = Card()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Program", "Uses the GPU for", "Video memory", "Process ID"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        card.body.addWidget(self.table)
        layout.addWidget(card, 1)

    def show_state(self, state: DashboardState):
        self.note.setText(state.processes_note)
        self.table.setRowCount(len(state.processes))
        for row, proc in enumerate(state.processes):
            for col, text in enumerate((proc.name, proc.kind, proc.memory, proc.pid)):
                item = QTableWidgetItem(text)
                item.setToolTip(proc.path)
                if col >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(row, col, item)


# ------------------------------------------------------------------ driver ---

class DriverPage(QWidget):
    def __init__(self, vm: DriverViewModel, colours: Colours, confirm, ask_restart):
        super().__init__()
        self.vm = vm
        self._confirm = confirm
        layout = page_layout(self)

        status = Card()
        row = QHBoxLayout()
        row.setSpacing(16)
        self.icon = StatusIcon(colours)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        self.title = label(name="sectionTitle", wrap=True)
        self.message = label(wrap=True, selectable=True)
        text.addWidget(self.title)
        text.addWidget(self.message)
        row.addLayout(text, 1)
        status.body.addLayout(row)
        self.progress = QProgressBar()
        self.progress.setObjectName("thin")
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)          # moving bar: we can't know how long apt takes
        self.progress.hide()
        status.body.addWidget(self.progress)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.check_button = QPushButton("Check again")
        self.update_button = QPushButton("Update driver")
        self.update_button.setObjectName("primary")
        buttons.addWidget(self.check_button)
        buttons.addWidget(self.update_button)
        status.body.addLayout(buttons)
        layout.addWidget(status)

        details = Card()
        details.body.addWidget(label("Details", "sectionTitle"))
        self.form = make_form()
        self._rows: dict[str, object] = {}
        details.body.addLayout(self.form)
        layout.addWidget(details)

        log_card = Card()
        log_row = QHBoxLayout()
        log_row.addWidget(label("Update log", "sectionTitle"))
        log_row.addStretch()
        self.log_toggle = QPushButton("Show details")
        self.log_toggle.setCheckable(True)
        log_row.addWidget(self.log_toggle)
        log_card.body.addLayout(log_row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        self.log.setPlaceholderText("What the package manager prints during an update shows here.")
        self.log.hide()
        log_card.body.addWidget(self.log)
        layout.addWidget(log_card)
        layout.addStretch()

        self.log_toggle.toggled.connect(self._toggle_log)
        self.check_button.clicked.connect(vm.check_for_updates)
        self.update_button.clicked.connect(self._update_clicked)
        vm.stateChanged.connect(self.show_state)
        vm.logCleared.connect(self.log.clear)
        vm.logAppended.connect(lambda t: self.log.appendPlainText(t.rstrip("\n")))
        vm.restartSuggested.connect(ask_restart)

    def _toggle_log(self, shown: bool):
        self.log.setVisible(shown)
        self.log_toggle.setText("Hide details" if shown else "Show details")

    def _update_clicked(self):
        question = self.vm.update_confirmation()
        if question and self._confirm("Update the NVIDIA driver?", question):
            self.log_toggle.setChecked(True)
            self.vm.start_update()

    def show_state(self, state: DriverState):
        self.icon.show_level(state.level)
        self.title.setText(state.title)
        self.message.setText(state.message)
        self.message.setVisible(bool(state.message))
        self.progress.setVisible(state.busy)
        self.check_button.setEnabled(not state.busy)
        self.update_button.setText(state.update_label)
        self.update_button.setEnabled(state.can_update and not state.busy)
        self.update_button.setVisible(state.can_update or state.busy)
        if state.level == "critical" and self.log.toPlainText():
            self.log_toggle.setChecked(True)
        for name, value in state.rows:
            if name not in self._rows:
                widget = label(selectable=True, wrap=True, expand=True)
                self.form.addRow(label(name, "secondary"), widget)
                self._rows[name] = widget
            self._rows[name].setText(value)


# ------------------------------------------------------- settings & about ---

class SettingsPage(QWidget):
    def __init__(self, dashboard: DashboardViewModel, updates: AppUpdateViewModel,
                 colours: Colours, confirm):
        super().__init__()
        self.dashboard, self.updates, self._confirm = dashboard, updates, confirm
        layout = page_layout(self)

        prefs = Card()
        prefs.body.addWidget(label("Settings", "sectionTitle"))
        self.live = QCheckBox("Show live figures (temperature, load, power, programs)")
        self.live.setChecked(dashboard.live)
        prefs.body.addWidget(self.live)
        prefs.body.addWidget(label("On laptops, reading live figures keeps the NVIDIA chip "
                                   "awake and uses a little more battery.", "secondary", wrap=True))
        refresh_row = QHBoxLayout()
        refresh_row.addWidget(label("Refresh every"))
        self.refresh = QSpinBox()
        self.refresh.setRange(1, 10)
        self.refresh.setSuffix(" s")
        self.refresh.setValue(dashboard.refresh_seconds)
        refresh_row.addWidget(self.refresh)
        refresh_row.addStretch()
        prefs.body.addLayout(refresh_row)
        self.auto = QCheckBox("Check for new versions of GPU Dashboard when it starts")
        self.auto.setChecked(updates.auto_check)
        prefs.body.addWidget(self.auto)
        prefs.body.addWidget(label("This contacts GitHub once per start. Nothing about you "
                                   "or your computer is sent.", "secondary", wrap=True))
        layout.addWidget(prefs)

        app = Card()
        row = QHBoxLayout()
        self.icon = StatusIcon(colours)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.addWidget(label("App updates", "sectionTitle"))
        self.app_message = label(wrap=True)
        text.addWidget(self.app_message)
        self.notes = label(name="secondary", wrap=True, selectable=True)
        text.addWidget(self.notes)
        source = updates.releases_url
        self.source = label(
            f'Updates come only from <a href="{source}">{source}</a> and are checked '
            "against a published SHA-256 checksum before they're installed."
            if source else "App updates are switched off in this copy.", "secondary", wrap=True)
        self.source.setOpenExternalLinks(True)
        self.source.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        text.addWidget(self.source)
        row.addLayout(text, 1)
        app.body.addLayout(row)
        self.app_progress = QProgressBar()
        self.app_progress.setObjectName("thin")
        self.app_progress.setTextVisible(False)
        self.app_progress.setRange(0, 0)
        self.app_progress.hide()
        app.body.addWidget(self.app_progress)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.page_button = QPushButton("Open project page")
        self.check_button = QPushButton("Check now")
        self.install_button = QPushButton("Install update")
        self.install_button.setObjectName("primary")
        for b in (self.page_button, self.check_button, self.install_button):
            buttons.addWidget(b)
        app.body.addLayout(buttons)
        layout.addWidget(app)

        about = Card()
        about.body.addWidget(label("About", "sectionTitle"))
        about_text = label(
            f"GPU Dashboard for NVIDIA {updates.version}<br>"
            "Free and open-source software, licensed under the GNU GPL v3 or later.<br>"
            + (f'Source code and downloads: <a href="{updates.project_url}">{updates.project_url}</a><br>'
               if updates.project_url else "")
            + "Not affiliated with or endorsed by NVIDIA Corporation.", wrap=True)
        about_text.setOpenExternalLinks(True)
        about_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        about.body.addWidget(about_text)
        layout.addWidget(about)
        layout.addStretch()

        self._page_url = updates.project_url
        self.live.toggled.connect(dashboard.set_live)
        self.refresh.valueChanged.connect(dashboard.set_refresh_seconds)
        self.auto.toggled.connect(updates.set_auto_check)
        self.check_button.clicked.connect(updates.check)
        self.install_button.clicked.connect(self._install)
        self.page_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._page_url)))
        updates.stateChanged.connect(self.show_state)
        self.page_button.setVisible(bool(self._page_url))
        self.install_button.hide()

    def _install(self):
        question = self.updates.install_confirmation()
        if question and self._confirm("Update GPU Dashboard?", question):
            self.updates.install()

    def show_state(self, state: AppUpdateState):
        self.icon.show_level(state.level)
        self.app_message.setText(state.message)
        notes = state.notes.strip()
        self.notes.setText(f"What's new:\n{notes[:1200]}" if notes else "")
        self.notes.setVisible(bool(notes))
        self.app_progress.setVisible(state.level == "busy")
        self.check_button.setEnabled(state.level != "busy")
        self.install_button.setVisible(state.can_install)
        self._page_url = state.page_url or self._page_url
        self.page_button.setVisible(bool(self._page_url))
