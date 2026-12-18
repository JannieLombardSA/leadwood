"""SERVICE: the app's log, one file a day, kept for two weeks.

Logs live in ~/.local/state/gpu-dashboard/logs. They record what the app
did (checks, updates, errors), never personal data.
"""

import logging
import os
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

DAYS_KEPT = 14
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def log_dir():
    """Return the folder the log files are written to."""
    state = os.environ.get("XDG_STATE_HOME") or str(
        Path.home() / ".local" / "state")
    return Path(state) / "gpu-dashboard" / "logs"


def setup_logging(level=logging.INFO):
    """Send log messages to a daily file; never fail if it can't."""
    root = logging.getLogger()
    root.setLevel(level)
    try:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = TimedRotatingFileHandler(
            folder / "gpu-dashboard.log", when="midnight",
            backupCount=DAYS_KEPT, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(handler)
