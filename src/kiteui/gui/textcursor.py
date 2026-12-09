"""Document selection, Unicode caret movement, formatting and edits."""

from dataclasses import replace
from enum import IntEnum

from ._textdoc_blocks import Paragraph, at_format, plain_paragraphs
from ._textdoc_markup import parse_html, to_html
from .textblock import QTextBlock
from .textformat import QTextBlockFormat, QTextCharFormat


class QTextDocumentFragment:
    """A formatted value that can be copied between cursors and documents."""

    def __init__(self, source=None):
        if isinstance(source, QTextCursor):
            self._blocks = source._selected_blocks() if source.hasSelection() else ()
        elif isinstance(source, QTextDocumentFragment):
            self._blocks = source._blocks
        elif source is not None:
            self._blocks = tuple(record.data for record in source._records)
        else:
            self._blocks = ()

    @classmethod
    def fromPlainText(cls, text):
        """Construct a fragment containing plain text."""
        result = cls()
        result._blocks = plain_paragraphs(text)
        return result

    @classmethod
    def fromHtml(cls, html, resourceProvider=None):
        """Construct a fragment from the supported HTML subset."""
        result = cls()
        result._blocks = parse_html(html)
        return result

    def toPlainText(self):
        """Return the fragment with paragraph and soft breaks as newlines."""
        return "\n".join(block.text for block in self._blocks).replace("\u2028", "\n").replace("\xa0", " ")

    def toHtml(self, encoding=None):
        """Return the fragment as HTML."""
        return to_html(self._blocks)

    def isEmpty(self):
        """Return whether the fragment has any text or paragraph separators."""
        return not self._blocks or len(self._blocks) == 1 and not self._blocks[0].text


