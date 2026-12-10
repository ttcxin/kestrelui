"""Default Unicode 16 UAX #14 line-break opportunities."""

from kestrelui._lazy import exports as _exports
from ._properties import _deferred_lookup

__getattr__, __dir__ = _exports(
    globals(), aliases={"_data": ("._data.linebreak", None)},
)

_line = _deferred_lookup("linebreak", "LINE")
_wide = _deferred_lookup("linebreak", "EAST_ASIAN")
_quotes = _deferred_lookup("linebreak", "QUOTES")
_unassigned_emoji = _deferred_lookup("linebreak", "UNASSIGNED_EMOJI")
_HARD = {"BK", "CR", "LF", "NL"}
_NO_BASE = _HARD | {"SP", "ZW"}
_INITIAL_QUOTE = _NO_BASE | {"", "OP", "QU", "GL"}
_FINAL_QUOTE = _NO_BASE | {"", "GL", "WJ", "CL", "QU", "CP", "EX", "IS", "SY"}
_INITIAL_HYPHEN = _NO_BASE | {"", "CB", "GL"}
_ALPHA = {"AL", "HL"}
_PREFIX_POSTFIX = {"PR", "PO"}
_IDEO = {"ID", "EB", "EM"}
_HANGUL = {"JL", "JV", "JT", "H2", "H3"}
_AKSARA = {"AK", "AS"}
_CLOSE = {"CL", "CP"}


def line_breaks(text: str) -> tuple[int, ...]:
    """Return allowed and mandatory break indices, excluding the start."""
    if not text:
        return ()
    points = list(map(ord, text))
    raw = list(map(_line, points))
    # LB9–10: keep only bases for contextual rules, retaining original
    # boundaries for LB4–8a and the code point of each effective base.
    kinds, bases, effective = [""], [0], [0] * len(text)
    for i, (cp, kind) in enumerate(zip(points, raw)):
        if kind not in {"CM", "ZWJ"} or kinds[-1] in _NO_BASE or not kinds[-1]:
            unbased_mark = kind in {"CM", "ZWJ"}
            kinds.append("AL" if unbased_mark else kind)
            bases.append(0x41 if unbased_mark else cp)
        effective[i] = len(kinds) - 1
    kinds.extend(("", ""))
    bases.extend((0, 0))

    # Context before spaces, runs of numeric punctuation, and RI parity.
    nonspace, numeric, regional = [0], [False], [0]
    for i, kind in enumerate(kinds[1:-2], 1):
        nonspace.append(nonspace[-1] if kind == "SP" else i)
        numeric.append(kind == "NU" or kind in {"SY", "IS"} and numeric[-1])
        regional.append(regional[-1] + 1 if kind == "RI" else 0)

    result = []
    for i in range(1, len(text)):
        p, q = effective[i - 1], effective[i]
        before, after = raw[i - 1], raw[i]
        if before == "CR" and after == "LF":  # LB5
            continue
        if before in _HARD:  # LB4–5
            result.append(i)
        elif after in _NO_BASE:  # LB6–7
            continue
        elif kinds[nonspace[p]] == "ZW":  # LB8
            result.append(i)
        elif before != "ZWJ" and p != q and _break_between(
            p, q, kinds, bases, nonspace[p], numeric, regional[p]
        ):  # LB8a–9
            result.append(i)
    result.append(len(text))  # LB3
    return tuple(result)


def _break_between(p, q, kinds, bases, nonspace, numeric, regional):
    a, b = kinds[p], kinds[q]
    prev, following = kinds[p - 1], kinds[q + 1]
    last = kinds[nonspace]
    if a == "WJ" or b == "WJ" or a == "GL" or b == "GL" and a not in {"SP", "BA", "HY"}:
        return False  # LB11–12a
    if b in {"CL", "CP", "EX", "SY"} or last == "OP":
        return False  # LB13–14
    if last == "QU" and _quotes(bases[nonspace]) == "Pi" and kinds[nonspace - 1] in _INITIAL_QUOTE:
        return False  # LB15a
    if b == "QU" and _quotes(bases[q]) == "Pf" and following in _FINAL_QUOTE:
        return False  # LB15b
    if b == "IS":
        return a == "SP" and following == "NU"  # LB15c–d
    if last in _CLOSE and b == "NS" or last == b == "B2":
        return False  # LB16–17
    if a == "SP":
        return True  # LB18
    if b == "QU" and (
        _quotes(bases[q]) != "Pi" or not (_wide(bases[p]) and _wide(bases[q + 1]))
    ):
        return False  # LB19–19a
    if a == "QU" and (
        _quotes(bases[p]) != "Pf" or not (_wide(bases[p - 1]) and _wide(bases[q]))
    ):
        return False
    if a == "CB" or b == "CB":
        return True  # LB20
    if b == "AL" and (a == "HY" or bases[p] == 0x2010) and prev in _INITIAL_HYPHEN:
        return False  # LB20a
    if b in {"BA", "HY", "NS"} or a == "BB":
        return False  # LB21
    if prev == "HL" and b != "HL" and (a == "HY" or a == "BA" and not _wide(bases[p])):
        return False  # LB21a
    if a == "SY" and b == "HL" or b == "IN":
        return False  # LB21b–22
    if (
        a in _ALPHA and b == "NU" or a == "NU" and b in _ALPHA
        or a == "PR" and b in _IDEO or a in _IDEO and b == "PO"
        or a in _ALPHA and b in _PREFIX_POSTFIX or a in _PREFIX_POSTFIX and b in _ALPHA
    ):
        return False  # LB23–24
    if b in _PREFIX_POSTFIX and numeric[p - (a in _CLOSE)]:
        return False  # LB25
    if a in _PREFIX_POSTFIX and b == "OP" and (
        following == "NU" or following == "IS" and kinds[q + 2] == "NU"
    ):
        return False
    if b == "NU" and (a in {"PO", "PR", "HY", "IS"} or numeric[p]):
        return False
    if (
        a == "JL" and b in {"JL", "JV", "H2", "H3"}
        or a in {"JV", "H2"} and b in {"JV", "JT"}
        or a in {"JT", "H3"} and b == "JT"
        or a in _HANGUL and b == "PO" or a == "PR" and b in _HANGUL
    ):
        return False  # LB26–27
    if a in _ALPHA and b in _ALPHA:
        return False  # LB28
    aksara_a = a in _AKSARA or bases[p] == 0x25CC
    aksara_b = b in _AKSARA or bases[q] == 0x25CC
    if (
        a == "AP" and aksara_b
        or aksara_a and b in {"VF", "VI"}
        or a == "VI" and (prev in _AKSARA or bases[p - 1] == 0x25CC)
        and (b == "AK" or bases[q] == 0x25CC)
        or aksara_a and aksara_b and following == "VF"
    ):
        return False  # LB28a
    if a == "IS" and b in _ALPHA:
        return False  # LB29
    if (
        (a in _ALPHA or a == "NU") and b == "OP" and not _wide(bases[q])
        or a == "CP" and not _wide(bases[p]) and (b in _ALPHA or b == "NU")
    ):
        return False  # LB30
    if a == b == "RI" and regional % 2:
        return False  # LB30a
    if b == "EM" and (a == "EB" or _unassigned_emoji(bases[p])):
        return False  # LB30b
    return True  # LB31
