"""Document-owned lists, frames and tables, backed by paragraph ranges."""

from dataclasses import dataclass, field, replace
from itertools import groupby

from kestrelui.core._dispatch import _class_method, _signal
from kestrelui.core import QObject

from ._textdoc_blocks import Paragraph
from .textformat import QTextFormat, QTextFrameFormat, QTextListFormat, QTextTableCellFormat, QTextTableFormat


@dataclass(frozen=True, slots=True, eq=False)
class _Container:
    format: object
    key: object = field(default_factory=object)
    rows: int = 0
    start: int = 1


@dataclass(frozen=True, slots=True, eq=False)
class _Cell:
    row: int
    column: int
    rows: int = 1
    columns: int = 1
    format: QTextTableCellFormat | None = None
    key: object = field(default_factory=object)

    def coordinates(self):
        for row in range(self.row, self.row + self.rows):
            for column in range(self.column, self.column + self.columns):
                yield row, column


def _marker(fmt, number):
    style = fmt.style()
    if style >= fmt.ListSquare:
        return {fmt.ListCircle: "◦", fmt.ListSquare: "▪"}.get(style, "•")
    if style in (fmt.ListLowerAlpha, fmt.ListUpperAlpha) and number > 0:
        value = ""
        while number:
            number, digit = divmod(number - 1, 26)
            value = chr(65 + digit) + value
        if style == fmt.ListLowerAlpha:
            value = value.lower()
    elif style in (fmt.ListLowerRoman, fmt.ListUpperRoman) and 0 < number < 4000:
        value = ""
        for base, digits in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                             (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"),
                             (4, "IV"), (1, "I")):
            count, number = divmod(number, base)
            value += digits * count
        if style == fmt.ListLowerRoman:
            value = value.lower()
    else:
        value = str(number)
    return fmt.numberPrefix() + value + fmt.numberSuffix()


class QTextObject(QObject):
    """Base class for a formatting object owned by a text document."""

    _format_class = QTextFormat

    def __init__(self, document, key=None):
        super().__init__(document)
        self._document = document
        self._key = key

    def document(self):
        """Return the owning document."""
        return self._document

    def objectIndex(self):
        """Return the document's identifier for this object."""
        return self._document._object_index(self._key)

    def formatIndex(self):
        """Return the document's index for this object's current format."""
        return self._document._format_index(type(self).format(self))

    def format(self):
        """Return an independent copy of the current object format."""
        descriptor, _ = self._document._structure().get(self._key, (None, ()))
        if descriptor is None:
            return self._format_class()
        return self._format_class(descriptor.format)

    def _members(self):
        return self._document._structure().get(self._key, (None, ()))[1]

    def _set_format(self, fmt):
        descriptor, members = self._document._structure().get(self._key, (None, ()))
        if descriptor is None:
            return
        replacement = replace(descriptor, format=self._format_class(fmt))
        updates = {}
        for i in members:
            block = self._document._records[i].data
            if block.listing is descriptor:
                updates[i] = replace(block, listing=replacement)
            else:
                updates[i] = replace(block, path=tuple(replacement if part is descriptor else part for part in block.path))
        self._document._change_structure(updates)


class QTextBlockGroup(QTextObject):
    """A document object associated with a collection of blocks."""


    def blockInserted(self, block):
        """Refresh document layout after a paragraph joins this group."""
        self._refresh_block(block)

    def blockRemoved(self, block):
        """Refresh document layout after a paragraph leaves this group."""
        self._refresh_block(block)

    def blockFormatChanged(self, block):
        """Refresh document layout after a member's format changes."""
        self._refresh_block(block)

    def _refresh_block(self, block):
        layout = self._document.documentLayout()
        _signal(layout, "updateBlock").emit(block)

    def blockList(self):
        """Return the blocks belonging to the group in document order."""
        return [self._document.findBlockByNumber(i) for i in self._members()]


