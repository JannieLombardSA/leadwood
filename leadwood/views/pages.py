"""VIEW: the pages in the sidebar (the CPU & RAM page has its own file,
system_page.py). Each page only shows ViewModel state and passes clicks
back; no hardware or driver logic lives here."""

from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFormLayout,
    QHBoxLayout, QHeaderView, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from .. import LACT_URL
from ..services.settings import MAX_REFRESH, MIN_REFRESH
from .panel_card import PanelCard
from .power_card import PowerCard
from .responsive import ResponsiveGrid, ResponsiveRow
from .widgets import (
    Card, StatTile, StatusIcon, label, link_label, mark_area, paragraph,
    value_label,
)

TILE_COLUMNS = 3          # most Overview tiles per row (wide window)
DETAIL_COLUMNS = 2        # most Details cards per row (wide window)
COPIED_MS = 2000          # how long "Copied" shows on the copy button
# Programs table: the memory and process-number columns hold numbers,
# which the GUI guidelines say to right-align so they compare easily.
NUMBER_COLUMNS = (2, 3)
# The update log keeps its last 5,000 lines, so a long update can't
# fill the memory.
LOG_LINES = 5000


def make_form(ui):
    """Make a two-column form (labels left, values right).

    KDE's Breeze style keeps form values at their natural width by
    default, which cut long values off; here they grow to fill the
    space and wrap instead.

    Arguments:
    ui -- the UiContext

    Returns:
    The QFormLayout.
    """
    form = QFormLayout()
    form.setFieldGrowthPolicy(
        QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
    form.setHorizontalSpacing(ui.theme.size("gap"))
    form.setVerticalSpacing(ui.theme.size("small_gap"))
    return form


def page_layout(ui, widget):
    """Give a page its standard margins and spacing.

    Arguments:
    ui -- the UiContext
    widget -- the page

    Returns:
    The page's QVBoxLayout, to add cards to.
    """
    layout = QVBoxLayout(widget)
    margin = ui.theme.size("page_margin")
    layout.setContentsMargins(margin, ui.theme.size("small_gap"),
                              margin, margin)
    layout.setSpacing(ui.theme.size("gap"))
    return layout


def scrolling(content):
    """Make content scroll when the window is too small for it.

    Arguments:
    content -- the widget to scroll

    Returns:
    The scroll area holding it.
    """
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setWidget(content)
    return area


def add_left(layout, widgets):
    """Add widgets to a layout, kept to the left, not centred.

    A layout centres a widget narrower than its column; paragraphs are
    capped in width, so without this they float to the middle.

    Arguments:
    layout -- the layout
    widgets -- the widgets, in order
    """
    for widget in widgets:
        layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)


def thin_progress():
    """Make a thin progress bar for work of unknown length.

    The guidelines ask for visible feedback on anything that takes
    more than a few seconds; a range of 0 to 0 makes Qt show a moving
    bar instead of a percentage.

    Returns:
    The hidden QProgressBar.
    """
    bar = QProgressBar()
    bar.setObjectName("thin")
    bar.setTextVisible(False)
    bar.setRange(0, 0)
    bar.hide()
    return bar


class FormRows:
    """Keeps a form's value labels so updates don't rebuild the form."""

    def __init__(self, form):
        """Start with an empty form.

        Arguments:
        form -- the QFormLayout to fill
        """
        self._form = form
        self._values = {}       # {row label: its value QLabel}

    def show(self, rows):
        """Show rows, adding a row only the first time its label appears.

        Updating the text in place (instead of rebuilding the form
        every two seconds) avoids flicker and keeps a selection.

        Arguments:
        rows -- ((label, value), ...)
        """
        for name, value in rows:
            if name not in self._values:
                widget = value_label()
                self._form.addRow(label(name, "secondary"), widget)
                self._values[name] = widget
            self._values[name].setText(value)


# ---------------------------------------------------------- Overview ---

