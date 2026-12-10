"""Font measurements and shared preparation for painter text boxes."""

from dataclasses import dataclass
from functools import lru_cache
from math import ceil
import re

from kestrelui.core import QRect, QRectF, QSize, QSizeF, Qt

from .font import QFont, _capitalize, _round
from .text import FontResolver, TextLayout, defaultLocale, elideText
from .text.layout import _natural_width
from .textdocument_lite import _case_offsets, _is_rich, _parse_rich, _styled_spans
from .textoption import QTextOption

_RESOLVER = FontResolver()
_EOL = re.compile(r"\r\n|[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]")
_ELIDE = ("left", "right", "middle", "none")
_RECTS = QRect, QRectF
_TEXT_SINGLE_LINE = int(Qt.TextSingleLine)
_TEXT_SHOW_MNEMONIC = int(Qt.TextShowMnemonic)
_TEXT_HIDE_MNEMONIC = int(Qt.TextHideMnemonic)
_TEXT_EXPAND_TABS = int(Qt.TextExpandTabs)
_DISPLAY_FLAGS = _TEXT_SINGLE_LINE | _TEXT_SHOW_MNEMONIC | _TEXT_HIDE_MNEMONIC


def _mnemonics(text):
    output, marks = [], []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "&":
            index += 1
            if index == len(text):
                break
            char = text[index]
            if char != "&":
                marks.append(len(output))
        output.append(char)
        index += 1
    return "".join(output), marks


def _plain_display(text, caps, flags=0):
    if flags & _TEXT_SINGLE_LINE:
        text = _EOL.sub(" ", text)
    if flags & (_TEXT_SHOW_MNEMONIC | _TEXT_HIDE_MNEMONIC) and "&" in text:
        text, marks = _mnemonics(text)
        if flags & _TEXT_SHOW_MNEMONIC and not flags & _TEXT_HIDE_MNEMONIC:
            display, offsets = _case_offsets(text, caps)
            return display, tuple((offsets[index], offsets[index + 1]) for index in marks)
    return _capitalize(text, caps), ()


@dataclass(frozen=True, slots=True)
class _TextBox:
    layout: TextLayout
    left: float
    right: float
    height: float
    ascent: float
    underlines: tuple = ()


def _box(text, font, width, flags=0, *, option=None, tab_stops=0, text_format=Qt.PlainText, point=False):
    flags = int(flags)
    spec, caps = font._spec(), font.capitalization()
    locale, revision = defaultLocale(), _RESOLVER._revision
    replace_tabs = point or (option is None and not flags & _TEXT_EXPAND_TABS)
    line_height = _line_height(spec, locale, revision)
    if option is None:
        options = _flag_options(flags, tab_stops, width, line_height)
        suppress_colors = False
    else:
        options = option._engine_options(width, line_height)
        suppress_colors = bool(option.flags() & QTextOption.SuppressColors)
    return _prepare(
        text, spec, caps, options, flags & _DISPLAY_FLAGS,
        _is_rich(text, text_format), suppress_colors,
        replace_tabs, locale, revision,
    )


@lru_cache(maxsize=256)
def _flag_options(flags, tab_stops, width, line_height):
    return QTextOption._from_text_flags(flags, tab_stops)._engine_options(width, line_height)


@lru_cache(maxsize=512)
def _line_height(spec, locale, revision):
    metrics = _RESOLVER.metrics(spec, _RESOLVER.primary(spec, locale))
    return 1.4 * spec.pixel_size / (metrics.height or spec.pixel_size)


def _build_box(text, spec, caps, options, flags, rich, suppress_colors, replace_tabs, locale, revision):
    spans = ()
    if rich:
        display, runs = _parse_rich(text, spec, caps)
        marks = ()
        spans = _styled_spans(runs, spec, suppress_colors)
        if flags & _TEXT_SINGLE_LINE:
            display = display.replace("\n", " ")
    else:
        display, marks = _plain_display(text, caps, flags)
    if replace_tabs:
        display = display.replace("\t", " ")
    layout = TextLayout(display, spec, options, spans=spans)
    if not marks and not (spec.underline or spec.strikeout or spec.overline):
        layout._prepare_ink(locale, revision)
    lines = layout.lines
    return _TextBox(
        layout, min(line.x for line in lines), max(line.x + line.width for line in lines),
        lines[-1].baseline + lines[-1].descent, lines[0].ascent, marks,
    )


_cached_box = lru_cache(maxsize=512)(_build_box)


def _prepare(text, *args):
    return (_cached_box if len(text) <= 192 else _build_box)(text, *args)


