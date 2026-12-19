"""Keep the old panel widget working until Leadwood has started once.

The Plasma panel widget of an old GPU Dashboard install runs
`python3 -m gpu_dashboard.panel_cli` every few seconds. Until Leadwood
starts and points the widget at its new folder, this passes those
runs on to the Leadwood app carried in this package.
"""

import runpy
import sys
from pathlib import Path

# The folder holding the carried leadwood package goes first on the
# search path, so `leadwood` is found there.
sys.path.insert(0, str(Path(__file__).resolve().parent))
runpy.run_module("leadwood.panel_cli", run_name="__main__")
