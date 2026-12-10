"""Prepared text layouts for repeated painting."""

from enum import IntEnum
from math import isfinite

from kestrelui.core import QSizeF, Qt

from .font import QFont
from .fontmetrics import _box
from .text import FontResolver, defaultLocale
from .textoption import QTextOption

_RESOLVER = FontResolver()


class _PerformanceHint(IntEnum):
    ModerateCaching = 0
    AggressiveCaching = 1


class QStaticText:
    """Cache text layout and glyph blobs for reuse at arbitrary draw origins."""

    PerformanceHint = _PerformanceHint
    ModerateCaching = _PerformanceHint.ModerateCaching
    AggressiveCaching = _PerformanceHint.AggressiveCaching

    def __init__(self, text=""):
        self._box = self._key = None
        if isinstance(text, QStaticText):
            self._text, self._width, self._format = text._text, text._width, text._format
            self._option, self._hint = QTextOption(text._option), text._hint
            self._font = QFont(text._font)
            self._box, self._key = text._box, text._key
        else:
            self._text, self._width, self._format = text, -1., Qt.AutoText
            self._option, self._hint, self._font = QTextOption(), self.ModerateCaching, QFont()

    def text(self):
        """Return the source string."""
        return self._text

    def setText(self, text):
        """Replace the source string and invalidate its prepared layout."""
        self._text, self._key = text, None

    def textWidth(self):
        """Return the preferred width, or -1 when width is unconstrained."""
        return self._width

    def setTextWidth(self, width):
        """Set the preferred logical width for wrapping."""
        if not isfinite(width):
            raise ValueError("text width must be finite")
        self._width, self._key = float(width), None

    def textFormat(self):
        """Return the plain, rich or auto-detected text format."""
        return self._format

    def setTextFormat(self, textFormat):
        """Select plain, rich or automatically detected text."""
        self._format, self._key = Qt.TextFormat(textFormat), None

    def textOption(self):
        """Return a copy of the current layout options."""
        return QTextOption(self._option)

    def setTextOption(self, option):
        """Replace the layout options."""
        self._option, self._key = QTextOption(option), None

    def performanceHint(self):
        """Return the recorded caching preference."""
        return self._hint

    def setPerformanceHint(self, hint):
        """Record the caching preference."""
        self._hint = self.PerformanceHint(hint)

    def size(self):
        """Return the occupied logical size at the last prepared font."""
        box = self._prepared(self._font)
        return QSizeF(box.right - box.left, box.height)

    def prepare(self, matrix=None, font=None):
        """Prepare logical glyph blobs for the given font and any canvas transform."""
        self._prepared(QFont() if font is None else font).layout.prepareDrawing()

    def _prepared(self, font):
        key = font._spec(), font.capitalization(), defaultLocale(), _RESOLVER._revision
        if self._key != key:
            width = self._width if self._width >= 0 else None
            self._box = _box(self._text, font, width, option=self._option, text_format=self._format)
            self._font, self._key = QFont(font), key
        return self._box
