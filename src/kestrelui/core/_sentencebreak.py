"""Default sentence boundaries from Unicode 16 UAX #29."""

from kestrelui.gui.text._data import segmentation as _data
from kestrelui.gui.text._properties import _lookup

_sentence = _lookup(_data.SENTENCE_STARTS, _data.SENTENCE_VALUES)
_PARAGRAPH = {"Sep", "CR", "LF"}
_IGNORE = {"Format", "Extend"}
_TERMINATOR = {"STerm", "ATerm"}
_SIGNIFICANT = {"OLetter", "Upper", "Lower"} | _PARAGRAPH | _TERMINATOR


def sentence_boundaries(text):
    """Return default sentence boundaries in Python code-point offsets."""
    if not text:
        return (0,)
    kinds, positions = [], []
    for index, char in enumerate(text):
        kind = _sentence(ord(char))
        if kind in _IGNORE and kinds and kinds[-1] not in _PARAGRAPH:
            continue
        kinds.append(kind)
        positions.append(index)

    # Precompute the significant lookahead needed after an ambiguous stop.
    next_significant = [""] * len(kinds)
    following = ""
    for index in range(len(kinds) - 1, -1, -1):
        if kinds[index] in _SIGNIFICANT:
            following = kinds[index]
        next_significant[index] = following

    result = [0]
    terminator = kinds[0] if kinds[0] in _TERMINATOR else ""
    after_space = False
    for index in range(1, len(kinds)):
        before, after = kinds[index - 1], kinds[index]
        earlier = kinds[index - 2] if index >= 2 else ""
        if before in _PARAGRAPH:
            if (before, after) != ("CR", "LF"):
                result.append(positions[index])
        elif terminator:
            no_break = (
                before == "ATerm" and after == "Numeric"
                or before == "ATerm" and earlier in {"Upper", "Lower"} and after == "Upper"
                or terminator == "ATerm" and next_significant[index] == "Lower"
                or after in _TERMINATOR | {"SContinue", "Sp"} | _PARAGRAPH
                or after == "Close" and not after_space
            )
            if not no_break:
                result.append(positions[index])

        if after in _TERMINATOR:
            terminator, after_space = after, False
        elif after == "Sp":
            after_space = True
        elif after != "Close" or after_space:
            terminator, after_space = "", False
    result.append(len(text))
    return tuple(result)
