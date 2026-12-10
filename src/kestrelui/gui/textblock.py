"""Handles to document paragraphs, their formatted fragments and visual lines."""

from unicodedata import bidirectional as _bidirectional

from kestrelui.core import Qt as _Qt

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


class _FragmentIterator:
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
        return isinstance(other, _FragmentIterator) and self._block == other._block and self._index == other._index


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

    def textList(self):
        """Return the list containing this paragraph, if any."""
        if self.isValid() and self._record.data.listing is not None:
            return self._document._object_for(self._record.data.listing)
        return None

    def text(self):
        """Return paragraph text without its terminating separator."""
        return self._record.data.text if self.isValid() else ""

    def blockNumber(self):
        """Return the ordinal of the paragraph, or -1 for an invalid handle."""
        return self._record.number if self.isValid() else -1

    def next(self):
        """Return the following paragraph."""
        return type(self._document).findBlockByNumber(self._document, self.blockNumber() + 1) if self.isValid() else QTextBlock()

    def previous(self):
        """Return the preceding paragraph."""
        return self._document.findBlockByNumber(self.blockNumber() - 1) if self.isValid() else QTextBlock()

    def layout(self):
        """Return a public layout for the paragraph's visual lines."""
        from .textlayout import QTextLayout

        return QTextLayout(self) if self.isValid() else None


    def contains(self, position):
        """Return whether the document position belongs to this paragraph."""
        return self.isValid() and self.position() <= position < self.position() + self.length()

    def revision(self):
        """Return the revision recorded for this paragraph."""
        return self._record.revision if self.isValid() else 0

    def setRevision(self, rev):
        """Set this paragraph's revision metadata."""
        if self.isValid():
            self._record.revision = int(rev)

    def setLineCount(self, count):
        """Set the number of visual lines reported for this paragraph."""
        if self.isValid():
            self._record.line_count = max(0, int(count))

    def clearLayout(self):
        """Invalidate cached line layout for this paragraph."""
        if self.isValid():
            self._record.line_count = None
            self._document.documentLayout()._records_changed(self._record.number, 1, False)

    def textDirection(self):
        """Determine paragraph direction from explicit format or its first strong character."""
        direction = self.blockFormat().layoutDirection()
        if direction != _Qt.LayoutDirectionAuto:
            return direction
        for character in self.text():
            kind = _bidirectional(character)
            if kind in ("L", "R", "AL"):
                return _Qt.LeftToRight if kind == "L" else _Qt.RightToLeft
        direction = self._document.defaultTextOption().textDirection() if self.isValid() else _Qt.LeftToRight
        return _Qt.RightToLeft if direction == _Qt.RightToLeft else _Qt.LeftToRight

    def blockFormatIndex(self):
        """Return the document index of the paragraph format."""
        return self._document._format_index(self.blockFormat()) if self.isValid() else -1

    def charFormatIndex(self):
        """Return the document index of the paragraph character format."""
        return self._document._format_index(self.charFormat()) if self.isValid() else -1

    def textFormats(self):
        """Return block-relative ranges for text character formatting."""
        from .textlayout import QTextLayout

        if not self.isValid():
            return []
        return [QTextLayout.FormatRange(run.start, run.end - run.start, QTextCharFormat(run.format))
                for run in full_runs(self._record.data)]

    def lineCount(self):
        """Return the number of visual lines in this paragraph."""
        if not self.isValid():
            return 0
        if self._record.line_count is not None:
            return self._record.line_count
        return self._document.documentLayout()._line_count(self._record)

    def firstLineNumber(self):
        """Return the visual line number of the paragraph's first line."""
        if not self.isValid():
            return -1
        return sum(QTextBlock(self._document, record).lineCount()
                   for record in self._document._records[:self.blockNumber()])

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
        return _FragmentIterator(self)

    def end(self):
        """Return an iterator positioned after the last fragment."""
        return _FragmentIterator(self, end=True)

    def __iter__(self):
        return self.begin()

    def __eq__(self, other):
        return isinstance(other, QTextBlock) and (
            self._record is other._record or not self.isValid() and not other.isValid())
