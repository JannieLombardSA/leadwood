"""SERVICE: the one words file.

Every sentence a person reads is in resources/lang/<language>.json and
is found by its key. A translation is a copy of that file; anything it
doesn't have yet is shown in English rather than as a blank.

Numbers are written the language's way too: "1,785.5" in English,
"1 785,5" in Afrikaans (the separators are in the words file).
"""

import json
import logging
from pathlib import Path

from ..models.language import resolve_language

LANG_DIR = Path(__file__).resolve().parent.parent / "resources" / "lang"
# British English, as the project's writing standard asks; also what a
# translation falls back on for anything it is missing.
DEFAULT_LANGUAGE = "en-GB"
LOG = logging.getLogger(__name__)


class Words:
    """Looks up the words a person reads, by key."""

    def __init__(self, language=None):
        """Load the words for a language.

        Arguments:
        language -- e.g. "af-ZA"; by default the person's choice in
                    Settings, or the computer's language
        """
        self.language = language or resolve_language(LANG_DIR)
        self._words = _load(DEFAULT_LANGUAGE)
        if self.language != DEFAULT_LANGUAGE:
            # The translation's words replace the English ones; keys it
            # doesn't have keep their English words.
            self._words.update(_load(self.language))

    def t(self, key, **values):
        """Look up the words for a key ("t" for "text", kept short
        because it is used everywhere).

        Arguments:
        key -- e.g. "tile.temp.title"
        **values -- parts to fill in, e.g. value=97 for "{value} °C"

        Returns:
        The finished words.
        """
        text = self._words.get(key)
        # A missing key shows the key itself instead of crashing, and
        # is logged so it can be fixed; the standard checker also
        # refuses missing keys before a release.
        if text is None:
            LOG.warning("Missing words key: %s", key)
            return key
        return text.format(**values) if values else text

    def number(self, value, digits=0):
        """Write a number the language's way.

        Arguments:
        value -- the number
        digits -- how many decimals to show

        Returns:
        e.g. "1,785.5" in English, "1 785,5" in Afrikaans.
        """
        # Python writes "1,785.5"; swap in the language's separators.
        # A placeholder keeps the two swaps from mixing up.
        text = f"{value:,.{digits}f}"
        return (text.replace(",", "\0").replace(".", self.t("number.decimal"))
                .replace("\0", self.t("number.group")))

    def release_notes(self, version):
        """Read the short release notes for one version.

        They live in their own file next to the words file,
        whats-new.<language>.json, so the notes can be written and
        translated without touching the code.

        Arguments:
        version -- e.g. "0.3.4"

        Returns:
        The note lines, or an empty list when that version has none
        (or the file is missing).
        """
        for language in (self.language, DEFAULT_LANGUAGE):
            notes = _load_json(LANG_DIR / f"whats-new.{language}.json")
            if notes.get(version):
                return list(notes[version])
        return []

    def message(self, message):
        """Look up the words for a Message from a model.

        Arguments:
        message -- a Message (a words key plus its values)

        Returns:
        The finished words.
        """
        return self.t(message.key, **message.params())

    def keys(self):
        """List the words file's keys (used by the tests).

        Returns:
        A set of every key.
        """
        return set(self._words)


def _load(language):
    """Read one language's words file.

    Arguments:
    language -- e.g. "af-ZA"

    Returns:
    Its words as a dict; empty (with a warning in the log) if the
    file can't be read, so the English words are used instead.
    """
    return _load_json(LANG_DIR / (language + ".json"))


def _load_json(path):
    """Read a JSON file of words or notes.

    Arguments:
    path -- the file

    Returns:
    Its contents, or an empty dict if it is missing or damaged.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        LOG.warning("Words file not readable: %s", path)
        return {}