class OverviewPage(QWidget):
    """Six live tiles, the performance line, a one-line processor and
    memory summary, and the overclocking tip."""

    # The person asked to open the CPU & RAM page.
    systemRequested = pyqtSignal()

    def __init__(self, ui):
        """Build the page.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        w = ui.words
        # The page scrolls when the window is too short for it, so the
        # tiles keep their full height (see StatTile).
        content = QWidget()
        layout = page_layout(ui, content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(content))
        layout.addWidget(self._built_in_card(ui))
        # As many tiles to a row as the window's width allows.
        grid = ResponsiveGrid(ui, "tile_min_width", TILE_COLUMNS)
        self.tiles = []
        for _ in range(6):
            tile = StatTile(ui)
            grid.add(tile)
            self.tiles.append(tile)
        layout.addWidget(grid)
        self.performance = Card(ui)
        mark_area(self.performance, "area.performance")
        self.performance.body.addWidget(
            label(w.t("performance.title"), "sectionTitle"))
        self.performance_text = paragraph(ui)
        self.performance.body.addWidget(self.performance_text)
        layout.addWidget(self.performance)
        layout.addWidget(self._summary_card(ui))
        layout.addWidget(self._overclocking_card(ui))
        layout.addStretch()

    def _built_in_card(self, ui):
        """Make the card that explains switched-off built-in graphics.

        Hidden unless the processor's built-in graphics are missing.

        Arguments:
        ui -- the UiContext

        Returns:
        The Card.
        """
        w = ui.words
        self.built_in = Card(ui)
        self.built_in.body.addWidget(
            label(w.t("built_in_off.title"), "sectionTitle"))
        self.built_in_text = paragraph(ui)
        self.built_in.body.addWidget(self.built_in_text)
        self.built_in.hide()
        return self.built_in

    def _summary_card(self, ui):
        """Make the processor and memory summary line.

        Arguments:
        ui -- the UiContext

        Returns:
        The Card, with a button to the CPU & RAM page.
        """
        w = ui.words
        card = Card(ui)
        mark_area(card, "area.cpu")
        card.body.addWidget(label(w.t("summary.title"), "sectionTitle"))
        row = ResponsiveRow(ui, ResponsiveRow.SPACE_BEFORE_LAST)
        self.summary = paragraph(ui)
        row.add(self.summary)
        button = QPushButton(w.t("summary.open"))
        button.clicked.connect(self.systemRequested)
        row.add(button)
        card.body.addWidget(row)
        return card

    @staticmethod
    def _overclocking_card(ui):
        """Make the card that sends overclockers to LACT.

        Overclocking is left out on purpose: LACT does it well for all
        three makes, so the app points there instead.

        Arguments:
        ui -- the UiContext

        Returns:
        The Card.
        """
        w = ui.words
        card = Card(ui)
        card.body.addWidget(label(w.t("lact.title"), "sectionTitle"))
        text = paragraph(ui, "secondary")
        text.setText(w.t("lact.text"))
        card.body.addWidget(text)
        row = QHBoxLayout()
        row.addStretch()
        button = QPushButton(w.t("lact.button"))
        button.setToolTip(LACT_URL)
        button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(LACT_URL)))
        row.addWidget(button)
        card.body.addLayout(row)
        return card

    def show_state(self, state):
        """Show the tiles and performance line of a DashboardState.

        Arguments:
        state -- the DashboardState
        """
        for widget, tile in zip(self.tiles, state.tiles):
            widget.show_tile(tile)
        self.performance_text.setText(state.performance)
        self.performance.setVisible(bool(state.performance))
        self.built_in_text.setText(state.built_in_off)
        self.built_in.setVisible(bool(state.built_in_off))

    def show_system(self, state):
        """Show the processor and memory summary of a SystemState.

        Arguments:
        state -- the SystemState
        """
        self.summary.setText(state.summary)


# ----------------------------------------------------------- Details ---

class DetailsPage(QWidget):
    """Every figure the driver reports, grouped, with a copy button."""

    def __init__(self, ui, vm):
        """Build the page.

        Arguments:
        ui -- the UiContext
        vm -- the DashboardViewModel (for the full report)
        """
        super().__init__()
        mark_area(self, "area.details")
        self._ui = ui
        self._vm = vm
        layout = page_layout(ui, self)
        top = ResponsiveRow(ui, ResponsiveRow.SPACE_BEFORE_LAST)
        intro = paragraph(ui, "secondary")
        intro.setText(ui.words.t("details.intro"))
        top.add(intro)
        self.copy_button = QPushButton(ui.words.t("details.copy"))
        self.copy_button.setToolTip(ui.words.t("details.copy_tip"))
        self.copy_button.clicked.connect(self._copy)
        top.add(self.copy_button)
        layout.addWidget(top)
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        # As many cards to a row as the window's width allows.
        self.grid = ResponsiveGrid(ui, "detail_min_width", DETAIL_COLUMNS)
        column.addWidget(self.grid)
        column.addStretch(1)
        layout.addWidget(scrolling(content), 1)
        self._cards = []     # FormRows of each Details card
        # The groups and row labels shown; the cards are only rebuilt
        # when this changes (e.g. another card is selected).
        self._shape = None

    def show_state(self, state):
        """Show the Details groups of a DashboardState.

        Arguments:
        state -- the DashboardState
        """
        shape = tuple((g.title, tuple(r[0] for r in g.rows))
                      for g in state.details)
        if shape != self._shape:
            self._rebuild(state.details)
            self._shape = shape
        for rows, group in zip(self._cards, state.details):
            rows.show(group.rows)

    def _rebuild(self, groups):
        """Replace the cards with one per Details group.

        Arguments:
        groups -- the DetailGroups
        """
        self.grid.clear()
        self._cards = []
        for index, group in enumerate(groups):
            card = Card(self._ui)
            card.body.addWidget(label(group.title, "sectionTitle"))
            form = make_form(self._ui)
            card.body.addLayout(form)
            card.body.addStretch()
            self.grid.add(card)
            self._cards.append(FormRows(form))

    def _copy(self):
        """Copy the full report to the clipboard and say so."""
        QApplication.clipboard().setText(self._vm.report_text())
        self.copy_button.setText(self._ui.words.t("details.copied"))
        QTimer.singleShot(COPIED_MS, lambda: self.copy_button.setText(
            self._ui.words.t("details.copy")))


# ---------------------------------------------------------- Programs ---

class ProgramsPage(QWidget):
    """The programs using the GPU and how much memory each takes."""

    def __init__(self, ui):
        """Build the page.

        Arguments:
        ui -- the UiContext
        """
        super().__init__()
        mark_area(self, "area.programs")
        w = ui.words
        layout = page_layout(ui, self)
        self.note = paragraph(ui, "secondary")
        layout.addWidget(self.note)
        card = Card(ui)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([
            w.t("programs.column.name"), w.t("programs.column.kind"),
            w.t("programs.column.memory"), w.t("programs.column.pid")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents)
        card.body.addWidget(self.table)
        layout.addWidget(card, 1)

    def show_state(self, state):
        """Fill the programs table from a DashboardState.

        Arguments:
        state -- the DashboardState
        """
        self.note.setText(state.processes_note)
        self.table.setRowCount(len(state.processes))
        for row, process in enumerate(state.processes):
            cells = (process.name, process.kind, process.memory,
                     process.pid)
            for column, text in enumerate(cells):
                self.table.setItem(row, column,
                                   _cell(text, process.path, column))


def _cell(text, tooltip, column):
    """Make a programs-table cell.

    Arguments:
    text -- what the cell shows
    tooltip -- shown on hover (the program's full path)
    column -- the column number; number columns are right-aligned

    Returns:
    The QTableWidgetItem.
    """
    item = QTableWidgetItem(text)
    item.setToolTip(tooltip)
    if column in NUMBER_COLUMNS:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight
                              | Qt.AlignmentFlag.AlignVCenter)
    return item


# ------------------------------------------------------------ Driver ---

class DriverSection(QWidget):
    """One driver (NVIDIA or Mesa): status, details and update log."""

    def __init__(self, ui, vm):
        """Build the section.

        Arguments:
        ui -- the UiContext
        vm -- the DriverViewModel it shows
        """
        super().__init__()
        mark_area(self, "area.driver." + vm.kind)
        self._ui = ui
        self._vm = vm
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ui.theme.size("gap"))
        self.title = label("", "pageTitle")
        layout.addWidget(self.title)
        layout.addWidget(self._status_card())
        details = Card(ui)
        details.body.addWidget(label(ui.words.t("driver.details"),
                                     "sectionTitle"))
        form = make_form(ui)
        details.body.addLayout(form)
        self._rows = FormRows(form)
        layout.addWidget(details)
        layout.addWidget(self._log_card())
        vm.stateChanged.connect(self.show_state)
        vm.relevantChanged.connect(self.setVisible)
        vm.logCleared.connect(self.log.clear)
        vm.logAppended.connect(
            lambda text: self.log.appendPlainText(text.rstrip("\n")))
        self.setVisible(vm.relevant)

    def _status_card(self):
        """Build the status card: icon, heading, message and buttons.

        Returns:
        The Card.
        """
        ui = self._ui
        card = Card(ui)
        row = QHBoxLayout()
        row.setSpacing(ui.theme.size("gap"))
        self.icon = StatusIcon(ui)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop
                      | Qt.AlignmentFlag.AlignLeft)
        text = QVBoxLayout()
        self.heading = label("", "sectionTitle")
        self.message = paragraph(ui)
        self.message.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        add_left(text, (self.heading, self.message))
        row.addLayout(text, 1)
        card.body.addLayout(row)
        self.progress = thin_progress()
        card.body.addWidget(self.progress)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.check_button = QPushButton(ui.words.t("driver.check_again"))
        self.update_button = QPushButton()
        self.update_button.setObjectName("primary")
        buttons.addWidget(self.check_button)
        buttons.addWidget(self.update_button)
        card.body.addLayout(buttons)
        self.check_button.clicked.connect(self._vm.check_for_updates)
        self.update_button.clicked.connect(self._update_clicked)
        return card

    def _log_card(self):
        """Build the card holding the update log, folded by default.

        Returns:
        The Card.
        """
        w = self._ui.words
        card = Card(self._ui)
        row = QHBoxLayout()
        row.addWidget(label(w.t("driver.log_title"), "sectionTitle"))
        row.addStretch()
        self.log_toggle = QPushButton(w.t("driver.log_show"))
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(self._toggle_log)
        row.addWidget(self.log_toggle)
        card.body.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(LOG_LINES)
        self.log.setPlaceholderText(w.t("driver.log_empty"))
        self.log.hide()
        card.body.addWidget(self.log)
        return card

    def _toggle_log(self, shown):
        """Show or hide the update log.

        Arguments:
        shown -- True to show it
        """
        self.log.setVisible(shown)
        key = "driver.log_hide" if shown else "driver.log_show"
        self.log_toggle.setText(self._ui.words.t(key))

    def _update_clicked(self):
        """Ask first, then start the update; the log opens to follow it."""
        question = self._vm.update_confirmation()
        if question and self._ui.dialogs.confirm("driver.confirm_title",
                                                 question):
            self.log_toggle.setChecked(True)
            self._vm.start_update()

    def show_state(self, state):
        """Show a DriverState.

        Arguments:
        state -- the DriverState
        """
        self.title.setText(state.title)
        self.icon.show_level(state.level)
        self.heading.setText(state.heading)
        self.message.setText(state.message)
        self.message.setVisible(bool(state.message))
        self.progress.setVisible(state.busy)
        self.check_button.setEnabled(not state.busy)
        self.update_button.setText(state.update_label)
        self.update_button.setEnabled(state.can_update and not state.busy)
        self.update_button.setVisible(state.can_update)
        if state.level == "critical" and self.log.toPlainText():
            self.log_toggle.setChecked(True)
        self._rows.show(state.rows)


class DriverPage(QWidget):
    """One section per driver this computer's cards use."""

    def __init__(self, ui, vms):
        """Build a section for each driver.

        Arguments:
        ui -- the UiContext
        vms -- the DriverViewModels (NVIDIA and Mesa); each section
               hides itself when no card uses its driver
        """
        super().__init__()
        content = QWidget()
        layout = page_layout(ui, content)
        for vm in vms:
            layout.addWidget(DriverSection(ui, vm))
        layout.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(content))


