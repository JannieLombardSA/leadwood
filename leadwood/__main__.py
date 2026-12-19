"""Start-up: build the Models, ViewModels and View and connect them."""

import logging
import os
import platform
import sys
from dataclasses import dataclass

from PyQt6.QtCore import QT_VERSION_STR
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from . import DESKTOP_ID, __version__
from .models.app_update import managed_install_dir
from .models.desktop_entry import MenuWords, refresh_entry, refresh_icon
from .models.driver_backends import pick_backends
from .models.gpu import GpuService
from .models.migration import Homes, migrate
from .models.panel import app_root, set_autostart
from .models.system import OsInfo
from .services.error_log import ERRORS
from .services.log import setup_logging
from .services.settings import Settings
from .services.single_instance import SingleInstance
from .services.theme import Theme
from .services.words import Words
from .viewmodels.app_update_viewmodel import AppUpdateViewModel
from .viewmodels.context import AppContext
from .viewmodels.dashboard_viewmodel import DashboardViewModel
from .viewmodels.driver_viewmodel import DriverViewModel
from .viewmodels.language_viewmodel import LanguageViewModel
from .viewmodels.power_viewmodel import PowerViewModel
from .viewmodels.system_viewmodel import SystemViewModel
from .viewmodels.suggestion_viewmodel import SuggestionViewModel
from .viewmodels.panel_viewmodel import PanelViewModel
from .viewmodels.report_viewmodel import ReportViewModel
from .views.main_window import ICON_FILE, MainWindow
from .views.ui import Dialogs, UiContext

LOG = logging.getLogger(__name__)
# Passed by the start-at-login entry: start hidden, with only the tray
# icon showing.
START_IN_TRAY = "--panel"


@dataclass
class ViewModels:
    """The ViewModels the main window shows."""

    dashboard: DashboardViewModel   # cards, tiles, details, programs
    drivers: list                   # [NVIDIA, Mesa] DriverViewModels
    updates: AppUpdateViewModel     # the app's own updates
    panel: PanelViewModel           # the panel widget setting
    report: ReportViewModel         # "Report a problem"
    language: LanguageViewModel     # the Language choice
    suggestion: SuggestionViewModel  # "Suggest a feature"
    power: PowerViewModel           # the processor power figure
    system: SystemViewModel         # the CPU & RAM page


def build_view_models(context):
    """Create every ViewModel.

    Arguments:
    context -- the shared AppContext

    Returns:
    The ViewModels.
    """
    power = PowerViewModel(context)
    return ViewModels(
        DashboardViewModel(context),
        [DriverViewModel(context, context.backends[kind])
         for kind in ("nvidia", "mesa")],
        AppUpdateViewModel(context),
        PanelViewModel(context),
        ReportViewModel(context),
        LanguageViewModel(context),
        SuggestionViewModel(context),
        power, SystemViewModel(context, power))


def refresh_menu(words):
    """Bring the application-menu entry up to date after an update.

    Only for copies installed by install.sh; other copies have no
    entry of ours to correct. A failure is logged, never shown: the
    app works without it.

    Arguments:
    words -- the Words service (the entry's name and description)
    """
    app_dir = managed_install_dir()
    if app_dir is None:
        return
    try:
        if refresh_icon(ICON_FILE):
            LOG.info("Menu icon installed")
        if refresh_entry(MenuWords(words.t("app.name"),
                                   words.t("menu.generic"),
                                   words.t("menu.comment")), app_dir):
            LOG.info("Application menu entry updated")
    except OSError as error:
        LOG.warning("Couldn't update the menu entry: %s", error)


def log_migration(result, words):
    """Log what moving over from the old name did, and finish it.

    Arguments:
    result -- the MigrationResult
    words -- the Words service (for a rewritten start-at-login entry)
    """
    if result.moved:
        LOG.info("Moved over from GPU Dashboard: %s",
                 ", ".join(result.moved))
    for step, error in result.failed:
        LOG.warning("Couldn't move the %s over from GPU Dashboard: %s",
                    step, error)
    if result.start_at_login:
        set_autostart(words.t("app.name"), True)
        LOG.info("Start-at-login entry rewritten under the new name")


def main():
    """Start the app: Models, then ViewModels, then the window.

    Returns:
    The exit code for the system (0 is normal).
    """
    # Before anything reads settings or logs: move them over from the
    # app's old name if this copy was GPU Dashboard until now.
    moved = migrate(Homes.current(), app_root())
    setup_logging()
    # Catch every error from here on: logged with its exact place, and
    # offered for a report, instead of closing the app.
    ERRORS.install()
    app = QApplication(sys.argv)
    # Tells the desktop which menu entry this window belongs to.
    app.setDesktopFileName(DESKTOP_ID)
    # If Leadwood is already running, bring that window forward
    # and stop here.
    instance = SingleInstance()
    if instance.ask_running_copy():
        return 0
    instance.listen()
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))
    words = Words()
    app.setApplicationName(words.t("app.name"))
    log_migration(moved, words)
    refresh_menu(words)
    # The theme reads the desktop's colours, so it needs the app first.
    theme = Theme()
    theme.apply(app)
    os_info = OsInfo.current()
    LOG.info("Starting version %s in %s on %s (%s), Python %s, Qt %s",
             __version__, words.language, os_info.name,
             os.environ.get("XDG_CURRENT_DESKTOP", "unknown desktop"),
             platform.python_version(), QT_VERSION_STR)
    context = AppContext(words, Settings(), os_info, GpuService(),
                         pick_backends(os_info))
    vms = build_view_models(context)
    window = MainWindow(UiContext(words, theme, Dialogs(words)), vms)
    instance.showRequested.connect(window.tray.open_window)
    vms.panel.start()
    # Started at login with the tray icon on: stay in the tray. In
    # every other case (including no tray available) show the window,
    # so the app can never run invisibly.
    if not (START_IN_TRAY in sys.argv and window.tray.isVisible()):
        window.show()
    window.offer_whats_new()
    vms.dashboard.start()
    vms.system.start()
    vms.updates.start()
    # Runs until the app quits: Qt waits for clicks, timers and
    # readings, and calls the connected functions.
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
