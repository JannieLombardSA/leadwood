"""MODEL: the panel widget's choices, start-at-login and launch commands.

Kept free of Qt so the panel reader (panel_cli.py), which the Plasma
widget runs every few seconds, starts quickly.
"""

import json
import os
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

from .. import DESKTOP_ID

# The figures the panel can show, in the order they appear on it: the
# graphics card's, then the processor's and memory's.
GPU_FIGURES = ("temp", "util", "memory", "power", "clock", "fan")
SYSTEM_FIGURES = ("cpu_temp", "cpu_load", "ram")
PANEL_FIGURES = GPU_FIGURES + SYSTEM_FIGURES
# What a new panel widget shows until the person chooses.
DEFAULT_FIGURES = ("temp", "util")
# The choices are kept in a small JSON file (not Qt's settings file) so
# the panel reader can read them without loading Qt.
CONFIG_NAME = "panel.json"
# The start-at-login entry: desktops start every .desktop file in
# ~/.config/autostart when the person logs in. --panel starts the app
# hidden in the tray.
AUTOSTART_NAME = DESKTOP_ID + ".desktop"
AUTOSTART_TEXT = """[Desktop Entry]
Type=Application
Name={name}
Exec={command} --panel
Icon={icon}
X-GNOME-Autostart-enabled=true
"""


@dataclass(frozen=True)
class PanelConfig:
    """Which figures the panel shows, and for which card."""

    figures: tuple = DEFAULT_FIGURES
    card: str = ""          # PCI slot; '' means the first card


def config_home():
    """Find the folder where programs keep a person's settings.

    Returns:
    $XDG_CONFIG_HOME if the person set one, otherwise ~/.config (the
    freedesktop.org standard).
    """
    return Path(os.environ.get("XDG_CONFIG_HOME")
                or Path.home() / ".config")


def config_path():
    """Give the panel settings file's path.

    Returns:
    ~/.config/leadwood/panel.json
    """
    return config_home() / "leadwood" / CONFIG_NAME


def load_config(path=None):
    """Read the panel choices.

    Arguments:
    path -- the settings file; by default config_path() (tests pass
            their own)

    Returns:
    The saved PanelConfig, or the default one when nothing is saved or
    the file is damaged. Unknown figure names are dropped, so an old
    or hand-edited file can't break the panel.
    """
    try:
        data = json.loads(Path(path or config_path()).read_text())
    except (OSError, ValueError):
        return PanelConfig()
    figures = tuple(f for f in data.get("figures", ())
                    if f in PANEL_FIGURES)
    return PanelConfig(figures, str(data.get("card", "")))


def save_config(config, path=None):
    """Save the panel choices, for the panel reader to pick up.

    Arguments:
    config -- the PanelConfig
    path -- the settings file; by default config_path()
    """
    target = Path(path or config_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"figures": list(config.figures),
                                  "card": config.card}))


def app_root():
    """Find the folder this copy of the app runs from.

    Returns:
    The folder that holds the leadwood package, e.g.
    ~/.local/share/leadwood for an installed copy.
    """
    return Path(sys.modules["leadwood"].__file__).resolve().parent.parent


def launch_command(module):
    """Build a command line that runs part of this copy of the app.

    The panel widget and the start-at-login entry run outside the app,
    so they need the full command: this Python, with this copy's
    folder on PYTHONPATH (it isn't installed system-wide).

    Arguments:
    module -- e.g. "leadwood" or "leadwood.panel_cli"

    Returns:
    The command as one line, with every part quoted for the shell so
    folders with spaces work.
    """
    return shlex.join(["env", f"PYTHONPATH={app_root()}", sys.executable,
                       "-m", module])


def is_plasma():
    """Tell whether this is the KDE Plasma desktop.

    Returns:
    True on Plasma (XDG_CURRENT_DESKTOP contains "KDE"). Other
    desktops get the tray icon instead of the Plasma widget.
    """
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def autostart_path():
    """Give the start-at-login file's path.

    Returns:
    ~/.config/autostart/io.github.jannielombardsa.Leadwood.desktop
    """
    return config_home() / "autostart" / AUTOSTART_NAME


def set_autostart(name, enabled):
    """Switch starting at login on or off.

    Arguments:
    name -- the app's name, from the words file
    enabled -- True writes the start-at-login file; False removes it
    """
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(AUTOSTART_TEXT.format(
        name=name, command=launch_command("leadwood"), icon=DESKTOP_ID))
