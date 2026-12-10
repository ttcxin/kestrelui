"""Offscreen editor input, formatting, and viewport integration."""


import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.gui import (
    QColor, QFont, QImage, QPalette, QSyntaxHighlighter, QTextCursor, QTextDocument,
    QTextFormat, kestrelDarkPalette,
)
from kestrelui.gui.tokens import tokenColor
from kestrelui.platform.base import WheelEvent
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import QPlainTextEdit, QTextBrowser, QTextEdit, QWidget


def _open(cls=QPlainTextEdit, text="", width=320, height=180, parent=None):
    editor = cls(parent=parent)
    editor.resize(width, height)
    editor.setPlainText(text)
    editor.show()
    editor.setFocus()
    editor._kestrel_app.processEvents()
    return editor


def _pixel(image, x, y, dpr):
    return image.pixelColor(round(x * dpr), round(y * dpr))


def _wheel(editor, direction, count=1):
    app = editor._kestrel_app
    point = editor.viewport().mapTo(editor.window(), QPoint(30, 30))
    for _ in range(count):
        app._platform.inject(WheelEvent(editor.window().winId(), point.x(), point.y(),
                                       0, direction, False, False, int(Qt.NoModifier)))
        app.processEvents()


@pytest.mark.parametrize("cls", (QPlainTextEdit, QTextEdit))
def test_typing_group_boundaries_and_visual_up(cls):
    with offscreen():
        edit = _open(cls)
        changes = QSignalSpy(edit.textChanged)
        count = QSignalSpy(edit.blockCountChanged)
        QTest.keyClicks(edit, "ab")
        QTest.keyClick(edit, Qt.Key_Return)
        QTest.keyClicks(edit, "c")
        assert edit.toPlainText() == "ab\nc"
        assert len(changes) == 4
        assert count == [[2]]
        QTest.keyClick(edit, Qt.Key_Up)
        assert edit.textCursor().columnNumber() == 1
        assert edit.textCursor().blockNumber() == 0
        QTest.keyClick(edit, Qt.Key_End, Qt.ControlModifier)
        assert edit.textCursor().atEnd()
        QTest.keyClick(edit, Qt.Key_Up, Qt.ShiftModifier)
        assert edit.textCursor().selectedText() == "b\u2029c"
        for expected in ("ab\n", "ab", ""):
            QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
            assert edit.toPlainText() == expected
        QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)
        assert edit.toPlainText() == "ab"


@pytest.mark.parametrize("cls", (QPlainTextEdit, QTextEdit))
@pytest.mark.parametrize("width", (140, 220, 300))
def test_wrap_bounds_and_visual_end(cls, width):
    with offscreen() as app:
        text = " ".join(["words"] * 500)
        edit = _open(cls, text, width)
        block = edit.document().begin()
        layout = block.layout()
        count = layout.lineCount()
        assert count > 1
        assert max(layout.lineAt(i).width() for i in range(count)) <= edit.viewport().width()
        QTest.keyClick(edit, Qt.Key_End)
        assert edit.textCursor().position() < len(text)
        assert edit.cursorRect().y() < 30
        QTest.keyClick(edit, Qt.Key_End, Qt.ControlModifier)
        assert edit.textCursor().position() == len(text)
        assert edit.viewport().rect().contains(edit.cursorRect().topLeft())
        edit.resize(width + 180, 180)
        app.processEvents()
        assert block.layout().lineCount() < count
        edit.setLineWrapMode(edit.NoWrap)
        assert block.layout().lineCount() == 1
        assert edit.horizontalScrollBar().isVisible()


@pytest.mark.parametrize("cls", (QPlainTextEdit, QTextEdit))
def test_tab_overwrite_and_read_only_shortcuts(cls):
    with offscreen():
        edit = _open(cls, "one two\nthree")
        assert edit.tabStopDistance() == 80
        assert not edit.tabChangesFocus()
        QTest.keyClick(edit, Qt.Key_Tab)
        assert edit.toPlainText() == "\tone two\nthree"
        QTest.keyClick(edit, Qt.Key_Insert)
        assert edit.overwriteMode()
        QTest.keyClicks(edit, "T")
        assert edit.toPlainText() == "\tTne two\nthree"
        edit.setReadOnly(True)
        QTest.keyClick(edit, Qt.Key_A, Qt.ControlModifier)
        QTest.keyClicks(edit, "X")
        QTest.keyClick(edit, Qt.Key_X, Qt.ControlModifier)
        assert edit.toPlainText() == "\tTne two\nthree"
        assert edit.textCursor().hasSelection()
        QTest.keyClick(edit, Qt.Key_C, Qt.ControlModifier)
        assert edit._kestrel_app.clipboard().text() == edit.toPlainText()