# -------------------------------------------------- Settings & about ---

class SettingsPage(QWidget):
    """Settings, app updates and the About card."""

    # Asked of the main window, which owns the report window and the
    # release-notes box.
    reportRequested = pyqtSignal()
    suggestionRequested = pyqtSignal()
    whatsNewRequested = pyqtSignal()

    def __init__(self, ui, vms):
        """Build the page.

        Arguments:
        ui -- the UiContext
        vms -- the ViewModels (dashboard, panel and app updates are
               used here)
        """
        super().__init__()
        self._ui = ui
        self._updates = vms.updates
        self._report = vms.report
        self._language = vms.language
        updates = vms.updates
        content = QWidget()
        layout = page_layout(ui, content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(content))
        settings = self._settings_card(vms)
        mark_area(settings, "area.settings")
        layout.addWidget(settings)
        self.panel_card = PanelCard(ui, vms.panel)
        mark_area(self.panel_card, "area.panel")
        vms.panel.cardsChanged.connect(self.panel_card.show_cards)
        layout.addWidget(self.panel_card)
        layout.addWidget(PowerCard(ui, vms.power))
        updates_card = self._updates_card()
        mark_area(updates_card, "area.app_update")
        layout.addWidget(updates_card)
        about = self._about_card()
        mark_area(about, "area.settings")
        layout.addWidget(about)
        layout.addStretch()
        updates.stateChanged.connect(self.show_state)

    def _settings_card(self, vms):
        """Build the Settings card.

        Arguments:
        vms -- the ViewModels (the dashboard's live figures and
               refresh rate; the refresh rate goes to the CPU & RAM
               page too)

        Returns:
        The Card.
        """
        ui = self._ui
        w = ui.words
        dashboard = vms.dashboard
        card = Card(ui)
        card.body.addWidget(label(w.t("settings.title"), "sectionTitle"))
        live = QCheckBox(w.t("settings.live"))
        live.setChecked(dashboard.live)
        live.toggled.connect(dashboard.set_live)
        card.body.addWidget(live)
        note = paragraph(ui, "secondary")
        note.setText(w.t("settings.live_note"))
        card.body.addWidget(note)
        row = QHBoxLayout()
        row.addWidget(label(w.t("settings.refresh")))
        refresh = QSpinBox()
        refresh.setRange(MIN_REFRESH, MAX_REFRESH)
        refresh.setSuffix(w.t("settings.refresh_suffix"))
        refresh.setValue(dashboard.refresh_seconds)
        refresh.valueChanged.connect(dashboard.set_refresh_seconds)
        refresh.valueChanged.connect(vms.system.set_refresh_seconds)
        row.addWidget(refresh)
        row.addStretch()
        card.body.addLayout(row)
        auto = QCheckBox(w.t("settings.auto_update"))
        auto.setChecked(self._updates.auto_check)
        auto.toggled.connect(self._updates.set_auto_check)
        card.body.addWidget(auto)
        privacy = paragraph(ui, "secondary")
        privacy.setText(w.t("settings.privacy"))
        card.body.addWidget(privacy)
        card.body.addLayout(self._language_row())
        return card

    def _language_row(self):
        """Build the Language choice and its note.

        Returns:
        Its layout.
        """
        ui = self._ui
        w = ui.words
        vm = self._language
        column = QVBoxLayout()
        row = QHBoxLayout()
        row.addWidget(label(w.t("settings.language")))
        choice = QComboBox()
        for key, name in vm.choices():
            choice.addItem(name, key)
        choice.setCurrentIndex(max(0, choice.findData(vm.current())))
        note = paragraph(ui, "secondary")
        note.setText(w.t("settings.language_note"))
        note.hide()

        def chosen(index):
            """Save the chosen language and say when it takes effect.

            Arguments:
            index -- the chosen entry
            """
            vm.set_choice(choice.itemData(index))
            note.show()

        choice.currentIndexChanged.connect(chosen)
        row.addWidget(choice)
        row.addStretch()
        column.addLayout(row)
        column.addWidget(note)
        return column

    def _updates_card(self):
        """Build the App updates card, which names where updates come from.

        Returns:
        The Card.
        """
        ui = self._ui
        w = ui.words
        card = Card(ui)
        row = QHBoxLayout()
        row.setSpacing(ui.theme.size("gap"))
        self.icon = StatusIcon(ui)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop
                      | Qt.AlignmentFlag.AlignLeft)
        text = QVBoxLayout()
        title = label(w.t("app_update.title"), "sectionTitle")
        self.message = paragraph(ui)
        self.notes = paragraph(ui, "secondary")
        self.source = link_label(ui)
        url = self._updates.releases_url
        self.source.setText(w.t("app_update.source", url=url) if url
                            else w.t("app_update.off"))
        add_left(text, (title, self.message, self.notes, self.source))
        row.addLayout(text, 1)
        card.body.addLayout(row)
        self.progress = thin_progress()
        card.body.addWidget(self.progress)
        card.body.addWidget(self._update_buttons())
        return card

    def _update_buttons(self):
        """Build the App updates buttons (project page, check, install).

        Returns:
        Their row (stacked on a narrow window).
        """
        w = self._ui.words
        buttons = ResponsiveRow(self._ui, ResponsiveRow.SPACE_FIRST)
        page = QPushButton(w.t("app_update.project_page"))
        page.setVisible(bool(self._updates.project_url))
        page.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(self._updates.project_url)))
        self.check_button = QPushButton(w.t("app_update.check_now"))
        self.check_button.clicked.connect(self._updates.check)
        self.install_button = QPushButton(w.t("app_update.install"))
        self.install_button.setObjectName("primary")
        self.install_button.clicked.connect(self._install)
        self.install_button.hide()
        for button in (page, self.check_button, self.install_button):
            buttons.add(button)
        return buttons

    def _about_card(self):
        """Build the About card: version, licence, source and a
        not-affiliated note.

        Returns:
        The Card.
        """
        ui = self._ui
        w = ui.words
        card = Card(ui)
        card.body.addWidget(label(w.t("about.title"), "sectionTitle"))
        text = link_label(ui)
        url = self._updates.project_url
        lines = [w.t("about.version", version=self._updates.version),
                 w.t("about.formerly"), w.t("about.licence")]
        if url:
            lines.append(w.t("about.source", url=url))
        lines.append(w.t("about.trademarks"))
        text.setText("<br>".join(lines))
        card.body.addWidget(text)
        card.body.addWidget(self._help_buttons())
        return card

    def _help_buttons(self):
        """Build the About card's buttons: report a problem, suggest a
        feature, release notes, and the log folder.

        Returns:
        Their row (stacked on a narrow window).
        """
        w = self._ui.words
        row = ResponsiveRow(self._ui, ResponsiveRow.SPACE_FIRST)
        logs = QPushButton(w.t("about.open_logs"))
        logs.setToolTip(w.t("about.open_logs_tip"))
        logs.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self._report.log_folder()))))
        notes = QPushButton(w.t("about.whats_new"))
        notes.clicked.connect(self.whatsNewRequested)
        report = QPushButton(w.t("report.button"))
        report.clicked.connect(self.reportRequested)
        suggest = QPushButton(w.t("suggest.button"))
        suggest.clicked.connect(self.suggestionRequested)
        for button in (logs, notes, report, suggest):
            row.add(button)
        return row

    def _install(self):
        """Ask first (naming the exact download), then install."""
        question = self._updates.install_confirmation()
        if question and self._ui.dialogs.confirm("app_update.confirm_title",
                                                 question):
            self._updates.install()

    def show_state(self, state):
        """Show an AppUpdateState.

        Arguments:
        state -- the AppUpdateState
        """
        self.icon.show_level(state.level)
        self.message.setText(state.message)
        self.notes.setText(self._ui.words.t("app_update.notes",
                                            notes=state.notes)
                           if state.notes else "")
        self.notes.setVisible(bool(state.notes))
        self.progress.setVisible(state.level == "busy")
        self.check_button.setEnabled(state.level != "busy")
        self.install_button.setVisible(state.can_install)
