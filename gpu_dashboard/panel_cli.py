"""The panel reader: prints one reading as JSON for the Plasma widget.

Run as `python3 -m gpu_dashboard.panel_cli`. It imports no Qt, so it
starts quickly every few seconds. It only reads; it changes nothing.
"""

import json
import sys
from dataclasses import asdict

from .models.gpu import GpuService
from .models.panel import load_config
from .services.words import Words
from .viewmodels.panel_text import panel_reading


def main():
    """Print one reading as JSON for the Plasma widget.

    The output looks like {"text": "46 °C · 37 %", "level": "good",
    "title": "...", "tooltip": "..."}; the widget's QML reads it.

    Returns:
    0, the exit code for success.
    """
    words = Words()
    reading = panel_reading(words, GpuService().read(live=True),
                            load_config())
    json.dump(asdict(reading), sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