@pytest.mark.parametrize("method", ("drag", "double", "triple"))
def test_mouse_selection_through_raw_events(method):
    with offscreen():
        edit = _open(text="alpha beta gamma\nsecond")
        view = edit.viewport()
        a = QPoint(edit.cursorRect().x() + 2, 11)
        cursor = edit.textCursor()
        cursor.setPosition(5)
        b = QPoint(edit.cursorRect(cursor).x(), 11)
        if method == "drag":
            QTest.mousePress(view, Qt.LeftButton, pos=a)
            QTest.mouseMove(view, b)
            QTest.mouseRelease(view, Qt.LeftButton, pos=b)
            assert edit.textCursor().selectedText() == "alpha"
        else:
            QTest.mouseDClick(view, Qt.LeftButton, pos=a)
            assert edit.textCursor().selectedText() == "alpha"
            if method == "triple":
                QTest.mouseClick(view, Qt.LeftButton, pos=a)
                assert edit.textCursor().selectedText() == "alpha beta gamma\u2029"


@pytest.mark.parametrize("cls", (QPlainTextEdit, QTextEdit))
@pytest.mark.parametrize("dpr", (1, 2))
def test_ime_inline_commit_and_query(cls, dpr):
    with offscreen(dpr) as app:
        edit = _open(cls, "line one\nalpha beta\nline three")
        cursor = edit.textCursor()
        cursor.setPosition(12)
        edit.setTextCursor(cursor)
        app.processEvents()
        before = edit.viewport().grab().toImage()
        QTest.inputMethod(edit, preedit="入力", cursor=1)
        after = edit.viewport().grab().toImage()
        caret = edit.cursorRect()
        y0 = caret.top() * dpr
        y1 = (caret.bottom() + 1) * dpr
        assert bytes(before.bits()) != bytes(after.bits())
        width = before.width()
        assert bytes(before.copy(0, 0, width, y0).bits()) == bytes(after.copy(0, 0, width, y0).bits())
        assert bytes(before.bits())[y1 * before.bytesPerLine():] == bytes(after.bits())[y1 * after.bytesPerLine():]
        assert edit.inputMethodQuery(Qt.ImSurroundingText) == "alpha beta"
        assert edit.viewport().geometry().contains(edit.inputMethodQuery(Qt.ImCursorRectangle))
        QTest.inputMethod(edit, preedit="", commit="入力")
        assert edit.toPlainText() == "line one\nalp入力ha beta\nline three"


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("dark", (False, True))
def test_selection_caret_and_focused_frame_tokens(dpr, dark):
    with offscreen(dpr) as app:
        if dark:
            app.setPalette(kestrelDarkPalette())
        edit = _open(text="Styled text")
        cursor = edit.textCursor()
        cursor.setPosition(6, cursor.KeepAnchor)
        edit.setTextCursor(cursor)
        image = edit.grab().toImage()
        palette = edit.palette()
        origin = edit.viewport().pos()
        caret = edit.cursorRect()
        assert _pixel(image, 64, 0, dpr) == palette.color(QPalette.Highlight)
        assert _pixel(image, origin.x() + caret.x(), origin.y() + caret.y() + 3, dpr) == palette.color(QPalette.Text)
        shade = _pixel(image, origin.x() + 12, origin.y() + caret.y() + 1, dpr)
        base = palette.color(QPalette.Base)
        accent = palette.color(QPalette.Highlight)
        alpha = tokenColor("selection", dark).alphaF()
        for actual, background, foreground in zip(shade.getRgb()[:3], base.getRgb()[:3], accent.getRgb()[:3]):
            assert abs(actual - round(background * (1 - alpha) + foreground * alpha)) <= 2


