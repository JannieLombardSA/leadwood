"""VIEWMODEL: turning numbers into the text a person reads."""


def number(words, value, digits=0):
    """Write a number for people to read.

    Arguments:
    words -- the Words service
    value -- the number, or None
    digits -- how many decimals to show

    Returns:
    The number with the language's separators (e.g. "4,096" in
    English, "4 096" in Afrikaans), or the
    "no value" mark (a dash) when it is None.
    """
    if value is None:
        return words.t("value.none")
    return words.number(value, digits)


def with_unit(words, value, unit_key):
    """Write a number with its unit.

    Arguments:
    words -- the Words service
    value -- the number, or None
    unit_key -- the unit's words key, e.g. "unit.celsius"

    Returns:
    e.g. "46 °C", or the "no value" mark.
    """
    if value is None:
        return words.t("value.none")
    # Small decimals keep one decimal place ("7.5 W"); large ones are
    # rounded ("120 W"), where the decimal adds nothing.
    digits = 1 if isinstance(value, float) and value < 100 else 0
    return words.t("value.with_unit", value=number(words, value, digits),
                   unit=words.t(unit_key))


def joined(words, parts):
    """Join short phrases into one line.

    Arguments:
    words -- the Words service
    parts -- phrases; empty ones and False are skipped, so callers can
             write `condition and phrase` for optional parts

    Returns:
    The phrases joined by the words file's separator (" · ").
    """
    return words.t("list.separator").join(p for p in parts if p)
