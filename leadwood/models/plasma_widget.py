"""MODEL: installing the Leadwood widget on the KDE Plasma panel.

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

# The widget's unique name in Plasma: by convention a reversed web
# address that belongs to the author.
# The widget keeps the ID it had when the app was called GPU Dashboard:
# Plasma remembers panel widgets by ID, so a new one would drop the
# widget off everyone's panel when they update.
WIDGET_ID = "io.github.jannielombardsa.gpudashboard"
# The widget's files in the app, with placeholders still in them.
TEMPLATE = Path(__file__).resolve().parent.parent / "resources" / "plasmoid"
QML_FILE = Path("contents") / "ui" / "main.qml"
# The widget never reads more often than every 2 seconds: each reading
# starts a small Python program.
MIN_INTERVAL_MS = 2000
# Plasma desktop scripts (JavaScript) run through D-Bus. This one adds
# the widget to the first panel, unless it is on a panel already, so
# switching the setting off and on doesn't add a second copy. The
# doubled braces become single ones after str.format().
DBUS_ADD = (
    "var found = false;"
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ found = true; }} }}); }});"
    "if (!found && panels().length > 0) {{ panels()[0].addWidget('{id}'); }}"
)
# Takes the widget off every panel it is on.
DBUS_REMOVE = (
    "panels().forEach(function (p) {{ p.widgets().forEach(function (w) {{"
    " if (w.type == '{id}') {{ w.remove(); }} }}); }});"
)


@dataclass(frozen=True)
class WidgetCommands:
    """What the widget runs: the reader, the app, and how often."""

    reader: str        # command that prints one reading as JSON
    opener: str        # command that opens the app (on a click)
    interval_ms: int   # milliseconds between readings


class PlasmaWidget:
    """Installs, adds and removes the Plasma panel widget."""

    def __init__(self, runner=run):
        """Set up the installer.

        Arguments:
        runner -- runs commands (tests pass a fake one)
        """
        self._run = runner

    def is_installed(self):
        """Tell whether the widget is installed for this person.

        Returns:
        True if kpackagetool6 (Plasma's package tool) knows it.
        """
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-s",
                            WIDGET_ID])
        return result.returncode == 0

    def install(self, commands):
        """Install the widget, or upgrade it if already installed.

        The widget's files are copied to a temporary folder, the
        commands are filled in, and kpackagetool6 installs that folder
        into ~/.local/share/plasma/plasmoids.

        Arguments:
        commands -- the WidgetCommands to build into the widget

        Returns:
        True if kpackagetool6 succeeded.
        """
        action = "-u" if self.is_installed() else "-i"
        with tempfile.TemporaryDirectory(prefix="leadwood-") as tmp:
            package = Path(tmp) / WIDGET_ID
            shutil.copytree(TEMPLATE, package)
            qml = package / QML_FILE
            qml.write_text(fill_template(qml.read_text(), commands))
            stamp_version(package / "metadata.json")
            result = self._run(["kpackagetool6", "-t", "Plasma/Applet",
                                action, str(package)])
        return result.returncode == 0

    def add_to_panel(self):
        """Put the widget on the first panel.

        Returns:
        True if Plasma ran the script without an error.
        """
        return self._evaluate(DBUS_ADD.format(id=WIDGET_ID))

    def remove(self):
        """Take the widget off every panel and uninstall it.

        Returns:
        True if it was uninstalled.
        """
        self._evaluate(DBUS_REMOVE.format(id=WIDGET_ID))
        result = self._run(["kpackagetool6", "-t", "Plasma/Applet", "-r",
                            WIDGET_ID])
        return result.returncode == 0

    def _evaluate(self, script):
        """Run a Plasma desktop script.

        --print-reply waits for Plasma's answer, so a script Plasma
        refuses is reported as a failure, not taken as done.

        Arguments:
        script -- the JavaScript to run

        Returns:
        True on success.
        """
        result = self._run([
            "dbus-send", "--session", "--print-reply",
            "--dest=org.kde.plasmashell", "/PlasmaShell",
            "org.kde.PlasmaShell.evaluateScript", "string:" + script])
        return result.returncode == 0


def fill_template(text, commands):
    """Fill the commands into the widget's QML.

    json.dumps() turns each command into a correctly quoted
    JavaScript string, so quotes or backslashes in a folder name
    can't break the QML.

    Arguments:
    text -- main.qml with @READER@, @OPENER@ and @INTERVAL@ in it
    commands -- the WidgetCommands

    Returns:
    The finished QML.
    """
    interval = max(MIN_INTERVAL_MS, commands.interval_ms)
    return (text.replace("@READER@", json.dumps(commands.reader))
            .replace("@OPENER@", json.dumps(commands.opener))
            .replace("@INTERVAL@", str(interval)))


def stamp_version(path):
    """Give the widget the app's version.

    Plasma reloads a widget only when its version changes, so each app
    release must stamp its own.

    Arguments:
    path -- the widget's metadata.json
    """
    data = json.loads(path.read_text())
    data["KPlugin"]["Version"] = __version__
    path.write_text(json.dumps(data, indent=2))
