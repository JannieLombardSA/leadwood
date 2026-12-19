"""VIEW: the main window: sidebar, header and banners around the pages.

Keyboard: Ctrl+1 to Ctrl+6 open the pages, F5 refreshes, Ctrl+Q quits.
"""

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
    QPushButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .pages import (
    DetailsPage, DriverPage, OverviewPage, ProgramsPage, SettingsPage,
)
from .power_dialog import ask_power_permission
from .system_page import SystemPage
from ..services.error_log import ERRORS
from .area_picker import AreaPicker
from .report_dialog import ReportDialog
from .responsive import ResponsiveRow
from .suggestion_dialog import SuggestionDialog
from .tray import TrayIcon
from .widgets import Banner, Card, CardSelector, label, mark_area, paragraph

ICON_FILE = (Path(__file__).resolve().parent.parent / "resources"
             / "leadwood.svg")
# The sidebar: (words key, desktop icons to try in order, shortcut).
# Icon names differ between icon themes, so each page lists a KDE name
# and a more general one.
NAV = (
    ("nav.overview", ("view-statistics", "utilities-system-monitor"),
     "Ctrl+1"),
    ("nav.details", ("documentinfo", "dialog-information"), "Ctrl+2"),
    ("nav.programs", ("view-process-system", "system-run"), "Ctrl+3"),
    ("nav.system", ("cpu", "utilities-system-monitor"), "Ctrl+4"),
    ("nav.driver", ("system-software-update", "update-none"), "Ctrl+5"),
    ("nav.settings", ("configure", "preferences-system"), "Ctrl+6"),
)
# Page positions, for the banners and buttons that jump to a page.
SYSTEM_PAGE = 3
DRIVER_PAGE = 4
SETTINGS_PAGE = 5
# Icons for the sidebar's "Report a problem" button, tried in order.
REPORT_ICONS = ("tools-report-bug", "dialog-warning")
# Icons for the sidebar's "Suggest a feature" button, tried in order.
SUGGEST_ICONS = ("help-hint", "dialog-information")
# Opens "Report a problem" from anywhere in the window.
REPORT_SHORTCUT = "Ctrl+Shift+R"
CARD_PAGES = 3          # Overview, Details and Programs need a card


def theme_icon(names):
    """Find a page icon in the desktop's icon theme.

    Arguments:
    names -- icon names to try, in order

    Returns:
    The first icon found, or an empty one (the page then shows text
    only).
    """
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    return QIcon()


