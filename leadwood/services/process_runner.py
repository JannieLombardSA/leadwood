"""SERVICE: runs a command in the background and reports its output as
it arrives. Kept apart so the ViewModels don't need QProcess details."""

from PyQt6.QtCore import QObject, QProcess, pyqtSignal

# Reported as the exit code when the program couldn't start at all
# (the shell's "command not found" code).
NOT_STARTED = 127


class ProcessRunner(QObject):
    """Runs one command at a time and reports what it prints."""

    output = pyqtSignal(str)           # a piece of text as it's printed
    finished = pyqtSignal(int, str)    # exit code, everything printed

    def __init__(self, parent=None):
        """Build an idle runner.

        Arguments:
        parent -- the Qt object that owns it (deleted together)
        """
        super().__init__(parent)
        self._process = None
        self._buffer = []

    def is_running(self):
        """Tell whether a command is running.

        Returns:
        True from start() until the command has ended.
        """
        return (self._process is not None
                and self._process.state() != QProcess.ProcessState.NotRunning)

    def start(self, program, args):
        """Start a command. Only one may run at a time.

        Arguments:
        program -- e.g. "pkexec"
        args -- its arguments, as a list
        """
        if self.is_running():
            raise RuntimeError("A command is already running")
        self._buffer = []
        process = QProcess(self)
        # Errors and normal output arrive as one stream, in the order
        # they were printed, so the log reads like a terminal.
        process.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._on_ready_read)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        self._process = process
        process.start(program, args)

    def _on_ready_read(self):
        """Pass on newly printed text, and keep it for the end."""
        text = bytes(self._process.readAllStandardOutput()).decode(
            errors="replace")
        self._buffer.append(text)
        self.output.emit(text)

    def _on_finished(self, exit_code, _status):
        """Report that the command ended.

        Arguments:
        exit_code -- the command's exit code (0 means success)
        _status -- not used: a crash also gives a non-zero exit code
        """
        self._process = None
        self.finished.emit(exit_code, "".join(self._buffer))

    def _on_error(self, error):
        """Report a command that couldn't start.

        Qt sends no "finished" for a program that never started, so
        this sends it instead, with exit code 127. Other errors are
        followed by a normal "finished" and need nothing here.

        Arguments:
        error -- the QProcess.ProcessError
        """
        if error == QProcess.ProcessError.FailedToStart:
            self._process = None
            self.finished.emit(NOT_STARTED, "".join(self._buffer))