def test_gutter_geometry_scroll_and_full_width_selection():
    with offscreen() as app:
        host = QWidget()
        host.resize(310, 160)
        edit = _open(text="\n".join(f"line {i}" for i in range(100)), parent=host, width=310, height=160)
        edit.setViewportMargins(40, 0, 0, 0)
        host.show()
        app.processEvents()
        edit.verticalScrollBar().setValue(42)
        block = edit.firstVisibleBlock()
        assert block.blockNumber() == 42
        assert edit.viewport().x() >= 40
        top = edit.blockBoundingGeometry(block).translated(edit.contentOffset()).top()
        next_top = edit.blockBoundingGeometry(block.next()).translated(edit.contentOffset()).top()
        assert top == 0 and next_top > top
        selection = QTextEdit.ExtraSelection()
        selection.cursor = QTextCursor(block)
        selection.format.setBackground(QColor("yellow"))
        selection.format.setProperty(QTextFormat.FullWidthSelection, True)
        edit.setExtraSelections([selection])
        image = edit.viewport().grab().toImage()
        assert image.pixelColor(edit.viewport().width() - 5, 3) == QColor("yellow")
        _wheel(edit, -1, 2)
        assert edit.firstVisibleBlock().blockNumber() == 48


def test_rich_format_signals_and_clipboard_roundtrip():
    with offscreen() as app:
        edit = _open(QTextEdit, "one two three")
        cursor = edit.textCursor()
        cursor.setPosition(4)
        cursor.setPosition(7, cursor.KeepAnchor)
        edit.setTextCursor(cursor)
        formats = QSignalSpy(edit.currentCharFormatChanged)
        edit.setFontWeight(QFont.Bold)
        assert "<b>two</b>" in edit.toHtml()
        assert [f.text() for f in edit.document().begin()] == ["one ", "two", " three"]
        edit.copy()
        assert app.clipboard().mimeData().hasHtml()
        target = _open(QTextEdit)
        target.paste()
        assert "<b>two</b>" in target.toHtml()
        target.clear()
        target.setAcceptRichText(False)
        target.paste()
        assert target.toPlainText() == "two" and "<b>" not in target.toHtml()
        app.clipboard().setText("two")
        assert not app.clipboard().mimeData().hasFormat("text/html")
        cursor.setPosition(1)
        edit.setTextCursor(cursor)
        assert [args[0].fontWeight() for args in formats] == [QFont.Bold, QFont.Normal]


def test_replace_document_disconnects_and_find_retains_selection():
    with offscreen():
        editor = _open(text="Old")
        old = editor.document()
        new = QTextDocument("New new")
        editor.setDocument(new)
        changes = QSignalSpy(editor.textChanged)
        old.setPlainText("Another")
        assert len(changes) == 0
        assert editor.find("new")
        assert editor.textCursor().selectedText() == "New"
        assert editor.find("new")
        assert editor.textCursor().selectedText() == "new"
        assert not editor.find("missing")
        new.setPlainText("Done")
        assert editor.toPlainText() == "Done" and len(changes) == 1


def test_browser_anchor_click_registered_and_local_history():
    with offscreen():
        browser = _open(QTextBrowser)
        first = browser.document().HtmlResource
        browser.document().addResource(first, "start", '<p><a href="next">follow link</a></p>')
        browser.document().addResource(first, "next", "<p>Next page</p>")
        browser.setSource("start")
        clicks = QSignalSpy(browser.anchorClicked)
        hovers = QSignalSpy(browser.highlighted)
        assert browser.isReadOnly()
        point = QPoint(16, 12)
        assert browser.anchorAt(point) == "next"
        QTest.mouseMove(browser.viewport(), point)
        QTest.mouseClick(browser.viewport(), Qt.LeftButton, pos=point)
        assert clicks == [["next"]]
        assert hovers[0] == ["next"]
        assert browser.toPlainText() == "Next page"
        browser.backward()
        assert browser.source() == "start"
        browser.forward()
        assert browser.source() == "next"
        browser.home()
        browser.setOpenLinks(False)
        QTest.mouseClick(browser.viewport(), Qt.LeftButton, pos=point)
        assert clicks[-1] == ["next"] and browser.source() == "start"


def test_browser_loads_local_file_and_moves_back(tmp_path):
    with offscreen():
        browser = _open(QTextBrowser)
        file = tmp_path / "note.html"
        file.write_text("<p><b>Local file</b></p>", encoding="utf-8")
        browser.document().addResource(browser.document().HtmlResource, "start", "<p>First source</p>")
        browser.setSource("start")
        browser.setSource(file.as_uri())
        assert browser.toPlainText() == "Local file"
        browser.backward()
        assert browser.toPlainText() == "First source"


