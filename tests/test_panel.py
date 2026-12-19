"""Tests for the panel widget: choices, reading text and Plasma steps."""

import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models.desktop_entry import MenuWords, refresh_entry
from gpu_dashboard.models.panel import (
    DEFAULT_FIGURES, PanelConfig, load_config, save_config,
)
from gpu_dashboard.models.plasma_widget import (
    TEMPLATE, WIDGET_ID, PlasmaWidget, WidgetCommands, fill_template,
)
from gpu_dashboard.viewmodels.panel_text import PanelSources, panel_reading
from tests.fixtures import FakeRunner, ok
from tests.test_viewmodels import WORDS, card

COMMANDS = WidgetCommands("env PYTHONPATH=/x python3 -m reader",
                          "env PYTHONPATH=/x python3 -m app", 500)


class PanelConfigTest(unittest.TestCase):
    """Saving and loading the panel choices."""

    def test_round_trip_drops_unknown_figures(self):
        """Saved choices come back; unknown figure names are dropped."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "panel.json"
            save_config(PanelConfig(("temp", "bogus", "power"), "x"), path)
            self.assertEqual(load_config(path),
                             PanelConfig(("temp", "power"), "x"))

    def test_missing_file_gives_defaults(self):
        """No settings file means the default figures."""
        config = load_config("/nonexistent/panel.json")
        self.assertEqual(config.figures, DEFAULT_FIGURES)


class PanelReadingTest(unittest.TestCase):
    """The words the panel shows."""

    def test_chosen_figures_in_order(self):
        """Only the chosen figures appear, in the panel's order."""
        gpu = card(temp=46, util_gpu=37, power=12.3)
        reading = panel_reading(WORDS, PanelSources((gpu,)),
                                PanelConfig(("temp", "util"), ""))
        self.assertEqual(reading.text, "46 °C · 37 %")
        self.assertEqual(reading.level, "good")
        self.assertIn("Temperature: 46 °C", reading.tooltip)

    def test_figure_the_card_lacks_is_left_off_the_panel(self):
        """A figure the card can't report shows as a dash only on hover."""
        gpu = card(temp=50, fan=None)
        reading = panel_reading(WORDS, PanelSources((gpu,)),
                                PanelConfig(("temp", "fan"), ""))
        self.assertEqual(reading.text, "50 °C")
        self.assertIn("Fan: –", reading.tooltip)

    def test_no_card(self):
        """No card gives a plain sentence, not an error."""
        reading = panel_reading(WORDS, PanelSources(), PanelConfig())
        self.assertEqual(reading.text, WORDS.t("panel.no_card"))


class PlasmaWidgetTest(unittest.TestCase):
    """Installing the KDE Plasma widget."""

    def test_template_has_every_placeholder_filled(self):
        """The QML has no placeholders left and a safe update interval."""
        qml = (TEMPLATE / "contents" / "ui" / "main.qml").read_text()
        filled = fill_template(qml, COMMANDS)
        for marker in ("@READER@", "@OPENER@", "@INTERVAL@"):
            self.assertNotIn(marker, filled)
        self.assertIn("interval: 2000", filled)

    def test_install_then_add(self):
        """A new widget is installed with -i, then added over D-Bus."""
        runner = FakeRunner({("kpackagetool6", "-t", "Plasma/Applet", "-i"):
                             ok(""), ("dbus-send",): ok("")})
        widget = PlasmaWidget(runner)
        self.assertTrue(widget.install(COMMANDS))
        self.assertTrue(widget.add_to_panel())
        self.assertEqual(runner.calls[1][3], "-i")
        self.assertIn(WIDGET_ID, runner.calls[-1][-1])

    def test_installed_widget_is_upgraded(self):
        """An installed widget is upgraded with -u."""
        runner = FakeRunner({("kpackagetool6", "-t", "Plasma/Applet", "-"):
                             ok("")})
        PlasmaWidget(runner).install(COMMANDS)
        self.assertEqual(runner.calls[1][3], "-u")


class MenuEntryTest(unittest.TestCase):
    """The application-menu entry after an update."""

    def test_old_name_is_replaced_once(self):
        """An old entry is rewritten; an up-to-date one is left alone."""
        words = MenuWords("GPU Dashboard", "Graphics card monitor", "See")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "gpu-dashboard.desktop"
            path.write_text("[Desktop Entry]\nName=GPU Dashboard for NVIDIA\n")
            self.assertTrue(refresh_entry(words, "/app", path))
            self.assertIn("Name=GPU Dashboard\n", path.read_text())
            self.assertFalse(refresh_entry(words, "/app", path))


if __name__ == "__main__":
    unittest.main()
