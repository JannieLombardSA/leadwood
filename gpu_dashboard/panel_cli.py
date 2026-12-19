"""The panel reader: prints one reading as JSON for the Plasma widget.

Run as `python3 -m gpu_dashboard.panel_cli`. It imports no Qt, so it
starts quickly every few seconds. It only reads; it changes nothing.
"""

import json
import logging
import sys
import time
from dataclasses import asdict

from .models.cpu import CpuReader, read_memory
from .models.gpu import GpuService
from .models.panel import SYSTEM_FIGURES, load_config
from .services.log import PANEL_LOG_FILE, setup_logging
from .services.words import Words
from .viewmodels.panel_text import PanelSources, panel_reading
from .viewmodels.system_tiles import SystemSnapshot

LOG = logging.getLogger(__name__)
# Processor load needs two readings a moment apart (see models/cpu.py);
# a quarter of a second is enough and keeps the panel quick.
LOAD_SAMPLE_SECONDS = 0.25


def system_snapshot(config):
    """Read the processor and memory, if the panel shows them.

    Arguments:
    config -- the PanelConfig

    Returns:
    A SystemSnapshot, or None when no processor or memory figure is
    chosen (then nothing is read).
    """
    if not set(config.figures) & set(SYSTEM_FIGURES):
        return None
    reader = CpuReader()
    reader.read()
    time.sleep(LOAD_SAMPLE_SECONDS)
    return SystemSnapshot(reader.read(), read_memory())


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
        config = load_config()
        sources = PanelSources(tuple(GpuService().read(live=True)),
                               system_snapshot(config))
        reading = panel_reading(words, sources, config)
    except Exception:
        LOG.exception("Panel reading failed")
        raise
    json.dump(asdict(reading), sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
