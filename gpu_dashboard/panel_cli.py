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
    """Print the current reading and return 0."""
    words = Words()
    reading = panel_reading(words, GpuService().read(live=True),
                            load_config())
    json.dump(asdict(reading), sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