def _vertical_offset(height, content_height, flags):
    if int(flags) & int(Qt.AlignVCenter):
        return (height - content_height) / 2
    if int(flags) & int(Qt.AlignBottom):
        return height - content_height
    return 0.


def _box_rect(rect, flags, box, integer=False):
    x, y = rect.x(), rect.y() + _vertical_offset(rect.height(), box.height, flags)
    out = QRectF(x + box.left, y, box.right - box.left, box.height)
    return out.toAlignedRect() if integer else out


def _measure_advance(text, spec, caps, length, locale, revision):
    flattened = _EOL.sub(" ", text)
    if length < 0:
        display = _capitalize(flattened, caps)
        return _natural_width(display, spec, locale, revision)
    display, offsets = _case_offsets(flattened, caps)
    limit = offsets[len(_EOL.sub(" ", text[:length]))]
    layout = TextLayout(display, spec)
    return sum((width for _, _, width, _ in layout.selectionRects(0, limit)), 0.)


_cached_advance = lru_cache(maxsize=512)(_measure_advance)


def _advance(text, spec, caps, length):
    measure = _cached_advance if len(text) <= 96 else _measure_advance
    return measure(text, spec, caps, length, defaultLocale(), _RESOLVER._revision)


@lru_cache(maxsize=256)
def _resolved_metrics(spec, locale, revision):
    face = _RESOLVER.primary(spec, locale)
    return face, _RESOLVER.metrics(spec, face)


