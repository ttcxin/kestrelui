"""Handles to document paragraphs, their formatted fragments and visual lines."""

from kiteui.core import QPointF, QRectF

from ._textdoc_blocks import full_runs
from .textformat import QTextBlockFormat, QTextCharFormat


class QTextBlockUserData:
    """Base class for application-owned metadata attached to a text block."""


class QTextFragment:
    """An immutable view of a range with one character format."""

    def __init__(self, text="", position=-1, format=None):
        self._text = text
        self._position = position
        self._format = format

    def isValid(self):
        """Return whether a fragment contains a valid range."""
        return self._position >= 0

    def position(self):
        """Return the fragment's document position."""
        return self._position

    def length(self):
        """Return the number of code points in the fragment."""
        return len(self._text)

    def text(self):
        """Return the fragment's text."""
        return self._text

    def charFormat(self):
        """Return a copy of the fragment's character format."""
        return QTextCharFormat(self._format)


class _BlockIterator:
    def __init__(self, block, end=False):
        self._block = block
        self._runs = tuple(full_runs(block._record.data)) if block.isValid() else ()
        self._index = len(self._runs) if end else 0

    def atEnd(self):
        """Return whether there are more fragments."""
        return self._index >= len(self._runs)

    def fragment(self):
        """Return the fragment at the current iterator position."""
        if self.atEnd() or not self._block.isValid():
            return QTextFragment()
        run = self._runs[self._index]
        return QTextFragment(self._block.text()[run.start:run.end], self._block.position() + run.start, run.format)

    def __iter__(self):
        return self

    def __next__(self):
        if self.atEnd():
            raise StopIteration
        fragment = self.fragment()
        self._index += 1
        return fragment

    def __iadd__(self, offset):
        self._index = max(0, min(len(self._runs), self._index + offset))
        return self

    def __eq__(self, other):
        return isinstance(other, _BlockIterator) and self._block == other._block and self._index == other._index


class _TextLine:
    def __init__(self, geometry=None, index=-1):
        self._geometry = geometry
        self._index = index

    def isValid(self):
        """Return whether this handle refers to a line."""
        return self._geometry is not None

    def rect(self):
        """Return the visual line rectangle in block coordinates."""
        return self._geometry.line_rect(self._index) if self.isValid() else QRectF()

    naturalTextRect = rect

    def position(self):
        """Return the visual origin within the paragraph."""
        return self.rect().topLeft()

    def textStart(self):
        """Return the line's block-relative starting offset."""
        return self._geometry.lines[self._index].start if self.isValid() else 0

    def textLength(self):
        """Return the number of code points in the line."""
        return self._geometry.lines[self._index].end - self.textStart() if self.isValid() else 0

    def height(self):
        """Return the visual line height in pixels."""
        return self.rect().height()

    def width(self):
        """Return the visual line width in pixels."""
        return self.rect().width()

    naturalTextWidth = width

    def lineNumber(self):
        """Return the line's index within the paragraph."""
        return self._index

    def x(self):
        """Return the horizontal origin in the paragraph."""
        return self.rect().x()

    def y(self):
        """Return the vertical origin in the paragraph."""
        return self.rect().y()


class _BlockLayout:
    def __init__(self, geometry):
        self._geometry = geometry

    def lineCount(self):
        """Return the number of visual lines in the block."""
        return len(self._geometry.lines)

    def lineAt(self, number):
        """Return visual line geometry at the supplied index."""
        return _TextLine(self._geometry, number) if 0 <= number < self.lineCount() else _TextLine()

    def lineForTextPosition(self, position):
        """Find a visual line by its block-relative text position."""
        return self.lineAt(self._geometry.engine.lineForIndex(position))

    def boundingRect(self):
        """Return the block's local bounds."""
        return QRectF(0, 0, self._geometry.width, self._geometry.height)

    def position(self):
        """Return the layout origin in block coordinates."""
        return QPointF()


class QTextBlock:
    """A live handle to a paragraph of a QTextDocument."""

    def __init__(self, document=None, record=None):
        if isinstance(document, QTextBlock):
            document, record = document._document, document._record
        self._document = document
        self._record = record

    def isValid(self):
        """Return whether the paragraph still exists in its document."""
        return self._record is not None and self._record.number >= 0

    def document(self):
        """Return the associated document, if the paragraph is valid."""
        return self._document if self.isValid() else None

    def position(self):
        """Return the paragraph's starting code-point position."""
        return self._document._positions.start(self._record.number) if self.isValid() else -1

    def length(self):
        """Return the paragraph length including its terminating separator."""
        return len(self._record.data.text) + 1 if self.isValid() else 0

    def text(self):
        """Return paragraph text without its terminating separator."""
        return self._record.data.text if self.isValid() else ""

    def blockNumber(self):
        """Return the ordinal of the paragraph, or -1 for an invalid handle."""
        return self._record.number if self.isValid() else -1

    def next(self):
        """Return the following paragraph."""
        return self._document.findBlockByNumber(self.blockNumber() + 1) if self.isValid() else QTextBlock()

    def previous(self):
        """Return the preceding paragraph."""
        return self._document.findBlockByNumber(self.blockNumber() - 1) if self.isValid() else QTextBlock()

    def layout(self):
        """Return a lightweight snapshot of the paragraph's visual lines."""
        if not self.isValid():
            return None
        layout = self._document.documentLayout()
        return _BlockLayout(layout._geometry(self._record, layout._width()))

    def lineCount(self):
        """Return the number of visual lines in this paragraph."""
        return self._document.documentLayout()._line_count(self._record) if self.isValid() else 0

    def firstLineNumber(self):
        """Return the visual line number of the paragraph's first line."""
        if not self.isValid():
            return -1
        layout = self._document.documentLayout()
        return sum(layout._line_count(record) for record in self._document._records[:self.blockNumber()])

    def userState(self):
        """Return the user state, initially -1."""
        return self._record.state if self.isValid() else -1

    def setUserState(self, state):
        """Set the integer state associated with the paragraph."""
        if self.isValid():
            self._record.state = int(state)

    def userData(self):
        """Return application-owned data attached to the paragraph."""
        return self._record.user_data if self.isValid() else None

    def setUserData(self, data):
        """Attach application-owned data to the paragraph."""
        if self.isValid():
            self._record.user_data = data

    def isVisible(self):
        """Return whether this paragraph participates in layout."""
        return self.isValid() and self._record.visible

    def setVisible(self, visible):
        """Show or hide this paragraph in layout."""
        if self.isValid() and self._record.visible != bool(visible):
            self._record.visible = bool(visible)
            self._document.documentLayout()._invalidate()

    def blockFormat(self):
        """Return a copy of the paragraph's block format."""
        return QTextBlockFormat(self._record.data.block_format() if self.isValid() else None)

    def charFormat(self):
        """Return a copy of the character format associated with the paragraph."""
        return QTextCharFormat(self._record.data.initial_format() if self.isValid() else None)

    def begin(self):
        """Return an iterator over the paragraph's character fragments."""
        return _BlockIterator(self)

    def end(self):
        """Return an iterator positioned after the last fragment."""
        return _BlockIterator(self, end=True)

    def __iter__(self):
        return self.begin()

    def __eq__(self, other):
        return isinstance(other, QTextBlock) and (
            self._record is other._record or not self.isValid() and not other.isValid())
