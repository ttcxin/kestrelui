"""HarfBuzz shaping and logical itemization for the text layout engine."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import groupby
from threading import RLock

import skia
import uharfbuzz as hb

from .bidi import resolve_bidi
from .fonts import (
    FontMetricsData, FontResolver, FontSpec, _FaceKey, _IGNORABLE, _SCRIPT,
    _scale_x, _skia_font, defaultLocale,
)
from .graphemes import grapheme_boundaries

_COMMON = {"Zyyy", "Zinh", "Zzzz"}
_HARD_BREAKS = "\n\r\v\f\x85\u2028\u2029"
_FACE_LOCK = RLock()
_UNITS = 64


def _read_table(_face, tag, data):
    typeface, tables = data
    if tag not in tables:
        with _FACE_LOCK:
            if tag not in tables:
                value = typeface.copyTableData(int.from_bytes(tag.encode("latin-1"), "big"))
                tables[tag] = bytes(value) if value is not None else b""
    return tables[tag]


@lru_cache(maxsize=128)
def _face(key):
    # Keep the callback context and all table bytes alive explicitly.
    data = (key.face, {})
    return hb.Face.create_for_tables(_read_table, data), data


@lru_cache(maxsize=512)
def _hb_font(key, size, stretch):
    owner = _face(key)
    font = hb.Font(owner[0])
    font.scale = (round(size * stretch * _UNITS), round(size * _UNITS))
    hb.ot_font_set_funcs(font)
    return font, owner


@lru_cache(maxsize=128)
def _blob_font(spec, key):
    # Only the builder reads this font. Public font requests remain mutable copies.
    return _skia_font(spec, key.face)


@dataclass(frozen=True, slots=True)
class ShapedRun:
    """A glyph run in visual order, with a parallel list of logical advances.

    Glyph positions are relative to the run origin and baseline. Boundaries
    and glyph clusters are code-point offsets relative to the run's start.
    """

    typeface: skia.Typeface
    metrics: FontMetricsData
    boundaries: tuple[int, ...]
    advances: tuple[float, ...]
    glyphs: tuple[int, ...]
    positions: tuple[tuple[float, float], ...]
    clusters: tuple[int, ...]
    width: float

    def textBlob(self, spec: FontSpec) -> skia.TextBlob | None:
        """Build a Skia text blob with the run's glyph positions."""
        if not self.glyphs:
            return None
        builder = skia.TextBlobBuilder()
        builder.allocRunPos(
            _blob_font(spec, _FaceKey(self.typeface)), self.glyphs,
            [skia.Point(x, y) for x, y in self.positions],
        )
        return builder.make()


@dataclass(frozen=True, slots=True)
class TextSpan:
    """Half-open code-point range with a font and optional ARGB foreground."""

    start: int
    end: int
    font: FontSpec
    color: int | None = None
    object_size: tuple[float, float, float] | None = None


@dataclass(frozen=True, slots=True)
class _Item:
    start: int
    end: int
    level: int
    face: _FaceKey
    script: str
    is_tab: bool = False
    style: TextSpan | None = None


@lru_cache(maxsize=128)
def _covers_printable_ascii(face):
    return all(face.face.unicharsToGlyphs(range(32, 127)))


def _itemize(text, boundaries, levels, base_level, spec, locale, spans=(), offset=0):
    resolver = FontResolver()
    primary = _FaceKey(resolver.primary(spec, locale))
    # Printable ASCII has only Latin and common scripts. A uniform bidi
    # level and complete primary face make the entire string one item.
    if (text and not spans and text.isascii() and text.isprintable()
            and levels.count(levels[0]) == len(text) and _covers_printable_ascii(primary)):
        script = "Latn" if text.lower().islower() else "Zyyy"
        return [_Item(0, len(text), levels[0], primary, script)]
    items = []
    level = base_level
    previous_script = ""
    previous_level = level
    remaining = iter(spans)
    style = next(remaining, None)
    for start, end in zip(boundaries, boundaries[1:]):
        cluster = text[start:end]
        # X9 removal is for bidi only. Keep joiners and other format
        # characters in the shaping buffer so they retain their effect.
        if levels[start] is not None:
            level = levels[start]
        if level != previous_level:
            previous_script = ""
        actual_script = next(
            (script for ch in cluster if (script := _SCRIPT(ord(ch))) not in _COMMON), ""
        )
        if actual_script:
            previous_script = actual_script
        tab = cluster == "\t"
        while style is not None and style.end <= offset + start:
            style = next(remaining, None)
        active = style if style is not None and style.start <= offset + start else None
        font = spec if active is None else active.font
        if tab:
            face = primary if active is None else _FaceKey(resolver.primary(font, locale))
        else:
            face = _FaceKey(resolver.forCluster(font, cluster, locale))
        items.append((start, end, level, face, actual_script or previous_script, tab, active))
        previous_level = level

    # At the leading edge of each level, inherit the next strong script.
    following_script = "Zyyy"
    following_level = base_level
    for i in range(len(items) - 1, -1, -1):
        start, end, level, face, script, tab, style = items[i]
        if level != following_level:
            following_script = "Zyyy"
        if script:
            following_script = script
        else:
            items[i] = (start, end, level, face, following_script, tab, style)
        following_level = level

    result = []
    for start, end, level, face, script, tab, style in items:
        if result and not tab:
            previous = result[-1]
            if (not previous.is_tab and previous.level == level and previous.face == face
                    and previous.script == script and previous.style == style):
                result[-1] = _Item(previous.start, end, level, face, script, style=style)
                continue
        result.append(_Item(start, end, level, face, script, tab, style))
    return result


