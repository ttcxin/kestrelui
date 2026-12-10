"""Public line layout, document paint contexts, and writer serialization."""

from io import BytesIO
from itertools import product

import pytest

from kestrelui.QtGui import (
    QColor, QFont, QImage, QPainter, QPdfWriter, QTextCharFormat, QTextCursor, QTextDocument,
    QTextDocumentFragment, QTextDocumentWriter, QTextLayout, QTextLine, QTextOption,
)
from kestrelui.QtWidgets import QPlainTextDocumentLayout
from kestrelui.core import QByteArray, QBuffer, QPointF, QRectF, Qt


_SAMPLES = (
    "English עברית Arabic العربية and digits 123",
    "עברית العربية mixed ASCII 123",
    "Combining e\u0301 and emoji 👩‍👧",
    "Ideographs 日本語 한국어 中文",
    "one\ttwo\tthree",
    "Soft break\u2028and then more text",
    "left (עברית) right under punctuation",
    "zero\u200bwidth and one   ",
)


@pytest.mark.parametrize("text", _SAMPLES)
@pytest.mark.parametrize("width,alignment,wrap", tuple(product(
    (45, 110, 200), (Qt.AlignLeft, Qt.AlignRight, Qt.AlignHCenter),
    (QTextOption.WrapAnywhere, QTextOption.WordWrap, QTextOption.WrapAtWordBoundaryOrAnywhere),
)))
def test_public_line_cursor_geometry_for_wrapping_and_direction(text, width, alignment, wrap):
    layout = QTextLayout(text)
    option = layout.textOption()
    option.setAlignment(alignment)
    option.setWrapMode(wrap)
    layout.setTextOption(option)
    layout.beginLayout()
    start = 0
    while (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        assert isinstance(line, QTextLine)
        assert line.textStart() == start and line.width() == width
        assert line.ascent() > 0 and line.height() >= line.ascent()
        stop = start + line.textLength()
        for i in range(start, stop):
            if not layout.isValidCursorPosition(i):
                continue
            x, snapped = line.cursorToX(i)
            assert snapped == i and line.xToCursor(x) == i
            assert layout.lineForTextPosition(i) is line
        start = stop
    layout.endLayout()
    assert start == len(text)
    assert layout.lineCount() >= 1 and layout.boundingRect().height() > 0
    assert layout.minimumWidth() <= layout.maximumWidth()
    assert not layout.lineAt(layout.lineCount()).isValid()


def test_per_line_widths_columns_positions_and_visual_navigation():
    layout = QTextLayout("A עברית B and more text long enough to wrap")
    layout.beginLayout()
    line = layout.createLine()
    line.setNumColumns(9, 140)
    assert line.textLength() == 9 and line.width() == 140
    line.setPosition(QPointF(40, 10))
    for index in range(9):
        assert line.xToCursor(line.cursorToX(index)[0]) == index
    visual = sorted(range(9), key=lambda i: line.cursorToX(i)[0])
    assert visual != list(range(9))
    for left, right in zip(visual, visual[1:]):
        assert layout.leftCursorPosition(right) == left
    second = layout.createLine()
    second.setLineWidth(70)
    assert second.textStart() == 9 and second.width() == 70
    third = layout.createLine()
    third.setNumColumns(2)
    assert third.textStart() == second.textStart() + second.textLength() and third.textLength() == 2
    layout.endLayout()
    assert layout.lineCount() == 3


def test_layout_formats_selection_and_preedit_draw_pixels():
    layout = QTextLayout("Red green")
    font = QFont(layout.font())
    font.setPixelSize(23)
    layout.setFont(font)
    fmt = QTextCharFormat()
    fmt.setForeground(QColor("#ff0000"))
    layout.setFormats([QTextLayout.FormatRange(0, 3, fmt)])
    fmt.setForeground(QColor("orange"))
    assert layout.formats()[0].format.foreground().color() == QColor("red")
    layout.setPreeditArea(4, "é")
    assert layout.preeditAreaText() == "é" and layout.preeditAreaPosition() == 4
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(200)
    layout.endLayout()
    assert line.textLength() == 10 and layout.text() == "Red green"
    image = QImage(240, 80, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.white)
    selected = QTextCharFormat()
    selected.setBackground(QColor("#04e803"))
    with QPainter(image) as painter:
        layout.draw(painter, QPointF(5, 5), [QTextLayout.FormatRange(4, 5, selected)], QRectF(0, 0, 220, 70))
        layout.drawCursor(painter, QPointF(5, 5), 2)
    pixels = [image.pixelColor(x, y) for y in range(45) for x in range(140)]
    assert QColor("red") in pixels
    assert QColor("#04e803") in pixels


def test_option_tabs_and_grapheme_skip_positions():
    option = QTextOption()
    option.setTabs([QTextOption.Tab(110), QTextOption.Tab(45)])
    option.setTabStopDistance(32)
    option.setUseDesignMetrics(True)
    copied = QTextOption(option)
    assert copied.tabArray() == [45, 110] and copied.useDesignMetrics()
    layout = QTextLayout("a\tb\te\u0301 one")
    layout.setTextOption(copied)
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(240)
    layout.endLayout()
    assert line.cursorToX(2)[0] == pytest.approx(45)
    assert line.cursorToX(4)[0] == pytest.approx(110)
    assert not layout.isValidCursorPosition(5)
    assert layout.nextCursorPosition(4) == 6 and layout.previousCursorPosition(6) == 4
    assert layout.nextCursorPosition(6, layout.SkipWords) >= 7


@pytest.mark.parametrize("format,extension,method", (
    (b"HTML", "htm", "toHtml"),
    (b"markdown", "md", "toMarkdown"),
    (b"plaintext", "txt", "toPlainText"),
))
@pytest.mark.parametrize("mode", ("explicit-file", "inferred-file", "buffer", "binary-stream"))
@pytest.mark.parametrize("fragment", (False, True))
def test_writer_matches_serializations(tmp_path, format, extension, method, mode, fragment):
    doc = QTextDocument()
    doc.setHtml("<p>Résumé <b>✓</b></p><ul><li>One</li></ul>")
    value = QTextDocumentFragment(doc) if fragment else doc
    expected = getattr(value, method)().encode()
    filename = tmp_path / f"document.{extension}"
    if mode in ("explicit-file", "inferred-file"):
        writer = QTextDocumentWriter(filename, format if mode == "explicit-file" else b"")
        assert writer.fileName() == str(filename)
        assert writer.write(value)
        assert filename.read_bytes() == expected
    elif mode == "buffer":
        buffer = QBuffer(QByteArray())
        writer = QTextDocumentWriter(buffer, format)
        assert writer.device() is buffer and writer.write(value)
        assert bytes(buffer.data()) == expected
    else:
        output = BytesIO()
        assert QTextDocumentWriter(output, format).write(value)
        assert output.getvalue() == expected


def test_invalid_writer_format_leaves_destination_alone(tmp_path):
    filename = tmp_path / "old.odf"
    filename.write_bytes(b"old")
    writer = QTextDocumentWriter(filename)
    assert not writer.write(QTextDocument("new"))
    assert filename.read_bytes() == b"old"
    assert {bytes(format).lower() for format in writer.supportedDocumentFormats()} == {b"html", b"markdown", b"plaintext"}


def test_plain_layout_installation_and_pdf_bytes():
    document = QTextDocument("Page text")
    layout = QPlainTextDocumentLayout(document)
    document.setDocumentLayout(layout)
    assert document.documentLayout() is layout
    layout.setCursorWidth(2)
    assert layout.cursorWidth() == 2
    assert isinstance(document.begin().layout(), QTextLayout)
    output = BytesIO()
    pdf = QPdfWriter(output)
    document.print_(pdf)
    assert output.getvalue().startswith(b"%PDF-")
    assert b"/Type /Page" in output.getvalue()
    assert document.textWidth() == -1.


def test_github_markdown_table_and_tasks_round_trip():
    doc = QTextDocument()
    doc.setMarkdown("| Head | Other |\n| --- | --- |\n| **Bold** | Value |\n\n- [x] Done\n    - [ ] Nested\n- Open")
    html = doc.toHtml()
    assert "<thead>" in html and "<th>" in html and 'disabled checked' in html
    md = doc.toMarkdown()
    assert "| Head | Other |" in md
    assert "- [x] Done\n    - [ ] Nested\n- Open" in md
    restored = QTextDocument()
    restored.setMarkdown(md)
    assert restored.toPlainText() == doc.toPlainText()
    assert restored.rootFrame().childFrames()[0].format().headerRowCount() == 1


def test_document_layout_anchor_and_range_format():
    doc = QTextDocument()
    doc.setHtml('<a href="note" style="color:#e03020">Link</a>')
    layout = doc.documentLayout()
    rect = layout.blockBoundingRect(doc.begin())
    point = QPointF(rect.x() + 1, rect.y() + 4)
    assert layout.anchorAt(point) == "note"
    assert layout.formatAt(point).foreground().color() == QColor("#e03020")
    ctx = layout.PaintContext()
    cursor = QTextCursor(doc)
    cursor.select(cursor.Document)
    selection = layout.Selection(cursor)
    selection.format.setBackground(QColor("#20e040"))
    ctx.selections.append(selection)
    image = QImage(100, 60, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.white)
    with QPainter(image) as painter:
        layout.draw(painter, ctx)
    assert QColor("#20e040") in [image.pixelColor(x, 5) for x in range(50)]


@pytest.mark.parametrize("alignment,anchor", (
    (QTextOption.LeftTab, "start"), (QTextOption.RightTab, "end"),
    (QTextOption.CenterTab, "middle"), (QTextOption.DelimiterTab, "delimiter"),
))
def test_typed_tab_stops_align_the_following_field(alignment, anchor):
    option = QTextOption()
    option.setTabs([QTextOption.Tab(130, alignment, ".")])
    layout = QTextLayout("Price\t12.34")
    layout.setTextOption(option)
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(260)
    layout.endLayout()
    start, end = line.cursorToX(6)[0], line.cursorToX(11)[0]
    values = {"start": start, "end": end, "middle": (start + end) / 2, "delimiter": line.cursorToX(8)[0]}
    assert values[anchor] == pytest.approx(130.)


def test_document_markdown_features_control_tables_tasks_and_raw_html():
    doc = QTextDocument()
    text = "- [x] Task <b>text</b>\n\n| H | J |\n| --- | --- |\n| A | B |"
    doc.setMarkdown(text, doc.MarkdownDialectCommonMark | doc.MarkdownNoHTML)
    assert not doc.rootFrame().childFrames()
    assert doc.begin().text() == "[x] Task text"
    assert "<b>" not in doc.toHtml()
    doc.setMarkdown(text, doc.MarkdownDialectGitHub | doc.MarkdownNoHTML)
    assert doc.begin().text() == "Task text"
    assert len(doc.rootFrame().childFrames()) == 1
    assert "| H | J |" in doc.toMarkdown()
