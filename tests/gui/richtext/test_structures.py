"""Document structures, editing and geometry through the public API."""

from itertools import groupby, product

import pytest

from kestrelui.QtGui import (
    QAbstractTextDocumentLayout, QColor, QImage, QPainter, QTextCursor, QTextDocument, QTextFrame,
    QTextFrameFormat, QTextImageFormat, QTextLength, QTextListFormat, QTextObjectInterface,
    QTextTable, QTextTableCellFormat, QTextTableFormat,
)
from kestrelui.core import QPointF, QRectF, QSizeF, Qt
from kestrelui.test import QSignalSpy


_STYLES = (
    (QTextListFormat.ListDisc, ("•",) * 16),
    (QTextListFormat.ListCircle, ("◦",) * 16),
    (QTextListFormat.ListSquare, ("▪",) * 16),
    (QTextListFormat.ListDecimal, tuple(map(str, (1, 2, 3, 4, 5, 8, 9, 10, 13, 19, 26, 27, 28, 39, 49, 52)))),
    (QTextListFormat.ListLowerAlpha, ("a", "b", "c", "d", "e", "h", "i", "j", "m", "s", "z", "aa", "ab", "am", "aw", "az")),
    (QTextListFormat.ListUpperAlpha, ("A", "B", "C", "D", "E", "H", "I", "J", "M", "S", "Z", "AA", "AB", "AM", "AW", "AZ")),
    (QTextListFormat.ListLowerRoman, ("i", "ii", "iii", "iv", "v", "viii", "ix", "x", "xiii", "xix", "xxvi", "xxvii", "xxviii", "xxxix", "xlix", "lii")),
    (QTextListFormat.ListUpperRoman, ("I", "II", "III", "IV", "V", "VIII", "IX", "X", "XIII", "XIX", "XXVI", "XXVII", "XXVIII", "XXXIX", "XLIX", "LII")),
)
_INDICES = (1, 2, 3, 4, 5, 8, 9, 10, 13, 19, 26, 27, 28, 39, 49, 52)


@pytest.mark.parametrize("style,values", _STYLES, ids=[entry[0].name for entry in _STYLES])
@pytest.mark.parametrize("index,number", tuple(enumerate(_INDICES)))
def test_list_numbering_styles(style, values, index, number):
    document = QTextDocument("\n".join(f"Item {i + 1}" for i in range(number)))
    cursor = QTextCursor(document)
    cursor.select(cursor.Document)
    fmt = QTextListFormat()
    fmt.setStyle(style)
    fmt.setNumberPrefix("(")
    fmt.setNumberSuffix(")")
    listing = cursor.createList(fmt)
    block = listing.item(number - 1)
    assert block.textList() is listing
    assert listing.count() == number and listing.itemNumber(block) == number - 1
    assert listing.itemText(block) == (values[index] if style >= fmt.ListSquare else f"({values[index]})")
    assert not listing.item(-1).isValid()
    assert not listing.item(number).isValid()


def test_nested_list_numbering_and_markup_round_trip():
    doc = QTextDocument("One\nNested\nTwo\nThree")
    cursor = QTextCursor(doc)
    cursor.select(cursor.Document)
    outer = cursor.createList(QTextListFormat.ListDecimal)
    fmt = QTextListFormat()
    fmt.setStyle(fmt.ListLowerAlpha)
    fmt.setIndent(2)
    cursor.setPosition(doc.findBlockByNumber(1).position())
    inner = cursor.createList(fmt)
    assert [outer.itemText(outer.item(i)) for i in range(3)] == ["1.", "2.", "3."]
    assert inner.itemText(inner.item(0)) == "a."
    html = doc.toHtml()
    assert '<ol><li>' in html and "<ol style=\"list-style-type:lower-alpha\">" in html
    for payload, setter in ((html, QTextDocument.setHtml), (doc.toMarkdown(), QTextDocument.setMarkdown)):
        restored = QTextDocument()
        setter(restored, payload)
        assert restored.toPlainText() == doc.toPlainText()
        nested = restored.findBlockByNumber(1).textList()
        assert nested.format().indent() == 2
        assert nested.format().style() == fmt.ListLowerAlpha
    doc.undo()
    assert outer.count() == 4 and inner.count() == 0
    doc.redo()
    assert inner.count() == 1