class QTextList(QTextBlockGroup):
    """A bullet or numbered list that uses the document's live blocks."""

    _format_class = QTextListFormat

    def count(self):
        """Return the number of items."""
        return len(self._members())

    def item(self, index):
        """Return the block at index, or an invalid block outside the list."""
        members = self._members()
        return self._document.findBlockByNumber(members[index] if 0 <= index < len(members) else -1)

    def itemNumber(self, block):
        """Return the zero-based index of a member block, or -1."""
        if block.document() is not self._document:
            return -1
        self._document._structure()
        return self._document._list_number.get((self._key, block.blockNumber()), -1)

    def itemText(self, block):
        """Return the displayed marker for a member block."""
        index = type(self).itemNumber(self, block)
        if index < 0:
            return ""
        descriptor = self._document._structure()[self._key][0]
        marker = block.blockFormat().marker()
        if marker:
            return "☑" if marker == block.blockFormat().Checked else "☐"
        return _marker(descriptor.format, descriptor.start + index)

    def add(self, block):
        """Make the supplied document block a member of this list."""
        self._set_membership(block, True)

    def remove(self, block):
        """Remove the supplied block from this list."""
        self._set_membership(block, False)

    def removeItem(self, index):
        """Remove the item at index."""
        type(self).remove(self, type(self).item(self, index))

    def _set_membership(self, block, add):
        if block.document() is not self._document or not block.isValid():
            return
        descriptor = self._document._structure().get(self._key, (None, ()))[0]
        data = block._record.data
        if descriptor is None or (not add and data.listing is not descriptor):
            return
        self._document._change_structure({block.blockNumber(): replace(data, listing=descriptor if add else None)})

    def setFormat(self, format):
        """Change marker styling for the whole list."""
        self._set_format(format)


class _FrameIterator:
    """A position among a frame's immediate blocks and child frames."""

    def __init__(self, frame=None, end=False):
        self._frame = frame
        self._items = () if frame is None else tuple(frame._frame_items())
        self._index = len(self._items) if end else 0

    def atEnd(self):
        """Return whether the iterator is at its end."""
        return self._index >= len(self._items)

    def currentFrame(self):
        """Return the frame at the iterator, if any."""
        item = None if self.atEnd() else self._items[self._index]
        return item if isinstance(item, QTextFrame) else None

    def currentBlock(self):
        """Return the block at the iterator, or an invalid handle."""
        from .textblock import QTextBlock

        item = None if self.atEnd() else self._items[self._index]
        return item if isinstance(item, QTextBlock) else QTextBlock()

    def __iter__(self):
        return self

    def __next__(self):
        if self.atEnd():
            raise StopIteration
        item = self._items[self._index]
        self._index += 1
        return item

    def __iadd__(self, offset):
        self._index = max(0, min(len(self._items), self._index + offset))
        return self

    def __isub__(self, offset):
        return self.__iadd__(-offset)

    def __eq__(self, other):
        return isinstance(other, _FrameIterator) and self._frame is other._frame and self._index == other._index


class QTextFrame(QTextObject):
    """A container of paragraphs, tables and child frames."""

    iterator = _FrameIterator
    _format_class = QTextFrameFormat

    def _members(self):
        return range(self._document.blockCount()) if self._key is None else super()._members()

    def _frame_items(self):
        seen = set()
        for i in self._members():
            path = self._document._records[i].data.path
            keys = [part.key for part in path if isinstance(part, _Container)]
            level = keys.index(self._key) + 1 if self._key is not None else 0
            if level == len(keys):
                yield self._document.findBlockByNumber(i)
            elif keys[level] not in seen:
                seen.add(keys[level])
                yield self._document._object_for(self._document._structure()[keys[level]][0])

    def childFrames(self):
        """Return the immediate child frames in document order."""
        return [item for item in self._frame_items() if isinstance(item, QTextFrame)]

    def parentFrame(self):
        """Return the containing frame, or None for the root."""
        members = self._members()
        if self._key is None or not members:
            return None
        doc = self._document
        keys = [part.key for part in doc._records[members[0]].data.path if isinstance(part, _Container)]
        level = keys.index(self._key)
        return doc._object_for(doc._structure()[keys[level - 1]][0]) if level else doc.rootFrame()

    def begin(self):
        """Return an iterator at the first child."""
        return self.iterator(self)

    def end(self):
        """Return an iterator just after the last child."""
        return self.iterator(self, True)

    def __iter__(self):
        return type(self).begin(self)

    def firstPosition(self):
        """Return the first document position inside the frame."""
        members = self._members()
        return self._document._positions.start(members[0]) if members else -1

    def lastPosition(self):
        """Return the last document position inside the frame."""
        members = self._members()
        return self._document._positions.start(members[-1] + 1) - 1 if members else -1

    def _cursor(self, position):
        from .textcursor import QTextCursor

        cursor = QTextCursor(self._document if position >= 0 else None)
        cursor.setPosition(position)
        return cursor

    def firstCursorPosition(self):
        """Return a cursor at the frame's first position."""
        return self._cursor(type(self).firstPosition(self))

    def lastCursorPosition(self):
        """Return a cursor at the frame's last position."""
        return self._cursor(type(self).lastPosition(self))

    def format(self):
        """Return a copy of the frame format."""
        return QTextFrameFormat(self._document._root_format) if self._key is None else super().format()

    frameFormat = format

    def setFrameFormat(self, format):
        """Apply a frame format."""
        if self._key is None:
            self._document._root_format = QTextFrameFormat(format)
            self._document.documentLayout()._invalidate()
        else:
            self._set_format(format)


