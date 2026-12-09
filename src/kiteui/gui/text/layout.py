"""Paragraph layout, caret and selection geometry, and Skia raster drawing."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from functools import lru_cache
from math import isfinite, nextafter, inf
import re

import skia

from .bidi import BidiResult, _ISOLATES, _isolate_info, reorder_visual, resolve_bidi
from .fonts import FontResolver, FontSpec, defaultLocale
from .graphemes import grapheme_boundaries
from .linebreak import line_breaks
from .shaping import ShapedRun, _HARD_BREAKS, _itemize, _shape
from .words import word_boundaries

_PARAGRAPH = re.compile(r"\r\n|[\r\n\x1c-\x1e\x85\u2029]")
_HARD_LINE = re.compile(r"[\v\f\u2028]")
_FLATTEN = str.maketrans({char: " " for char in _HARD_BREAKS + "\x1c\x1d\x1e"})
_ELIDE = {"none", "right", "left", "middle"}
_OPEN_FORMAT = {
    "LRE": "\u202a", "RLE": "\u202b", "LRO": "\u202d", "RLO": "\u202e",
    "LRI": "\u2066", "RLI": "\u2067", "FSI": "\u2068",
}
_EPSILON = 1e-7


class WrapMode(Enum):
    """Policy for breaking a paragraph to fit the available width."""

    NoWrap = auto()
    WordWrap = auto()
    WrapAnywhere = auto()
    WrapAtWordBoundaryOrAnywhere = auto()


class TextDirection(Enum):
    """Base direction of each paragraph."""

    Auto = auto()
    LeftToRight = auto()
    RightToLeft = auto()
    LTR = LeftToRight
    RTL = RightToLeft


class HAlign(Enum):
    """Horizontal placement of each line within the available width."""

    Left = auto()
    Center = auto()
    Right = auto()


@dataclass(frozen=True, slots=True)
class LayoutOptions:
    """Parameters for wrapping, alignment, elision, and IME preedit.

    A None tab width uses eight shaped space advances for the primary font.
    A line-height multiplier sets a minimum line box height relative to the
    primary font's ascent plus descent. Preedit cursor offsets are relative
    to the inserted preedit string.
    """

    width: float | None = None
    wrap: WrapMode = WrapMode.NoWrap
    align: HAlign = HAlign.Left
    direction: TextDirection = TextDirection.Auto
    tab_width: float | None = None
    line_height: float | None = None
    max_lines: int | None = None
    elide: str = "none"
    preedit: tuple[int, str, int] | None = None

    def __post_init__(self):
        for name in ("width", "tab_width", "line_height"):
            value = getattr(self, name)
            if value is not None and (not isfinite(value) or value < 0 or name != "width" and value == 0):
                raise ValueError(f"{name} must be finite and {'nonnegative' if name == 'width' else 'positive'}")
        if self.max_lines is not None and (not isinstance(self.max_lines, int) or self.max_lines < 1):
            raise ValueError("max_lines must be at least one")
        if self.elide not in _ELIDE:
            raise ValueError("elide must be none, right, left or middle")
        if self.preedit is not None and not 0 <= self.preedit[2] <= len(self.preedit[1]):
            raise ValueError("preedit cursor is outside the preedit string")


@dataclass(frozen=True, slots=True)
class LineInfo:
    """Visual line metrics with a half-open logical span excluding its hard break."""

    start: int
    end: int
    x: float
    y: float
    width: float
    ascent: float
    descent: float
    baseline: float
    is_rtl: bool
    hard_break: bool


@dataclass(frozen=True, slots=True)
class Selection:
    """Half-open logical range with an ARGB background and optional text color."""

    start: int
    end: int
    background: int
    foreground: int | None = None


@dataclass(frozen=True, slots=True)
class _Part:
    start: int
    level: int
    shape: ShapedRun | None


class _Block:
    """Shaped text between hard breaks, with bidi state from its paragraph."""

    def __init__(self, text, bidi, spec, locale):
        self.text = text
        self.bidi = bidi
        self.spec = spec
        self.locale = locale
        self.boundaries = grapheme_boundaries(text)
        self.items = _itemize(text, self.boundaries, bidi.levels, bidi.paragraph_level, spec, locale)
        self.ends = tuple(item.end for item in self.items)
        self.shapes = tuple(
            None if item.is_tab else _shape(text[item.start:item.end], spec, item, locale)
            for item in self.items
        )
        self.advances = tuple(
            advance for shape in self.shapes for advance in ((None,) if shape is None else shape.advances)
        )

    def parts(self, start, end):
        if start == end:
            return ()
        levels = self.bidi.line_levels(start, end)
        index = bisect_right(self.ends, start)
        parts = []
        while index < len(self.items):
            item = self.items[index]
            if item.start >= end:
                break
            first, last = max(start, item.start), min(end, item.end)
            span = levels[first - start:last - start]
            if item.is_tab:
                parts.append(_Part(first, span[0], None))
            elif all(level is None or level == item.level for level in span):
                shape = self.shapes[index] if (first, last) == (item.start, item.end) else (
                    _shape(self.text[first:last], self.spec, item, self.locale)
                )
                parts.append(_Part(first, item.level, shape))
            else:
                # L1 changes the level of trailing whitespace and tab
                # separators. Break only at complete grapheme boundaries.
                boundaries = self.boundaries
                a, b = bisect_left(boundaries, first), bisect_left(boundaries, last)
                run_start, run_level = first, span[0]
                run_level = item.level if run_level is None else run_level
                for offset in boundaries[a + 1:b]:
                    level = levels[offset - start]
                    if level is not None and level != run_level:
                        parts.append(self._part(item, run_start, offset, run_level))
                        run_start, run_level = offset, level
                parts.append(self._part(item, run_start, last, run_level))
            index += 1
        return tuple(parts[i] for i in reorder_visual([part.level for part in parts]))

    def _part(self, item, first, last, level):
        shape = _shape(self.text[first:last], self.spec, replace(item, level=level), self.locale)
        return _Part(first, level, shape)


@dataclass(frozen=True, slots=True)
class _Cell:
    start: int
    end: int
    left: float
    right: float


@dataclass(frozen=True, slots=True)
class _PlacedRun:
    x: float
    shape: ShapedRun


@dataclass(frozen=True, slots=True)
class _Line:
    info: LineInfo
    height: float
    runs: tuple[_PlacedRun, ...]
    cells: tuple[_Cell, ...]
    caret_starts: dict[int, float]
    trailing: dict[int, float]
    logical_stops: tuple[int, ...]
    visual_stops: tuple[int, ...]
    visual_x: tuple[float, ...]
    visual_indices: dict[int, int]


@dataclass(frozen=True, slots=True)
class _Layout:
    lines: tuple[_Line, ...]
    width: float
    height: float
    natural: float
    minimum: float
    starts: tuple[int, ...] = field(init=False)
    tops: tuple[float, ...] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "starts", tuple(line.info.start for line in self.lines))
        object.__setattr__(self, "tops", tuple(line.info.y for line in self.lines))


def _base_level(direction):
    if direction == TextDirection.Auto:
        return None
    return int(direction == TextDirection.RightToLeft)


def _paragraph_blocks(text, base, spec, locale):
    start = 0
    for hard in (*_PARAGRAPH.finditer(text), None):
        end = len(text) if hard is None else hard.start()
        paragraph = text[start:end]
        bidi = resolve_bidi(paragraph, base)
        from_offset = 0
        for soft in (*_HARD_LINE.finditer(paragraph), None):
            to_offset = len(paragraph) if soft is None else soft.start()
            part_bidi = BidiResult(
                bidi.paragraph_level, bidi.levels[from_offset:to_offset], bidi.types[from_offset:to_offset]
            )
            yield (
                start + from_offset,
                _Block(paragraph[from_offset:to_offset], part_bidi, spec, locale),
                soft is not None or hard is not None,
            )
            from_offset = to_offset + 1
        if hard is not None:
            start = hard.end()


def _tab_advance(x, width):
    return (int(nextafter(x / width, inf)) + 1) * width - x


def _part_width(parts, tab_width):
    width = 0.
    for part in parts:
        width += part.shape.width if part.shape is not None else _tab_advance(width, tab_width)
    return width


def _word_stops(block):
    breaks = set(line_breaks(block.text))
    return [i for i, offset in enumerate(block.boundaries) if offset in breaks]


def _intrinsic(block, word_stops, tab_width):
    x = minimum = 0.
    stops = iter(word_stops)
    stop = next(stops, None)
    for i, advance in enumerate(block.advances, 1):
        x += advance if advance is not None else _tab_advance(x, tab_width)
        if i == stop:
            minimum = max(minimum, x)
            x = 0.
            stop = next(stops, None)
    return minimum


def _wrap(block, word_stops, opts, tab_width, first_parts):
    """Yield endpoint pairs and L2-ordered line shapes."""
    offsets = block.boundaries
    last = len(offsets) - 1
    if opts.width is None or opts.wrap == WrapMode.NoWrap or _part_width(first_parts, tab_width) <= opts.width + _EPSILON:
        yield 0, offsets[-1], first_parts
        return
    start = 0
    everywhere = opts.wrap == WrapMode.WrapAnywhere
    emergency = opts.wrap == WrapMode.WrapAtWordBoundaryOrAnywhere
    while start < last:
        # Pre-shaped grapheme advances give a linear estimate. Reshape both
        # sides of a break so contextual glyphs see the actual line edges.
        x, end = 0., start
        while end < last:
            advance = block.advances[end]
            x += advance if advance is not None else _tab_advance(x, tab_width)
            if x > opts.width + _EPSILON:
                break
            end += 1
        if end == last:
            candidate = last
        elif everywhere:
            candidate = max(start + 1, end)
        else:
            previous = bisect_right(word_stops, end) - 1
            if previous >= 0 and word_stops[previous] > start:
                candidate = word_stops[previous]
            elif emergency:
                candidate = max(start + 1, end)
            else:
                candidate = word_stops[bisect_right(word_stops, start)]

        while True:
            parts = block.parts(offsets[start], offsets[candidate])
            if _part_width(parts, tab_width) <= opts.width + _EPSILON or candidate <= start + 1:
                break
            if everywhere:
                candidate -= 1
                continue
            previous = bisect_left(word_stops, candidate) - 1
            if previous >= 0 and word_stops[previous] > start:
                candidate = word_stops[previous]
            elif emergency:
                candidate -= 1
            else:
                break
        yield offsets[start], offsets[candidate], parts
        start = candidate


def _place_line(start, end, parts, hard, rtl, y, opts, primary, tab_width, mapping=None):
    width = _part_width(parts, tab_width)
    available = width if opts.width is None else opts.width
    x = 0.
    if opts.align == HAlign.Right:
        x = available - width
    elif opts.align == HAlign.Center:
        x = (available - width) / 2
    ascent = descent = leading = 0.
    runs, cells = [], []
    carets, trailing = {}, {}
    pen = x

    def index(offset):
        return start + offset if mapping is None else mapping[offset]

    for part in parts:
        shape = part.shape
        rtl_run = bool(part.level % 2)
        if shape is None:
            advances, bounds = (_tab_advance(pen - x, tab_width),), (0, 1)
            metrics = primary
        else:
            advances, bounds = shape.advances, shape.boundaries
            metrics = shape.metrics
            if shape.glyphs:
                runs.append(_PlacedRun(pen, shape))
        ascent, descent, leading = (
            max(ascent, metrics.ascent), max(descent, metrics.descent), max(leading, metrics.leading)
        )
        indices = range(len(advances) - 1, -1, -1) if rtl_run else range(len(advances))
        for i in indices:
            first, last = index(part.start + bounds[i]), index(part.start + bounds[i + 1])
            next_pen = pen + advances[i]
            if first != last:
                cells.append(_Cell(first, last, pen, next_pen))
                carets[first], trailing[first] = (next_pen, pen) if rtl_run else (pen, next_pen)
            pen = next_pen
    if cells:
        last_cell = max(cells, key=lambda cell: cell.end)
        carets[last_cell.end] = trailing[last_cell.start]
    else:
        if not parts:
            ascent, descent, leading = primary.ascent, primary.descent, primary.leading
        carets[start] = x
    height = (
        ascent + descent + leading if opts.line_height is None
        else max(ascent + descent, opts.line_height * primary.height)
    )

    # Opposite-direction boundaries, and zero-width graphemes, can share a
    # physical caret edge. Preserve both indices using adjacent float values.
    visual = sorted(carets, key=lambda i: (carets[i], -i if rtl else i))
    previous = -inf
    for i in visual:
        if carets[i] <= previous:
            carets[i] = nextafter(previous, inf)
        previous = carets[i]
    info = LineInfo(start, end, x, y, width, ascent, descent, y + ascent, rtl, hard)
    return _Line(
        info, height, tuple(runs), tuple(cells), carets, trailing, tuple(sorted(carets)),
        tuple(visual), tuple(carets[i] for i in visual), {i: j for j, i in enumerate(visual)},
    )


def _shift_parts(parts, offset):
    return tuple(_Part(part.start + offset, part.level, part.shape) for part in parts)


@lru_cache(maxsize=512)
def _space_advance(spec, locale):
    block = next(_paragraph_blocks(" ", 0, spec, locale))[1]
    return block.shapes[0].width or spec.pixel_size / 4


def _build_layout(text, spec, opts, locale):
    primary = FontResolver().metrics(spec, FontResolver().primary(spec, locale))
    tab_width = opts.tab_width or 8 * _space_advance(spec, locale)
    base = _base_level(opts.direction)
    natural = minimum = 0.
    pending = []
    for offset, block, hard in _paragraph_blocks(text, base, spec, locale):
        block_end = len(block.text)
        whole = block.parts(0, block_end)
        word_stops = _word_stops(block)
        natural = max(natural, _part_width(whole, tab_width))
        minimum = max(minimum, _intrinsic(block, word_stops, tab_width))
        for start, end, parts in _wrap(block, word_stops, opts, tab_width, whole):
            pending.append((
                offset + start, offset + end, _shift_parts(parts, -start),
                hard and end == block_end, block.bidi.paragraph_level,
            ))

    truncated = opts.max_lines is not None and len(pending) > opts.max_lines
    if truncated:
        pending = pending[:opts.max_lines]
    lines = []
    y = 0.
    for i, (start, end, parts, hard, level) in enumerate(pending):
        mapping = None
        over_width = opts.width is not None and _part_width(parts, tab_width) > opts.width + _EPSILON
        force = truncated and i == len(pending) - 1
        if opts.elide != "none" and (over_width or force):
            end = len(text) if force else end
            width = opts.width if opts.width is not None else _part_width(parts, tab_width)
            display, mapping = _elided(
                text[start:end], spec, opts.elide, width, locale, level, tab_width,
                force=force, flatten=force,
            )
            block = next(_paragraph_blocks(display, level, spec, locale))[1]
            parts = block.parts(0, len(block.text))
            mapping = tuple(start + index for index in mapping)
            hard = hard and not force
        line = _place_line(start, end, parts, hard, bool(level), y, opts, primary, tab_width, mapping)
        lines.append(line)
        y += line.height
    return _Layout(
        tuple(lines), max(line.info.width for line in lines), y, natural, min(minimum, natural)
    )


# A short, repeated measurement can reuse both the shared shapes and their
# placement. Larger documents only populate the shaped-run cache.
@lru_cache(maxsize=512)
def _short_layout(text, spec, opts, locale):
    return _build_layout(text, spec, opts, locale)


@lru_cache(maxsize=512)
def _measure(text, spec, locale, level, tab_width):
    return max(
        _part_width(block.parts(0, len(block.text)), tab_width)
        for _, block, _ in _paragraph_blocks(text, level, spec, locale)
    )


def _format_context(types):
    """Track explicit formatting scopes at possible elision cuts."""
    first, _ = _isolate_info(types)
    contexts = [()]
    stack = []
    for i, kind in enumerate(types):
        if kind in _OPEN_FORMAT:
            if kind == "FSI":
                kind = "RLI" if first.get(i, 0) else "LRI"
            stack.append(kind)
        elif kind == "PDF" and stack and stack[-1] not in _ISOLATES:
            stack.pop()
        elif kind == "PDI" and any(entry in _ISOLATES for entry in stack):
            while stack.pop() not in _ISOLATES:
                pass
        elif kind == "B":
            stack.clear()
        contexts.append(tuple(stack))
    return contexts


def _elision_base(text):
    end = _PARAGRAPH.search(text)
    return resolve_bidi(text if end is None else text[:end.start()]).paragraph_level


def _elision_candidate(source, prefix, suffix, contexts, paragraph, auto):
    before, after = source[:prefix], source[suffix:]
    close = reopen = ""
    if contexts is not None:
        close = "".join("\u2069" if kind in _ISOLATES else "\u202c" for kind in reversed(contexts[prefix]))
        if suffix < len(source):
            reopen = "".join(_OPEN_FORMAT[kind] for kind in contexts[suffix])
    candidate = before + close + "\u2026" + reopen + after
    marker = ""
    if auto and _elision_base(candidate) != paragraph:
        marker = "\u200f" if paragraph else "\u200e"
    return marker + candidate, (
        *((0,) if marker else ()), *range(prefix + 1), *((prefix,) * len(close)),
        *((suffix,) * len(reopen)), *range(suffix, len(source) + 1),
    )


def _elided(text, spec, mode, width, locale, level, tab_width, *, force=False, flatten=False):
    source = text.translate(_FLATTEN) if flatten else text
    if not force and _measure(source, spec, locale, level, tab_width) <= width:
        return source, range(len(source) + 1)
    contexts = None
    if any(char in source for char in _OPEN_FORMAT.values()):
        contexts = _format_context(resolve_bidi(source, level).types)
    auto = level is None
    paragraph = _elision_base(source) if auto else level
    ellipsis, mapping = _elision_candidate(source, 0, len(source), contexts, paragraph, auto)
    if _measure(ellipsis, spec, locale, level, tab_width) > width:
        return "", (0,)
    bounds = grapheme_boundaries(text)
    count = len(bounds) - 1
    lo, hi = 0, max(0, count - 1)
    best = ellipsis
    while lo <= hi:
        keep = (lo + hi) // 2
        left = keep if mode == "right" else (keep + 1) // 2 if mode == "middle" else 0
        right = keep - left
        prefix, suffix = bounds[left], bounds[count - right]
        candidate, candidate_mapping = _elision_candidate(source, prefix, suffix, contexts, paragraph, auto)
        if _measure(candidate, spec, locale, level, tab_width) <= width:
            best, mapping = candidate, candidate_mapping
            lo = keep + 1
        else:
            hi = keep - 1
    return best, mapping


def elideText(text: str, spec: FontSpec, mode: str, width: float) -> str:
    """Fit text to a width with U+2026 at a logical end or in the middle.

    Cuts follow extended grapheme boundaries. A width smaller than the
    ellipsis yields an empty string. The none mode returns the input.
    """
    if mode not in _ELIDE:
        raise ValueError("mode must be none, right, left or middle")
    if mode == "none":
        return text
    if width <= 0:
        return ""
    locale = defaultLocale()
    return _elided(text, spec, mode, width, locale, None, 8 * _space_advance(spec, locale))[0]


class TextLayout:
    """Lay out immutable text and expose Python code-point caret positions.

    The text argument is the committed buffer. With preedit, `text` and all
    query and selection indices address the composed buffer: committed prefix
    + preedit + committed suffix. Indices after insertion are shifted by the
    length of the preedit. `preeditCursor` is the insertion index plus its
    relative caret offset. All geometry is local to the top-left of the box.

    When a line is elided, its ellipsis occupies the logical range of the
    hidden text. Caret geometry for hidden indices snaps to a visible edge.
    """

    __slots__ = ("_text", "_spec", "_opts", "_data", "_graphemes", "_words", "_blobs")

    def __init__(self, text: str, spec: FontSpec, opts: LayoutOptions = LayoutOptions()):
        if opts.preedit is not None:
            index, preedit, _ = opts.preedit
            if not 0 <= index <= len(text):
                raise ValueError("preedit insertion index is outside the text")
            text = text[:index] + preedit + text[index:]
        self._text = text
        self._spec = spec
        self._opts = opts
        self._data = self._graphemes = self._words = self._blobs = None

    @property
    def text(self) -> str:
        """Return the logical buffer, including any inserted preedit text."""
        return self._text

    @property
    def preeditCursor(self) -> int | None:
        """Return the composed-buffer preedit cursor, or None without preedit."""
        preedit = self._opts.preedit
        return None if preedit is None else preedit[0] + preedit[2]

    def layout(self) -> None:
        """Compute layout once, using the current application locale."""
        if self._data is None:
            build = _short_layout if len(self._text) <= 96 else _build_layout
            self._data = build(self._text, self._spec, self._opts, defaultLocale())

    @property
    def width(self) -> float:
        """Return the largest visible line advance in pixels."""
        self.layout()
        return self._data.width

    @property
    def height(self) -> float:
        """Return the height of all visible line boxes in pixels."""
        self.layout()
        return self._data.height

    @property
    def naturalWidth(self) -> float:
        """Return the maximum unwrapped line advance before any elision."""
        self.layout()
        return self._data.natural

    @property
    def minIntrinsicWidth(self) -> float:
        """Return the width of the widest segment between word-wrap opportunities."""
        self.layout()
        return self._data.minimum

    @property
    def lines(self) -> list[LineInfo]:
        """Return copies of the line list containing immutable line metrics."""
        self.layout()
        return [line.info for line in self._data.lines]

    def lineForIndex(self, i: int) -> int:
        """Find the visual line for a code-point index, favoring the next line at a wrap."""
        self.layout()
        return max(0, bisect_right(self._data.starts, i) - 1)

    def lineAt(self, y: float) -> int:
        """Find the line box at y, clamping above and below the layout."""
        self.layout()
        return max(0, bisect_right(self._data.tops, y) - 1)

    def _boundaries(self):
        if self._graphemes is None:
            self._graphemes = grapheme_boundaries(self._text)
        return self._graphemes

    def _word_boundaries(self):
        if self._words is None:
            graphemes = set(self._boundaries())
            self._words = tuple(i for i in word_boundaries(self._text) if i in graphemes)
        return self._words

    def _cursor(self, i):
        bounds = self._boundaries()
        stop = bounds[max(0, bisect_right(bounds, i) - 1)]
        number = self.lineForIndex(stop)
        line = self._data.lines[number]
        if stop not in line.caret_starts:
            pos = bisect_left(line.logical_stops, stop)
            if pos == len(line.logical_stops):
                stop = line.logical_stops[-1]
            elif not pos or line.logical_stops[pos] - stop < stop - line.logical_stops[pos - 1]:
                stop = line.logical_stops[pos]
            else:
                stop = line.logical_stops[pos - 1]
        return line, number, stop

    def cursorToX(self, i: int, trailing: bool = False) -> tuple[float, int]:
        """Return x and line number for the leading or trailing edge of a grapheme."""
        line, number, stop = self._cursor(i)
        lead = line.caret_starts[stop]
        return (line.trailing.get(stop, lead) if trailing else lead), number

    def cursorRect(self, i: int) -> tuple[float, float, float, float]:
        """Return the one-pixel-wide caret rectangle at a logical index."""
        line, _, stop = self._cursor(i)
        return line.caret_starts[stop], line.info.y, 1., line.height

    def hitTest(self, x: float, y: float) -> int:
        """Find the nearest visible grapheme boundary to a point."""
        number = self.lineAt(y)
        line = self._data.lines[number]
        pos = bisect_left(line.visual_x, x)
        if pos == len(line.visual_stops):
            return line.visual_stops[-1]
        if pos and x - line.visual_x[pos - 1] < line.visual_x[pos] - x:
            pos -= 1
        return line.visual_stops[pos]

    def selectionRects(self, start: int, end: int) -> list[tuple[float, float, float, float]]:
        """Return one rectangle per contiguous selected visual span per line."""
        self.layout()
        lo, hi = sorted((start, end))
        if lo == hi:
            return []
        rects = []
        for line in self._data.lines:
            if lo >= line.info.end or hi <= line.info.start:
                continue
            for left, right in _selected_spans(line, lo, hi):
                rects.append((left, line.info.y, right - left, line.height))
        return rects

    def nextCursorPosition(self, i: int) -> int:
        """Step forward to the next logical grapheme boundary."""
        breaks = self._boundaries()
        return breaks[min(bisect_right(breaks, i), len(breaks) - 1)]

    def previousCursorPosition(self, i: int) -> int:
        """Step backward to the previous logical grapheme boundary."""
        breaks = self._boundaries()
        return breaks[max(0, bisect_left(breaks, i) - 1)]

    def _move_visual(self, i, delta):
        line, number, stop = self._cursor(i)
        pos = line.visual_indices[stop] + delta
        while 0 <= number < len(self._data.lines):
            while 0 <= pos < len(line.visual_stops):
                if line.visual_stops[pos] != stop:
                    return line.visual_stops[pos]
                pos += delta
            number += delta
            if 0 <= number < len(self._data.lines):
                line = self._data.lines[number]
                pos = 0 if delta > 0 else len(line.visual_stops) - 1
        return stop

    def leftCursorPosition(self, i: int) -> int:
        """Step to the adjacent caret at the visual left."""
        return self._move_visual(i, -1)

    def rightCursorPosition(self, i: int) -> int:
        """Step to the adjacent caret at the visual right."""
        return self._move_visual(i, 1)

    def nextWordBoundary(self, i: int) -> int:
        """Step forward to the next logical word boundary."""
        breaks = self._word_boundaries()
        return breaks[min(bisect_right(breaks, i), len(breaks) - 1)]

    def previousWordBoundary(self, i: int) -> int:
        """Step backward to the previous logical word boundary."""
        breaks = self._word_boundaries()
        return breaks[max(0, bisect_left(breaks, i) - 1)]

    def wordAt(self, i: int) -> tuple[int, int]:
        """Return the half-open word segment containing i, including separators."""
        breaks = self._word_boundaries()
        if len(breaks) == 1:
            return 0, 0
        pos = max(0, min(bisect_right(breaks, i) - 1, len(breaks) - 2))
        return breaks[pos], breaks[pos + 1]

    def draw(
        self, canvas: skia.Canvas, x: float, y: float, color: int,
        selections: list[Selection] | tuple[Selection, ...] = (),
        clip: tuple[float, float, float, float] | None = None,
    ) -> None:
        """Draw into a Skia canvas with optional ARGB selections and (x, y, w, h) local clip."""
        self.layout()
        canvas.save()
        try:
            canvas.translate(x, y)
            if clip is not None:
                canvas.clipRect(skia.Rect.MakeXYWH(*clip))
            foregrounds = []
            for selection in selections:
                paint = skia.Paint(Color=selection.background)
                for rect in self.selectionRects(selection.start, selection.end):
                    area = skia.Rect.MakeXYWH(*rect)
                    canvas.drawRect(area, paint)
                    foregrounds.append((area, selection.foreground))
            if self._blobs is None:
                self._blobs = tuple(
                    tuple(run.shape.textBlob(self._spec) for run in line.runs)
                    for line in self._data.lines
                )
            if not any(shade is not None for _, shade in foregrounds):
                self._draw_ink(canvas, color)
                return
            # Paint a glyph pixel once even where a selection intersects
            # a ligature or successive selections overlap.
            canvas.save()
            try:
                for rect, _ in foregrounds:
                    canvas.clipRect(rect, skia.ClipOp.kDifference)
                self._draw_ink(canvas, color)
            finally:
                canvas.restore()
            for i, (rect, shade) in enumerate(foregrounds):
                canvas.save()
                try:
                    canvas.clipRect(rect)
                    for above, _ in foregrounds[i + 1:]:
                        canvas.clipRect(above, skia.ClipOp.kDifference)
                    self._draw_ink(canvas, color if shade is None else shade)
                finally:
                    canvas.restore()
        finally:
            canvas.restore()

    def _draw_ink(self, canvas, color):
        paint = skia.Paint(Color=color, AntiAlias=True)
        for line, blobs in zip(self._data.lines, self._blobs):
            baseline = line.info.baseline
            for run, blob in zip(line.runs, blobs):
                canvas.drawTextBlob(blob, run.x, baseline, paint)
            if self._spec.underline or self._spec.strikeout or self._spec.overline:
                self._draw_decorations(canvas, line, paint)
            if self._opts.preedit is not None:
                start, text, _ = self._opts.preedit
                if text:
                    for left, right in _selected_spans(line, start, start + len(text)):
                        y = baseline + max(0., min(1., line.info.descent - 1.))
                        canvas.drawRect(skia.Rect.MakeXYWH(left, y, right - left, 1.), paint)

    def _draw_decorations(self, canvas, line, paint):
        if not line.cells:
            return
        # Use one elevation and thickness per visual line, including tabs.
        metrics = line.runs[0].shape.metrics if line.runs else FontResolver().metrics(self._spec)
        for enabled, dy, thickness in (
            (self._spec.underline, metrics.underline_pos, metrics.underline_thickness),
            (self._spec.strikeout, metrics.strikeout_pos, metrics.strikeout_thickness),
            (self._spec.overline, -metrics.cap_height, metrics.underline_thickness),
        ):
            if enabled:
                y = line.info.baseline + dy - thickness / 2
                canvas.drawRect(skia.Rect.MakeXYWH(line.info.x, y, line.info.width, thickness), paint)


def _selected_spans(line, start, end):
    spans = []
    for cell in line.cells:
        if cell.start >= end or cell.end <= start or cell.left >= cell.right:
            continue
        if spans and cell.left <= spans[-1][1] + _EPSILON:
            spans[-1] = (spans[-1][0], cell.right)
        else:
            spans.append((cell.left, cell.right))
    return spans
