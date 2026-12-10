"""Default extended grapheme clusters from Unicode 16 UAX #29."""

from kestrelui._lazy import exports as _exports
from ._properties import _deferred_lookup

__getattr__, __dir__ = _exports(
    globals(), aliases={"_data": ("._data.segmentation", None)},
)

_grapheme = _deferred_lookup("segmentation", "GRAPHEME")
_indic = _deferred_lookup("segmentation", "INDIC")
_pictographic = _deferred_lookup("segmentation", "PICTOGRAPHIC")
_CONTROL = {"CR", "LF", "Control"}


def grapheme_boundaries(text: str) -> tuple[int, ...]:
    """Return every extended grapheme boundary, including both endpoints."""
    if not text:
        return (0,)
    if text.isascii() and "\r\n" not in text:
        return tuple(range(len(text) + 1))
    points = list(map(ord, text))
    kinds = list(map(_grapheme, points))
    breaks = [0]
    ri_count = 0
    indic_link = False
    indic_base = False
    emoji_base = False
    emoji_joiner = False
    for i, (cp, kind) in enumerate(zip(points, kinds)):
        if i:
            previous = kinds[i - 1]
            if previous == "CR" and kind == "LF":  # GB3
                pass
            elif previous in _CONTROL or kind in _CONTROL:  # GB4–5
                breaks.append(i)
            elif (
                previous == "L" and kind in {"L", "V", "LV", "LVT"}  # GB6
                or previous in {"LV", "V"} and kind in {"V", "T"}  # GB7
                or previous in {"LVT", "T"} and kind == "T"  # GB8
                or kind in {"Extend", "ZWJ", "SpacingMark"} or previous == "Prepend"  # GB9–9b
                or indic_link and _indic(cp) == "Consonant"  # GB9c
                or emoji_joiner and _pictographic(cp)  # GB11
                or kind == "Regional_Indicator" and ri_count % 2  # GB12–13
            ):
                pass
            else:
                breaks.append(i)
        indic = _indic(cp)
        if indic == "Linker":
            indic_link = indic_base
        elif indic != "Extend":
            indic_base = indic == "Consonant"
            indic_link = False
        emoji_joiner = kind == "ZWJ" and emoji_base
        if kind != "Extend":
            emoji_base = _pictographic(cp)
        ri_count = ri_count + 1 if kind == "Regional_Indicator" else 0
    breaks.append(len(text))
    return tuple(breaks)
