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
from .shaping import ShapedRun, TextSpan, _HARD_BREAKS, _itemize, _shape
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
    Justify = auto()


@dataclass(frozen=True, slots=True)
class LayoutOptions:
    """Parameters for wrapping, alignment, elision, and IME preedit.

    A None tab width uses eight shaped space advances for the primary font.
    A line-height multiplier sets a minimum line box height relative to the
    primary font's ascent plus descent. Preedit cursor offsets are relative
    to the inserted preedit string. Trailing whitespace can be excluded
    from line fitting without removing its caret positions. Relative
    horizontal alignment exchanges left and right in RTL paragraphs.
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
    include_trailing_spaces: bool = True
    relative_alignment: bool = False
    tab_stops: tuple[tuple[float, int, str], ...] = ()
    line_offsets: tuple[float, ...] = ()
    space_for_separator: bool = False
    line_constraints: tuple[tuple[float | None, int | None], ...] = ()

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
    style: TextSpan | None = None
    tab_field: tuple[float, dict] | None = None


class _Block:
    """Shaped text between hard breaks, with bidi state from its paragraph."""

    def __init__(self, text, bidi, spec, locale, spans, offset):
        self.text = text
        self.bidi = bidi
        self.spec = spec
        self.locale = locale
        self.boundaries = grapheme_boundaries(text)
        self.items = _itemize(text, self.boundaries, bidi.levels, bidi.paragraph_level, spec, locale, spans, offset)
        self.ends = tuple(item.end for item in self.items)
        self.shapes = tuple(
            None if item.is_tab else _shape(text[item.start:item.end], spec, item, locale)
            for item in self.items
        )
        self.advances = tuple(
            advance for shape in self.shapes for advance in ((None,) if shape is None else shape.advances)
        )
        self.tab_fields = {}
        self._whole_parts = None
        if "\t" in text:
            self._measure_tab_fields()

    def _measure_tab_fields(self):
        width = 0.
        delimiters = {}
        # Walk each tab-separated field from the right, recording the characters
        # that can act as a tab delimiter and the advance before each one.
        for i in range(len(self.advances) - 1, -1, -1):
            advance = self.advances[i]
            offset = self.boundaries[i]
            if advance is None:
                self.tab_fields[offset] = width, {char: width - remaining for char, remaining in delimiters.items()}
                width = 0.
                delimiters.clear()
            else:
                width += advance
                delimiters[self.text[offset]] = width

    def whole_parts(self):
        if self._whole_parts is None:
            self._whole_parts = self.parts(0, len(self.text))
        return self._whole_parts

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
                parts.append(_Part(first, span[0], None, item.style, self.tab_fields.get(first)))
            elif all(level is None or level == item.level for level in span):
                shape = self.shapes[index] if (first, last) == (item.start, item.end) else (
                    _shape(self.text[first:last], self.spec, item, self.locale)
                )
                parts.append(_Part(first, item.level, shape, item.style))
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
        return _Part(first, level, shape, item.style)


@dataclass(frozen=True, slots=True)
class _Cell:
    start: int
    end: int
    left: float
    right: float


@dataclass(frozen=True, slots=True)
class _PlacedRun:
    x: float
    shape: ShapedRun | None
    style: TextSpan | None
    width: float
    source_start: int
    rtl: bool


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


@lru_cache(maxsize=768)
def _short_plain_block(text, base, spec, locale, revision):
    return _Block(text, resolve_bidi(text, base), spec, locale, (), 0)


def _paragraph_blocks(text, base, spec, locale, revision, spans=()):
    # Width probes (such as elision) and the ensuing paint can share the
    # same shaped paragraph even though their layout options differ.
    if not spans and len(text) <= 96 and text.isprintable():
        yield 0, _short_plain_block(text, base, spec, locale, revision), False
        return
    span_starts = tuple(span.start for span in spans)
    span_ends = tuple(span.end for span in spans)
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
            first = bisect_right(span_ends, start + from_offset)
            last = bisect_left(span_starts, start + to_offset)
            yield (
                start + from_offset,
                _Block(paragraph[from_offset:to_offset], part_bidi, spec, locale, spans[first:last], start + from_offset),
                soft is not None or hard is not None,
            )
            from_offset = to_offset + 1
        if hard is not None:
            start = hard.end()


def _tab_advance(x, width, field=None):
    if isinstance(width, tuple):
        width, stops = width
        for position, alignment, delimiter in stops:
            if position <= x + _EPSILON:
                continue
            field_width, delimiters = field if field else (0., {})
            if alignment == 1:
                position -= field_width
            elif alignment == 2:
                position -= field_width / 2
            elif alignment == 3:
                position -= delimiters.get(delimiter, field_width)
            if position > x + _EPSILON:
                return position - x
        if stops:
            x -= stops[-1][0]
            if x < 0:
                return width - x
    return (int(nextafter(x / width, inf)) + 1) * width - x


def _part_width(parts, tab_width):
    width = 0.
    for part in parts:
        width += part.shape.width if part.shape is not None else _tab_advance(width, tab_width, part.tab_field)
    return width


def _visible_extents(parts, tab_width, trim_at):
    if trim_at is None:
        return 0., _part_width(parts, tab_width)
    x, left, right = 0., inf, -inf
    for part in parts:
        shape = part.shape
        if shape is None:
            stop = x + _tab_advance(x, tab_width, part.tab_field)
            if part.start < trim_at:
                left, right = min(left, x), stop
            x = stop
        elif part.start + shape.boundaries[-1] <= trim_at:
            left, right = min(left, x), x + shape.width
            x = right
        elif part.start < trim_at:
            count = bisect_left(shape.boundaries, trim_at)
            width = sum(shape.advances[:count])
            start = x + shape.width - width if part.level % 2 else x
            left, right = min(left, start), start + width
            x += shape.width
        else:
            x += shape.width
    return (0., 0.) if left == inf else (left, right)


def _justify_parts(parts, text, start, end, width, available):
    if available is None or available <= width or any(part.shape is None for part in parts):
        return parts
    content_end = start + len(text[start:end].rstrip())
    spaces = [i - start for i in range(start, content_end) if text[i] == " "]
    if not spaces:
        return parts
    extra = (available - width) / len(spaces)
    justified = []
    for part in parts:
        shape = part.shape
        left = bisect_left(spaces, part.start)
        right = bisect_left(spaces, part.start + shape.boundaries[-1], lo=left)
        if left == right:
            justified.append(part)
            continue
        offsets = [space - part.start for space in spaces[left:right]]
        advances = list(shape.advances)
        for offset in offsets:
            advances[bisect_right(shape.boundaries, offset) - 1] += extra
        if part.level % 2:
            shifts = [len(offsets) - bisect_right(offsets, cluster) for cluster in shape.clusters]
        else:
            shifts = [bisect_left(offsets, cluster) for cluster in shape.clusters]
        positions = tuple((x + shift * extra, y) for (x, y), shift in zip(shape.positions, shifts))
        justified.append(replace(part, shape=replace(
            shape, advances=tuple(advances), positions=positions, width=shape.width + len(offsets) * extra
        )))
    return tuple(justified)


def _trim_offset(text, start, end, opts):
    if opts.include_trailing_spaces or start == end or not text[end - 1].isspace():
        return None
    return start + len(text[start:end].rstrip())


def _word_stops(block):
    breaks = set(line_breaks(block.text))
    return [i for i, offset in enumerate(block.boundaries) if offset in breaks]


def _intrinsic(block, word_stops, tab_width):
    x = minimum = 0.
    stops = iter(word_stops)
    stop = next(stops, None)
    for i, advance in enumerate(block.advances, 1):
        x += advance if advance is not None else _tab_advance(x, tab_width, block.tab_fields.get(block.boundaries[i - 1]))
        if i == stop:
            minimum = max(minimum, x)
            x = 0.
            stop = next(stops, None)
    return minimum


def _wrap(block, word_stops, opts, tab_width, first_parts, first_line=0):
    """Yield endpoint pairs and L2-ordered line shapes."""
    offsets = block.boundaries
    last = len(offsets) - 1

    def line_width(parts, start, end):
        left, right = _visible_extents(parts, tab_width, _trim_offset(block.text, start, end, opts))
        return right - left

    constraints = opts.line_constraints
    if not constraints and (opts.width is None or opts.wrap == WrapMode.NoWrap
                            or line_width(first_parts, 0, offsets[-1]) <= opts.width + _EPSILON):
        yield 0, offsets[-1], first_parts, opts.width
        return
    if not last:
        width = constraints[min(first_line, len(constraints) - 1)][0] if constraints else opts.width
        yield 0, 0, first_parts, width
        return
    start = 0
    line = first_line
    everywhere = opts.wrap == WrapMode.WrapAnywhere
    emergency = opts.wrap == WrapMode.WrapAtWordBoundaryOrAnywhere
    while start < last:
        width, columns = constraints[min(line, len(constraints) - 1)] if constraints else (opts.width, None)
        if columns is not None or width is None or opts.wrap == WrapMode.NoWrap:
            candidate = last if columns is None else min(last, start + max(1, columns))
            yield offsets[start], offsets[candidate], block.parts(offsets[start], offsets[candidate]), width
            start = candidate
            line += 1
            continue
        # Pre-shaped grapheme advances give a linear estimate. Reshape both
        # sides of a break so contextual glyphs see the actual line edges.
        x, end = 0., start
        while end < last:
            advance = block.advances[end]
            x += advance if advance is not None else _tab_advance(x, tab_width, block.tab_fields.get(offsets[end]))
            if x > width + _EPSILON and (
                opts.include_trailing_spaces or not block.text[offsets[end]:offsets[end + 1]].isspace()
            ):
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
            if line_width(parts, offsets[start], offsets[candidate]) <= width + _EPSILON or candidate <= start + 1:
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
        yield offsets[start], offsets[candidate], parts, width
        start = candidate
        line += 1


def _place_line(start, end, parts, hard, rtl, y, opts, primary, tab_width,
                mapping=None, trim_at=None, indent=0., *, ink_only=False):
    if ink_only and len(parts) == 1 and parts[0].shape is not None and trim_at is None:
        # A single shaped run already has its ink origin and advance.
        run = parts[0]
        shape = run.shape
        metrics = shape.metrics
        separator = primary.avg_char_width if hard and opts.space_for_separator else 0.
        width = shape.width + separator
        available = width if opts.width is None else opts.width
        align = opts.align if opts.align != HAlign.Justify else HAlign.Left
        if rtl and opts.relative_alignment and align != HAlign.Center:
            align = HAlign.Right if align == HAlign.Left else HAlign.Left
        x = (available - width if align == HAlign.Right else
             (available - width) / 2 if align == HAlign.Center else 0.) + indent
        height = metrics.ascent + metrics.descent
        height = height + metrics.leading if opts.line_height is None else max(height, opts.line_height * primary.height)
        source = start + run.start if mapping is None else mapping[run.start]
        placed = (_PlacedRun(x + (separator if rtl else 0.), shape, run.style, shape.width,
                             source, bool(run.level % 2)),) if shape.glyphs or run.style is not None else ()
        info = LineInfo(start, end, x, y, width, metrics.ascent, metrics.descent, y + metrics.ascent, rtl, hard)
        return _Line(info, height, placed, (), {}, {}, (), (), (), {})
    left, right = _visible_extents(parts, tab_width, trim_at)
    separator_space = primary.avg_char_width if hard and opts.space_for_separator else 0.
    width = right - left + separator_space
    available = width if opts.width is None else opts.width
    x = 0.
    align = HAlign.Left if opts.align == HAlign.Justify else opts.align
    if rtl and opts.relative_alignment and align != HAlign.Center:
        align = HAlign.Right if align == HAlign.Left else HAlign.Left
    if align == HAlign.Right:
        x = available - width
    elif align == HAlign.Center:
        x = (available - width) / 2
    ascent = descent = leading = 0.
    runs, cells = [], []
    carets, trailing = {}, {}
    x += indent
    origin = pen = x - left + (separator_space if rtl else 0.)

    def index(offset):
        return start + offset if mapping is None else mapping[offset]

    for part in parts:
        shape = part.shape
        rtl_run = bool(part.level % 2)
        if shape is None:
            advances, bounds = (_tab_advance(pen - origin, tab_width, part.tab_field),), (0, 1)
            metrics = primary if part.style is None else FontResolver().metrics(part.style.font)
            if part.style is not None:
                runs.append(_PlacedRun(pen, None, part.style, advances[0], index(part.start), rtl_run))
        else:
            advances, bounds = shape.advances, shape.boundaries
            metrics = shape.metrics
            if shape.glyphs or part.style is not None:
                runs.append(_PlacedRun(pen, shape, part.style, shape.width, index(part.start), rtl_run))
        ascent, descent, leading = (
            max(ascent, metrics.ascent), max(descent, metrics.descent), max(leading, metrics.leading)
        )
        indices = range(len(advances) - 1, -1, -1) if rtl_run else range(len(advances))
        if ink_only:
            for i in indices:
                pen += advances[i]
            continue
        for i in indices:
            first, last = index(part.start + bounds[i]), index(part.start + bounds[i + 1])
            next_pen = pen + advances[i]
            if first != last:
                cells.append(_Cell(first, last, pen, next_pen))
                carets[first], trailing[first] = (next_pen, pen) if rtl_run else (pen, next_pen)
            pen = next_pen
    if not parts:
        ascent, descent, leading = primary.ascent, primary.descent, primary.leading
    if cells:
        last_cell = max(cells, key=lambda cell: cell.end)
        carets[last_cell.end] = trailing[last_cell.start]
    elif not ink_only:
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
    return tuple(replace(part, start=part.start + offset) for part in parts) if offset else parts


@lru_cache(maxsize=512)
def _space_advance(spec, locale, revision):
    block = next(_paragraph_blocks(" ", 0, spec, locale, revision))[1]
    return block.shapes[0].width or spec.pixel_size / 4


def _elided_block(display, mapping, start, level, spec, locale, spans):
    display_spans = []
    for span in spans:
        first = bisect_left(mapping, span.start - start, hi=len(display))
        last = bisect_left(mapping, span.end - start, hi=len(display))
        if first < last:
            display_spans.append(replace(span, start=first, end=last))
    return next(_paragraph_blocks(display, level, spec, locale, FontResolver()._revision, display_spans))[1]


def _build_layout(text, spec, opts, locale, revision, spans=(), *, ink_only=False):
    primary = FontResolver().metrics(spec, FontResolver().primary(spec, locale))
    tab_width = opts.tab_width or 8 * _space_advance(spec, locale, revision)
    if opts.tab_stops:
        tab_width = (tab_width, opts.tab_stops)
    base = _base_level(opts.direction)
    natural = minimum = 0.
    pending = []
    for offset, block, hard in _paragraph_blocks(text, base, spec, locale, revision, spans):
        block_end = len(block.text)
        whole = block.whole_parts()
        word_stops = () if ink_only and opts.wrap == WrapMode.NoWrap else _word_stops(block)
        if not ink_only:
            natural = max(natural, _part_width(whole, tab_width))
            minimum = max(minimum, _intrinsic(block, word_stops, tab_width))
        for start, end, parts, width in _wrap(block, word_stops, opts, tab_width, whole, len(pending)):
            trim = _trim_offset(block.text, start, end, opts)
            shifted = _shift_parts(parts, -start)
            if opts.align == HAlign.Justify and end < block_end:
                left, right = _visible_extents(parts, tab_width, trim)
                shifted = _justify_parts(shifted, block.text, start, end, right - left, width)
            pending.append((
                offset + start, offset + end, shifted,
                hard and end == block_end, block.bidi.paragraph_level, None if trim is None else trim - start, width,
            ))

    truncated = opts.max_lines is not None and len(pending) > opts.max_lines
    if truncated:
        pending = pending[:opts.max_lines]
    lines = []
    y = 0.
    for i, (start, end, parts, hard, level, trim, width) in enumerate(pending):
        line_options = opts if width == opts.width else replace(opts, width=width)
        mapping = None
        force = truncated and i == len(pending) - 1
        over_width = False
        if opts.elide != "none" and opts.width is not None:
            left, right = _visible_extents(parts, tab_width, trim)
            over_width = right - left > opts.width + _EPSILON
        if opts.elide != "none" and (over_width or force):
            end = len(text) if force else end
            width = opts.width if opts.width is not None else _part_width(parts, tab_width)

            def measure(display, mapping):
                block = _elided_block(display, mapping, start, level, spec, locale, spans)
                end = len(block.text)
                left, right = _visible_extents(
                    block.parts(0, end), tab_width, _trim_offset(block.text, 0, end, opts)
                )
                return right - left

            display, mapping = _elided(
                text[start:end], spec, opts.elide, width, locale, level, tab_width,
                force=force, flatten=force, measure=measure if spans or not opts.include_trailing_spaces else None,
            )
            block = _elided_block(display, mapping, start, level, spec, locale, spans)
            parts = block.parts(0, len(block.text))
            trim = _trim_offset(display, 0, len(display), opts)
            mapping = tuple(start + index for index in mapping)
            hard = hard and not force
        indent = opts.line_offsets[i] if i < len(opts.line_offsets) else 0.
        line = _place_line(start, end, parts, hard, bool(level), y, line_options, primary,
                           tab_width, mapping, trim, indent, ink_only=ink_only)
        lines.append(line)
        y += line.height
    return _Layout(
        tuple(lines), max(line.info.width for line in lines), y, natural, min(minimum, natural)
    )


# A short, repeated measurement can reuse both the shared shapes and their
# placement. Larger documents only populate the shaped-run cache.
@lru_cache(maxsize=512)
def _short_layout(text, spec, opts, locale, revision, spans):
    return _build_layout(text, spec, opts, locale, revision, spans)


def _natural_width(text, spec, locale, revision):
    measure = _measure if len(text) <= 96 else _measure.__wrapped__
    return measure(text, spec, locale, None, 8 * _space_advance(spec, locale, revision), revision)


@lru_cache(maxsize=512)
def _measure(text, spec, locale, level, tab_width, revision):
    if text.isascii() and text.isprintable() and len(text) <= 96:
        block = _short_plain_block(text, level, spec, locale, revision)
        parts = block.whole_parts()
        if len(parts) == 1 and parts[0].shape is not None:
            return parts[0].shape.width
    return max(
        _part_width(block.whole_parts(), tab_width)
        for _, block, _ in _paragraph_blocks(text, level, spec, locale, revision)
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


def _elided(text, spec, mode, width, locale, level, tab_width, *, force=False, flatten=False, measure=None):
    source = text.translate(_FLATTEN) if flatten else text
    if measure is None:
        revision = FontResolver()._revision

        def measure(display, _mapping):
            return _measure(display, spec, locale, level, tab_width, revision)

    if not force and measure(source, range(len(source) + 1)) <= width:
        return source, range(len(source) + 1)
    contexts = None
    if any(char in source for char in _OPEN_FORMAT.values()):
        contexts = _format_context(resolve_bidi(source, level).types)
    auto = level is None
    paragraph = _elision_base(source) if auto else level
    ellipsis, mapping = _elision_candidate(source, 0, len(source), contexts, paragraph, auto)
    if measure(ellipsis, mapping) > width:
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
        if measure(candidate, candidate_mapping) <= width:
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
    return _elided(text, spec, mode, width, locale, None, 8 * _space_advance(spec, locale, FontResolver()._revision))[0]


@lru_cache(maxsize=128)
def _text_paint(shade, opacity, blend):
    paint = skia.Paint(Color=shade, AntiAlias=True, BlendMode=blend)
    if opacity != 1.:
        paint.setAlphaf(opacity * (shade >> 24) / 255)
    return paint


class TextLayout:
    """Lay out immutable text and expose Python code-point caret positions.

    The text argument is the committed buffer. With preedit, `text` and all
    query and selection indices address the composed buffer: committed prefix
    + preedit + committed suffix. Indices after insertion are shifted by the
    length of the preedit. `preeditCursor` is the insertion index plus its
    relative caret offset. All geometry is local to the top-left of the box.

    When a line is elided, its ellipsis occupies the logical range of the
    hidden text. Caret geometry for hidden indices snaps to a visible edge.
    Style spans use offsets into the committed buffer, in ascending order.
    When a span boundary splits a grapheme, its first code point supplies
    the style for the whole cluster.
    """

    __slots__ = ("_text", "_spec", "_opts", "_data", "_graphemes", "_words", "_blobs", "_spans", "_ink")

    def __init__(self, text: str, spec: FontSpec, opts: LayoutOptions = LayoutOptions(), *, spans=()):
        spans = tuple(spans)
        lower = 0
        for span in spans:
            if not lower <= span.start < span.end <= len(text):
                raise ValueError("style spans must be non-overlapping, ordered, and within the text")
            lower = span.end
        if opts.preedit is not None:
            index, preedit, _ = opts.preedit
            if not 0 <= index <= len(text):
                raise ValueError("preedit insertion index is outside the text")
            text = text[:index] + preedit + text[index:]
            spans = tuple(
                replace(span, start=span.start + (len(preedit) if span.start >= index else 0),
                        end=span.end + (len(preedit) if span.end > index else 0))
                for span in spans
            )
        self._text = text
        self._spec = spec
        self._opts = opts
        self._spans = spans
        self._data = self._graphemes = self._words = self._blobs = self._ink = None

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
            self._data = build(self._text, self._spec, self._opts, defaultLocale(), FontResolver()._revision, self._spans)

    def _prepare_ink(self, locale, revision):
        # Painter text boxes only use line metrics and glyph runs. Callers
        # that need carets (including mnemonic ranges) use full layout.
        self._data = _build_layout(self._text, self._spec, self._opts, locale, revision,
                                   self._spans, ink_only=True)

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

    def prepareDrawing(self) -> None:
        """Build and retain the glyph blobs used by subsequent draws."""
        self.layout()
        if self._blobs is None:
            self._blobs = tuple(
                tuple(
                    run.shape.textBlob(self._spec if run.style is None else run.style.font)
                    if run.shape is not None else None
                    for run in line.runs
                )
                for line in self._data.lines
            )

    def inkBounds(self) -> tuple[float, float, float, float]:
        """Return the union of the glyph bounds relative to the layout origin."""
        self.layout()
        if self._ink is None:
            resolver = FontResolver()
            bounds = skia.Rect.MakeEmpty()
            for line in self._data.lines:
                for run in line.runs:
                    shape = run.shape
                    if shape is None or not shape.glyphs:
                        continue
                    spec = self._spec if run.style is None else run.style.font
                    font = resolver.skiaFont(spec, shape.typeface)
                    for rect, (x, y) in zip(font.getBounds(shape.glyphs), shape.positions):
                        if not rect.isEmpty():
                            rect.offset(run.x + x, line.info.baseline + y)
                            bounds.join(rect)
            self._ink = bounds.x(), bounds.y(), bounds.width(), bounds.height()
        return self._ink

    def draw(
        self, canvas: skia.Canvas, x: float, y: float, color: int,
        selections: list[Selection] | tuple[Selection, ...] = (),
        clip: tuple[float, float, float, float] | None = None,
        *,
        opacity: float = 1.,
        blend_mode: skia.BlendMode = skia.BlendMode.kSrcOver,
        underlines: tuple[tuple[int, int], ...] = (),
        line_index: int | None = None,
    ) -> None:
        """Draw glyphs and decorations, with optional selection and painter state."""
        self.prepareDrawing()
        if clip is None and not selections:
            self._draw_ink(canvas, color, x, y, opacity, blend_mode, underlines, line_index=line_index)
            return
        canvas.save()
        try:
            canvas.translate(x, y)
            if clip is not None:
                canvas.clipRect(skia.Rect.MakeXYWH(*clip))
            foregrounds = []
            for selection in selections:
                paint = skia.Paint(Color=selection.background)
                if line_index is None:
                    rectangles = self.selectionRects(selection.start, selection.end)
                else:
                    line = self._data.lines[line_index]
                    rectangles = ((left, line.info.y, right - left, line.height)
                                  for left, right in _selected_spans(line, selection.start, selection.end))
                for rect in rectangles:
                    area = skia.Rect.MakeXYWH(*rect)
                    canvas.drawRect(area, paint)
                    foregrounds.append((area, selection.foreground))
            if not any(shade is not None for _, shade in foregrounds):
                self._draw_ink(canvas, color, 0., 0., opacity, blend_mode, underlines, line_index=line_index)
                return
            # Paint a glyph pixel once even where a selection intersects
            # a ligature or successive selections overlap.
            canvas.save()
            try:
                for rect, _ in foregrounds:
                    canvas.clipRect(rect, skia.ClipOp.kDifference)
                self._draw_ink(canvas, color, 0., 0., opacity, blend_mode, underlines, line_index=line_index)
            finally:
                canvas.restore()
            for i, (rect, shade) in enumerate(foregrounds):
                canvas.save()
                try:
                    canvas.clipRect(rect)
                    for above, _ in foregrounds[i + 1:]:
                        canvas.clipRect(above, skia.ClipOp.kDifference)
                    self._draw_ink(canvas, color if shade is None else shade, 0., 0., opacity,
                                   blend_mode, underlines, override_color=shade is not None, line_index=line_index)
                finally:
                    canvas.restore()
        finally:
            canvas.restore()

    def _draw_ink(self, canvas, color, x, y, opacity, blend, underlines, *, override_color=False, line_index=None):
        paint = _text_paint(color, opacity, blend)
        paints = {}
        lines = (zip(self._data.lines, self._blobs) if line_index is None
                 else ((self._data.lines[line_index], self._blobs[line_index]),))
        for line, blobs in lines:
            baseline = y + line.info.baseline
            for run, blob in zip(line.runs, blobs):
                style = run.style
                ink = paint
                if style is not None and style.color is not None and not override_color:
                    if style.color not in paints:
                        paints[style.color] = _text_paint(style.color, opacity, blend)
                    ink = paints[style.color]
                if blob is not None:
                    canvas.drawTextBlob(blob, x + run.x, baseline, ink)
                if self._spans:
                    spec = self._spec if style is None else style.font
                    if spec.underline or spec.strikeout or spec.overline:
                        metrics = run.shape.metrics if run.shape is not None else FontResolver().metrics(spec)
                        self._draw_decorations(canvas, spec, metrics, ink, x + run.x, baseline, run.width)
            if not self._spans and (self._spec.underline or self._spec.strikeout or self._spec.overline) and line.cells:
                metrics = line.runs[0].shape.metrics if line.runs else FontResolver().metrics(self._spec)
                self._draw_decorations(canvas, self._spec, metrics, paint, x + line.info.x, baseline, line.info.width)
            if underlines and not self._spec.underline:
                metrics = line.runs[0].shape.metrics if line.runs and line.runs[0].shape else FontResolver().metrics(self._spec)
                thickness = metrics.underline_thickness
                top = baseline + metrics.underline_pos - thickness / 2
                for start, end in underlines:
                    for left, right in _selected_spans(line, start, end):
                        canvas.drawRect(skia.Rect.MakeXYWH(x + left, top, right - left, thickness), paint)
            if self._opts.preedit is not None:
                start, text, _ = self._opts.preedit
                if text:
                    for left, right in _selected_spans(line, start, start + len(text)):
                        top = baseline + max(0., min(1., line.info.descent - 1.))
                        canvas.drawRect(skia.Rect.MakeXYWH(x + left, top, right - left, 1.), paint)

    @staticmethod
    def _draw_decorations(canvas, spec, metrics, paint, x, baseline, width):
        for enabled, dy, thickness in (
            (spec.underline, metrics.underline_pos, metrics.underline_thickness),
            (spec.strikeout, metrics.strikeout_pos, metrics.strikeout_thickness),
            (spec.overline, -metrics.cap_height, metrics.underline_thickness),
        ):
            if enabled:
                y = baseline + dy - thickness / 2
                canvas.drawRect(skia.Rect.MakeXYWH(x, y, width, thickness), paint)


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
