"""Tests for what the ViewModels make of the figures (no window)."""

import unittest

from gpu_dashboard.models.gpu_types import GpuInfo, Thresholds
from gpu_dashboard.services.words import Words
from gpu_dashboard.viewmodels.details import build_details, display_name
from gpu_dashboard.viewmodels.tiles import TileBuilder, temperature_status

WORDS = Words("en-GB")
EMPTY_HISTORY = {f: () for f in ("temp", "util", "memory", "power",
                                 "clock", "fan")}


def card(**figures):
    """Make a pretend GTX 1650 reading.

    Arguments:
    **figures -- GpuInfo fields to set or change

    Returns:
    The GpuInfo.
    """
    base = {"slot": "0000:01:00.0", "vendor": "nvidia",
            "name": "NVIDIA GeForce GTX 1650", "kernel_driver": "nvidia",
            "live": True}
    base.update(figures)
    return GpuInfo(**base)


class TileTests(unittest.TestCase):
    """The Overview tiles."""

    def test_temperature_levels_have_words(self):
        """Every level carries a word, not just a colour."""
        status = temperature_status(WORDS, 95, 97)
        self.assertEqual((status.level, status.label), ("warning", "Hot"))
        self.assertEqual(temperature_status(WORDS, 97, 97).level,
                         "critical")

    def test_missing_figure_says_why(self):
        """A figure the card can't give becomes a muted, explained tile."""
        gpu = card(fan=None, unavailable=(("fan", "tile.fan.laptop"),))
        tiles = TileBuilder(WORDS, gpu, EMPTY_HISTORY)
        fan = tiles.fan()
        self.assertFalse(fan.available)
        self.assertEqual(fan.caption, WORDS.t("tile.fan.laptop"))

    def test_shared_memory_tile(self):
        """Built-in graphics say they share the computer's memory."""
        tiles = TileBuilder(WORDS, card(vendor="intel", shared_memory=True),
                            EMPTY_HISTORY)
        self.assertEqual(tiles.memory().caption,
                         WORDS.t("tile.memory.shared"))

    def test_no_capital_titles(self):
        """Tile titles are in sentence case (no all-capitals)."""
        tiles = TileBuilder(WORDS, card(temp=50,
                                        thresholds=Thresholds(97)),
                            EMPTY_HISTORY)
        title = tiles.temperature().title
        self.assertNotEqual(title, title.upper())


class DetailsTests(unittest.TestCase):
    """The Details page."""

    def test_empty_rows_are_left_out(self):
        """An Intel chip doesn't get a page of empty rows."""
        groups = build_details(WORDS, card(vendor="intel", clk_gr=350,
                                           shared_memory=True), "")
        titles = [g.title for g in groups]
        self.assertNotIn(WORDS.t("details.power"), titles)

    def test_vendor_name_added_once(self):
        """The make is put in front of the name only if missing."""
        self.assertEqual(display_name(WORDS, card()),
                         "NVIDIA GeForce GTX 1650")
        self.assertEqual(display_name(WORDS, card(vendor="amd",
                                                  name="Radeon RX 6600")),
                         "AMD Radeon RX 6600")


if __name__ == "__main__":
    unittest.main()
