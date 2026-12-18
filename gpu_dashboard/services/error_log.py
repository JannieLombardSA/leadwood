"""SERVICE: catches every unexpected error, so nothing fails silently.

Three kinds of error are caught:
  * an error in the app's own code on the main thread (a click, a
    timer); Qt would otherwise close the app at once
  * an error in background work (reading the cards, downloads)
  * warnings Qt itself prints (a missing icon, a layout problem)

Each is written to the log with the full trace: the file, line and
function where it happened. Errors in the app's own code are also kept
as an ErrorRecord and announced, so the window can offer to report it.
"""

import logging
import sys
import threading
import traceback
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QObject, QtMsgType, pyqtSignal, qInstallMessageHandler

from ..models.problem_report import scrub

LOG = logging.getLogger(__name__)
# The package folder, to find the last line of the app's own code in a
# trace (lines in Python's or Qt's code don't say where to fix it).
PACKAGE_DIR = str(Path(__file__).resolve().parent.parent)
# Only the latest errors are kept for reports; older ones are in the log.
KEPT_ERRORS = 20
# Qt's message levels written to the log; debug and info are noise.
QT_LEVELS = {
    QtMsgType.QtWarningMsg: logging.WARNING,
    QtMsgType.QtCriticalMsg: logging.ERROR,
    QtMsgType.QtFatalMsg: logging.CRITICAL,
}


@dataclass(frozen=True)
class ErrorRecord:
    """One unexpected error, as the report and the banner need it."""

    when: str            # time it happened, e.g. "2026-12-18 21:40:03"
    # The app's module it happened in, e.g.
    # "gpu_dashboard.viewmodels.driver_viewmodel"; '' if outside it.
    module: str
    where: str           # exact place: "driver_viewmodel.py:212 in _x"
    summary: str         # the error in one line: "KeyError: 'temp'"
    trace: str           # the full trace, personal details removed


def make_record(error):
    """Describe an error for the log, the banner and a report.

    Arguments:
    error -- the exception, with its trace attached

    Returns:
    An ErrorRecord.
    """
    frames = traceback.extract_tb(error.__traceback__)
    own = [f for f in frames if f.filename.startswith(PACKAGE_DIR)]
    # The deepest frame in the app's own code is where to start
    # looking; if the error came from outside it entirely, use the
    # deepest frame of all.
    frame = (own or frames or [None])[-1]
    where, module = "", ""
    if frame is not None:
        path = Path(frame.filename)
        where = f"{path.name}:{frame.lineno} in {frame.name}"
    if own:
        relative = path.resolve().relative_to(Path(PACKAGE_DIR).parent)
        module = ".".join(relative.with_suffix("").parts)
    trace = "".join(traceback.format_exception(error))
    return ErrorRecord(datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       module, where,
                       scrub(f"{type(error).__name__}: {error}"),
                       scrub(trace).rstrip())


class ErrorLog(QObject):
    """Collects unexpected errors and announces them.

    One ErrorLog exists for the whole app (see ERRORS below), because
    errors can happen anywhere, including in background threads.
    """

    # Sent on the main thread, even for errors in background work:
    # Qt delivers a signal to the thread its receiver lives on.
    errorRecorded = pyqtSignal(object)        # ErrorRecord

    def __init__(self):
        """Start with no errors recorded."""
        super().__init__()
        self.records = deque(maxlen=KEPT_ERRORS)

    def install(self):
        """Catch errors that nothing else catches, and Qt's warnings.

        Without this, PyQt closes the whole app when code run by a
        click or timer raises an error.
        """
        sys.excepthook = self._on_uncaught
        threading.excepthook = self._on_thread_error
        qInstallMessageHandler(_on_qt_message)

    def record(self, error, context=""):
        """Log an unexpected error with its full trace and announce it.

        Arguments:
        error -- the exception
        context -- what was being done, e.g. the background work's name

        Returns:
        The ErrorRecord.
        """
        record = make_record(error)
        LOG.error("Unexpected error%s at %s: %s\n%s",
                  f" during {context}" if context else "", record.where,
                  record.summary, record.trace)
        self.records.append(record)
        self.errorRecorded.emit(record)
        return record

    def latest(self):
        """Give the most recent error.

        Returns:
        The ErrorRecord, or None if there has been none.
        """
        return self.records[-1] if self.records else None

    def _on_uncaught(self, kind, error, trace):
        """Handle an error nothing else caught, on the main thread.

        Arguments:
        kind -- the error's class (part of Python's hook; not needed)
        error -- the exception
        trace -- its trace (also on the exception itself)
        """
        if issubclass(kind, KeyboardInterrupt):
            # Ctrl+C in a terminal should still stop the app.
            sys.__excepthook__(kind, error, trace)
            return
        self.record(error.with_traceback(trace), "uncaught")

    def _on_thread_error(self, hook):
        """Handle an error that ended a plain Python thread.

        Arguments:
        hook -- Python's description of the error (exc_value is the
                exception)
        """
        self.record(hook.exc_value, f"thread {hook.thread.name}")


def _on_qt_message(kind, context, message):
    """Write Qt's own warnings to the log.

    Arguments:
    kind -- Qt's message level
    context -- where in Qt's code it came from (not useful to us)
    message -- the text
    """
    level = QT_LEVELS.get(kind)
    if level is not None:
        LOG.log(level, "Qt: %s", message)


# The one ErrorLog of the app. Created here (not in main) so background
# work anywhere can reach it without being handed it.
ERRORS = ErrorLog()
