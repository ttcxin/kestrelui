#!/usr/bin/env python3
"""Capture editor states under both Kestrel palettes and device scales."""

from argparse import ArgumentParser
from html import escape
from pathlib import Path
import sys

from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QPlainTextEdit, QTextBrowser, QTextEdit, QWidget

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from examples.code_editor import CodeEditor, SAMPLE

DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p5_text"
STATES = ("rest", "hover", "pressed", "focused", "disabled", "read-only", "invalid",
          "placeholder", "selection", "preedit", "wrapped")
RTL = "مرحبًا بكم في محرر النصوص. 中文示例包含换行与标点。 כאן אפשר לערוך טקסט בכמה שפות。 " * 2
RICH = """<h3>Project notes</h3><p><strong>Draft</strong> and <em>review</em> the
<a href="next">release notes</a>.</p><ul><li>Check <code>render()</code></li>
<li><span style="color:#5b8dff">Update screenshots</span></li></ul>"""


def _capture(app, control, state, path):
    host = QWidget()
    host.resize(278, 150)
    widget = control(parent=host)
    widget.setGeometry(5, 5, 268, 140)
    if isinstance(widget, QTextBrowser):
        widget.document().addResource(widget.document().HtmlResource, "start", RICH)
        widget.document().addResource(widget.document().HtmlResource, "next", "<p>Release notes</p>")
        widget.setSource("start")
    elif isinstance(widget, QTextEdit):
        widget.setHtml(RICH)
    elif isinstance(widget, CodeEditor):
        widget.setPlainText(SAMPLE)
    else:
        widget.setPlainText("The quick brown fox\njumps over the lazy dog.\nEdit this paragraph.")
    if state == "read-only":
        widget.setReadOnly(True)
    elif state == "disabled":
        widget.setEnabled(False)
    elif state == "invalid":
        widget.setProperty("invalid", True)
    elif state == "placeholder":
        widget.setPlainText("")
        widget.setPlaceholderText("Write your next idea…")
    elif state == "wrapped":
        widget.setLayoutDirection(Qt.RightToLeft)
        widget.setLineWrapMode(widget.WidgetWidth)
        widget.setPlainText(RTL)
    host.show()
    focus_sink = QWidget(host)
    focus_sink.setFocusPolicy(Qt.StrongFocus)
    focus_sink.setGeometry(0, 0, 1, 1)
    focus_sink.show()
    focus_sink.setFocus()
    app.processEvents()
    point = QPoint(25, 12)
    if state == "hover":
        QTest.mouseMove(widget.viewport(), point)
    elif state == "pressed":
        QTest.mousePress(widget.viewport(), Qt.LeftButton, pos=point)
    elif state in ("focused", "preedit", "selection"):
        QTest.keyClick(focus_sink, Qt.Key_Tab)
        if state == "selection":
            QTest.keyClick(widget, Qt.Key_Right, Qt.ShiftModifier)
            QTest.keyClick(widget, Qt.Key_Right, Qt.ShiftModifier)
            QTest.keyClick(widget, Qt.Key_Down, Qt.ShiftModifier)
        elif state == "preedit":
            QTest.keyClick(widget, Qt.Key_End)
            QTest.inputMethod(widget, preedit="入力中", cursor=2)
    pixmap = host.grab() if state in ("focused", "selection", "pressed", "preedit") else widget.grab()
    if not pixmap.save(str(path), "PNG"):
        raise RuntimeError(f"Could not save {path}")
    if state == "pressed":
        QTest.mouseRelease(widget.viewport(), Qt.LeftButton, pos=point)
    delete(host)
    return pixmap


def _render(output, theme, dpr, palette):
    controls = (QPlainTextEdit, QTextEdit, QTextBrowser, CodeEditor)
    step_x, step_y, labels = 288, 160, 132
    key = f"{theme}_{dpr}x"
    paths = []
    width = labels + step_x * len(STATES)
    height = 32 + step_y * len(controls)
    with offscreen(dpr) as app:
        app.setPalette(palette)
        sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(dpr)
        sheet.fill(palette.color(QPalette.Window))
        with QPainter(sheet) as painter:
            painter.setPen(palette.color(QPalette.WindowText))
            for column, state in enumerate(STATES):
                left = labels + column * step_x
                painter.drawText(QRect(left, 0, step_x - 10, 28), Qt.AlignCenter, state)
                for row, control in enumerate(controls):
                    top = 32 + row * step_y
                    if not column:
                        painter.drawText(QRect(8, top, labels - 8, 32), Qt.AlignVCenter, control.__name__)
                    if control is QTextBrowser and state in ("preedit", "read-only"):
                        continue
                    filename = f"{key}_{control.__name__}_{state}.png"
                    pixmap = _capture(app, control, state, output / filename)
                    painter.drawPixmap(QPoint(left + 5, top), pixmap)
                    paths.append(filename)
        sheet_name = f"sheet_{key}.png"
        if not sheet.save(str(output / sheet_name), "PNG"):
            raise RuntimeError(f"Could not save {sheet_name}")
    return sheet_name, paths


def main(args=None):
    """Write the editor captures, contact sheets and linked gallery index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    output = parser.parse_args(args).output
    output.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            sheet, paths = _render(output, theme, dpr, palette)
            entries = "".join(f'<li><a href="{escape(path)}">{escape(path[:-4])}</a></li>' for path in paths)
            sections.append(f'<h2>{theme.title()} at {dpr}×</h2><p><a href="{sheet}">Contact sheet</a></p>'
                            f'<ul>{entries}</ul>')
    (output / "index.html").write_text(
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><title>Kestrel text editors</title>"
        "<h1>Kestrel text editors</h1>" + "".join(sections) + "</html>\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
