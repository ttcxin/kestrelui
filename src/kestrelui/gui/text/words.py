"""Default Unicode 16 UAX #29 word boundaries."""

from kestrelui._lazy import exports as _exports
from ._properties import _deferred_lookup
from .graphemes import _pictographic

__getattr__, __dir__ = _exports(
    globals(), aliases={"_data": ("._data.segmentation", None)},
)

_word = _deferred_lookup("segmentation", "WORD")
_NEWLINE = {"Newline", "CR", "LF"}
_IGNORE = {"Extend", "Format", "ZWJ"}
_LETTER = {"ALetter", "Hebrew_Letter"}
_MID_LETTER = {"MidLetter", "MidNumLet", "Single_Quote"}
_MID_NUMBER = {"MidNum", "MidNumLet", "Single_Quote"}
_WORD = _LETTER | {"Numeric", "Katakana"}
_EXTENDED = _WORD | {"ExtendNumLet"}
_RI = "Regional_Indicator"


def word_boundaries(text: str) -> tuple[int, ...]:
    """Return word boundaries, including endpoints and between ideographs."""
    if not text:
        return (0,)
    points = list(map(ord, text))
    kinds = list(map(_word, points))
    significant = [i for i, kind in enumerate(kinds) if kind not in _IGNORE]
    significant.append(len(text))
    kinds.extend(("", ""))
    breaks = [0]
    position = 0
    ri_count = int(kinds[0] == _RI)
    for i in range(1, len(text)):
        before, after = kinds[i - 1], kinds[i]
        preceding_ri = ri_count
        if after not in _IGNORE:
            ri_count = ri_count + 1 if after == _RI else 0
        if before == "CR" and after == "LF":  # WB3
            continue
        if before in _NEWLINE or after in _NEWLINE:  # WB3a–b
            breaks.append(i)
            continue
        if before == "ZWJ" and _pictographic(points[i]):  # WB3c
            continue
        if before == after == "WSegSpace":  # WB3d
            continue
        if after in _IGNORE:  # WB4
            continue
        while significant[position] < i:
            position += 1
        before = kinds[significant[position - 1]] if position else ""
        earlier = kinds[significant[position - 2]] if position >= 2 else ""
        later = kinds[significant[position + 1]]
        no_break = (
            before in _LETTER and after in _LETTER  # WB5
            or before in _LETTER and after in _MID_LETTER and later in _LETTER  # WB6
            or earlier in _LETTER and before in _MID_LETTER and after in _LETTER  # WB7
            or before == "Hebrew_Letter" and after == "Single_Quote"  # WB7a
            or before == "Hebrew_Letter" and after == "Double_Quote" and later == "Hebrew_Letter"
            or earlier == "Hebrew_Letter" and before == "Double_Quote" and after == "Hebrew_Letter"
            or before == after == "Numeric"  # WB8
            or before in _LETTER and after == "Numeric"  # WB9
            or before == "Numeric" and after in _LETTER  # WB10
            or earlier == "Numeric" and before in _MID_NUMBER and after == "Numeric"  # WB11
            or before == "Numeric" and after in _MID_NUMBER and later == "Numeric"  # WB12
            or before == after == "Katakana"  # WB13
            or before in _EXTENDED and after == "ExtendNumLet"  # WB13a
            or before == "ExtendNumLet" and after in _WORD  # WB13b
            or before == after == _RI and preceding_ri % 2  # WB15–16
        )
        if not no_break:
            breaks.append(i)
    breaks.append(len(text))
    return tuple(breaks)
