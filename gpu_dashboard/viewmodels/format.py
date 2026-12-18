"""VIEWMODEL: turning numbers into the text a person reads."""


def number(words, value, digits=0):
    """Return `value` with thousands separators, or the "none" mark."""
    if value is None:
        return words.t("value.none")
    return f"{value:,.{digits}f}"


def with_unit(words, value, unit_key):
    """Return a number followed by its unit, e.g. "46 °C"."""
    if value is None:
        return words.t("value.none")
    digits = 1 if isinstance(value, float) and value < 100 else 0
    return words.t("value.with_unit", value=number(words, value, digits),
                   unit=words.t(unit_key))


def joined(words, parts):
    """Return the non-empty `parts` joined by the list separator."""
    return words.t("list.separator").join(p for p in parts if p)
