"""MODEL: which language the app speaks.

Each language is one words file in resources/lang (en-GB.json,
af-ZA.json ...); adding a file adds a language, with no code change.
The person can choose one in Settings, or leave it on "same as the
computer", which follows the desktop's language setting.

The choice is kept in its own small file (not Qt's settings file), so
the panel widget's reader, which loads no Qt, speaks the same language
as the app.
"""

import json
import os
import re

from .panel import config_home

DEFAULT_LANGUAGE = "en-GB"
SYSTEM = "system"          # the saved choice "follow the computer"
CHOICE_FILE = "language.json"
# A words file's name: two letters, a dash, two capitals, ".json",
# e.g. "af-ZA.json" (release-note files like "whats-new.af-ZA.json"
# don't match).
_WORDS_FILE = re.compile(r"^([a-z]{2})-([A-Z]{2})\.json$")
# The environment settings that name the desktop's language, most
# specific first (the same order programs normally use).
LOCALE_VARIABLES = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


def available_languages(lang_dir):
    """List the languages that have a words file.

    Arguments:
    lang_dir -- the folder of words files

    Returns:
    Their codes, sorted, e.g. ["af-ZA", "en-GB"].
    """
    return sorted(f"{m.group(1)}-{m.group(2)}"
                  for m in map(_WORDS_FILE.match, os.listdir(lang_dir))
                  if m)


def system_language(available, environ=None):
    """Find the computer's language among the available ones.

    Arguments:
    available -- the language codes that have a words file
    environ -- the environment (tests pass their own); by default the
               real one

    Returns:
    The best match: the same language and country ("af_ZA.UTF-8" ->
    "af-ZA"), else the same language in another country, else English.
    """
    env = os.environ if environ is None else environ
    for variable in LOCALE_VARIABLES:
        # LANGUAGE can list several, separated by ":" ("af:en_GB").
        for wanted in env.get(variable, "").split(":"):
            match = _best_match(wanted, available)
            if match:
                return match
    return DEFAULT_LANGUAGE


def _best_match(locale_name, available):
    """Match one locale name to a words file.

    Arguments:
    locale_name -- e.g. "af_ZA.UTF-8", "af" or "C"
    available -- the language codes that have a words file

    Returns:
    The matching code, or '' when none matches.
    """
    # "af_ZA.UTF-8@euro" -> "af-ZA"; "af" stays "af"
    base = locale_name.split(".")[0].split("@")[0].replace("_", "-")
    if base in available:
        return base
    language = base.split("-")[0].lower()
    return next((code for code in available
                 if code.split("-")[0] == language), "")


def choice_path():
    """Give the path of the saved language choice.

    Returns:
    ~/.config/gpu-dashboard/language.json
    """
    return config_home() / "gpu-dashboard" / CHOICE_FILE


def load_choice(path=None):
    """Read the saved language choice.

    Arguments:
    path -- the file (tests pass their own); by default choice_path()

    Returns:
    A language code, or SYSTEM when nothing (or nothing valid) is
    saved.
    """
    try:
        with open(path or choice_path(), encoding="utf-8") as handle:
            return str(json.load(handle).get("language", SYSTEM))
    except (OSError, ValueError, AttributeError):
        return SYSTEM


def save_choice(choice, path=None):
    """Save the language choice.

    Arguments:
    choice -- a language code, or SYSTEM
    path -- the file; by default choice_path()
    """
    target = path or choice_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"language": choice}), encoding="utf-8")


def resolve_language(lang_dir, choice=None):
    """Decide which language to use now.

    Arguments:
    lang_dir -- the folder of words files
    choice -- the saved choice; by default read from its file

    Returns:
    A language code that has a words file.
    """
    available = available_languages(lang_dir)
    saved = load_choice() if choice is None else choice
    if saved in available:
        return saved
    return system_language(available)
