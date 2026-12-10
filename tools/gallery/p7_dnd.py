#!/usr/bin/env python3
"""Capture item and text drop feedback and the drag image at both scales."""

from html import escape
from pathlib import Path

from kestrelui.core import QMimeData, QPoint, QRect, QTimer, Qt, delete
from kestrelui.gui import QDrag, QPainter, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QLineEdit, QListWidget, QPlainTextEdit, QTextEdit, QWidget


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p7_dnd"
WIDTH, HEIGHT = 292, 112
COLUMNS = ("Above item", "On item", "Below item", "Caret under pointer", "Pixmap under pointer")
CONTROLS = {
    "List widget": ("Above item", "On item", "Below item"),
    "Line edit": ("Caret under pointer",),
    "Plain text edit": ("Caret under pointer",),
    "Rich text edit": ("Caret under pointer",),
    "Drag image": ("Pixmap under pointer",),
}


def _capture(app, control, state, dark, dpr):
    host = QWidget()
    host.setGeometry(40, 40, WIDTH, HEIGHT)
    source = QWidget(host)
    source.setGeometry(0, 0, 24, 24)
    source.setFocusPolicy(Qt.ClickFocus)
    mime = QMimeData()
    mime.setText("Selected text")
    drag = QDrag(source)
    if control == "List widget":
        target = QListWidget(host)
        target.setGeometry(18, 8, 256, 96)
        target.addItems(["Artwork", "Review", "Archive"])
        target.item(1).setFlags(target.item(1).flags() | Qt.ItemIsDropEnabled)
        target.setDragDropMode(target.DropOnly)
        target.setDragDropOverwriteMode(True)
        mime = target.model().mimeData([target.model().index(0, 0)])
    elif control != "Drag image":
        editor = {"Line edit": QLineEdit, "Plain text edit": QPlainTextEdit, "Rich text edit": QTextEdit}[control]
        target = editor("Insert the dragged text here", host)
        target.setGeometry(18, 24, 256, 32 if editor is QLineEdit else 73)
    else:
        target = host
        pixmap = QPixmap(128 * dpr, 37 * dpr)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(painter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(tokenColor("accent", dark))
            painter.drawRoundedRect(QRect(0, 0, 128, 37), 6, 6)
            painter.setPen(tokenColor("on-accent", dark))
            painter.drawText(QRect(0, 0, 128, 37), Qt.AlignCenter, "Selected text")
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(8, 7))
    drag.setMimeData(mime)
    host.show()
    app.processEvents()
    position = QPoint(115, 16)
    if control == "List widget":
        rect = target.visualItemRect(target.item(1)).translated(target.viewport().pos())
        y = {"Above item": rect.top() + 1, "On item": rect.center().y(),
             "Below item": rect.bottom() - 1}[state]
        position = QPoint(120, y)
    elif control == "Drag image":
        position = QPoint(85, 47)

    QTest.mousePress(source, pos=QPoint(6, 6))
    captured = []

    def finish():
        try:
            QTest.mouseMove(target, position)
            captured.append(host.grab())
        finally:
            QDrag.cancel()
            QTest.mouseRelease(target, pos=position)

    QTimer.singleShot(0, finish)
    drag.exec(Qt.CopyAction)
    delete(host)
    if len(captured) != 1:
        raise RuntimeError(f"Missing drag capture for {control} / {state}")
    return captured[0]


def _slug(value):
    return value.lower().replace(" ", "_")


def _sheet(dark, dpr):
    theme = "dark" if dark else "light"
    tag = f"{theme}_{dpr}x"
    cell_w, cell_h, header, label = WIDTH + 12, HEIGHT + 12, 42, 116
    width, height = label + len(COLUMNS) * cell_w, header + len(CONTROLS) * cell_h
    sheet = QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(tokenColor("window", dark))
    links = []
    with offscreen(dpr) as app, QPainter(sheet) as painter:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        painter.setFont(app.font())
        painter.setPen(tokenColor("text", dark))
        for col, state in enumerate(COLUMNS):
            painter.drawText(QRect(label + col * cell_w, 0, cell_w, header), Qt.AlignCenter, state)
        for row, (control, states) in enumerate(CONTROLS.items()):
            y = header + row * cell_h
            painter.drawText(QRect(6, y, label - 10, cell_h), Qt.AlignVCenter, control)
            for state in states:
                col = COLUMNS.index(state)
                pixmap = _capture(app, control, state, dark, dpr)
                name = f"{tag}_{_slug(control)}_{_slug(state)}.png"
                if not pixmap.save(OUTPUT / name):
                    raise RuntimeError(f"Could not save {name}")
                painter.drawPixmap(label + col * cell_w + 6, y + 6, pixmap)
                links.append((name, f"{control} / {state}"))
    filename = f"sheet_{tag}.png"
    if not sheet.save(OUTPUT / filename):
        raise RuntimeError(f"Could not save {filename}")
    return filename, links


def main():
    """Write four labeled contact sheets and an HTML gallery index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    index = ['<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Drag and drop</title>',
             "<h1>Drag and drop</h1>"]
    for dark in (False, True):
        for dpr in (1, 2):
            sheet, links = _sheet(dark, dpr)
            theme = "Dark" if dark else "Light"
            index.append(f'<h2>{theme} at DPR {dpr}</h2><a href="{sheet}">Contact sheet</a><ul>')
            index.extend(f'<li><a href="{name}">{escape(label)}</a></li>' for name, label in links)
            index.append("</ul>")
    index.append("</html>")
    (OUTPUT / "index.html").write_text("\n".join(index), encoding="utf-8")


if __name__ == "__main__":
    main()