class QFontMetricsF:
    """Fractional font measurements in logical pixels at 96 DPI."""

    _integer = False

    def __init__(self, font, paintDevice=None):
        if isinstance(font, QFontMetricsF):
            self._font, self._spec, self._caps = font._font, font._spec, font._caps
            self._face, self._metrics, self._sk_font = font._face, font._metrics, font._sk_font
            self._dpi = font._dpi
        else:
            self._font = QFont(font)
            self._dpi = type(paintDevice).logicalDpiY(paintDevice) if paintDevice is not None else 96.
            if self._dpi > 0 and self._dpi != 96 and self._font.pointSizeF() > 0:
                self._font.setPointSizeF(self._font.pointSizeF() * self._dpi / 96)
            self._spec, self._caps = self._font._spec(), self._font.capitalization()
            self._face, self._metrics = _resolved_metrics(self._spec, defaultLocale(), _RESOLVER._revision)
            self._sk_font = None

    def _bearing_font(self):
        if self._sk_font is None:
            self._sk_font = _RESOLVER.skiaFont(self._spec, self._face)
        return self._sk_font

    def _number(self, value):
        return _round(value) if self._integer else value

    def fontDpi(self):
        """Return the device resolution used to scale point-sized fonts."""
        return float(self._dpi)

    def swap(self, other):
        """Exchange two font metric snapshots."""
        fields = ("_font", "_spec", "_caps", "_face", "_metrics", "_sk_font", "_dpi")
        for name in fields:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def boundingRectChar(self, character):
        """Return the single character's bounds relative to the baseline."""
        if len(character) != 1:
            raise TypeError("expected one character")
        return self.boundingRect(character)

    def widthChar(self, character):
        """Return the advance width for a single character."""
        if len(character) != 1:
            raise TypeError("expected one character")
        return self.horizontalAdvance(character)

    def ascent(self):
        """Return the distance above the baseline."""
        return ceil(self._metrics.ascent) if self._integer else self._metrics.ascent

    def descent(self):
        """Return the distance below the baseline."""
        return ceil(self._metrics.descent) if self._integer else self._metrics.descent

    def height(self):
        """Return ascent plus descent."""
        return self.ascent() + self.descent()

    def leading(self):
        """Return the font's extra interline spacing."""
        return self._number(self._metrics.leading)

    def lineSpacing(self):
        """Return the font's baseline spacing before any paragraph line-height override."""
        return self.height() + self.leading()

    def xHeight(self):
        """Return the primary face's lowercase x height."""
        return self._number(self._metrics.x_height)

    def capHeight(self):
        """Return the primary face's capital height."""
        return self._number(self._metrics.cap_height)

    def averageCharWidth(self):
        """Return the primary face's average character width."""
        return self._number(self._metrics.avg_char_width)

    def maxWidth(self):
        """Return the primary face's maximum character width."""
        return self._number(self._metrics.max_char_width)

    def minLeftBearing(self):
        """Approximate the most negative left overhang using the face extents."""
        return self._number(self._bearing_font().getMetrics().fXMin)

    def minRightBearing(self):
        """Approximate the smallest right bearing over printable ASCII glyphs."""
        font = self._bearing_font()
        glyphs = font.textToGlyphs(_BEARING_SAMPLE)
        widths, bounds = font.getWidthsBounds(glyphs)
        return self._number(min(
            (width - rect.right() for glyph, width, rect in zip(glyphs, widths, bounds) if glyph),
            default=0.,
        ))

    def horizontalAdvance(self, text, len=-1):
        """Return the horizontal advance of text or its first len code points."""
        value = _advance(text, self._spec, self._caps, len)
        return self._number(value)

    width = horizontalAdvance

    def boundingRect(self, *args, tabStops=0):
        """Measure text at the baseline, or a formatted block inside a rectangle."""
        if len(args) == 1:
            return self._baseline_bounds(args[0], tight=False)
        if 3 <= len(args) <= 4 and isinstance(args[0], _RECTS):
            rect, flags, text = args[:3]
            if len(args) == 4:
                tabStops = args[3]
        elif 6 <= len(args) <= 7:
            rect, flags, text = QRectF(*args[:4]), args[4], args[5]
            if len(args) == 7:
                tabStops = args[6]
        else:
            raise TypeError("boundingRect expects text or rectangle, flags and text")
        box = _box(text, self._font, max(0., rect.width()), flags, tab_stops=tabStops)
        return _box_rect(rect, flags, box, self._integer)

    def tightBoundingRect(self, text):
        """Return the glyph ink bounds relative to a baseline origin."""
        return self._baseline_bounds(text, tight=True)

    def _baseline_bounds(self, text, tight):
        if not text:
            return QRect() if self._integer else QRectF()
        box = _box(text, self._font, None, Qt.TextSingleLine | Qt.TextIncludeTrailingSpaces, point=True)
        x, y, width, height = box.layout.inkBounds()
        if tight:
            rect = QRectF(x, y - box.ascent, width, height) if width and height else QRectF()
        else:
            left = min(0., x)
            top = min(-self.ascent(), -box.ascent, y - box.ascent if height else 0.)
            bottom = max(self.descent(), box.height - box.ascent, y + height - box.ascent)
            rect = QRectF(left, top, max(box.right, x + width) - left, bottom - top)
        return rect.toAlignedRect() if self._integer else rect

    def size(self, flags, text, tabStops=0):
        """Return the size needed by the formatted text without a width constraint."""
        box = _box(text, self._font, None, flags, tab_stops=tabStops)
        width = box.right - box.left
        return QSize(ceil(width), ceil(box.height)) if self._integer else QSizeF(width, box.height)

    def elidedText(self, text, mode, width, flags=0):
        """Return text fitted to width using a Unicode ellipsis when needed."""
        mode = Qt.TextElideMode(mode)
        if mode == Qt.ElideNone:
            return text
        display, _ = _plain_display(text, self._caps, int(flags) | _TEXT_SINGLE_LINE)
        return elideText(display, self._spec, _ELIDE[mode], width)

    def inFont(self, char):
        """Return whether the primary face contains this character."""
        if len(char) != 1:
            raise ValueError("inFont expects one character")
        return self.inFontUcs4(ord(char))

    def inFontUcs4(self, codepoint):
        """Return whether the primary face covers the Unicode scalar."""
        return (0 <= codepoint <= 0x10FFFF and not 0xD800 <= codepoint <= 0xDFFF
                and bool(self._face.unicharToGlyph(codepoint)))

    def underlinePos(self):
        """Return the underline's distance below the baseline."""
        return self._number(self._metrics.underline_pos)

    def overlinePos(self):
        """Return the overline's distance above the baseline."""
        return self.capHeight()

    def strikeOutPos(self):
        """Return the strikeout's distance above the baseline."""
        return self._number(-self._metrics.strikeout_pos)

    def lineWidth(self):
        """Return the underline thickness used for the face."""
        width = self._metrics.underline_thickness
        return max(1, _round(width)) if self._integer else width

    def leftBearing(self, char):
        """Return the distance from the character origin to the left ink edge."""
        if len(char) != 1:
            raise ValueError("leftBearing expects one character")
        bounds = self._bearing_font().getBounds([self._face.unicharToGlyph(ord(char))])[0]
        return self._number(bounds.left())

    def rightBearing(self, char):
        """Return the distance from the right ink edge to the next origin."""
        if len(char) != 1:
            raise ValueError("rightBearing expects one character")
        glyph = self._face.unicharToGlyph(ord(char))
        widths, bounds = self._bearing_font().getWidthsBounds([glyph])
        return self._number(widths[0] - bounds[0].right())


_BEARING_SAMPLE = "".join(map(chr, range(32, 127)))


class QFontMetrics(QFontMetricsF):
    """Integer font metrics with ascent and descent rounded up.

    Other scalar metrics round to the nearest pixel, with half pixels away
    from zero. Bounding rectangles round outward to contain their extents.
    """

    _integer = True