def test_list_add_remove_and_edit_block():
    doc = QTextDocument("Start")
    cursor = QTextCursor(doc)
    cursor.movePosition(cursor.End)
    listing = cursor.insertList(QTextListFormat.ListDisc)
    cursor.insertText("Item")
    listing.add(doc.begin())
    assert listing.count() == 2
    listing.removeItem(0)
    assert doc.begin().textList() is None and listing.count() == 1
    listing.remove(listing.item(0))
    assert cursor.currentList() is None
    doc.undo()
    assert cursor.currentList() is listing
    fmt = listing.format()
    fmt.setStyle(fmt.ListCircle)
    listing.setFormat(fmt)
    assert listing.itemText(listing.item(0)) == "◦"


@pytest.mark.parametrize("rows,columns", tuple(product(range(1, 6), repeat=2)))
@pytest.mark.parametrize("axis,operation", tuple(product(("row", "column"), ("prepend", "append", "remove", "resize"))))
def test_table_axis_edits_preserve_surviving_contents(rows, columns, axis, operation):
    doc = QTextDocument("After")
    cursor = QTextCursor(doc)
    table = cursor.insertTable(rows, columns)
    original = table.cellAt(rows - 1, columns - 1)
    original.firstCursorPosition().insertText("retained")
    live = original.lastCursorPosition()
    index = rows if axis == "row" else columns
    suffix = "Rows" if axis == "row" else "Columns"
    if operation == "prepend":
        getattr(table, "insert" + suffix)(0, 2)
        new_index = index + 2
    elif operation == "append":
        getattr(table, "append" + suffix)(2)
        new_index = index + 2
    elif operation == "remove":
        getattr(table, "remove" + suffix)(0, 1)
        new_index = index - 1
    else:
        table.resize(rows + 1, columns + 1)
        new_index = index + 1
    assert (table.rows() if axis == "row" else table.columns()) == new_index
    if new_index:
        assert original.isValid()
        assert table.cellAt(live) == original
        assert live.block().text() == "retained"
        for row, col in product(range(table.rows()), range(table.columns())):
            cell = table.cellAt(row, col)
            assert cell.isValid() and (cell.row(), cell.column()) == (row, col)
    else:
        assert not original.isValid() and "After" in doc.toPlainText()
    doc.undo()
    assert (table.rows(), table.columns()) == (rows, columns)
    assert table.cellAt(rows - 1, columns - 1) == original
    assert original.firstCursorPosition().block().text() == "retained"


@pytest.mark.parametrize("rows,columns", tuple(product((1, 2, 3), repeat=2)))
def test_table_cell_spans_cover_grid_and_restore_on_undo(rows, columns):
    doc = QTextDocument()
    table = QTextCursor(doc).insertTable(4, 4)
    table.cellAt(1, 1).firstCursorPosition().insertText("A")
    if rows * columns > 1:
        table.cellAt(rows, columns).firstCursorPosition().insertText("B")
    table.mergeCells(1, 1, rows, columns)
    root = table.cellAt(1, 1)
    assert (root.rowSpan(), root.columnSpan()) == (rows, columns)
    for row, col in product(range(1, rows + 1), range(1, columns + 1)):
        assert table.cellAt(row, col) == root
    restored = QTextDocument()
    restored.setHtml(doc.toHtml())
    copy = restored.rootFrame().childFrames()[0]
    assert copy.cellAt(rows, columns).rowSpan() == rows
    assert copy.cellAt(rows, columns).columnSpan() == columns
    table.splitCell(1, 1, 1, 1)
    assert table.cellAt(rows, columns).rowSpan() == 1
    assert table.cellAt(rows, columns).columnSpan() == 1
    if rows * columns > 1:
        doc.undo()
        assert table.cellAt(rows, columns) == root


