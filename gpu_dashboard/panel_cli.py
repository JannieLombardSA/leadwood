"""The panel reader: prints one reading as JSON for the Plasma widget.

Run as `python3 -m gpu_dashboard.panel_cli`. It imports no Qt, so it
starts quickly every few seconds. It only reads; it changes nothing.
"""

import json
import logging
import sys
from dataclasses import asdict

from .models.gpu import GpuService
from .models.panel import load_config
from .services.log import PANEL_LOG_FILE, setup_logging
from .services.words import Words
from .viewmodels.panel_text import panel_reading

LOG = logging.getLogger(__name__)


def main():
    """Print one reading as JSON for the Plasma widget.

    The output looks like {"text": "46 °C · 37 %", "level": "good",
    "title": "...", "tooltip": "..."}; the widget's QML reads it.

    Problems are written to the panel widget's own log (only
    warnings and errors: it runs every few seconds, so a line per
    reading would flood it). The error is raised again so the widget
    can show it on hover.

    Returns:
    0, the exit code for success.
    """
    setup_logging(PANEL_LOG_FILE, logging.WARNING)
    try:
        words = Words()
        reading = panel_reading(words, GpuService().read(live=True),
                                load_config())
    except Exception:
        LOG.exception("Panel reading failed")
        raise
    json.dump(asdict(reading), sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
