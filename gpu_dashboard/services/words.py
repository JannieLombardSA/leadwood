"""SERVICE: the one words file.

Every sentence a person reads is in resources/lang/<language>.json and
is found by its key. A translation is a copy of that file.
"""

import json
import logging
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent.parent / "resources" / "lang"
# British English, as the project's writing standard asks.
DEFAULT_LANGUAGE = "en-GB"
LOG = logging.getLogger(__name__)


class Words:
    """Looks up the words a person reads, by key."""

    def __init__(self, language=DEFAULT_LANGUAGE):
        """Load a words file.

        Arguments:
        language -- the file's name without .json, e.g. "en-GB"
        """
        self._language = language
        path = LANG_DIR / (language + ".json")
        with open(path, encoding="utf-8") as handle:
            self._words = json.load(handle)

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
        path = LANG_DIR / f"whats-new.{self._language}.json"
        try:
            with open(path, encoding="utf-8") as handle:
                notes = json.load(handle)
        except (OSError, ValueError):
            LOG.warning("Release notes not readable: %s", path)
            return []
        return list(notes.get(version, []))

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
