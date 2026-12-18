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

PANEL_FIGURES = ("temp", "util", "memory", "power", "clock", "fan")
DEFAULT_FIGURES = ("temp", "util")
CONFIG_NAME = "panel.json"
AUTOSTART_NAME = "gpu-dashboard.desktop"
AUTOSTART_TEXT = """[Desktop Entry]
Type=Application
Name={name}
Exec={command} --panel
Icon=gpu-dashboard
X-GNOME-Autostart-enabled=true
"""


@dataclass(frozen=True)
class PanelConfig:
    """Which figures the panel shows, and for which card."""

    figures: tuple = DEFAULT_FIGURES
    card: str = ""          # PCI slot; '' means the first card


def config_home():
    """Return the folder for the user's settings (~/.config)."""
    return Path(os.environ.get("XDG_CONFIG_HOME")
                or Path.home() / ".config")


def config_path():
    """Return the panel settings file."""
    return config_home() / "gpu-dashboard" / CONFIG_NAME


def load_config(path=None):
    """Return the saved PanelConfig, or the default one."""
    try:
        data = json.loads(Path(path or config_path()).read_text())
    except (OSError, ValueError):
        return PanelConfig()
    figures = tuple(f for f in data.get("figures", ())
                    if f in PANEL_FIGURES)
    return PanelConfig(figures, str(data.get("card", "")))


def save_config(config, path=None):
    """Save `config` for the panel reader."""
    target = Path(path or config_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"figures": list(config.figures),
                                  "card": config.card}))


def app_root():
    """Return the folder holding the gpu_dashboard package."""
    return Path(sys.modules["gpu_dashboard"].__file__).resolve().parent.parent


def launch_command(module):
    """Return the command that runs `module` of this copy of the app."""
    return shlex.join(["env", f"PYTHONPATH={app_root()}", sys.executable,
                       "-m", module])


def is_plasma():
    """Return True on the KDE Plasma desktop."""
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def autostart_path():
    """Return the start-at-login file."""
    return config_home() / "autostart" / AUTOSTART_NAME


def set_autostart(name, enabled):
    """Create or remove the start-at-login file (starts in the tray)."""
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(AUTOSTART_TEXT.format(
        name=name, command=launch_command("gpu_dashboard")))