@pytest.mark.parametrize("width", (320, 420, 620))
@pytest.mark.parametrize("padding,border,spacing", ((0, 0, 0), (3, 1, 2), (12, 2, 5)))
def test_table_width_constraints_and_hit_testing(width, padding, border, spacing):
    doc = QTextDocument()
    doc.setTextWidth(width)
    fmt = QTextTableFormat()
    fmt.setCellPadding(padding)
    fmt.setBorder(border)
    fmt.setCellSpacing(spacing)
    fmt.setColumnWidthConstraints([
        QTextLength(QTextLength.FixedLength, 100), QTextLength(QTextLength.PercentageLength, 50), QTextLength()])
    table = QTextCursor(doc).insertTable(3, 3, fmt)
    for row, col in product(range(3), repeat=2):
        table.cellAt(row, col).firstCursorPosition().insertText(f"Cell {row}/{col}")
    layout = doc.documentLayout()
    flow = layout._flow(layout._width())
    flow.finish()
    for row in range(3):
        first, second = table.cellAt(row, 0), table.cellAt(row, 1)
        assert flow._cell_boxes[first._key].width() == pytest.approx(100)
        assert flow._cell_boxes[second._key].width() == pytest.approx((width - 2 * doc.documentMargin()) / 2)
        for column in range(3):
            block = table.cellAt(row, column).firstCursorPosition().block()
            rect = layout.blockBoundingRect(block)
            got = layout.hitTest(QPointF(rect.x() + 1, rect.y() + 2), Qt.ExactHit)
            assert table.cellAt(got) == table.cellAt(row, column)
    assert layout.hitTest(QPointF(-100, -100), Qt.ExactHit) == -1
    assert layout.frameBoundingRect(table).width() > 100


@pytest.mark.parametrize("collapse,stroke", [(False, 2), (True, 1)])
def test_table_draws_one_pixel_at_collapsed_cell_boundaries(collapse, stroke):
    doc = QTextDocument()
    doc.setTextWidth(110)
    fmt = QTextTableFormat()
    fmt.setBorder(1)
    fmt.setBorderBrush(QColor("red"))
    fmt.setCellPadding(4)
    fmt.setCellSpacing(0)
    fmt.setBorderCollapse(collapse)
    table = QTextCursor(doc).insertTable(2, 2, fmt)
    image = QImage(110, 130, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("white"))
    with QPainter(image) as painter:
        doc.drawContents(painter)

    def red_runs(pixels):
        return [sum(group) for red, group in groupby(pixel == QColor("red") for pixel in pixels) if red]

    # Sample columns and rows away from their intersections. The separated
    # model draws neighboring cell edges as well as the table's outer border.
    origin = doc.documentLayout().frameBoundingRect(table).topLeft()
    x, y = round(origin.x()) + 8, round(origin.y()) + 8
    expected = [stroke] * 3
    assert red_runs(image.pixelColor(column, y) for column in range(image.width())) == expected
    assert red_runs(image.pixelColor(x, row) for row in range(image.height())) == expected


def test_cell_formats_are_copies_and_padding_changes_geometry():
    doc = QTextDocument()
    table = QTextCursor(doc).insertTable(2, 2)
    cell = table.cellAt(0, 0)
    fmt = QTextTableCellFormat()
    fmt.setLeftPadding(17)
    fmt.setRightPadding(9)
    fmt.setBottomBorder(3)
    fmt.setBottomBorderStyle(QTextFrameFormat.BorderStyle_Dotted)
    fmt.setBottomBorderBrush(QColor("red"))
    fmt.setBackground(QColor("yellow"))
    cell.setFormat(fmt)
    fmt.setLeftPadding(40)
    stored = cell.format().toTableCellFormat()
    assert stored.leftPadding() == 17 and stored.bottomBorderBrush().color() == QColor("red")
    assert doc.allFormats()[cell.tableCellFormatIndex()] == stored
    exported = QTextDocument()
    exported.setHtml(doc.toHtml())
    got = exported.rootFrame().childFrames()[0].cellAt(0, 0).format()
    assert got.leftPadding() == 17
    assert got.background().color() == QColor("yellow")
    assert got.bottomBorderStyle() == QTextFrameFormat.BorderStyle_Dotted


