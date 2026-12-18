"""Start-up: build the Model, ViewModel and View and connect them."""

import sys

from PyQt6.QtWidgets import QApplication

from . import APP_ID, APP_NAME
from .models.driver_backends import pick_backend
from .models.gpu import GpuService
from .models.system import OsInfo
from .viewmodels.main_viewmodel import MainViewModel
from .views.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)

    os_info = OsInfo.current()
    vm = MainViewModel(GpuService(), pick_backend(os_info), os_info)
    window = MainWindow(vm)
    window.show()
    vm.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
