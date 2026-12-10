"""Unicode 16 bidirectional paragraph resolution and per-line reordering."""

from dataclasses import dataclass

from kestrelui._lazy import exports as _exports
from ._properties import _deferred_lookup

_class = _deferred_lookup("bidi", "BIDI")
_ISOLATES = {"LRI", "RLI", "FSI"}
_ISOLATE_FORMAT = _ISOLATES | {"PDI"}
_EMBEDDINGS = {"LRE", "RLE", "LRO", "RLO"}
_REMOVED = _EMBEDDINGS | {"PDF", "BN"}
_RESET = _ISOLATE_FORMAT | {"WS"}
_NEUTRALS = _RESET | {"ON", "S", "B"}
_RTL_OR_FORMAT = _ISOLATE_FORMAT | _REMOVED | {"R", "AL", "AN"}
_STRONG = {"L", "R", "AL"}
_NUMBER = {"AN", "EN"}


@dataclass(frozen=True, slots=True)
class BidiResult:
    """Paragraph level and implicit levels before per-line rule L1.

    None marks code points removed by X9. Original types are retained for L1.
    """

    paragraph_level: int
    levels: tuple[int | None, ...]
    types: tuple[str, ...]

    def line_levels(self, start: int = 0, end: int | None = None) -> tuple[int | None, ...]:
        """Return the levels of a logical slice after the line's L1 resets."""
        levels = list(self.levels[start:end])
        reset = True
        types = self.types[start:end]
        for i in range(len(types) - 1, -1, -1):
            if levels[i] is None:
                continue
            kind = types[i]
            if kind in {"B", "S"}:
                reset = True
                levels[i] = self.paragraph_level
            elif reset and kind in _RESET:
                levels[i] = self.paragraph_level
            else:
                reset = False
        return tuple(levels)


def mirrored_char(char: str) -> str:
    """Return the Unicode mirrored counterpart of one character if available."""
    from ._data.bidi import MIRRORING

    return chr(MIRRORING.get(ord(char), ord(char)))


def _isolate_info(types):
    """Record matching PDIs and first strong directions outside nested isolates."""
    stack = [-1]
    first = {}
    matches = {}
    for i, kind in enumerate(types):
        if kind in _ISOLATES:
            stack.append(i)
        elif kind == "PDI":
            if len(stack) > 1:
                matches[stack.pop()] = i
        elif kind in _STRONG:
            first.setdefault(stack[-1], int(kind != "L"))
    return first, matches


def _explicit(types, first, paragraph):
    stack = [(paragraph, "", False)]
    levels = [None] * len(types)
    resolved = list(types)
    overflow_isolates = overflow_embeddings = valid_isolates = 0
    for i, kind in enumerate(types):
        level, override, _ = stack[-1]
        if kind in _ISOLATES or kind in _EMBEDDINGS:  # X2–X5c
            isolate = kind in _ISOLATES
            odd = first.get(i, 0) if kind == "FSI" else kind.startswith("R")
            new_level = level + (1 if level % 2 != odd else 2)
            if isolate:
                levels[i] = level
                resolved[i] = override or kind
            if new_level <= 125 and not (overflow_isolates or overflow_embeddings):
                new_override = _direction(new_level) if kind.endswith("O") else ""
                stack.append((new_level, new_override, isolate))
                valid_isolates += isolate
            elif isolate:
                overflow_isolates += 1
            elif not overflow_isolates:
                overflow_embeddings += 1
        elif kind == "PDI":  # X6a
            if overflow_isolates:
                overflow_isolates -= 1
            elif valid_isolates:
                overflow_embeddings = 0
                while not stack.pop()[2]:
                    pass
                valid_isolates -= 1
            level, override, _ = stack[-1]
            levels[i], resolved[i] = level, override or kind
        elif kind == "PDF":  # X7
            if not overflow_isolates:
                if overflow_embeddings:
                    overflow_embeddings -= 1
                elif len(stack) > 1 and not stack[-1][2]:
                    stack.pop()
        elif kind == "B":  # X8
            levels[i] = paragraph
        elif kind != "BN":  # X6, X9
            levels[i], resolved[i] = level, override or kind
    return levels, resolved


def _direction(level):
    return "R" if level % 2 else "L"


def _sequences(levels, types, matches, paragraph):
    """Build X10 isolating run sequences using original explicit levels."""
    active = [i for i, level in enumerate(levels) if level is not None]
    if not active:
        return
    edges = [0]
    for j in range(1, len(active)):
        if levels[active[j]] != levels[active[j - 1]]:
            edges.append(j)
    edges.append(len(active))
    starts = {active[edge]: n for n, edge in enumerate(edges[:-1])}
    links = {
        n: starts[partner]
        for n, edge in enumerate(edges[1:])
        if (partner := matches.get(active[edge - 1])) in starts
    }
    linked = set(links.values())
    for run, start in enumerate(edges[:-1]):
        if run in linked:
            continue
        seq = active[start:edges[run + 1]]
        while run in links:
            run = links[run]
            seq.extend(active[edges[run]:edges[run + 1]])
        end = edges[run + 1]
        level = levels[seq[0]]
        prev_level = levels[active[start - 1]] if start else paragraph
        next_level = (
            levels[active[end]]
            if end < len(active) and types[seq[-1]] not in _ISOLATES else paragraph
        )
        yield seq, level, _direction(max(level, prev_level)), _direction(max(level, next_level))