@lru_cache(maxsize=256)
def _shape_font(spec, key):
    scale_x = _scale_x(spec, key.face)
    font, owner = _hb_font(key, spec.pixel_size, scale_x)
    features = dict(spec.features)
    if not spec.kerning:
        features["kern"] = 0
    return font, owner, FontResolver().metrics(spec, key.face), features


@lru_cache(maxsize=4096)
def _shape_cached(text, spec, key, rtl, script, locale):
    boundaries = grapheme_boundaries(text)
    font, _owner, metrics, features = _shape_font(spec, key)
    buffer = hb.Buffer()
    ascii_printable = text.isascii() and text.isprintable()
    if ascii_printable:
        buffer.add_str(text)
    else:
        buffer.add_codepoints([cp if not 0xD800 <= cp <= 0xDFFF else 0xFFFD for cp in map(ord, text)])
    buffer.direction = "rtl" if rtl else "ltr"
    buffer.script = script
    buffer.language = locale
    buffer.flags = hb.BufferFlags.REMOVE_DEFAULT_IGNORABLES
    hb.shape(font, buffer, features)

    # Group HarfBuzz clusters into the editor's grapheme clusters. For a
    # multi-grapheme ligature, distribute its advance across caret stops.
    advances = [0.] * (len(boundaries) - 1)
    glyphs, points, clusters = [], [], []
    infos, positions = buffer.glyph_infos or (), buffer.glyph_positions or ()
    if (ascii_printable and not rtl and len(infos) == len(text)
            and all(info.cluster == i for i, info in enumerate(infos))):
        # The simple case has one glyph per grapheme in logical order.
        # Ligatures, decompositions and reordered glyphs use cluster grouping.
        x = 0.
        for i, (info, pos) in enumerate(zip(infos, positions)):
            word_space = spec.word_spacing if text[i] == " " else 0.
            advance = max(0., pos.x_advance / _UNITS * spec.letter_spacing_factor
                          + spec.letter_spacing + word_space)
            advances[i] = advance
            glyphs.append(info.codepoint)
            points.append((x + pos.x_offset / _UNITS, -pos.y_offset / _UNITS))
            x += advance
        clusters = range(len(text))
    elif infos:
        records = [
            (bisect_right(boundaries, info.cluster) - 1, info.codepoint, pos)
            for info, pos in zip(infos, positions)
        ]
        groups = [(index, list(group)) for index, group in groupby(records, key=lambda row: row[0])]
        starts = sorted(index for index, _ in groups)
        ends = dict(zip(starts, starts[1:] + [len(advances)]))
        x = 0.
        for index, group in groups:
            stop = ends[index]
            active = [
                i for i in range(index, stop)
                if not all(_IGNORABLE(ord(ch)) for ch in text[boundaries[i]:boundaries[i + 1]])
            ]
            raw_width = sum(pos.x_advance for _, _, pos in group) / _UNITS
            start_x = x
            if active:
                for i in active:
                    word_space = spec.word_spacing if text[boundaries[i]] in {" ", "\u00a0"} else 0.
                    advances[i] = max(
                        0., raw_width / len(active) * spec.letter_spacing_factor + spec.letter_spacing + word_space
                    )
                x += sum(advances[index:stop])
            for _, glyph, pos in group:
                glyphs.append(glyph)
                clusters.append(boundaries[index])
                points.append((start_x + pos.x_offset / _UNITS, -pos.y_offset / _UNITS))
                start_x += pos.x_advance / _UNITS
    return ShapedRun(
        key.face, metrics, boundaries, tuple(advances), tuple(glyphs),
        tuple(points), tuple(clusters), sum(advances),
    )


def _shape(text, spec, item, locale):
    if item.style is not None:
        spec = item.style.font
        if item.style.object_size is not None:
            width, ascent, descent = item.style.object_size
            boundaries = grapheme_boundaries(text)
            metrics = FontResolver().metrics(spec, item.face.face)
            metrics = replace(metrics, ascent=ascent, descent=descent, leading=0.,
                              height=ascent + descent, line_spacing=ascent + descent)
            advances = (width,) * (len(boundaries) - 1)
            return ShapedRun(item.face.face, metrics, boundaries, advances, (), (), (), sum(advances))
    return _shape_cached(text, spec, item.face, bool(item.level % 2), item.script, locale)


def shape_text(
    text: str, spec: FontSpec, base_level: int | None = None, *,
    locale: str | None = None,
) -> tuple[tuple[int, int, int, ShapedRun], ...]:
    """Shape one paragraph of inline text into logical (start, end, level, run) tuples.

    Tabs require a line origin to determine their advance and are omitted.
    """
    locale = locale or defaultLocale()
    bidi = resolve_bidi(text, base_level)
    boundaries = grapheme_boundaries(text)
    return tuple(
        (item.start, item.end, item.level, _shape(text[item.start:item.end], spec, item, locale))
        for item in _itemize(text, boundaries, bidi.line_levels(), bidi.paragraph_level, spec, locale)
        if not item.is_tab
    )