def test_table_rectangular_selection_clears_only_selected_cells():
    doc = QTextDocument()
    table = QTextCursor(doc).insertTable(3, 3)
    for row, col in product(range(3), repeat=2):
        table.cellAt(row, col).firstCursorPosition().insertText(f"{row}:{col}")
    cursor = table.cellAt(0, 1).firstCursorPosition()
    cursor.setPosition(table.cellAt(2, 2).lastPosition(), cursor.KeepAnchor)
    assert cursor.hasComplexSelection()
    assert cursor.selectedTableCells() == (0, 3, 1, 2)
    cursor.removeSelectedText()
    assert cursor.currentTable() is table
    assert table.rows() == 3 and table.columns() == 3
    for row in range(3):
        for col in range(3):
            assert table.cellAt(row, col).firstCursorPosition().block().text() == (f"{row}:0" if col == 0 else "")
    doc.undo()
    assert table.cellAt(1, 2).firstCursorPosition().block().text() == "1:2"


@pytest.mark.parametrize("side", (QTextFrameFormat.InFlow, QTextFrameFormat.FloatLeft, QTextFrameFormat.FloatRight))
def test_frame_cursor_tree_iteration_and_wrapping(side):
    doc = QTextDocument("Before\nAfter frame " * 9)
    doc.setTextWidth(420)
    cursor = QTextCursor(doc)
    cursor.movePosition(cursor.EndOfBlock)
    fmt = QTextFrameFormat()
    fmt.setPosition(side)
    fmt.setWidth(110)
    fmt.setHeight(72)
    fmt.setPadding(3)
    fmt.setBorder(1)
    frame = cursor.insertFrame(fmt)
    cursor.insertText("Inside frame")
    assert cursor.currentFrame() is frame and cursor.currentTable() is None
    assert frame.firstCursorPosition().block().text() == "Inside frame"
    assert doc.rootFrame().childFrames() == [frame]
    assert frame.parentFrame() is doc.rootFrame()
    assert isinstance(frame, QTextFrame)
    it = frame.begin()
    assert it.currentBlock().text() == "Inside frame"
    it += 1
    assert it == frame.end()
    rect = doc.documentLayout().frameBoundingRect(frame)
    assert rect.width() == 110 and rect.height() >= 72
    if side == fmt.FloatRight:
        assert rect.right() == pytest.approx(416)
    elif side == fmt.FloatLeft:
        assert rect.left() == doc.documentMargin()
    restored = QTextDocument()
    restored.setHtml(doc.toHtml())
    assert restored.rootFrame().childFrames()[0].frameFormat().position() == side


def test_table_is_a_nested_frame_and_undo_restores_root_content():
    doc = QTextDocument("Before")
    cursor = QTextCursor(doc)
    cursor.movePosition(cursor.End)
    frame = cursor.insertFrame(QTextFrameFormat())
    table = cursor.insertTable(3, 3)
    assert isinstance(table, QTextFrame)
    assert doc.rootFrame().childFrames() == [frame]
    assert frame.childFrames() == [table]
    assert table.parentFrame() is frame
    doc.undo()
    assert frame.childFrames() == []
    doc.redo()
    assert frame.childFrames() == [table]


@pytest.mark.parametrize("page_height", (82, 100, 140))
def test_paginated_table_repeats_headers_and_emits_extent_changes(page_height):
    doc = QTextDocument()
    layout = doc.documentLayout()
    sizes, pages = QSignalSpy(layout.documentSizeChanged), QSignalSpy(layout.pageCountChanged)
    doc.setHtml("<table cellpadding='2'><thead><tr><th>Header</th></tr></thead><tbody>"
                + "".join(f"<tr><td>Body {i}</td></tr>" for i in range(20)) + "</tbody></table>")
    doc.setPageSize(QSizeF(280, page_height))
    assert isinstance(layout, QAbstractTextDocumentLayout)
    count = doc.pageCount()
    assert count > 2 and sizes[-1][0] == doc.size() and pages[-1] == [count]
    flow = layout._flow(layout._width())
    flow.finish()
    header = doc.begin().blockNumber()
    repeats = [p for band in flow.bands for p in band.blocks if p.number == header]
    assert len(repeats) == count
    assert {int(p.y / page_height) for p in repeats} == set(range(count))
    assert all(p.geometry.engine.text == "Header" for p in repeats)


class _Chip(QTextObjectInterface):
    object_type = 0x1001

    def __init__(self):
        self.events = []

    def intrinsicSize(self, doc, posInDocument, format):
        self.events.append(("size", posInDocument, format.objectType()))
        return QSizeF(36, 22)

    def drawObject(self, painter, rect, doc, posInDocument, format):
        self.events.append(("draw", posInDocument, QRectF(rect)))
        painter.fillRect(rect, QColor("#208040"))


