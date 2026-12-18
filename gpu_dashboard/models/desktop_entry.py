"""MODEL: keeps the application-menu entry in step with the app.

install.sh writes the menu entry once. App updates replace only the
code, so without this an old name (such as "GPU Dashboard for NVIDIA")
would stay in the menu. On every start the entry is rewritten from
the words file, and only when it has changed.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from .. import APP_ID
from .system import run

ENTRY_TEXT = """[Desktop Entry]
Type=Application
Name={name}
GenericName={generic}
Comment={comment}
Exec=env PYTHONPATH={app_dir} python3 -m gpu_dashboard
Icon=gpu-dashboard
Terminal=false
Categories=System;Monitor;HardwareSettings;
Keywords=nvidia;amd;intel;radeon;gpu;graphics;driver;mesa;temperature;
StartupWMClass=gpu-dashboard
"""


@dataclass(frozen=True)
class MenuWords:
    """The words the application menu shows for the app."""

    name: str
    generic: str
    comment: str


def entry_path():
    """Return the user's menu entry file for the app."""
    data_home = Path(os.environ.get("XDG_DATA_HOME")
                     or Path.home() / ".local" / "share")
    return data_home / "applications" / (APP_ID + ".desktop")


def refresh_entry(words, app_dir, path=None):
    """Rewrite the menu entry if it differs; return True if it did."""
    target = Path(path or entry_path())
    text = ENTRY_TEXT.format(name=words.name, generic=words.generic,
                             comment=words.comment, app_dir=app_dir)
    try:
        if target.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    run(["kbuildsycoca6"])      # KDE re-reads the menu; harmless elsewhere
    return True
