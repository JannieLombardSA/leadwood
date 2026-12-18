"""SERVICE: runs a command in the background and reports its output as
it arrives. Kept apart so the ViewModels don't need QProcess details."""

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

NOT_STARTED = 127


class ProcessRunner(QObject):
    """Runs one command at a time and reports what it prints."""

    output = pyqtSignal(str)           # a piece of text as it's printed
    finished = pyqtSignal(int, str)    # exit code, everything printed

    def __init__(self, parent=None):
        """Build an idle runner."""
        super().__init__(parent)
        self._process = None
        self._buffer = []

    def is_running(self):
        """Return True while a command is running."""
        return (self._process is not None
                and self._process.state() != QProcess.ProcessState.NotRunning)

    def start(self, program, args):
        """Start `program` with `args`; only one command at a time."""
        if self.is_running():
            raise RuntimeError("A command is already running")
        self._buffer = []
        process = QProcess(self)
        process.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._on_ready_read)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        self._process = process
        process.start(program, args)

    def _on_ready_read(self):
        """Pass on newly printed text."""
        text = bytes(self._process.readAllStandardOutput()).decode(
            errors="replace")
        self._buffer.append(text)
        self.output.emit(text)

    def _on_finished(self, exit_code, _status):
        """Report the exit code and everything printed."""
        self._process = None
        self.finished.emit(exit_code, "".join(self._buffer))

    def _on_error(self, error):
        """Report a command that couldn't start as exit code 127."""
        if error == QProcess.ProcessError.FailedToStart:
            self._process = None
            self.finished.emit(NOT_STARTED, "".join(self._buffer))
