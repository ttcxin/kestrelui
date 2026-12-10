"""Rich structures in editors through offscreen user input."""

import pytest

from kestrelui.QtGui import QTextCursor
from kestrelui.QtWidgets import QTextBrowser, QTextEdit
from kestrelui.core import QPoint, Qt
from kestrelui.test import QTest, offscreen


@pytest.mark.parametrize("rows,columns", ((1, 1), (1, 3), (3, 1), (3, 3)))
def test_typing_tab_backtab_and_tab_appends_a_row(rows, columns):
    with offscreen() as app:
        edit = QTextEdit()
        edit.resize(440, 310)
        edit.show()
        edit.setFocus()
        app.processEvents()
        cursor = edit.textCursor()
        table = cursor.insertTable(rows, columns)
        edit.setTextCursor(cursor)
        for row in range(rows):
            for column in range(columns):
                assert table.cellAt(edit.textCursor()) == table.cellAt(row, column)
                QTest.keyClicks(edit, "work")
                assert edit.textCursor().block().text() == "work"
                QTest.keyClick(edit, Qt.Key_Tab)
        assert table.rows() == rows + 1 and table.cellAt(edit.textCursor()) == table.cellAt(rows, 0)
        QTest.keyClick(edit, Qt.Key_Tab, Qt.ShiftModifier)
        assert table.cellAt(edit.textCursor()) == table.cellAt(rows - 1, columns - 1)
        assert edit.textCursor().block().text() == "work"
        edit.undo()
        assert table.rows() == rows


def test_table_insert_is_one_undo_and_redo_step():
    with offscreen() as app:
        edit = QTextEdit()
        edit.resize(410, 260)
        edit.show()
        edit.setFocus()
        app.processEvents()
        cursor = edit.textCursor()
        table = cursor.insertTable(3, 3)
        assert len(table._cell_entries()) == 9
        edit.setTextCursor(cursor)
        QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
        assert edit.document().rootFrame().childFrames() == []
        assert not edit.document().isUndoAvailable()
        edit.redo()
        assert edit.document().rootFrame().childFrames() == [table]


@pytest.mark.parametrize("cls", (QTextEdit, QTextBrowser))
def test_table_hit_testing_with_pointer_input(cls):
    with offscreen() as app:
        edit = cls()
        edit.resize(450, 280)
        edit.setHtml("<p>Test</p><table border='1' cellpadding='5'><tr><td>A</td><td>B</td></tr>"
                     "<tr><td>C</td><td>D</td></tr></table>")
        edit.show()
        app.processEvents()
        table = edit.document().rootFrame().childFrames()[0]
        target = table.cellAt(1, 1).firstCursorPosition()
        caret = edit.cursorRect(target)
        point = QPoint(caret.x() + 1, caret.y() + 4)
        if cls is QTextEdit:
            QTest.mouseClick(edit.viewport(), Qt.LeftButton, pos=point)
            assert table.cellAt(edit.textCursor()) == table.cellAt(1, 1)
        assert table.cellAt(edit.cursorForPosition(point)) == table.cellAt(1, 1)


def test_pdf_export_keeps_editor_viewport_width_and_uses_page_width():
    from io import BytesIO

    from kestrelui.QtGui import QPdfWriter
    from kestrelui.test import QSignalSpy

    with offscreen() as app:
        edit = QTextEdit()
        edit.resize(310, 170)
        edit.setHtml("<table><tr><th>Header</th></tr>" + "<tr><td>Body</td></tr>" * 25 + "</table>")
        edit.show()
        app.processEvents()
        doc = edit.document()
        layout = doc.documentLayout()
        width = doc.textWidth()
        size_changes = QSignalSpy(layout.documentSizeChanged)
        geometry_during_print = []
        draw = doc.drawContents

        def inspect(painter, rect):
            geometry_during_print.append((doc.textWidth(), rect.width()))
            draw(painter, rect)

        doc.drawContents = inspect
        buffer = BytesIO()
        edit.print_(QPdfWriter(buffer))
        assert buffer.getvalue().startswith(b"%PDF-")
        assert geometry_during_print
        assert all(page_width == clipped_width and page_width > width
                   for page_width, clipped_width in geometry_during_print)
        assert doc.textWidth() == width
        assert not size_changes
