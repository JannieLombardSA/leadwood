"""Tests for the language files and the language choice."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from gpu_dashboard.models.language import (
    SYSTEM, available_languages, load_choice, save_choice, system_language,
)
from gpu_dashboard.services.words import LANG_DIR, Words

# A placeholder in the words, e.g. "{value}".
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _read(name):
    """Read one file from the language folder.

    Arguments:
    name -- the file name

    Returns:
    Its contents.
    """
    with open(LANG_DIR / name, encoding="utf-8") as handle:
        return json.load(handle)


class LanguageFileTests(unittest.TestCase):
    """Every translation must match the English words file."""

    def test_same_keys_and_placeholders(self):
        """Each language has every key, with the same placeholders."""
        english = _read("en-GB.json")
        for code in available_languages(LANG_DIR):
            words = _read(code + ".json")
            self.assertEqual(set(words), set(english), code)
            for key, text in english.items():
                self.assertEqual(set(PLACEHOLDER.findall(words[key])),
                                 set(PLACEHOLDER.findall(text)),
                                 f"{code}: {key}")

    def test_release_notes_cover_the_same_versions(self):
        """Each language has notes for the same versions as English."""
        english = _read("whats-new.en-GB.json")
        for code in available_languages(LANG_DIR):
            notes = _read(f"whats-new.{code}.json")
            self.assertEqual(set(notes), set(english), code)

    def test_numbers_follow_the_language(self):
        """Afrikaans writes "1 785,5"; English writes "1,785.5"."""
        self.assertEqual(Words("af-ZA").number(1785.5, 1), "1 785,5")
        self.assertEqual(Words("en-GB").number(1785.5, 1), "1,785.5")


class LanguageChoiceTests(unittest.TestCase):
    """The saved choice and the computer's language."""

    def test_system_language_matching(self):
        """Locale names map to the nearest words file."""
        available = ["af-ZA", "en-GB"]
        self.assertEqual(system_language(available, {"LANG": "af_ZA.UTF-8"}),
                         "af-ZA")
        self.assertEqual(system_language(available, {"LANG": "en_US.UTF-8"}),
                         "en-GB")
        self.assertEqual(system_language(available, {"LANG": "C"}), "en-GB")
        self.assertEqual(system_language(available, {"LANGUAGE": "af:en"}),
                         "af-ZA")

    def test_choice_round_trip(self):
        """A saved choice reads back; no file means SYSTEM."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "language.json"
            self.assertEqual(load_choice(path), SYSTEM)
            save_choice("af-ZA", path)
            self.assertEqual(load_choice(path), "af-ZA")


if __name__ == "__main__":
    unittest.main()
