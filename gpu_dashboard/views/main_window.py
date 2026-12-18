"""VIEW: the main window: sidebar, header and banners around the pages.

Keyboard: Ctrl+1 to Ctrl+5 open the pages, F5 refreshes, Ctrl+Q quits.
"""

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .pages import (
    DetailsPage, DriverPage, OverviewPage, ProgramsPage, SettingsPage,
)
from .tray import TrayIcon
from .widgets import Banner, Card, CardSelector, label, paragraph

ICON_FILE = (Path(__file__).resolve().parent.parent / "resources"
             / "gpu-dashboard.svg")
# (words key, theme icons to try, shortcut)
NAV = (
    ("nav.overview", ("view-statistics", "utilities-system-monitor"),
     "Ctrl+1"),
    ("nav.details", ("documentinfo", "dialog-information"), "Ctrl+2"),
    ("nav.programs", ("view-process-system", "system-run"), "Ctrl+3"),
    ("nav.driver", ("system-software-update", "update-none"), "Ctrl+4"),
    ("nav.settings", ("configure", "preferences-system"), "Ctrl+5"),
)
DRIVER_PAGE = 3
SETTINGS_PAGE = 4
CARD_PAGES = 3          # Overview, Details and Programs need a card


def theme_icon(names):
    """Return the first desktop-theme icon found among `names`."""
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    return QIcon()


class MainWindow(QMainWindow):
    """The app's window. Shows ViewModel state; holds no logic."""

    def __init__(self, ui, vms):
        """Build the window for the ViewModels in `vms`."""
        super().__init__()
        self._ui = ui
        self._vms = vms
        self._has_cards = False
        self._banners = {}
        ui.dialogs.parent = self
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
        """Return the sidebar with the page list and version."""
        ui = self._ui
        w = ui.words
        side = QWidget()
        side.setFixedWidth(ui.theme.size("sidebar_width"))
        layout = QVBoxLayout(side)
        gap = ui.theme.size("small_gap")
        layout.setContentsMargins(gap, ui.theme.size("gap"), gap, gap)
        layout.addWidget(label(w.t("app.name"), "sectionTitle"))
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        icon = ui.theme.size("nav_icon")
        self.nav.setIconSize(QSize(icon, icon))
        for key, icons, keys in NAV:
            item = QListWidgetItem(theme_icon(icons), w.t(key))
            item.setToolTip(w.t("nav.tooltip", name=w.t(key), keys=keys))
            self.nav.addItem(item)
        layout.addWidget(self.nav, 1)
        layout.addWidget(label(w.t("app.version",
                                   version=self._vms.updates.version),
                               "secondary"))
        return side

    def _main_area(self):
        """Return the header, banners and pages."""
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
        pages = (self.overview, self.details, self.programs,
                 DriverPage(ui, self._vms.drivers),
                 SettingsPage(ui, self._vms))
        for page in pages:
            self.stack.addWidget(page)
        self.empty = self._empty_page()
        self.stack.addWidget(self.empty)
        layout.addWidget(self.stack, 1)
        return main

    def _header(self):
        """Return the title, subtitle, badges and card selector."""
        ui = self._ui
        margin = ui.theme.size("page_margin")
        header = QVBoxLayout()
        header.setContentsMargins(margin, 0, margin, 0)
        top = QHBoxLayout()
        self.title = label(ui.words.t("header.looking"), "pageTitle")
        top.addWidget(self.title, 1)
        self.selector = CardSelector()
        top.addWidget(self.selector, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(top)
        self.subtitle = label("", "secondary")
        header.addWidget(self.subtitle)
        self.badges = QHBoxLayout()
        self.badges.setSpacing(ui.theme.size("small_gap"))
        row = QHBoxLayout()
        row.addLayout(self.badges)
        row.addStretch()
        header.addLayout(row)
        return header

    def _banner_area(self):
        """Return the banners for updates and errors."""
        ui = self._ui
        margin = ui.theme.size("page_margin")
        area = QVBoxLayout()
        area.setContentsMargins(margin, 0, margin, 0)
        self.driver_banner = Banner(ui, "banner.open_driver")
        self.app_banner = Banner(ui, "banner.whats_new")
        self.error_banner = Banner(ui, "banner.retry")
        for banner in (self.driver_banner, self.app_banner,
                       self.error_banner):
            area.addWidget(banner)
        return area

    def _empty_page(self):
        """Return the page shown when no graphics card is found."""
        ui = self._ui
        page = QWidget()
        layout = QVBoxLayout(page)
        margin = ui.theme.size("page_margin")
        layout.setContentsMargins(margin, 0, margin, margin)
        card = Card(ui)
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
        for row, (_, _, keys) in enumerate(NAV):
            QShortcut(QKeySequence(keys), self,
                      lambda r=row: self.nav.setCurrentRow(r))
        QShortcut(QKeySequence("F5"), self, vms.dashboard.refresh_all)
        QShortcut(QKeySequence("Ctrl+Q"), self, self.quit)
        vms.dashboard.cardsRead.connect(vms.panel.take_cards)
        vms.panel.trayChanged.connect(self._show_tray)
        vms.panel.readingChanged.connect(self.tray.show_reading)

    def _go(self, row):
        """Open page `row`, or the empty page if it needs a card."""
        if self._has_cards or row >= CARD_PAGES:
            self.stack.setCurrentIndex(row)
        else:
            self.stack.setCurrentWidget(self.empty)

    def _show_dashboard(self, state):
        """Show a DashboardState (None: no graphics card found)."""
        self._has_cards = state is not None
        if state is None:
            self.title.setText(self._ui.words.t("empty.title"))
            self.subtitle.setText("")
            self._set_badges(())
            self._go(self.nav.currentRow())
            return
        self.title.setText(state.header.title)
        self.subtitle.setText(state.header.subtitle)
        self._set_badges(state.header.badges)
        self.selector.show_choices(state.choices, state.selected)
        if self.stack.currentWidget() is self.empty:
            self._go(self.nav.currentRow())
        self.overview.show_state(state)
        self.details.show_state(state)
        self.programs.show_state(state)

    def _set_badges(self, badges):
        """Replace the header badges."""
        while self.badges.count():
            item = self.badges.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for text in badges:
            badge = label(text, "pill")
            self.badges.addWidget(badge)

    def _driver_banner(self, driver, text):
        """Show one banner for every driver that has an update."""
        self._banners[driver] = text
        self.driver_banner.show_text(next(
            (t for t in self._banners.values() if t), ""))

    # ---- dialogs ------------------------------------------------------

    def _ask_restart(self, driver):
        """Offer to restart the computer after a driver update."""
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
        """
        super().showEvent(event)
        self.nav.doItemsLayout()

    def _show_tray(self, on):
        """Show or hide the tray icon; say so when there is no tray."""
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
        """Return True (after saying so) while a driver update runs."""
        if any(d.is_updating for d in self._vms.drivers):
            self._ui.dialogs.warn("wait.title", "wait.text")
            return True
        return False

    def closeEvent(self, event):
        """Close to the tray when it shows; otherwise quit."""
        if self.tray.isVisible():
            event.ignore()
            self.hide()
            return
        if self._busy():
            event.ignore()
            return
        event.accept()
        QApplication.quit()
