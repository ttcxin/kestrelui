"""Document selection, Unicode caret movement, formatting and edits."""

from dataclasses import replace
from enum import IntEnum

from ._textdoc_blocks import Paragraph, at_format, plain_paragraphs
from ._textdoc_markup import parse_html, to_html, to_markdown
from .textblock import QTextBlock
from .textformat import (
    QTextBlockFormat, QTextCharFormat, QTextFrameFormat, QTextImageFormat, QTextListFormat, QTextTableFormat,
)
from .textobjects import _Cell, _Container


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

    @classmethod
    def fromMarkdown(cls, markdown, features=None):
        """Construct a fragment from supported Markdown."""
        from ._textdoc_markup import parse_markdown

        result = cls()
        result._blocks = parse_markdown(markdown, features)
        return result

    def toMarkdown(self, features=None):
        """Return the fragment as Markdown."""
        return to_markdown(self._blocks, features)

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
        NextCell, PreviousCell, NextRow, PreviousRow = range(21, 25)

    class SelectionType(IntEnum):
        """Identify the range to select around the cursor."""

        WordUnderCursor, LineUnderCursor, BlockUnderCursor, Document = range(4)

    def __init__(self, source=None):
        self._position = self._anchor = 0
        self._format = self._vertical_x = self._line_hint = self._view = None
        self._keep_on_insert = False
        self._visual_navigation = False
        self._copy_identity = object() if source is not None else None
        if isinstance(source, QTextCursor):
            self._document = source._document
            self._position, self._anchor = source._position, source._anchor
            self._format = None if source._format is None else QTextCharFormat(source._format)
            self._vertical_x, self._line_hint, self._view = source._vertical_x, source._line_hint, source._view
            self._keep_on_insert = source._keep_on_insert
            self._copy_identity = source._copy_identity
            self._visual_navigation = source._visual_navigation
        elif isinstance(source, QTextBlock):
            self._document = source.document()
            if self._document is not None:
                self._position = self._anchor = source.position()
        else:
            self._document = source
        if self._document is not None:
            self._document._cursors.add(self)


    def isCopyOf(self, other):
        """Return whether the cursors still share an unmodified copy identity."""
        return isinstance(other, QTextCursor) and self._copy_identity is other._copy_identity

    def visualNavigation(self):
        """Return whether cursor navigation skips invisible paragraphs."""
        return self._visual_navigation

    def setVisualNavigation(self, b):
        """Choose whether block navigation skips hidden paragraphs."""
        value = bool(b)
        if value != self._visual_navigation:
            self._copy_identity = object()
            self._visual_navigation = value

    def isNull(self):
        """Return whether the cursor has no document."""
        return self._document is None

    def keepPositionOnInsert(self):
        """Return whether external insertions at the cursor leave it in place."""
        return self._keep_on_insert

    def setKeepPositionOnInsert(self, enabled):
        """Control whether the cursor moves when text is inserted at its position."""
        self._keep_on_insert = bool(enabled)

    def verticalMovementX(self):
        """Return the stored horizontal coordinate for consecutive vertical movements."""
        return int(self._vertical_x) if self._vertical_x is not None else 0

    def setVerticalMovementX(self, x):
        """Set or clear the horizontal coordinate used for vertical movement."""
        self._vertical_x = None if x < 0 else int(x)

    def swap(self, other):
        """Exchange the document, selection and movement state of two cursors."""
        fields = ("_document", "_position", "_anchor", "_format", "_vertical_x",
                  "_line_hint", "_view", "_keep_on_insert", "_copy_identity", "_visual_navigation")
        cursors = (self, other)
        for cursor in cursors:
            if cursor._document is not None:
                cursor._document._cursors.discard(cursor)
        for name in fields:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)
        for cursor in cursors:
            if cursor._document is not None:
                cursor._document._cursors.add(cursor)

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
        if not self.isNull() and 0 <= pos < type(self._document).characterCount(self._document):
            self._move(int(pos), mode)

    def _move(self, position, mode, line=None, x=None):
        self._copy_identity = object()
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
            if operation >= self.NextCell:
                position, hint, x = self._table_step(operation), None, None
            else:
                position, hint, x = self._step(operation)
            if position == previous and hint == self._line_hint:
                return False
            self._move(position, mode, hint, x)
        return True

    def _table_step(self, operation):
        table = self.currentTable()
        if table is None:
            return self._position
        cell = table.cellAt(self)
        cells = tuple(table._cell_entries())
        if operation in (self.NextCell, self.PreviousCell):
            index = cells.index(cell._key) + (1 if operation == self.NextCell else -1)
            if 0 <= index < len(cells):
                return table._cell(table._cell_entries()[cells[index]][0]).firstPosition()
        else:
            row = cell.row() + (1 if operation == self.NextRow else -1)
            target = table.cellAt(row, 0 if operation == self.NextRow else table.columns() - 1)
            if target.isValid():
                return target.firstPosition()
        return self._position

    def _geometry(self, block):
        editor = None if self._view is None else self._view()
        if editor is not None and type(editor).document(editor) is self._document:
            return editor._paragraph_geometry(block._record)
        layout = self._document.documentLayout()
        return layout._block_geometry(block._record)

    def _visible_neighbor(self, block, step):
        result = block.next() if step > 0 else block.previous()
        while self._visual_navigation and result.isValid() and not result.isVisible():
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
                table = self.currentTable()
                if table is not None:
                    cell = table.cellAt(self)
                    row = cell.row() - 1 if direction < 0 else cell.row() + cell.rowSpan()
                    adjacent = table.cellAt(row, cell.column())
                    sequential = self._visible_neighbor(block, direction)
                    if sequential.isValid() and table.cellAt(sequential.position()) == cell:
                        other = sequential
                    elif adjacent.isValid():
                        caret = adjacent.firstCursorPosition() if direction > 0 else adjacent.lastCursorPosition()
                        other = caret.block()
                    else:
                        position = table.lastPosition() + 1 if direction > 0 else table.firstPosition() - 1
                        other = self._document.findBlock(position)
                else:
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
        selection = self.selectedTableCells()
        if selection[0] >= 0:
            return self.currentTable()._selection_fragment(*selection)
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
            if self.hasComplexSelection():
                self._clear_table_selection()
            else:
                self._document._replace(self.selectionStart(), self.selectionEnd(), (Paragraph(),), self)

    def _clear_table_selection(self):
        row, rows, column, columns = self.selectedTableCells()
        table = self.currentTable()
        cells = {cell.key: cell for r in range(row, row + rows) for c in range(column, column + columns)
                 if (cell := table._grid().get((r, c))) is not None}
        handles = sorted((table._cell(cell) for cell in cells.values()), key=lambda handle: handle.firstPosition())
        first = handles[0].firstPosition()
        self.beginEditBlock()
        try:
            for cell in reversed(handles):
                self._document._replace(cell.firstPosition(), cell.lastPosition(), (Paragraph(),))
            self._move(first, self.MoveAnchor)
            if self._document._command.changes:
                self._document._command.after_cursor = first, first
        finally:
            self.endEditBlock()

    def insertText(self, text, format=None):
        """Replace the selection with text using the supplied or current format."""
        if not self.isNull():
            fmt = self.charFormat() if format is None else QTextCharFormat(format)
            if format is None and fmt.objectType():
                for prop in (fmt.ObjectType, fmt.ObjectIndex, fmt.ImageName, fmt.ImageWidth, fmt.ImageHeight, fmt.ImageQuality):
                    fmt.clearProperty(prop)
            if self.hasComplexSelection():
                self.beginEditBlock()
                try:
                    self._clear_table_selection()
                    self.insertText(text, fmt)
                finally:
                    self.endEditBlock()
                return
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

    def currentList(self):
        """Return the list at the caret, if any."""
        return self.block().textList()

    def createList(self, format):
        """Place the current or selected paragraphs in a new list."""
        if self.isNull():
            return None
        if not isinstance(format, QTextListFormat):
            style = format
            format = QTextListFormat()
            format.setStyle(style)
        descriptor = _Container(QTextListFormat(format))
        doc = self._document
        first = doc.findBlock(self.selectionStart()).blockNumber()
        last, offset = doc._positions.locate(self.selectionEnd())
        if self.hasSelection() and not offset:
            last -= 1
        doc._change_structure({i: replace(doc._records[i].data, listing=descriptor) for i in range(first, last + 1)}, self)
        return doc._object_for(descriptor)

    def insertList(self, format):
        """Insert a new paragraph and start a list there."""
        if self.isNull():
            return None
        self.beginEditBlock()
        try:
            self.insertBlock()
            return self.createList(format)
        finally:
            self.endEditBlock()

    def currentFrame(self):
        """Return the innermost frame at the caret."""
        if self.isNull():
            return None
        path = self.block()._record.data.path
        node = next((node for node in reversed(path) if isinstance(node, _Container)), None)
        return self._document._object_for(node)

    def currentTable(self):
        """Return the innermost enclosing table, if any."""
        if self.isNull():
            return None
        path = self.block()._record.data.path
        node = next((node for node in reversed(path) if isinstance(node, _Container) and node.rows), None)
        return self._document._object_for(node) if node else None

    def _insert_container(self, descriptor, contents, *, selected=False):
        from .textdocument import _Change

        doc = self._document
        start, end = self.selectionStart(), self.selectionEnd()
        first, left = doc._positions.locate(start)
        last, right = doc._positions.locate(end)
        before = tuple(record.data for record in doc._records[first:last + 1])
        prefix = doc._fragment(start - left, start)[0]
        suffix = doc._fragment(end, end - right + len(before[-1].text))[-1]
        path = prefix.path
        if selected:
            contents = [replace(block, path=(*path, descriptor, *block.path[len(path):]))
                        for block in doc._fragment(start, end)]
        else:
            contents = [replace(block, path=(*path, descriptor, *block.path)) for block in contents]
        after = (prefix, *contents, suffix)
        added = sum(len(block.text) + 1 for block in contents) + 1
        target = (start + 1,) * 2
        doc._edit(_Change(first, before, after, start, end - start, added), self, target)
        self._format = None
        return doc._object_for(descriptor)

    def insertFrame(self, format):
        """Wrap the selection in a new frame or create an empty frame at the caret."""
        if self.isNull():
            return None
        return self._insert_container(_Container(QTextFrameFormat(format)), [Paragraph()], selected=self.hasSelection())

    def insertTable(self, rows, columns, format=None):
        """Insert a rows-by-columns table and move into its first cell."""
        if self.isNull() or rows < 1 or columns < 1:
            return None
        fmt = QTextTableFormat(format)
        fmt.setColumns(columns)
        table = _Container(fmt, rows=rows)
        blocks = [Paragraph(path=(_Cell(row, column),)) for row in range(rows) for column in range(columns)]
        return self._insert_container(table, blocks)

    def selectedTableCells(self):
        """Return first row, row count, first column and column count for a cell selection."""
        table = self.currentTable()
        if table is not None and self.hasSelection():
            first, last = table.cellAt(self.selectionStart()), table.cellAt(self.selectionEnd())
            if first.isValid() and last.isValid() and first != last:
                top, left = min(first.row(), last.row()), min(first.column(), last.column())
                bottom = max(first.row() + first.rowSpan(), last.row() + last.rowSpan())
                right = max(first.column() + first.columnSpan(), last.column() + last.columnSpan())
                return top, bottom - top, left, right - left
        return -1, -1, -1, -1

    def hasComplexSelection(self):
        """Return whether the selection covers more than one table cell."""
        return self.selectedTableCells()[0] >= 0

    def insertImage(self, format, name=None):
        """Insert an image format, resource name, or image with an optional resource name."""
        if self.isNull():
            return
        if isinstance(format, QTextImageFormat):
            image = QTextImageFormat(format)
        else:
            image = QTextImageFormat()
            if isinstance(format, str):
                image.setName(format)
            else:
                resource = str(name or f"image-{id(format):x}")
                self._document.addResource(self._document.ImageResource, resource, format)
                image.setName(resource)
        current = self.charFormat()
        self.insertText("\ufffc", image)
        self._format = current

    def insertHtml(self, html):
        """Replace the selection with the parsed HTML subset."""
        if not self.isNull():
            fragment = QTextDocumentFragment()
            fragment._blocks = parse_html(html, self._document._default_style_rules)
            self.insertFragment(fragment)

    def insertFragment(self, fragment):
        """Replace the selection with a formatted fragment."""
        if not self.isNull() and not fragment.isEmpty():
            fresh = {}
            path = self._document.findBlock(self.selectionStart())._record.data.path

            def clone(node):
                if node is None:
                    return None
                if node.key not in fresh:
                    fresh[node.key] = replace(node, key=object())
                return fresh[node.key]

            blocks = tuple(replace(block, path=(*path, *map(clone, block.path)), listing=clone(block.listing))
                           for block in fragment._blocks)
            if fragment._blocks[0].path:
                blocks = (Paragraph(path=path), *blocks)
            if fragment._blocks[-1].path:
                blocks = (*blocks, Paragraph(path=path))
            self._format = None
            self._document._replace(self.selectionStart(), self.selectionEnd(), blocks, self)

    def _delete(self, operation):
        if not self.isNull():
            if self.hasSelection():
                self.removeSelectedText()
                return
            target, _, _ = self._step(operation)
            if target != self._position:
                other = self._document.findBlock(target)
                if other._record.data.path == self.block()._record.data.path:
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

    def blockCharFormat(self):
        """Return the character formatting of the current paragraph marker."""
        return self.block().charFormat()

    def setBlockCharFormat(self, format):
        """Replace the character format of the selected paragraph markers."""
        if not self.isNull():
            self._document._format_block_markers(self, format)

    def mergeBlockCharFormat(self, format):
        """Overlay character formatting on the selected paragraph markers."""
        if not self.isNull():
            self._document._format_block_markers(self, format, merge=True)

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
        return type(self._document).findBlock(self._document, self._position) if not self.isNull() else QTextBlock()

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