class QTextCursor:
    """A live position and optional selection in a text document."""

    class MoveMode(IntEnum):
        """Choose whether movement preserves the selection anchor."""

        MoveAnchor, KeepAnchor = range(2)

    class MoveOperation(IntEnum):
        """Identify logical and visual cursor movements."""

        NoMove, Start, Up, StartOfLine, StartOfBlock, StartOfWord = range(6)
        PreviousBlock, PreviousCharacter, PreviousWord, Left, WordLeft = range(6, 11)
        End, Down, EndOfLine, EndOfWord, EndOfBlock = range(11, 16)
        NextBlock, NextCharacter, NextWord, Right, WordRight = range(16, 21)

    class SelectionType(IntEnum):
        """Identify the range to select around the cursor."""

        WordUnderCursor, LineUnderCursor, BlockUnderCursor, Document = range(4)

    def __init__(self, source=None):
        self._position = self._anchor = 0
        self._format = self._vertical_x = self._line_hint = self._view = None
        if isinstance(source, QTextCursor):
            self._document = source._document
            self._position, self._anchor = source._position, source._anchor
            self._format = None if source._format is None else QTextCharFormat(source._format)
            self._vertical_x, self._line_hint, self._view = source._vertical_x, source._line_hint, source._view
        elif isinstance(source, QTextBlock):
            self._document = source.document()
            if self._document is not None:
                self._position = self._anchor = source.position()
        else:
            self._document = source
        if self._document is not None:
            self._document._cursors.add(self)

    def isNull(self):
        """Return whether the cursor has no document."""
        return self._document is None

    def document(self):
        """Return the document associated with the cursor."""
        return self._document

    def position(self):
        """Return the document-relative caret position."""
        return self._position if not self.isNull() else -1

    def anchor(self):
        """Return the document-relative selection anchor."""
        return self._anchor if not self.isNull() else -1

    def setPosition(self, pos, mode=MoveMode.MoveAnchor):
        """Move the cursor to a valid document position."""
        if not self.isNull() and 0 <= pos < self._document.characterCount():
            self._move(int(pos), mode)

    def _move(self, position, mode, line=None, x=None):
        self._position = position
        if mode != self.KeepAnchor:
            self._anchor = position
        self._format = None
        self._line_hint, self._vertical_x = line, x

    def movePosition(self, operation, mode=MoveMode.MoveAnchor, n=1):
        """Perform a movement n times and report whether all steps succeeded."""
        if self.isNull():
            return False
        operation = self.MoveOperation(operation)
        if operation == self.NoMove:
            if mode == self.MoveAnchor:
                self.clearSelection()
            return True
        if operation == self.NextCharacter and mode == self.MoveAnchor and self.hasSelection() and n > 0:
            self.clearSelection()
            n -= 1
        for _ in range(max(0, int(n))):
            previous = self._position
            position, hint, x = self._step(operation)
            if position == previous and hint == self._line_hint:
                return False
            self._move(position, mode, hint, x)
        return True

    def _geometry(self, block):
        editor = None if self._view is None else self._view()
        if editor is not None and editor.document() is self._document:
            return editor._paragraph_geometry(block._record)
        layout = self._document.documentLayout()
        return layout._geometry(block._record, layout._width())

    def _visible_neighbor(self, block, step):
        result = block.next() if step > 0 else block.previous()
        while result.isValid() and not result.isVisible():
            result = result.next() if step > 0 else result.previous()
        return result

    def _step(self, op):
        pos = self._position
        if op in (self.Start, self.End):
            return (0 if op == self.Start else self._document.characterCount() - 1), None, None
        block = self.block()
        base = block.position()
        local = pos - base
        length = block.length() - 1
        if op in (self.StartOfBlock, self.EndOfBlock):
            return base + (length if op == self.EndOfBlock else 0), None, None
        if op in (self.NextBlock, self.PreviousBlock):
            other = block.next() if op == self.NextBlock else block.previous()
            return (other.position() if other.isValid() else pos), None, None
        if op in (self.NextCharacter, self.PreviousCharacter):
            if op == self.NextCharacter and local == length:
                return min(pos + 1, self._document.characterCount() - 1), None, None
            if op == self.PreviousCharacter and local == 0:
                return max(0, pos - 1), None, None
        geometry = self._geometry(block)
        engine = geometry.engine
        number = self._line_hint if self._line_hint is not None else engine.lineForIndex(local)
        number = min(number, len(geometry.lines) - 1)
        line = geometry.lines[number]

        if op in (self.StartOfLine, self.EndOfLine):
            target = line.start if op == self.StartOfLine else line.end
            hint = number if engine.lineForIndex(target) != number else None
            return base + target, hint, None
        if op in (self.Up, self.Down):
            direction = -1 if op == self.Up else 1
            x = self._vertical_x
            if x is None:
                x = self._line_x(geometry, local, number) + geometry.left
            target_line = number + direction
            if not 0 <= target_line < len(geometry.lines):
                other = self._visible_neighbor(block, direction)
                if not other.isValid():
                    return pos, self._line_hint, x
                geometry = self._geometry(other)
                target_line = 0 if direction > 0 else len(geometry.lines) - 1
                base = other.position()
            target = geometry.engine.hitTest(x - geometry.left, geometry.tops[target_line])
            hint = target_line if geometry.engine.lineForIndex(target) != target_line else None
            return base + target, hint, x
        if op in (self.NextCharacter, self.PreviousCharacter):
            move = engine.nextCursorPosition if op == self.NextCharacter else engine.previousCursorPosition
            return base + move(local), None, None
        if op in (self.Left, self.Right):
            direction = 1 if op == self.Right else -1
            if self._line_hint is not None and number != engine.lineForIndex(local):
                if (direction < 0) != line.is_rtl and local > line.start:
                    return base + engine.previousCursorPosition(local), None, None
                return pos, None, None
            move = engine.rightCursorPosition if direction > 0 else engine.leftCursorPosition
            target = move(local)
            if target != local:
                return base + target, None, None
            other = self._visible_neighbor(block, direction * (-1 if line.is_rtl else 1))
            if other.isValid():
                other_layout = self._geometry(other)
                following = other.blockNumber() > block.blockNumber()
                other_line = other_layout.lines[0 if following else -1]
                x = other_line.x if direction > 0 else other_line.x + other_line.width
                target = other_layout.engine.hitTest(x, other_line.y)
                return other.position() + target, None, None
            return pos, self._line_hint, None
        if op in (self.WordLeft, self.WordRight):
            op = self.PreviousWord if (op == self.WordLeft) != line.is_rtl else self.NextWord
        if op in (self.StartOfWord, self.EndOfWord):
            a, b = engine.wordAt(local)
            return base + (a if op == self.StartOfWord else b), None, None
        if op in (self.NextWord, self.PreviousWord):
            forward = op == self.NextWord
            if forward:
                target = engine.nextWordBoundary(local)
                while target < length and block.text()[target].isspace():
                    target = engine.nextWordBoundary(target)
                if target == local and block.next().isValid():
                    return block.next().position(), None, None
            else:
                target = engine.previousWordBoundary(local)
                while target > 0 and block.text()[target].isspace():
                    target = engine.previousWordBoundary(target)
                if target == local and block.previous().isValid():
                    return block.previous().position() + block.previous().length() - 1, None, None
            return base + target, None, None
        return pos, self._line_hint, None

    @staticmethod
    def _line_x(geometry, local, line):
        engine = geometry.engine
        if engine.lineForIndex(local) == line:
            return engine.cursorToX(local)[0]
        info = geometry.lines[line]
        return info.x if info.is_rtl else info.x + info.width

    def select(self, selection):
        """Select the designated word, visual line, paragraph or document."""
        if self.isNull():
            return
        if selection == self.Document:
            start, end = 0, self._document.characterCount() - 1
        else:
            block = self.block()
            start = block.position()
            end = start + block.length() - 1
            if selection == self.BlockUnderCursor:
                if block.next().isValid():
                    end += 1
                elif start:
                    start -= 1
            else:
                geometry = self._geometry(block)
                offset = self.position() - start
                if selection == self.LineUnderCursor:
                    line = geometry.lines[self._line_hint if self._line_hint is not None
                                          else geometry.engine.lineForIndex(offset)]
                    a, b = line.start, line.end
                elif selection == self.WordUnderCursor:
                    a, b = geometry.engine.wordAt(offset)
                    if block.text()[a:b].isspace():
                        self.clearSelection()
                        return
                else:
                    return
                start, end = start + a, start + b
        self.setPosition(start)
        self.setPosition(end, self.KeepAnchor)

    def hasSelection(self):
        """Return whether the caret differs from the selection anchor."""
        return self._position != self._anchor

    def selectionStart(self):
        """Return the lesser endpoint of the selection."""
        return min(self.position(), self.anchor())

    def selectionEnd(self):
        """Return the greater endpoint of the selection."""
        return max(self.position(), self.anchor())

    def selection(self):
        """Return a formatted copy of the selected content."""
        return QTextDocumentFragment(self)

    def _selected_blocks(self):
        return self._document._fragment(self.selectionStart(), self.selectionEnd())

    def selectedText(self):
        """Return the selected text with U+2029 paragraph separators."""
        return "\u2029".join(block.text for block in self._selected_blocks()) if self.hasSelection() else ""

    def clearSelection(self):
        """Collapse the selection at the caret."""
        self._anchor = self._position

    def removeSelectedText(self):
        """Delete the selected range and collapse the cursor at its start."""
        if self.hasSelection():
            self._document._replace(self.selectionStart(), self.selectionEnd(), (Paragraph(),), self)

    def insertText(self, text, format=None):
        """Replace the selection with text using the supplied or current format."""
        if not self.isNull():
            fmt = self.charFormat() if format is None else QTextCharFormat(format)
            paragraphs = plain_paragraphs(text, fmt)
            if len(paragraphs) > 1:
                block_fmt = self.blockFormat()
                paragraphs = (paragraphs[0], *(replace(block, format=block_fmt, char_format=fmt)
                                               for block in paragraphs[1:]))
            self._document._replace(self.selectionStart(), self.selectionEnd(), paragraphs, self)
            self._format = fmt if format is not None or self._format is not None else None

    def insertBlock(self, format=None, charFormat=None):
        """Insert a paragraph break, optionally setting formats for the new block."""
        if not self.isNull():
            block = self.blockFormat() if format is None else QTextBlockFormat(format)
            char = self.charFormat() if charFormat is None else QTextCharFormat(charFormat)
            self._document._replace(self.selectionStart(), self.selectionEnd(),
                                    (Paragraph(), Paragraph(format=block, char_format=char)), self)
            self._format = char

    def insertHtml(self, html):
        """Replace the selection with the parsed HTML subset."""
        self.insertFragment(QTextDocumentFragment.fromHtml(html))

    def insertFragment(self, fragment):
        """Replace the selection with a formatted fragment."""
        if not self.isNull() and not fragment.isEmpty():
            self._format = None
            self._document._replace(self.selectionStart(), self.selectionEnd(), fragment._blocks, self)

    def _delete(self, operation):
        if not self.isNull():
            if self.hasSelection():
                self.removeSelectedText()
                return
            target, _, _ = self._step(operation)
            if target != self._position:
                self._document._replace(min(target, self._position), max(target, self._position),
                                        (Paragraph(),), self)

    def deleteChar(self):
        """Delete the selected range or the next grapheme."""
        self._delete(self.NextCharacter)

    def deletePreviousChar(self):
        """Delete the selected range or the previous grapheme."""
        self._delete(self.PreviousCharacter)

    def charFormat(self):
        """Return the typing format or the format immediately before the caret."""
        if self._format is not None:
            return QTextCharFormat(self._format)
        block = self.block()
        if block.isValid():
            data = block._record.data
            local = self._position - block.position()
            if local == 0 and not data.text:
                return QTextCharFormat(data.initial_format())
            return QTextCharFormat(at_format(data, max(0, local - 1)))
        return QTextCharFormat()

    def setCharFormat(self, format):
        """Replace character formatting in the selection or for subsequent text."""
        if not self.isNull():
            self._format = QTextCharFormat(format)
            if self.hasSelection():
                self._document._format_range(self, self._format)

    def mergeCharFormat(self, format):
        """Overlay character formatting while preserving other properties."""
        if not self.isNull():
            self._format = self.charFormat()
            self._format.merge(format)
            if self.hasSelection():
                self._document._format_range(self, format, merge=True)

    def blockFormat(self):
        """Return the current paragraph format."""
        return self.block().blockFormat()

    def setBlockFormat(self, format):
        """Replace formatting on each selected paragraph."""
        if not self.isNull():
            self._document._format_range(self, format, blocks=True)

    def mergeBlockFormat(self, format):
        """Overlay formatting on each selected paragraph."""
        if not self.isNull():
            self._document._format_range(self, format, merge=True, blocks=True)

    def block(self):
        """Return the paragraph containing the caret."""
        return self._document.findBlock(self._position) if not self.isNull() else QTextBlock()

    def blockNumber(self):
        """Return the zero-based paragraph number at the caret."""
        return self.block().blockNumber()

    def columnNumber(self):
        """Return the caret's position relative to its visual line."""
        if self.isNull():
            return -1
        block = self.block()
        geometry = self._geometry(block)
        local = self._position - block.position()
        number = self._line_hint if self._line_hint is not None else geometry.engine.lineForIndex(local)
        return local - geometry.lines[min(number, len(geometry.lines) - 1)].start

    def positionInBlock(self):
        """Return the caret offset from the start of its paragraph."""
        return self._position - self.block().position() if not self.isNull() else -1

    def atStart(self):
        """Return whether the caret is at the start of the document."""
        return self.position() == 0

    def atEnd(self):
        """Return whether the caret is at the end of the document."""
        return not self.isNull() and self._position == self._document.characterCount() - 1

    def atBlockStart(self):
        """Return whether the caret is at the start of a paragraph."""
        return self.positionInBlock() == 0

    def atBlockEnd(self):
        """Return whether the caret is at the end of a paragraph."""
        return not self.isNull() and self.positionInBlock() == self.block().length() - 1

    def beginEditBlock(self):
        """Group the following changes into one undo command."""
        if not self.isNull():
            self._document._begin()

    def joinPreviousEditBlock(self):
        """Extend the previous undo command with subsequent changes."""
        if not self.isNull():
            self._document._begin(join=True)

    def endEditBlock(self):
        """Close the current undo group."""
        if not self.isNull():
            self._document._end()


for _enum in (QTextCursor.MoveMode, QTextCursor.MoveOperation, QTextCursor.SelectionType):
    for _member in _enum:
        setattr(QTextCursor, _member.name, _member)
