"""SERVICE: keeps one copy of the app running per person.

Starting the app again (from the menu or the panel widget) asks the
running copy to show its window, instead of opening a second one.
"""

import getpass

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from .. import APP_ID

# How long to wait for a running copy to answer. Locally this takes
# milliseconds; no answer within half a second means none is running.
WAIT_MS = 500
# The message sent to the running copy.
SHOW = b"show"


class SingleInstance(QObject):
    """Listens for later starts and passes them on as `showRequested`."""

    showRequested = pyqtSignal()

    def __init__(self, parent=None):
        """Set up, with a name unique to this person.

        Arguments:
        parent -- the Qt object that owns it
        """
        super().__init__(parent)
        # Including the user name means two people signed in to the
        # same computer each get their own copy.
        self._name = f"{APP_ID}-{getpass.getuser()}"
        self._server = None

    def ask_running_copy(self):
        """Ask an already running copy to show its window.

        Returns:
        True if one answered; this start should then end quietly.
        """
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
        # A copy that crashed can leave its connection point behind;
        # remove it, or listening would fail.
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