class MainWindow(QMainWindow):
    """The app's window. Shows ViewModel state; holds no logic."""

    def __init__(self, ui, vms):
        """Build the window.

        Arguments:
        ui -- the UiContext (words, theme, dialogs)
        vms -- the ViewModels to show
        """
        super().__init__()
        self._ui = ui
        self._vms = vms
        self._has_cards = False   # a graphics card was found
        self._card_state = None   # the latest DashboardState
        self._card_read = False   # the cards have been read once
        self._system_state = None  # the latest SystemState
        self._banners = {}        # {driver ViewModel: its banner text}
        # Question boxes open centred on this window.
        ui.dialogs.parent = self
        # Made before the sidebar, whose button opens the report.
        self.picker = AreaPicker(ui, self)
        self.report = ReportDialog(ui, vms.report, self.picker)
        self.suggestion = SuggestionDialog(ui, vms.suggestion)
        theme = ui.theme
        self.setWindowTitle(ui.words.t("app.name"))
        if ICON_FILE.exists():
            self.setWindowIcon(QIcon(str(ICON_FILE)))
        self.resize(theme.size("window_width"), theme.size("window_height"))
        self.setMinimumSize(theme.size("min_width"), theme.size("min_height"))
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._sidebar())
        root.addWidget(self._main_area(), 1)
        self.setCentralWidget(central)
        self.tray = TrayIcon(ui, self, ICON_FILE)
        self._bind()
        self.nav.setCurrentRow(0)

    # ---- layout -------------------------------------------------------

    def _sidebar(self):
        """Build the sidebar: app name, page list and version.

        Returns:
        The sidebar widget.
        """
        ui = self._ui
        w = ui.words
        side = QWidget()
        side.setFixedWidth(ui.theme.size("sidebar_width"))
        layout = QVBoxLayout(side)
        gap = ui.theme.size("small_gap")
        layout.setContentsMargins(gap, ui.theme.size("gap"), gap, gap)
        layout.addWidget(label(w.t("app.name"), "sectionTitle"))
        tagline = label(w.t("app.tagline"), "secondary")
        tagline.setWordWrap(True)
        layout.addWidget(tagline)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        # A page name too long for the sidebar (they are longer in some
        # languages) wraps onto a second line instead of adding a
        # sideways scroll bar.
        self.nav.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setWordWrap(True)
        icon = ui.theme.size("nav_icon")
        self.nav.setIconSize(QSize(icon, icon))
        for key, icons, keys in NAV:
            item = QListWidgetItem(theme_icon(icons), w.t(key))
            item.setToolTip(w.t("nav.tooltip", name=w.t(key), keys=keys))
            self.nav.addItem(item)
        mark_area(self.nav, "area.menu")
        layout.addWidget(self.nav, 1)
        self.report_button = QPushButton(theme_icon(REPORT_ICONS),
                                         w.t("report.button"))
        self.report_button.setToolTip(w.t("report.button_tip",
                                          keys=REPORT_SHORTCUT))
        self.report_button.clicked.connect(self.report.open_report)
        layout.addWidget(self.report_button)
        self.suggest_button = QPushButton(theme_icon(SUGGEST_ICONS),
                                          w.t("suggest.button"))
        self.suggest_button.setToolTip(w.t("suggest.button_tip"))
        self.suggest_button.clicked.connect(
            self.suggestion.open_suggestion)
        layout.addWidget(self.suggest_button)
        layout.addWidget(label(w.t("app.version",
                                   version=self._vms.updates.version),
                               "secondary"))
        return side

    def _main_area(self):
        """Build the right-hand side: header, banners and pages.

        Returns:
        The widget holding them.
        """
        ui = self._ui
        main = QWidget()
        layout = QVBoxLayout(main)
        layout.setContentsMargins(0, ui.theme.size("gap"), 0, 0)
        layout.setSpacing(ui.theme.size("small_gap"))
        layout.addLayout(self._header())
        layout.addLayout(self._banner_area())
        self.stack = QStackedWidget()
        self.overview = OverviewPage(ui)
        self.details = DetailsPage(ui, self._vms.dashboard)
        self.programs = ProgramsPage(ui)
        self.system = SystemPage(ui)
        self.settings = SettingsPage(ui, self._vms)
        pages = (self.overview, self.details, self.programs, self.system,
                 DriverPage(ui, self._vms.drivers),
                 self.settings)
        for page in pages:
            self.stack.addWidget(page)
        self.empty = self._empty_page()
        self.stack.addWidget(self.empty)
        layout.addWidget(self.stack, 1)
        return main

    def _header(self):
        """Build the header: title, subtitle, badges and card selector.

        Returns:
        Its layout.
        """
        ui = self._ui
        margin = ui.theme.size("page_margin")
        header = QVBoxLayout()
        header.setContentsMargins(margin, 0, margin, 0)
        # Card buttons beside the title on a wide window, under it on a
        # narrow one.
        top = ResponsiveRow(ui, ResponsiveRow.SPACE_BEFORE_LAST)
        self.title = label(ui.words.t("header.looking"), "pageTitle")
        mark_area(self.title, "area.header")
        top.add(self.title)
        self.selector = CardSelector()
        mark_area(self.selector, "area.header")
        top.add(self.selector)
        header.addWidget(top)
        self.subtitle = label("", "secondary")
        mark_area(self.subtitle, "area.header")
        header.addWidget(self.subtitle)
        self.badges = QHBoxLayout()
        self.badges.setSpacing(ui.theme.size("small_gap"))
        row = QHBoxLayout()
        row.addLayout(self.badges)
        row.addStretch()
        header.addLayout(row)
        return header

    def _banner_area(self):
        """Build the banners for driver updates, app updates and errors.

        Returns:
        Their layout (each banner hides itself until needed).
        """
        ui = self._ui
        margin = ui.theme.size("page_margin")
        area = QVBoxLayout()
        area.setContentsMargins(margin, 0, margin, 0)
        self.driver_banner = Banner(ui, "banner.open_driver")
        self.app_banner = Banner(ui, "banner.whats_new")
        self.error_banner = Banner(ui, "banner.retry")
        # Shown when the app catches a fault in its own code.
        self.problem_banner = Banner(ui, "banner.report_it",
                                     "glyph.warning")
        # Shown once after an update, with the release notes.
        self.whats_new_banner = Banner(ui, "banner.whats_new_notes")
        for banner in (self.driver_banner, self.app_banner,
                       self.error_banner, self.problem_banner,
                       self.whats_new_banner):
            area.addWidget(banner)
        return area

    def _empty_page(self):
        """Build the page shown when no graphics card is found.

        Returns:
        The page.
        """
        ui = self._ui
        page = QWidget()
        layout = QVBoxLayout(page)
        margin = ui.theme.size("page_margin")
        layout.setContentsMargins(margin, 0, margin, margin)
        card = Card(ui)
        mark_area(card, "area.header")
        card.body.addWidget(label(ui.words.t("empty.title"),
                                  "sectionTitle"))
        text = paragraph(ui, "secondary")
        text.setText(ui.words.t("empty.text"))
        card.body.addWidget(text)
        layout.addWidget(card)
        layout.addStretch()
        return page

    # ---- binding ------------------------------------------------------

    def _bind(self):
        """Connect the ViewModels' signals and the window's controls."""
        vms = self._vms
        self.nav.currentRowChanged.connect(self._go)
        self.selector.chosen.connect(vms.dashboard.select)
        vms.dashboard.stateChanged.connect(self._show_dashboard)
        vms.dashboard.errorChanged.connect(self.error_banner.show_text)
        self.error_banner.clicked.connect(vms.dashboard.refresh_all)
        for driver in vms.drivers:
            vms.dashboard.vendorsChanged.connect(driver.set_vendors)
            driver.bannerChanged.connect(
                lambda text, d=driver: self._driver_banner(d, text))
            driver.restartSuggested.connect(
                lambda d=driver: self._ask_restart(d))
        self.driver_banner.clicked.connect(
            lambda: self.nav.setCurrentRow(DRIVER_PAGE))
        vms.updates.bannerChanged.connect(self.app_banner.show_text)
        self.app_banner.clicked.connect(
            lambda: self.nav.setCurrentRow(SETTINGS_PAGE))
        vms.updates.restartReady.connect(self._ask_restart_app)
        vms.panel.reloadSuggested.connect(self._ask_reload_panel)
        for row, (_, _, keys) in enumerate(NAV):
            QShortcut(QKeySequence(keys), self,
                      lambda r=row: self.nav.setCurrentRow(r))
        QShortcut(QKeySequence("F5"), self, vms.dashboard.refresh_all)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.quit)
        vms.dashboard.cardsRead.connect(vms.panel.take_cards)
        vms.dashboard.cardsRead.connect(vms.report.take_cards)
        QShortcut(QKeySequence(REPORT_SHORTCUT), self,
                  self.report.open_report)
        ERRORS.errorRecorded.connect(self._show_problem)
        self.problem_banner.clicked.connect(
            lambda: self.report.open_report(True))
        self.whats_new_banner.clicked.connect(self.show_whats_new)
        self.settings.reportRequested.connect(self.report.open_report)
        self.settings.suggestionRequested.connect(
            self.suggestion.open_suggestion)
        self.settings.whatsNewRequested.connect(self.show_whats_new)
        vms.system.stateChanged.connect(self._show_system)
        vms.system.snapshotTaken.connect(vms.panel.take_system)
        self.system.powerRequested.connect(self._ask_power)
        self.overview.systemRequested.connect(
            lambda: self.nav.setCurrentRow(SYSTEM_PAGE))
        vms.panel.trayChanged.connect(self._show_tray)
        vms.panel.readingChanged.connect(self.tray.show_reading)

    def offer_whats_new(self):
        """Show the "updated" banner once after an update."""
        updates = self._vms.updates
        if updates.whats_new_pending():
            self.whats_new_banner.show_text(self._ui.words.t(
                "whats_new.banner", version=updates.version))

    def show_whats_new(self):
        """Show this version's release notes, and don't offer them again."""
        updates = self._vms.updates
        w = self._ui.words
        self.whats_new_banner.show_text("")
        updates.mark_whats_new_seen()
        lines = updates.whats_new_text() or w.t("whats_new.none")
        self._ui.dialogs.inform(
            w.t("whats_new.title", version=updates.version), lines)

    def _show_problem(self, record):
        """Tell the person a fault was caught, and offer to report it.

        Arguments:
        record -- the ErrorRecord (its area is named in the banner)
        """
        self.problem_banner.show_text(self._ui.words.t(
            "problem.banner",
            area=self._vms.report.area_name_for(record)))

    def _go(self, row):
        """Open a page.

        Arguments:
        row -- the page's position in the sidebar; pages that need a
               card show the "no card found" page instead when there
               is none
        """
        if self._has_cards or row >= CARD_PAGES:
            self.stack.setCurrentIndex(row)
        else:
            self.stack.setCurrentWidget(self.empty)
        self._show_header()

    def _show_header(self):
        """Fill the header for the page that is open.

        The CPU & RAM page names the processor; every other page names
        the chosen graphics card and offers the card selector.
        """
        on_system = self.nav.currentRow() == SYSTEM_PAGE
        state = self._card_state
        # The selector is for graphics cards: only with two or more,
        # and never on the CPU & RAM page.
        self.selector.setVisible(not on_system and state is not None
                                 and len(state.choices) > 1)
        if on_system and self._system_state is not None:
            self.title.setText(self._system_state.title)
            self.subtitle.setText(self._system_state.subtitle)
            self._set_badges(())
            return
        if state is None:
            self.title.setText(self._ui.words.t(
                "empty.title" if self._card_read else "header.looking"))
            self.subtitle.setText("")
            self._set_badges(())
            return
        self.title.setText(state.header.title)
        self.subtitle.setText(state.header.subtitle)
        self._set_badges(state.header.badges)

    def _show_system(self, state):
        """Show a new SystemState on the CPU & RAM page and Overview.

        Arguments:
        state -- the SystemState
        """
        self._system_state = state
        self.system.show_state(state)
        self.overview.show_system(state)
        if self.nav.currentRow() == SYSTEM_PAGE:
            self._show_header()

    def _ask_power(self):
        """Explain the power password, then start the power figure."""
        choice = ask_power_permission(self._ui, self._vms.power.never_ask)
        if choice is not None:
            self._vms.system.show_power(choice)

    def _show_dashboard(self, state):
        """Show a new DashboardState on the header and card pages.

        Arguments:
        state -- the DashboardState, or None when no card was found
        """
        self._has_cards = state is not None
        self._card_read = True
        self._card_state = state
        if state is None:
            self._go(self.nav.currentRow())
            return
        self.selector.show_choices(state.choices, state.selected)
        self._show_header()
        if self.stack.currentWidget() is self.empty:
            self._go(self.nav.currentRow())
        self.overview.show_state(state)
        self.details.show_state(state)
        self.programs.show_state(state)

    def _set_badges(self, badges):
        """Replace the header badges.

        Arguments:
        badges -- the labels to show
        """
        while self.badges.count():
            item = self.badges.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for text in badges:
            badge = label(text, "pill")
            mark_area(badge, "area.header")
            self.badges.addWidget(badge)

    def _driver_banner(self, driver, text):
        """Show one banner for every driver that has an update.

        NVIDIA and Mesa each report on their own but share one banner.
        It shows the first driver's message that has one, and hides
        only when neither has an update.

        Arguments:
        driver -- the DriverViewModel that reported
        text -- its banner text, or '' for none
        """
        self._banners[driver] = text
        self.driver_banner.show_text(next(
            (t for t in self._banners.values() if t), ""))

    # ---- dialogs ------------------------------------------------------

    def _ask_reload_panel(self):
        """Offer to reload the panel so it shows the updated widget."""
        if self._ui.dialogs.confirm("panel_reload.title",
                                    self._ui.words.t("panel_reload.text")):
            self._vms.panel.reload_panel()

    def _ask_restart(self, driver):
        """Offer to restart the computer after a driver update.

        Arguments:
        driver -- the DriverViewModel whose update succeeded
        """
        if self._ui.dialogs.confirm("restart.title",
                                    self._ui.words.t("restart.text")):
            driver.restart_computer()

    def _ask_restart_app(self):
        """Offer to restart the app after an app update."""
        if self._ui.dialogs.confirm("restart_app.title",
                                    self._ui.words.t("restart_app.text")):
            self._vms.updates.restart_app()

    def showEvent(self, event):
        """Lay the sidebar out again once the style sheet is in force.

        Qt can place the list items before their padding is known,
        which made the page names overlap.

        Arguments:
        event -- Qt's show event, passed on
        """
        super().showEvent(event)
        self.nav.doItemsLayout()

    def _show_tray(self, on):
        """Show or hide the tray icon.

        Arguments:
        on -- True to show it; if the desktop has no tray, the panel
              card says so instead
        """
        if on and not TrayIcon.available():
            self._vms.panel.statusChanged.emit(
                self._ui.words.t("panel_settings.no_tray"))
            return
        self.tray.setVisible(on)

    def quit(self):
        """Quit the app, unless a driver update is running."""
        if self._busy():
            return
        QApplication.quit()

    def _busy(self):
        """Check for a running driver update, and warn if there is one.

        Closing in the middle of an update could leave the system
        half-updated, so the app refuses to quit then.

        Returns:
        True if an update is running.
        """
        if any(d.is_updating for d in self._vms.drivers):
            self._ui.dialogs.warn("wait.title", "wait.text")
            return True
        return False

    def closeEvent(self, event):
        """Handle the window's close button.

        With the tray icon showing, the window only hides and the app
        keeps running in the tray; otherwise the app quits.

        Arguments:
        event -- Qt's close event, accepted or ignored
        """
        if self.tray.isVisible():
            event.ignore()
            self.hide()
            return
        if self._busy():
            event.ignore()
            return
        event.accept()
        QApplication.quit()