def _weak(kinds, sos):
    previous = strong = sos
    for i, kind in enumerate(kinds):
        if kind == "NSM":  # W1
            kind = "ON" if previous in _ISOLATE_FORMAT else previous
        previous = kind
        if kind in _STRONG:
            strong = kind
        elif kind == "EN" and strong == "AL":  # W2
            kind = "AN"
        kinds[i] = "R" if kind == "AL" else kind  # W3
    for i in range(1, len(kinds) - 1):  # W4
        before, kind, after = kinds[i - 1:i + 2]
        if before == after and (kind == "ES" and before == "EN" or kind == "CS" and before in _NUMBER):
            kinds[i] = before
    i = 0
    while i < len(kinds):
        kind = kinds[i]
        if kind == "ET":  # W5
            end = i + 1
            while end < len(kinds) and kinds[end] == "ET":
                end += 1
            if (i and kinds[i - 1] == "EN") or (end < len(kinds) and kinds[end] == "EN"):
                kinds[i:end] = ["EN"] * (end - i)
            else:
                kinds[i:end] = ["ON"] * (end - i)
            i = end
        else:
            if kind in {"ES", "CS"}:  # W6
                kinds[i] = "ON"
            i += 1
    strong = sos
    for i, kind in enumerate(kinds):  # W7
        if kind in {"L", "R"}:
            strong = kind
        elif kind == "EN" and strong == "L":
            kinds[i] = "L"


def _pairs(points, seq, kinds):
    from ._data.bidi import BRACKETS

    stack, pairs = [], []
    for i, (index, kind) in enumerate(zip(seq, kinds)):
        if kind != "ON" or (bracket := BRACKETS.get(points[index])) is None:
            continue
        partner, form = bracket
        if form == "o":
            if len(stack) == 63:
                return []
            stack.append((0x3009 if partner == 0x232A else partner, i))
        else:
            cp = points[index]
            match = 0x3009 if cp == 0x232A else cp
            for j in range(len(stack) - 1, -1, -1):
                if stack[j][0] == match:
                    pairs.append((stack[j][1], i))
                    del stack[j:]
                    break
    return sorted(pairs)


def _neutral(kinds, original, points, seq, embedding, sos, eos):
    pairs = _pairs(points, seq, kinds)
    if pairs:
        # The counts before an opening bracket are independent of those
        # before its close. Nested brackets have yet to be resolved.
        left, right = [0], [0]
        for kind in kinds:
            left.append(left[-1] + (kind == "L"))
            right.append(right[-1] + (kind in {"R", "AN", "EN"}))
        same, other = (left, right) if embedding == "L" else (right, left)
        for start, end in pairs:  # N0
            direction = embedding
            if same[end] == same[start]:
                if other[end] == other[start]:
                    continue
                j = start - 1
                while j >= 0 and kinds[j] not in {"L", "R", "AN", "EN"}:
                    j -= 1
                direction = sos if j < 0 else ("L" if kinds[j] == "L" else "R")
            for bracket in (start, end):
                kinds[bracket] = direction
                j = bracket + 1
                while j < len(seq) and original[seq[j]] == "NSM":
                    kinds[j] = direction
                    j += 1
    i, before = 0, sos
    while i < len(kinds):  # N1–N2
        kind = kinds[i]
        if kind not in _NEUTRALS:
            before = "R" if kind in _NUMBER else kind
            i += 1
            continue
        end = i + 1
        while end < len(kinds) and kinds[end] in _NEUTRALS:
            end += 1
        after = kinds[end] if end < len(kinds) else eos
        after = "R" if after in _NUMBER else after
        direction = before if before == after else embedding
        kinds[i:end] = [direction] * (end - i)
        i = end


def resolve_bidi(text: str, base_level: int | None = None) -> BidiResult:
    """Resolve one logical paragraph, using first strong direction by default."""
    if base_level not in (None, 0, 1):
        raise ValueError("base_level must be None, 0 or 1")
    points = tuple(map(ord, text))
    types = tuple(map(_class, points))
    if base_level != 1 and _RTL_OR_FORMAT.isdisjoint(types):
        return BidiResult(0, (0,) * len(text), types)
    first, matches = _isolate_info(types)
    paragraph = first.get(-1, 0) if base_level is None else base_level
    explicit, types_after_x = _explicit(types, first, paragraph)
    result = explicit.copy()
    for seq, level, sos, eos in _sequences(explicit, types, matches, paragraph):
        kinds = [types_after_x[i] for i in seq]
        _weak(kinds, sos)
        _neutral(kinds, types, points, seq, _direction(level), sos, eos)
        for i, kind in zip(seq, kinds):  # I1–I2
            result[i] = level + ((kind != "R") if level % 2 else {"L": 0, "R": 1}.get(kind, 2))
    return BidiResult(paragraph, tuple(result), types)


def reorder_visual(levels) -> tuple[int, ...]:
    """Return visual-to-logical indices for one line by rule L2, omitting X9."""
    order = [i for i, level in enumerate(levels) if level is not None]
    odd = [level for level in levels if level is not None and level % 2]
    if odd:
        for level in range(max(levels[i] for i in order), min(odd) - 1, -1):
            start = 0
            while start < len(order):
                if levels[order[start]] < level:
                    start += 1
                    continue
                end = start + 1
                while end < len(order) and levels[order[end]] >= level:
                    end += 1
                order[start:end] = reversed(order[start:end])
                start = end
    return tuple(order)


__getattr__, __dir__ = _exports(
    globals(), {"._data.bidi": ("BIDI_STARTS", "BIDI_VALUES", "BRACKETS", "MIRRORING")}, wildcard=True,
)
