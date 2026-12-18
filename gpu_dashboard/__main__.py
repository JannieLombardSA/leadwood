"""Start-up: build the Models, ViewModels and View and connect them."""

import logging
import sys
from dataclasses import dataclass

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from . import APP_ID, __version__
from .models.app_update import managed_install_dir
from .models.desktop_entry import MenuWords, refresh_entry
from .models.driver_backends import pick_backends
from .models.gpu import GpuService
from .models.system import OsInfo
from .services.log import setup_logging
from .services.settings import Settings
from .services.single_instance import SingleInstance
from .services.theme import Theme
from .services.words import Words
from .viewmodels.app_update_viewmodel import AppUpdateViewModel
from .viewmodels.context import AppContext
from .viewmodels.dashboard_viewmodel import DashboardViewModel
from .viewmodels.driver_viewmodel import DriverViewModel
from .viewmodels.panel_viewmodel import PanelViewModel
from .views.main_window import ICON_FILE, MainWindow
from .views.ui import Dialogs, UiContext

LOG = logging.getLogger(__name__)
START_IN_TRAY = "--panel"     # used by the start-at-login entry


@dataclass
class ViewModels:
    """The ViewModels the main window shows."""

    dashboard: DashboardViewModel
    drivers: list
    updates: AppUpdateViewModel
    panel: PanelViewModel


def build_view_models(context):
    """Return the ViewModels for the shared `context`."""
    return ViewModels(
        DashboardViewModel(context),
        [DriverViewModel(context, context.backends[kind])
         for kind in ("nvidia", "mesa")],
        AppUpdateViewModel(context),
        PanelViewModel(context))


def refresh_menu(words):
    """Bring the application-menu entry up to date after an update."""
    app_dir = managed_install_dir()
    if app_dir is None:
        return
    try:
        if refresh_entry(MenuWords(words.t("app.name"),
                                   words.t("menu.generic"),
                                   words.t("menu.comment")), app_dir):
            LOG.info("Application menu entry updated")
    except OSError as error:
        LOG.warning("Couldn't update the menu entry: %s", error)


def main():
    """Start the app and return its exit code."""
    setup_logging()
    app = QApplication(sys.argv)
    app.setDesktopFileName(APP_ID)
    instance = SingleInstance()
    if instance.ask_running_copy():
        return 0
    instance.listen()
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))
    words = Words()
    app.setApplicationName(words.t("app.name"))
    refresh_menu(words)
    theme = Theme()
    theme.apply(app)
    os_info = OsInfo.current()
    LOG.info("Starting version %s on %s", __version__, os_info.name)
    context = AppContext(words, Settings(), os_info, GpuService(),
                         pick_backends(os_info))
    vms = build_view_models(context)
    window = MainWindow(UiContext(words, theme, Dialogs(words)), vms)
    instance.showRequested.connect(window.tray.open_window)
    vms.panel.start()
    if not (START_IN_TRAY in sys.argv and window.tray.isVisible()):
        window.show()
    vms.dashboard.start()
    vms.updates.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