class _Blue(QSyntaxHighlighter):
    def highlightBlock(self, text):
        if text.startswith("def"):
            self.setFormat(0, 3, QColor("blue"))


def test_highlighter_and_inline_image_raster():
    with offscreen():
        editor = _open(QTextEdit, "def sample")
        highlighter = _Blue(editor.document())
        highlighter.rehighlight()
        capture = editor.viewport().grab().toImage()
        pixels = (capture.pixelColor(x, y) for x in range(9, 30) for y in range(4, 24))
        assert any(color.blue() > 220 and color.red() < 35 and color.green() < 35 for color in pixels)
        image = QImage(18, 12, QImage.Format_ARGB32)
        image.fill(QColor("magenta"))
        editor.document().addResource(editor.document().ImageResource, "magenta", image)
        editor.setHtml('A<img src="magenta" width="18" height="12">Z')
        capture = editor.viewport().grab().toImage()
        assert any(capture.pixelColor(x, y) == QColor("magenta") for x in range(10, 45) for y in range(4, 30))
        assert editor.toPlainText() == "A\ufffcZ"


def test_large_editor_lays_out_only_rows_near_viewport():
    with offscreen() as app:
        editor = _open(width=620, height=380)
        text = "\n".join(f"{i:06} def calc(value): return value + 1" for i in range(100_000))
        layout = editor.document().documentLayout()
        before = layout._layout_count
        editor.setPlainText(text)
        app.processEvents()
        assert layout._layout_count - before <= 48
        assert editor._layout_blocks_last_paint <= 23
        _wheel(editor, -1, 100)
        assert editor.firstVisibleBlock().blockNumber() == 300
        cursor = editor.textCursor()
        middle = editor.document().findBlockByNumber(50_000)
        cursor.setPosition(middle.position() + 6)
        editor.setTextCursor(cursor)
        app.processEvents()
        before = layout._layout_count
        QTest.keyClicks(editor, "x")
        assert middle.text().startswith("050000x")
        assert layout._layout_count - before <= 2


def test_placeholder_uses_palette_without_persisting_text():
    with offscreen():
        editor = _open()
        editor.clearFocus()
        editor.setPlaceholderText("Placeholder text")
        image = editor.viewport().grab().toImage()
        color = editor.palette().color(QPalette.PlaceholderText)
        pixels = [image.pixelColor(x, y) for x in range(8, 105) for y in range(5, 24)]
        assert any(sum(abs(a - b) for a, b in zip(pixel.getRgb(), color.getRgb())) < 15 for pixel in pixels)
        assert editor.toPlainText() == ""
        assert not editor.document().isModified()


def test_fixed_pixel_width_zoom_and_background_visibility():
    with offscreen():
        editor = _open(QTextEdit, "some words to wrap onto several short lines")
        editor.setLineWrapMode(editor.FixedPixelWidth)
        editor.setLineWrapColumnOrWidth(92)
        lines = editor.document().begin().layout().lineCount()
        assert lines > 1
        editor.zoomIn(4)
        assert editor.document().begin().layout().lineCount() >= lines
        editor.zoomOut(4)
        editor.setBackgroundVisible(True)
        image = editor.viewport().grab().toImage()
        assert image.pixelColor(100, image.height() - 10) == editor.palette().color(QPalette.Window)


def test_browser_scrolls_to_named_anchor_and_reports_committed_history():
    with offscreen():
        browser = _open(QTextBrowser, height=125)
        kind = QTextDocument.HtmlResource
        source = "<p>Body</p>" * 30 + '<p id="details">Details</p>'
        browser.document().addResource(kind, "guide", source)
        browser.document().addResource(kind, "other", "<p>Other</p>")
        browser.setSource("guide#details")
        assert browser.textCursor().block().text() == "Details"
        assert browser.verticalScrollBar().value() > 0
        changes = []
        browser.sourceChanged.connect(lambda name: changes.append((name, browser.isBackwardAvailable())))
        browser.setSource("other")
        browser.backward()
        assert changes == [("other", True), ("guide#details", False)]


def test_nowrap_horizontal_bar_disappears_after_shortening_line():
    with offscreen():
        editor = _open(text="Long word " * 140, width=220)
        editor.setLineWrapMode(editor.NoWrap)
        assert editor.horizontalScrollBar().isVisible()
        editor.selectAll()
        editor.insertPlainText("Short")
        assert not editor.horizontalScrollBar().isVisible()
