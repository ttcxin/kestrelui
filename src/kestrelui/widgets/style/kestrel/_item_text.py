"""Prepare bounded, reusable glyph blobs for single-line item labels."""

from functools import lru_cache

import skia

from kestrelui.core import Qt
from kestrelui.gui import QFont, QFontMetrics
from kestrelui.gui.text.fonts import FontResolver, _FaceKey, defaultLocale
from kestrelui.gui.text.layout import _text_paint
from kestrelui.gui.text.shaping import _covers_printable_ascii, _shape_cached

_RESOLVER = FontResolver()
_LEFT_CENTERED = int(Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter) | int(Qt.TextSingleLine)


@lru_cache(maxsize=256)
def _ascii_face(spec, locale, revision):
    face = _FaceKey(_RESOLVER.primary(spec, locale))
    return face if _covers_printable_ascii(face) else None


@lru_cache(maxsize=4096)
def _item_ink(text, spec, face, locale):
    # The normal itemizer uses the same script for printable ASCII.
    script = "Latn" if text.lower().islower() else "Zyyy"
    run = _shape_cached(text, spec, face, False, script, locale)
    return run.width, run.metrics.ascent, run.metrics.descent, run.textBlob(spec)


def draw_item_text(painter, rect, flags, text, metrics, foreground, elide):
    """Draw the common left-aligned unadorned item using the existing HarfBuzz shape."""
    if (flags != _LEFT_CENTERED or not 0 < len(text) <= 96 or not text.isascii()
            or not text.isprintable() or text.endswith(" ") or type(metrics) is not QFontMetrics
            or metrics._caps != QFont.MixedCase or painter._custom_engine is not None):
        return False
    spec = painter._state.font._spec()
    if spec != metrics._spec or spec.underline or spec.strikeout or spec.overline:
        return False
    locale = defaultLocale()
    face = _ascii_face(spec, locale, _RESOLVER._revision)
    if face is None:
        return False
    width, ascent, descent, blob = _item_ink(text, spec, face, locale)
    if elide != Qt.ElideNone and width > rect.width():
        return False
    canvas = painter._canvas
    if canvas is not None and blob is not None:
        state = painter._state
        paint = _text_paint(foreground, state.opacity, painter._text_blend_mode())
        canvas.save()
        try:
            y = rect.y() + (rect.height() - (ascent + descent)) / 2
            canvas.translate(rect.x(), y)
            canvas.clipRect(skia.Rect.MakeXYWH(0., rect.y() - y, rect.width(), rect.height()))
            canvas.drawTextBlob(blob, 0., ascent, paint)
        finally:
            canvas.restore()
    return True
