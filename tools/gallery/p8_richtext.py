#!/usr/bin/env python3
"""Capture rich document structures in the Kestrel editor and browser."""

from argparse import ArgumentParser
from html import escape
from pathlib import Path

from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QColor, QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QTextBrowser, QTextEdit, QWidget


DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p8_richtext"
SAMPLES = {
    "Nested lists": """<ol><li>Review the draft<ul><li>Check the figures</li>
    <li>Confirm references</li></ul></li><li>Send for approval</li><li>Publish</li></ol>
    <p dir="rtl">ملخص المشروع</p>""",
    "Spanning table": """<table border="1" cellpadding="5" width="96%">
    <thead><tr><th colspan="2">Publication schedule</th><th>Owner</th></tr></thead>
    <tbody><tr><td rowspan="2">Draft</td><td>Outline</td><td>Jo</td></tr>
    <tr><td>Proofread</td><td>Sam</td></tr><tr><td>Release</td><td>Friday</td><td>Lee</td></tr></tbody></table>""",
    "Floating frame": """<div style="float:right;width:106px;height:66px;border:1px solid #718499;padding:7px">Field notes</div>
    <p>Early observations from the lakeside trail. The eastern bank stays cool into the afternoon.
    Look for birds on the low branches near the water.</p><hr><p>Survey route and observations</p>""",
    "Inline image": """<p><img src="trail" width="144" height="64"> Lakeside trail</p>
    <p>Photograph location and notes for the next visit.</p>""",
    "Linked table": """<table border="1" cellpadding="6" width="92%"><thead><tr><th>Reference</th><th>Section</th></tr></thead>
    <tbody><tr><td><a href="notes">Field notes</a></td><td>Overview</td></tr>
    <tr><td>Survey form</td><td>Observations</td></tr></tbody></table>""",
}
STATES = ("Rest", "Hover", "Pressed", "Focused", "Selection", "Read-only", "Disabled", "RTL")


def _illustration():
    image = QImage(144, 64, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#bbe0f2"))
    with QPainter(image) as painter:
        painter.fillRect(QRect(0, 29, 144, 35), QColor("#608a99"))
        painter.setPen(QColor("#a2c9d1"))
        for x, y, width in ((8, 40, 24), (35, 47, 36), (84, 38, 28), (100, 56, 33)):
            painter.drawLine(x, y, x + width, y)
        painter.setBrush(QColor("#ede0a6"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRect(109, 9, 15, 15))
    return image


def _capture(app, title, html, state):
    host = QWidget()
    host.resize(326, 163)
    cls = QTextBrowser if title == "Linked table" else QTextEdit
    editor = cls(parent=host)
    editor.setGeometry(3, 3, 320, 157)
    editor.document().addResource(editor.document().ImageResource, "trail", _illustration())
    editor.setHtml(html)
    sink = QWidget(host)
    sink.setFocusPolicy(Qt.StrongFocus)
    sink.setGeometry(0, 0, 1, 1)
    sink.show()
    if state == "Read-only":
        editor.setReadOnly(True)
    if state == "Disabled":
        editor.setEnabled(False)
    if state == "RTL":
        editor.setLayoutDirection(Qt.RightToLeft)
        if title == "Nested lists":
            editor.setHtml("<ol><li>التخطيط</li><li>المراجعة<ul><li>تدقيق المراجع</li></ul></li><li>النشر</li></ol>")
    host.show()
    sink.setFocus()
    app.processEvents()
    if state == "Hover":
        QTest.mouseMove(editor.viewport(), QPoint(35, 25))
    if state == "Pressed":
        QTest.mousePress(editor.viewport(), Qt.LeftButton, pos=QPoint(35, 25))
    if state in ("Focused", "Selection"):
        QTest.keyClick(sink, Qt.Key_Tab)
    if state == "Selection":
        tables = [frame for frame in editor.document().rootFrame().childFrames() if hasattr(frame, "cellAt")]
        if tables:
            table = tables[0]
            start = editor.cursorRect(table.cellAt(0, 0).firstCursorPosition())
            finish = editor.cursorRect(table.cellAt(table.rows() - 1, table.columns() - 1).lastCursorPosition())
            a, b = QPoint(start.x() + 1, start.y() + 5), QPoint(finish.x(), finish.y() + 5)
            QTest.mousePress(editor.viewport(), Qt.LeftButton, pos=a)
            QTest.mouseMove(editor.viewport(), b)
            QTest.mouseRelease(editor.viewport(), Qt.LeftButton, pos=b)
            if not editor.textCursor().hasComplexSelection():
                raise RuntimeError("table selection was not captured")
        else:
            QTest.keyClick(editor, Qt.Key_A, Qt.ControlModifier)
    app.processEvents()
    result = host.grab()
    if state == "Pressed":
        QTest.mouseRelease(editor.viewport(), Qt.LeftButton, pos=QPoint(35, 25))
    delete(host)
    return result


def _render(output, theme, dpr, palette):
    key = f"{theme}_{dpr}x"
    labels, cell_width, cell_height, header = 120, 332, 170, 32
    width = labels + len(STATES) * cell_width
    height = header + len(SAMPLES) * cell_height
    paths = []
    with offscreen(dpr) as app:
        app.setPalette(palette)
        sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(dpr)
        sheet.fill(palette.color(QPalette.Window))
        with QPainter(sheet) as painter:
            painter.setPen(palette.color(QPalette.WindowText))
            for col, state in enumerate(STATES):
                x = labels + col * cell_width
                painter.drawText(QRect(x, 0, cell_width, header), Qt.AlignCenter, state)
                for row, (title, html) in enumerate(SAMPLES.items()):
                    y = header + row * cell_height
                    if not col:
                        painter.drawText(QRect(8, y, labels - 8, 27), Qt.AlignVCenter, title)
                    pixmap = _capture(app, title, html, state)
                    name = f"{key}_{title.lower().replace(' ', '_')}_{state.lower().replace('-', '_')}.png"
                    if not pixmap.save(str(output / name), "PNG"):
                        raise RuntimeError(f"could not save {name}")
                    paths.append((name, f"{title}, {state}"))
                    painter.drawPixmap(QPoint(x + 3, y), pixmap)
        sheet_name = f"sheet_{key}.png"
        if not sheet.save(str(output / sheet_name), "PNG"):
            raise RuntimeError(f"could not save {sheet_name}")
    return sheet_name, paths


def main():
    """Write all four contact sheets, captures and the linked gallery index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            sheet, paths = _render(output, theme, dpr, palette)
            links = "".join(f'<li><a href="{escape(name)}">{escape(label)}</a></li>' for name, label in paths)
            sections.append(f'<h2>{theme.title()} at {dpr}×</h2><p><a href="{sheet}">Contact sheet</a></p><ul>{links}</ul>')
    (output / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Rich text</title>'
        '<h1>Rich text</h1>' + "".join(sections) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