class QTextTableCell:
    """A handle to a table cell, including cells spanning multiple coordinates."""

    def __init__(self, other=None):
        self._table = other._table if isinstance(other, QTextTableCell) else None
        self._key = other._key if isinstance(other, QTextTableCell) else None

    def _entry(self):
        return self._table._cell_entries().get(self._key, (None, ())) if self._table else (None, ())

    def isValid(self):
        """Return whether this cell is in the current document."""
        return self._entry()[0] is not None

    def row(self):
        """Return the top row of this cell."""
        cell = self._entry()[0]
        return cell.row if cell else -1

    def column(self):
        """Return the leftmost column of this cell."""
        cell = self._entry()[0]
        return cell.column if cell else -1

    def rowSpan(self):
        """Return the number of rows covered."""
        cell = self._entry()[0]
        return cell.rows if cell else 0

    def columnSpan(self):
        """Return the number of columns covered."""
        cell = self._entry()[0]
        return cell.columns if cell else 0

    def firstPosition(self):
        """Return the document position at the start of the cell."""
        _, members = self._entry()
        return self._table.document()._positions.start(members[0]) if members else -1

    def lastPosition(self):
        """Return the document position at the end of the cell."""
        _, members = self._entry()
        return self._table.document()._positions.start(members[-1] + 1) - 1 if members else -1

    def firstCursorPosition(self):
        """Return a cursor at the beginning of the cell."""
        from .textcursor import QTextCursor

        return self._table._cursor(self.firstPosition()) if self._table else QTextCursor()

    def lastCursorPosition(self):
        """Return a cursor at the end of the cell."""
        from .textcursor import QTextCursor

        return self._table._cursor(self.lastPosition()) if self._table else QTextCursor()

    def format(self):
        """Return a copy of the cell's character format."""
        cell = self._entry()[0]
        fmt = QTextTableCellFormat(cell.format if cell else None)
        if cell:
            fmt.setProperty(fmt.TableCellRowSpan, cell.rows)
            fmt.setProperty(fmt.TableCellColumnSpan, cell.columns)
        return fmt

    def setFormat(self, format):
        """Set the cell's formatting while preserving its span."""
        cell, members = self._entry()
        if cell is None:
            return
        doc = self._table.document()
        replacement = replace(cell, format=QTextTableCellFormat(format))
        updates = {}
        for i in members:
            block = doc._records[i].data
            updates[i] = replace(block, path=tuple(replacement if part is cell else part for part in block.path))
        doc._change_structure(updates)

    def tableCellFormatIndex(self):
        """Return the document's format index for this cell."""
        return self._table.document()._format_index(self.format()) if self.isValid() else -1

    def __eq__(self, other):
        return isinstance(other, QTextTableCell) and self._table is other._table and self._key is other._key


