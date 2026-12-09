"""Ordering helpers for native role values."""


def sort_key(value, insensitive=False):
    """Provide ordering across empty, numeric and textual cells."""
    if value is None:
        return 2, ""
    if isinstance(value, (int, float)):
        return 0, value
    text = str(value)
    return 1, text.casefold() if insensitive else text
