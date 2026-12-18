"""MODEL: installing the GPU Dashboard widget on the KDE Plasma panel.

The widget (resources/plasmoid) is plain QML. It runs the panel reader
every few seconds and shows its text. Widgets a person adds themselves
live in ~/.local/share/plasma/plasmoids, so no password is needed.
Adding it to the panel uses Plasma's own scripting over D-Bus.
"""

import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from .system import run

WIDGET_ID = "io.github.jannielombardsa.gpudashboard"
TEMPLATE = Path(__file__).resolve().parent.parent / "resources" / "plasmoid"
QML_FILE = Path("contents") / "ui" / "main.qml"
MIN_INTERVAL_MS = 2000
DBUS_ADD = (
    "var found = false;"
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ found = true; }} }}); }});"
    "if (!found && panels().length > 0) {{ panels()[0].addWidget('{id}'); }}"
)
DBUS_REMOVE = (
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ w.remove(); }} }}); }});"
)


@dataclass(frozen=True)
class WidgetCommands:
    """What the widget runs: the reader, the app, and how often."""

    reader: str
    opener: str
    interval_ms: int


class PlasmaWidget:
    """Installs, adds and removes the Plasma panel widget."""

    def __init__(self, runner=run):
        """Use `runner` to run commands (tests pass a fake one)."""
        self._run = runner

    def is_installed(self):
        """Return True when the widget is installed for this person."""
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-s",
                            WIDGET_ID])
        return result.returncode == 0

    def install(self, commands):
        """Install or upgrade the widget; return True on success."""
        action = "-u" if self.is_installed() else "-i"
        with tempfile.TemporaryDirectory(prefix="gpu-dashboard-") as tmp:
            package = Path(tmp) / WIDGET_ID
            shutil.copytree(TEMPLATE, package)
            qml = package / QML_FILE
            qml.write_text(fill_template(qml.read_text(), commands))
            stamp_version(package / "metadata.json")
            result = self._run(["kpackagetool6", "-t", "Plasma/Applet",
                                action, str(package)])
        return result.returncode == 0

    def add_to_panel(self):
        """Put the widget on the first panel; return True on success."""
        return self._evaluate(DBUS_ADD.format(id=WIDGET_ID))

    def remove(self):
        """Take the widget off every panel and uninstall it."""
        self._evaluate(DBUS_REMOVE.format(id=WIDGET_ID))
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-r",
                            WIDGET_ID])
        return result.returncode == 0

    def _evaluate(self, script):
        """Run a Plasma desktop script; return True on success.

        --print-reply waits for Plasma's answer, so a script Plasma
        refuses is reported as a failure, not taken as done.
        """
        result = self._run([
            "dbus-send", "--session", "--print-reply",
            "--dest=org.kde.plasmashell", "/PlasmaShell",
            "org.kde.PlasmaShell.evaluateScript", "string:" + script])
        return result.returncode == 0


def fill_template(text, commands):
    """Return the widget's QML with the commands filled in."""
    interval = max(MIN_INTERVAL_MS, commands.interval_ms)
    return (text.replace("@READER@", json.dumps(commands.reader))
            .replace("@OPENER@", json.dumps(commands.opener))
            .replace("@INTERVAL@", str(interval)))


def stamp_version(path):
    """Give the widget the app's version, so Plasma sees upgrades."""
    data = json.loads(path.read_text())
    data["KPlugin"]["Version"] = __version__
    path.write_text(json.dumps(data, indent=2))