class QTextTable(QTextFrame):
    """A rectangular grid of editable document cells."""

    _format_class = QTextTableFormat

    def rows(self):
        """Return the number of table rows."""
        descriptor = self._document._structure().get(self._key, (None, ()))[0]
        return descriptor.rows if descriptor else 0

    def columns(self):
        """Return the number of table columns."""
        return type(self).format(self).columns() if type(self).rows(self) else 0

    def setFormat(self, format):
        """Change table styling while preserving the grid dimensions."""
        fmt = QTextTableFormat(format)
        fmt.setColumns(type(self).columns(self))
        self._set_format(fmt)

    setFrameFormat = setFormat

    def _cell_entries(self):
        self._document._structure()
        return self._document._table_cells.get(self._key, {})

    def _cell(self, descriptor):
        result = QTextTableCell()
        if descriptor is not None:
            result._table, result._key = self, descriptor.key
        return result

    def _grid(self):
        self._document._structure()
        return self._document._table_grid.get(self._key, {})

    def cellAt(self, row, column=None):
        """Find a cell at a grid coordinate, document position or cursor."""
        if column is not None:
            return self._cell(self._grid().get((row, column)))
        if hasattr(row, "position"):
            if row.document() is not self._document:
                return QTextTableCell()
            row = row.position()
        block = self._document.findBlock(row)
        if block.isValid():
            path = block._record.data.path
            for i, node in enumerate(path[:-1]):
                if node.key is self._key:
                    return self._cell(path[i + 1])
        return QTextTableCell()

    def rowStart(self, cursor):
        """Return a cursor at the first cell covering the cursor's row."""
        return type(self).cellAt(self, type(self).cellAt(self, cursor).row(), 0).firstCursorPosition()

    def rowEnd(self, cursor):
        """Return a cursor at the end of the last cell covering the cursor's row."""
        return type(self).cellAt(self, type(self).cellAt(self, cursor).row(), type(self).columns(self) - 1).lastCursorPosition()

    def _selection_fragment(self, row, rows, column, columns):
        doc = self._document
        descriptor, _ = doc._structure()[self._key]
        fmt = type(self).format(self)
        fmt.setColumns(columns)
        widths = fmt.columnWidthConstraints()
        if widths:
            fmt.setColumnWidthConstraints(widths[column:column + columns])
        fmt.setHeaderRowCount(max(0, min(rows, fmt.headerRowCount() - row)))
        table = replace(descriptor, format=fmt, rows=rows)
        contents = []
        for cell, members in self._cell_entries().values():
            top, left = max(cell.row, row), max(cell.column, column)
            bottom, right = min(cell.row + cell.rows, row + rows), min(cell.column + cell.columns, column + columns)
            if top >= bottom or left >= right:
                continue
            clipped = replace(cell, row=top - row, column=left - column, rows=bottom - top, columns=right - left)
            for number in members:
                block = doc._records[number].data
                level = next(i for i, node in enumerate(block.path) if node.key is self._key)
                contents.append(replace(block, path=(table, clipped, *block.path[level + 2:])))
        return tuple(sorted(contents, key=lambda block: (block.path[1].row, block.path[1].column)))

    def _contents(self):
        return [(cell, [self._document._records[i].data for i in members])
                for cell, members in self._cell_entries().values()]

    def _replace_grid(self, rows, columns, contents, constraints=None):
        doc = self._document
        descriptor, members = doc._structure()[self._key]
        old_path = doc._records[members[0]].data.path
        level = old_path.index(descriptor)
        parent = old_path[:level]
        if not rows or not columns:
            doc._splice_structure(members[0], members[-1] + 1, ())
            return
        fmt = type(self).format(self)
        fmt.setColumns(columns)
        if constraints is not None:
            fmt.setColumnWidthConstraints(constraints)
        new = replace(descriptor, format=fmt, rows=rows)
        covered = {point for cell, _ in contents for point in cell.coordinates()}
        for row in range(rows):
            for column in range(columns):
                if (row, column) not in covered:
                    contents.append((_Cell(row, column), [Paragraph()]))
        paragraphs = []
        for cell, blocks in sorted(contents, key=lambda entry: (entry[0].row, entry[0].column)):
            path = (*parent, new, cell)
            paragraphs.extend(replace(block, path=(*path, *block.path[level + 2:])) for block in blocks)
        doc._splice_structure(members[0], members[-1] + 1, paragraphs)

    def _change_axis(self, axis, at, count, insert):
        rows, columns = type(self).rows(self), type(self).columns(self)
        limit = rows if axis == "row" else columns
        if not rows or count <= 0 or not 0 <= at <= limit:
            return
        if not insert:
            count = min(count, limit - at)
        span_axis = axis + "s"
        contents = []
        for cell, blocks in self._contents():
            start = getattr(cell, axis)
            stop = start + getattr(cell, span_axis)
            if insert:
                start, stop = start + count * (start >= at), stop + count * (stop > at)
            else:
                start -= max(0, min(count, start - at))
                stop -= max(0, min(count, stop - at))
            if start < stop:
                contents.append((replace(cell, **{axis: start, span_axis: stop - start}), blocks))
        delta = count if insert else -count
        if axis == "row":
            self._replace_grid(rows + delta, columns, contents)
        else:
            widths = type(self).format(self).columnWidthConstraints()
            if widths:
                from .textformat import QTextLength

                widths.extend([QTextLength()] * max(0, columns - len(widths)))
                widths[at:at if insert else at + count] = [QTextLength()] * count if insert else []
            self._replace_grid(rows, columns + delta, contents, widths)

    def insertRows(self, position, count):
        """Insert count rows before position."""
        self._change_axis("row", position, count, True)

    def insertColumns(self, position, count):
        """Insert count columns before position."""
        self._change_axis("column", position, count, True)

    def appendRows(self, count):
        """Append count rows to the grid."""
        type(self).insertRows(self, type(self).rows(self), count)

    def appendColumns(self, count):
        """Append count columns to the grid."""
        type(self).insertColumns(self, type(self).columns(self), count)

    def removeRows(self, position, count):
        """Remove count rows beginning at position."""
        self._change_axis("row", position, count, False)

    def removeColumns(self, position, count):
        """Remove count columns beginning at position."""
        self._change_axis("column", position, count, False)

    def resize(self, rows, columns):
        """Resize the grid, keeping the upper-left portion."""
        self._document._begin()
        try:
            for size, current, insert, remove in (
                (rows, type(self).rows(self), _class_method(self, "insertRows"), _class_method(self, "removeRows")),
                (columns, type(self).columns(self), _class_method(self, "insertColumns"), _class_method(self, "removeColumns")),
            ):
                if size < current:
                    remove(max(0, size), current - max(0, size))
                elif size > current:
                    insert(current, size - current)
        finally:
            self._document._end()

    def mergeCells(self, row, column=None, numRows=None, numCols=None):
        """Merge the rectangular range or the cells selected by a cursor."""
        if column is None:
            row, numRows, column, numCols = row.selectedTableCells()
        if not (0 <= row < type(self).rows(self) and 0 <= column < type(self).columns(self)
                and 1 <= numRows <= type(self).rows(self) - row and 1 <= numCols <= type(self).columns(self) - column):
            return
        interior = {(r, c) for r in range(row, row + numRows) for c in range(column, column + numCols)}
        keep, merged = [], []
        source = self._grid()[row, column]
        for cell, blocks in self._contents():
            coordinates = set(cell.coordinates())
            if coordinates & interior:
                if coordinates - interior:
                    return
                merged.extend(block for block in blocks if block.text or block.listing or len(block.path) > len(blocks[0].path))
            else:
                keep.append((cell, blocks))
        keep.append((replace(source, rows=numRows, columns=numCols), merged or [Paragraph()]))
        self._replace_grid(type(self).rows(self), type(self).columns(self), keep)

    def splitCell(self, row, column, numRows, numCols):
        """Shrink the spanning cell, creating empty cells in uncovered slots."""
        source = self._grid().get((row, column))
        if source is None or not (1 <= numRows <= source.rows and 1 <= numCols <= source.columns):
            return
        contents = [(replace(cell, rows=numRows, columns=numCols) if cell is source else cell, blocks)
                    for cell, blocks in self._contents()]
        self._replace_grid(type(self).rows(self), type(self).columns(self), contents)


def _group_path(items, depth):
    return groupby(items, key=lambda block: block.path[depth] if len(block.path) > depth else None)
