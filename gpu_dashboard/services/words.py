"""SERVICE: the one words file.

Every sentence a person reads is in resources/lang/<language>.json and
is found by its key. A translation is a copy of that file.
"""

import json
import logging
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent.parent / "resources" / "lang"
DEFAULT_LANGUAGE = "en-GB"
LOG = logging.getLogger(__name__)


class Words:
    """Looks up the words a person reads, by key."""

    def __init__(self, language=DEFAULT_LANGUAGE):
        """Load the words file for `language`."""
        path = LANG_DIR / (language + ".json")
        with open(path, encoding="utf-8") as handle:
            self._words = json.load(handle)

    def t(self, key, **values):
        """Return the words for `key` with any {name} parts filled in."""
        text = self._words.get(key)
        if text is None:
            LOG.warning("Missing words key: %s", key)
            return key
        return text.format(**values) if values else text

    def message(self, message):
        """Return the words for a model Message (key plus values)."""
        return self.t(message.key, **message.params())

    def keys(self):
        """Return every key in the words file."""
        return set(self._words)
