"""Start-up: build the Models, ViewModels and View and connect them."""

import sys

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from . import APP_ID, APP_NAME
from .models.driver_backends import pick_backend
from .models.gpu import GpuService
from .models.system import OsInfo
from .services.settings import Settings
from .viewmodels.app_update_viewmodel import AppUpdateViewModel
from .viewmodels.dashboard_viewmodel import DashboardViewModel
from .viewmodels.driver_viewmodel import DriverViewModel
from .views.main_window import ICON_FILE, MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))

    settings = Settings()
    os_info = OsInfo.current()
    dashboard = DashboardViewModel(GpuService(), os_info, settings)
    driver = DriverViewModel(pick_backend(os_info), os_info)
    updates = AppUpdateViewModel(settings)

    window = MainWindow(dashboard, driver, updates)
    window.show()
    dashboard.start()
    driver.start()
    updates.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
