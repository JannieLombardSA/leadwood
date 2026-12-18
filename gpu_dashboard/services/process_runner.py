"""SERVICE – runs a command in the background and reports its output as it arrives.

Kept separate so the ViewModel doesn't need to know about QProcess details.
"""

from __future__ import annotations

from PyQt6.QtCore import QObject, QProcess, pyqtSignal


class ProcessRunner(QObject):
    output = pyqtSignal(str)           # a chunk of text as it's printed
    finished = pyqtSignal(int, str)    # exit code, everything that was printed

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._process: QProcess | None = None
        self._buffer: list[str] = []

    def is_running(self) -> bool:
        return (self._process is not None
                and self._process.state() != QProcess.ProcessState.NotRunning)

    def start(self, program: str, args: list[str]) -> None:
        if self.is_running():
            raise RuntimeError("A command is already running")
        self._buffer = []
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._on_ready_read)
        process.finished.connect(self._on_finished)
        process.errorOccurred.connect(self._on_error)
        self._process = process
        process.start(program, args)

    def _on_ready_read(self):
        text = bytes(self._process.readAllStandardOutput()).decode(errors="replace")
        self._buffer.append(text)
        self.output.emit(text)

    def _on_finished(self, exit_code, _status):
        self._process = None
        self.finished.emit(exit_code, "".join(self._buffer))

    def _on_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self._process = None
            self.finished.emit(127, "".join(self._buffer))