def _surface():
    image = QImage(280, 140, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.white)
    return image


@pytest.mark.parametrize("inline", ("image", "chip"))
def test_inline_object_uses_exact_size_and_paints(inline):
    doc = QTextDocument("AB")
    cursor = QTextCursor(doc)
    cursor.setPosition(1)
    layout = doc.documentLayout()
    image = _surface()
    if inline == "image":
        source = QImage(18, 11, QImage.Format_ARGB32_Premultiplied)
        source.fill(QColor("#208040"))
        doc.addResource(doc.ImageResource, "logo", source)
        fmt = QTextImageFormat()
        fmt.setName("logo")
        fmt.setWidth(36)
        fmt.setHeight(22)
        cursor.insertImage(fmt)
    else:
        chip = _Chip()
        layout.registerHandler(chip.object_type, chip)
        assert layout.handlerForObject(chip.object_type) is chip
        fmt = cursor.charFormat()
        fmt.setObjectType(chip.object_type)
        cursor.insertText("\ufffc", fmt)
    with QPainter(image) as painter:
        doc.drawContents(painter, QRectF(0, 0, 200, 100))
    greens = [(x, y) for y in range(60) for x in range(100) if image.pixelColor(x, y) == QColor("#208040")]
    assert len(greens) == 36 * 22
    point = QPointF(greens[10][0], greens[10][1] + 3)
    if inline == "image":
        assert layout.imageAt(point) == "logo"
        assert '<img src="logo" width="36" height="22">' in doc.toHtml()
        target = QTextDocument()
        target.setHtml(doc.toHtml())
        assert target.toPlainText() == "A\ufffcB"
    else:
        assert ("size", 1, chip.object_type) in chip.events
        draw = next(event for event in chip.events if event[0] == "draw")
        assert draw[1] == 1 and draw[2].size() == QSizeF(36, 22)
        layout.unregisterHandler(chip.object_type, chip)
        assert layout.handlerForObject(chip.object_type) is None


def test_float_wrap_uses_the_full_line_after_passing_the_float():
    doc = QTextDocument()
    doc.setTextWidth(320)
    doc.setHtml('<div style="float:left;width:115px;height:48px;padding:3px">Float</div>'
                '<p>' + "Words after the float can use the full available width. " * 6 + "</p>")
    follow = doc.lastBlock().layout()
    assert follow.lineCount() >= 4
    assert follow.lineAt(0).naturalTextRect().left() >= 115
    assert follow.lineAt(3).naturalTextRect().left() < 1


def test_table_selection_fragment_excludes_unselected_columns():
    doc = QTextDocument()
    doc.setHtml("<table><tr><td>A</td><td>B</td><td>C</td></tr><tr><td>D</td><td>E</td><td>F</td></tr></table>")
    table = doc.rootFrame().childFrames()[0]
    cursor = table.cellAt(0, 1).firstCursorPosition()
    cursor.setPosition(table.cellAt(1, 2).lastPosition(), cursor.KeepAnchor)
    assert cursor.selectedText() == "B\u2029C\u2029E\u2029F"
    copy = QTextDocument()
    copy.setHtml(cursor.selection().toHtml())
    result = copy.rootFrame().childFrames()[0]
    assert (result.rows(), result.columns()) == (2, 2)
    assert result.cellAt(1, 0).firstCursorPosition().block().text() == "E"


def test_rtl_html_list_uses_the_right_marker_margin():
    doc = QTextDocument()
    doc.setTextWidth(240)
    doc.setHtml('<ol><li dir="rtl">التخطيط</li></ol>')
    block = doc.begin()
    assert block.blockFormat().layoutDirection() == Qt.RightToLeft
    geometry = doc.documentLayout()._block_geometry(block._record)
    assert geometry.lines[0].is_rtl
    assert geometry.marker_x > geometry.lines[0].x + geometry.lines[0].width
    restored = QTextDocument()
    restored.setHtml(doc.toHtml())
    assert restored.begin().blockFormat().layoutDirection() == Qt.RightToLeft
