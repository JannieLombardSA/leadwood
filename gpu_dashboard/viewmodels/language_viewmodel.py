"""VIEWMODEL: the Language choice in Settings.

The list shows "same as the computer" first, then every language that
has a words file, each in its own language ("English", "Afrikaans"),
so a person can always find theirs. A change takes effect the next
time the app starts; the panel widget follows it at its next reading.
"""

from ..models.language import (
    SYSTEM, available_languages, load_choice, save_choice, system_language,
)
from ..services.words import LANG_DIR, Words


class LanguageViewModel:
    """Lists the languages and saves the person's choice."""

    def __init__(self, context):
        """Set up the choice.

        Arguments:
        context -- the shared AppContext (for the words)
        """
        self._w = context.words
        self._available = available_languages(LANG_DIR)

    def choices(self):
        """List the choices for the Language drop-down.

        Returns:
        A list of (choice, words): SYSTEM first, named with the
        computer's language, then one entry per language in its own
        name.
        """
        computer = system_language(self._available)
        entries = [(SYSTEM, self._w.t("settings.language_system",
                                      name=_own_name(computer)))]
        return entries + [(code, _own_name(code))
                          for code in self._available]

    def current(self):
        """Give the saved choice.

        Returns:
        A language code, or SYSTEM.
        """
        return load_choice()

    def set_choice(self, choice):
        """Save a new choice (used from the next start).

        Arguments:
        choice -- a language code, or SYSTEM
        """
        save_choice(choice)


def _own_name(code):
    """Name a language in that language itself.

    Arguments:
    code -- e.g. "af-ZA"

    Returns:
    e.g. "Afrikaans", from that language's own words file.
    """
    return Words(code).t("language.name")
