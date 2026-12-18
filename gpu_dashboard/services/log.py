"""SERVICE: the app's log, one file a day, kept for two weeks.

Logs live in ~/.local/state/gpu-dashboard/logs. They record what the app
did (checks, updates, errors), never personal data.
"""

import logging
import os
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

DAYS_KEPT = 14
# The app writes its own file; the panel widget's reader (a separate
# program that runs every few seconds) writes another, because two
# programs sharing one daily file can lose lines when it is renamed at
# midnight.
APP_LOG_FILE = "gpu-dashboard.log"
PANEL_LOG_FILE = "panel-widget.log"
# Each line: time, level (INFO, WARNING, ERROR, CRITICAL), the part of
# the app that wrote it with the function and line number, then the
# message. The function and line say exactly where to look.
LOG_FORMAT = ("%(asctime)s %(levelname)s %(name)s.%(funcName)s:"
              "%(lineno)d: %(message)s")


def log_dir():
    """Give the folder the log files are written to.

    Returns:
    ~/.local/state/gpu-dashboard/logs (or under $XDG_STATE_HOME), the
    freedesktop.org place for logs.
    """
    state = os.environ.get("XDG_STATE_HOME") or str(
        Path.home() / ".local" / "state")
    return Path(state) / "gpu-dashboard" / "logs"


def setup_logging(file_name=APP_LOG_FILE, level=logging.INFO):
    """Send log messages to a new file each day.

    If the log folder can't be made, messages go to the terminal
    instead: a missing log must never stop the app from starting.

    Arguments:
    file_name -- APP_LOG_FILE for the app, PANEL_LOG_FILE for the
                 panel widget's reader
    level -- the least important level to record
    """
    root = logging.getLogger()
    root.setLevel(level)
    try:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = TimedRotatingFileHandler(
            # Starts a new file at midnight; old ones get the date
            # added to their name and are deleted after DAYS_KEPT.
            folder / file_name, when="midnight",
            backupCount=DAYS_KEPT, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(handler)
