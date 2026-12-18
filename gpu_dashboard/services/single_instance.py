"""SERVICE: keeps one copy of the app running per person.

Starting the app again (from the menu or the panel widget) asks the
running copy to show its window, instead of opening a second one.
"""

import getpass

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from .. import APP_ID

WAIT_MS = 500
SHOW = b"show"


class SingleInstance(QObject):
    """Listens for later starts and passes them on as `showRequested`."""

    showRequested = pyqtSignal()

    def __init__(self, parent=None):
        """Use a socket name unique to this person."""
        super().__init__(parent)
        self._name = f"{APP_ID}-{getpass.getuser()}"
        self._server = None

    def ask_running_copy(self):
        """Return True when a running copy was found and asked to show."""
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if not socket.waitForConnected(WAIT_MS):
            return False
        socket.write(SHOW)
        socket.waitForBytesWritten(WAIT_MS)
        socket.disconnectFromServer()
        return True

    def listen(self):
        """Start listening for later starts."""
        QLocalServer.removeServer(self._name)
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(self._name)

    def _on_connection(self):
        """Pass a later start on as a request to show the window."""
        socket = self._server.nextPendingConnection()
        if socket is not None:
            socket.disconnected.connect(socket.deleteLater)
            self.showRequested.emit()
