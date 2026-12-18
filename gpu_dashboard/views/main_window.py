"""VIEW – the main window: sidebar, header and banners around the pages."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME
from ..viewmodels.app_update_viewmodel import AppUpdateViewModel
from ..viewmodels.dashboard_viewmodel import DashboardState, DashboardViewModel
from ..viewmodels.driver_viewmodel import DriverViewModel
from .pages import DetailsPage, DriverPage, OverviewPage, ProgramsPage, SettingsPage
from .theme import current_colours, style_sheet
from .widgets import Banner, Card, label

ICON_FILE = Path(__file__).resolve().parent.parent / "resources" / "gpu-dashboard.svg"

NAV = [  # (title, theme icons to try)
    ("Overview", ["view-statistics", "utilities-system-monitor"]),
    ("Details", ["documentinfo", "dialog-information"]),
    ("Programs", ["view-process-system", "system-run"]),
    ("Driver", ["system-software-update", "update-none"]),
    ("Settings & about", ["configure", "preferences-system"]),
]
DRIVER_PAGE, SETTINGS_PAGE = 3, 4


def theme_icon(names: list[str]) -> QIcon:
    for name in names:
        icon = QIcon.fromTheme(name)
        if not icon.isNull():
            return icon
    return QIcon()


class MainWindow(QMainWindow):
    def __init__(self, dashboard: DashboardViewModel, driver: DriverViewModel,
                 updates: AppUpdateViewModel):
        super().__init__()
        self.dashboard, self.driver, self.updates = dashboard, driver, updates
        self.colours = current_colours()
        self.setStyleSheet(style_sheet(self.colours))
        self.setWindowTitle(APP_NAME)
        if ICON_FILE.exists():
            self.setWindowIcon(QIcon(str(ICON_FILE)))
        self.resize(1120, 780)
        self.setMinimumSize(820, 560)
        self._build()
        self._bind()

    # ---- layout -------------------------------------------------------------

    def _build(self):
        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        side = QWidget()
        side.setFixedWidth(210)
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(8, 18, 8, 12)
        brand = label("GPU Dashboard", "sectionTitle")
        brand.setContentsMargins(12, 0, 0, 10)
        side_layout.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(20, 20))
        for title, icons in NAV:
            self.nav.addItem(QListWidgetItem(theme_icon(icons), title))
        side_layout.addWidget(self.nav, 1)
        version = label(f"Version {self.updates.version}", "secondary")
        version.setContentsMargins(12, 0, 0, 0)
        side_layout.addWidget(version)
        root.addWidget(side)

        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 18, 0, 0)
        main_layout.setSpacing(10)

        header = QHBoxLayout()
        header.setContentsMargins(24, 0, 24, 0)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = label("Looking for NVIDIA graphics…", "pageTitle")
        self.subtitle = label(name="secondary")
        titles.addWidget(self.title)
        titles.addWidget(self.subtitle)
        self.badges = QHBoxLayout()
        self.badges.setSpacing(6)
        badge_row = QHBoxLayout()
        badge_row.addLayout(self.badges)
        badge_row.addStretch()
        titles.addLayout(badge_row)
        header.addLayout(titles, 1)
        self.selector = QComboBox()
        self.selector.hide()
        header.addWidget(self.selector, 0, Qt.AlignmentFlag.AlignTop)
        main_layout.addLayout(header)

        banners = QVBoxLayout()
        banners.setContentsMargins(24, 0, 24, 0)
        self.driver_banner = Banner("Open Driver")
        self.app_banner = Banner("See what's new")
        self.error_banner = Banner("Retry")
        banners.addWidget(self.driver_banner)
        banners.addWidget(self.app_banner)
        banners.addWidget(self.error_banner)
        main_layout.addLayout(banners)

        self.stack = QStackedWidget()
        self.overview = OverviewPage(self.dashboard, self.colours)
        self.details = DetailsPage(self.dashboard)
        self.programs = ProgramsPage()
        self.driver_page = DriverPage(self.driver, self.colours, self._confirm, self._ask_restart)
        self.settings_page = SettingsPage(self.dashboard, self.updates, self.colours, self._confirm)
        for page in (self.overview, self.details, self.programs, self.driver_page,
                     self.settings_page):
            self.stack.addWidget(page)

        self.empty = QWidget()
        empty_layout = QVBoxLayout(self.empty)
        empty_card = Card()
        empty_card.body.addWidget(label("No NVIDIA graphics card found", "sectionTitle"))
        empty_card.body.addWidget(label(
            "This app works with NVIDIA cards only. If you do have one, it may be switched "
            "off in the BIOS or by a hybrid-graphics setting.", "secondary", wrap=True))
        empty_layout.addWidget(empty_card)
        empty_layout.addStretch()
        empty_layout.setContentsMargins(24, 8, 24, 24)
        self.stack.addWidget(self.empty)

        main_layout.addWidget(self.stack, 1)
        root.addWidget(main, 1)
        self.setCentralWidget(central)
        self.nav.setCurrentRow(0)

    # ---- binding ------------------------------------------------------------

    def _bind(self):
        self.nav.currentRowChanged.connect(self._go)
        self.selector.currentIndexChanged.connect(self.dashboard.select)
        self.dashboard.stateChanged.connect(self._show_dashboard)
        self.dashboard.errorChanged.connect(self.error_banner.show_text)
        self.error_banner.clicked.connect(self.dashboard.refresh)
        self.driver.bannerChanged.connect(self.driver_banner.show_text)
        self.driver_banner.clicked.connect(lambda: self.nav.setCurrentRow(DRIVER_PAGE))
        self.updates.bannerChanged.connect(self.app_banner.show_text)
        self.app_banner.clicked.connect(lambda: self.nav.setCurrentRow(SETTINGS_PAGE))
        self.updates.restartReady.connect(self._ask_restart_app)

    def _go(self, row: int):
        if self._has_cards or row >= DRIVER_PAGE:
            self.stack.setCurrentIndex(row)
        else:
            self.stack.setCurrentWidget(self.empty)

    _has_cards = False

    def _show_dashboard(self, state: DashboardState | None):
        self._has_cards = state is not None
        self.driver.set_has_cards(self._has_cards)
        if state is None:
            self.title.setText("No NVIDIA graphics card found")
            self.subtitle.setText("")
            self._set_badges(())
            self._go(self.nav.currentRow())
            return
        self.title.setText(state.header.title)
        self.subtitle.setText(state.header.subtitle)
        self._set_badges(state.header.badges)
        if self.selector.count() != len(state.gpu_names):
            self.selector.blockSignals(True)
            self.selector.clear()
            self.selector.addItems([f"{i + 1}. {n}" for i, n in enumerate(state.gpu_names)])
            self.selector.blockSignals(False)
        self.selector.setCurrentIndex(state.selected)
        self.selector.setVisible(len(state.gpu_names) > 1)
        if self.stack.currentWidget() is self.empty:
            self._go(self.nav.currentRow())
        self.overview.show_state(state)
        self.details.show_state(state)
        self.programs.show_state(state)

    def _set_badges(self, badges):
        while self.badges.count():
            item = self.badges.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for text in badges:
            self.badges.addWidget(label(text, "pill"))

    # ---- dialogs ------------------------------------------------------------

    def _confirm(self, title: str, text: str) -> bool:
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    def _ask_restart(self):
        if self._confirm("Restart the computer?",
                         "The new driver starts working after a restart.\n\nRestart now?"):
            self.driver.restart_computer()

    def _ask_restart_app(self):
        if self._confirm("Restart GPU Dashboard?", "The update is installed. Restart the app now?"):
            self.updates.restart_app()

    def closeEvent(self, event):
        # Closing mid-update could leave the system half-updated.
        if self.driver.is_updating:
            QMessageBox.warning(self, "Please wait",
                                "A driver update is still running. Wait for it to finish.")
            event.ignore()
        else:
            event.accept()
