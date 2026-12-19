"""Keep an old panel widget working after the move to Leadwood.

The Plasma panel widget of an old GPU Dashboard install runs
`python3 -m gpu_dashboard.panel_cli` every few seconds. Leadwood
installs an updated widget, but the panel keeps running the old one
until it restarts (at the next login). Until then, this passes those
runs on to Leadwood: the copy carried in this package if there is one
(right after an update), otherwise the installed Leadwood.
"""

import os
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("XDG_DATA_HOME")
            or Path.home() / ".local/share")
# The first folder that holds a leadwood package goes first on the
# search path, so `leadwood` is found there.
for folder in (HERE, DATA / "leadwood"):
    if (folder / "leadwood" / "__init__.py").is_file():
        sys.path.insert(0, str(folder))
        break
runpy.run_module("leadwood.panel_cli", run_name="__main__")
