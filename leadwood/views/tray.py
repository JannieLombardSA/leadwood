"""VIEW: the system tray icon used on desktops other than KDE Plasma.

Pointing at the icon shows the chosen figures; clicking it opens the
window. Desktops without a tray (some GNOME set-ups) get no icon.
"""

from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon


class TrayIcon(QSystemTrayIcon):
    """Shows the panel figures in the system tray."""

    def __init__(self, ui, window, icon_file):
        """Build the tray icon (hidden until switched on).

        Arguments:
        ui -- the UiContext
        window -- the main window, opened on a click
        icon_file -- the app's icon
        """
        super().__init__(QIcon(str(icon_file)), window)
        self._ui = ui
        self._window = window
        self.setToolTip(ui.words.t("app.name"))
        menu = QMenu(window)
        open_action = QAction(ui.words.t("tray.open"), menu)
        open_action.triggered.connect(self.open_window)
        quit_action = QAction(ui.words.t("tray.quit"), menu)
        quit_action.triggered.connect(QApplication.quit)
        menu.addAction(open_action)
        menu.addAction(quit_action)
        self.setContextMenu(menu)
        self.activated.connect(self._clicked)

    @staticmethod
    def available():
        """Tell whether this desktop has a system tray.

        Returns:
        True on KDE, Cinnamon, Xfce and others; often False on plain
        GNOME, which needs an extension for tray icons.
        """
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show_reading(self, reading):
        """Show the chosen figures in the tooltip.

        Arguments:
        reading -- the PanelReading
        """
        self.setToolTip(self._ui.words.t(
            "tray.tooltip", title=reading.title, figures=reading.tooltip))

    def open_window(self):
        """Show the window and bring it to the front."""
        self._window.showNormal()
        self._window.raise_()
        self._window.activateWindow()

    def _clicked(self, reason):
        """Open the window on a left click.

        Arguments:
        reason -- how the icon was activated; a right click opens the
                  menu instead, which Qt handles itself
        """
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.open_window()
