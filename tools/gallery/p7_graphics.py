#!/usr/bin/env python3
"""Capture the Graphics View states offscreen in both Kestrel themes and DPRs."""

from argparse import ArgumentParser
from html import escape
import os
from pathlib import Path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"

from kestrelui.QtCore import QPoint, QPointF, QRect, QRectF, Qt, delete
from kestrelui.QtGui import (
    QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
    kestrelDarkPalette, kestrelLightPalette,
)
from kestrelui.QtWidgets import (
    QGraphicsBlurEffect, QGraphicsColorizeEffect, QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect, QGraphicsScene, QGraphicsView, QLineEdit,
)
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p7_graphics"
WIDTH, HEIGHT = 220, 100
COLUMNS = ("Rest", "Hover", "Pressed", "Selected", "Focused", "Disabled")
STATES = {
    "Rectangle": range(6),
    "Ellipse": range(6),
    "Line": range(6),
    "Path": range(6),
    "Polygon": range(6),
    "Pixmap": range(6),
    "Simple text": range(6),
    "Document text": range(6),
    "Embedded input": (0, 1, 2, 4, 5),
    "Rubber band": (0, 2, 3),
    "Blur effect": (0, 3, 5),
    "Shadow effect": (0, 3, 5),
    "Colorize effect": (0, 3, 5),
    "Opacity effect": (0, 3, 5),
}


def _item(scene, name, dark, dpr):
    ink = tokenColor("text", dark)
    outline = QPen(tokenColor("border-strong", dark), 1.5)
    fill = tokenColor("accent-soft", dark)
    if name == "Ellipse":
        return scene.addEllipse(66, 24, 90, 49, outline, fill)
    if name == "Line":
        return scene.addLine(60, 67, 160, 32, QPen(tokenColor("accent", dark), 2))
    if name == "Path":
        path = QPainterPath()
        path.addRoundedRect(QRectF(65, 24, 92, 49), 8, 8)
        return scene.addPath(path, outline, fill)
    if name == "Polygon":
        poly = QPolygonF([QPointF(59, 68), QPointF(110, 22), QPointF(164, 68)])
        return scene.addPolygon(poly, outline, fill)
    if name == "Pixmap":
        pixmap = QPixmap(84 * dpr, 42 * dpr)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)
        with QPainter(pixmap) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(outline)
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(2, 2, 80, 38), 6, 6)
            painter.setPen(QPen(ink))
            painter.drawText(QRectF(0, 0, 84, 42), Qt.AlignCenter, "Preview")
        item = scene.addPixmap(pixmap)
        item.setOffset(68, 28)
        return item
    if name == "Simple text":
        item = scene.addSimpleText("Scene label")
        item.setBrush(ink)
        item.setPos(75, 40)
        return item
    if name == "Document text":
        item = scene.addText("Document text")
        item.setPos(59, 34)
        item.setDefaultTextColor(ink)
        item.setHtml("<b>Document</b> text")
        item.setTextInteractionFlags(Qt.TextEditorInteraction)
        return item
    if name == "Embedded input":
        editor = QLineEdit("Embedded input")
        item = scene.addWidget(editor)
        item.resize(144, 32)
        item.setPos(38, 33)
        return item
    item = scene.addRect(66, 26, 86, 46, outline, fill)
    if name.endswith("effect"):
        if name == "Shadow effect":
            effect = QGraphicsDropShadowEffect()
            effect.setOffset(10, 7)
            effect.setBlurRadius(12)
            effect.setColor(tokenColor("shadow", dark))
        elif name == "Colorize effect":
            effect = QGraphicsColorizeEffect()
            effect.setColor(tokenColor("accent", dark))
        elif name == "Opacity effect":
            effect = QGraphicsOpacityEffect()
            effect.setOpacity(.48)
        else:
            effect = QGraphicsBlurEffect()
            effect.setBlurRadius(5)
        item.setBrush(tokenColor("accent", dark) if name != "Colorize effect" else tokenColor("text-secondary", dark))
        item.setGraphicsEffect(effect)
    return item


def _capture(app, name, state, dark, dpr):
    scene = QGraphicsScene(0, 0, WIDTH, HEIGHT)
    view = QGraphicsView(scene)
    view.setFrameShape(view.NoFrame)
    view.resize(WIDTH, HEIGHT)
    view.setRenderHint(QPainter.Antialiasing)
    scene.setBackgroundBrush(tokenColor("surface", dark))
    item = _item(scene, name, dark, dpr)
    if name == "Rubber band":
        second = scene.addEllipse(163, 37, 32, 27, QPen(tokenColor("border", dark)), tokenColor("hover", dark))
        second.setFlag(second.ItemIsSelectable)
        view.setDragMode(view.RubberBandDrag)
    if name != "Embedded input":
        item.setFlag(item.ItemIsSelectable)
    item.setFlag(item.ItemIsFocusable)
    item.setAcceptHoverEvents(True)
    if state == 5:
        item.setEnabled(False)
        if name == "Embedded input":
            item.widget().setEnabled(False)
        elif item.graphicsEffect() is not None:
            item.graphicsEffect().setEnabled(False)
        else:
            item.setOpacity(.45)
    view.show()
    app.processEvents()
    viewport = view.viewport()
    point = view.mapFromScene(item.sceneBoundingRect().center()).toPoint()
    if name == "Line":
        point = view.mapFromScene(110, 49.5).toPoint()
    if state == 1:
        QTest.mouseMove(viewport, point)
    elif state == 2 or (state == 3 and name == "Rubber band"):
        if name == "Rubber band":
            QTest.mousePress(viewport, pos=QPoint(44, 18))
            QTest.mouseMove(viewport, QPoint(168, 80))
            if state == 3:
                QTest.mouseRelease(viewport, pos=QPoint(168, 80))
        else:
            QTest.mousePress(viewport, pos=point)
    elif state == 3:
        if name == "Document text":
            item.setTextInteractionFlags(Qt.NoTextInteraction)
        QTest.mouseClick(viewport, pos=point)
    elif state == 4:
        QTest.mouseClick(viewport, pos=point)
        if name in ("Document text", "Embedded input"):
            QTest.keyClick(view, Qt.Key_End)
    snapshot = view.grab()
    if state == 2:
        QTest.mouseRelease(viewport, pos=point)
    view.close()
    delete(view)
    delete(scene)
    app.processEvents()
    return snapshot


def _sheet(path, images, dark, dpr):
    label, column, row, header = 136, WIDTH + 10, HEIGHT + 10, 36
    width, height = label + column * len(COLUMNS), header + row * len(STATES)
    image = QImage(width * dpr, height * dpr, QImage.Format_ARGB32)
    image.setDevicePixelRatio(dpr)
    image.fill(tokenColor("window", dark))
    font = QFont()
    font.setPixelSize(13)
    font.setWeight(QFont.DemiBold)
    with QPainter(image) as painter:
        painter.setFont(font)
        painter.setPen(tokenColor("text", dark))
        for x, title in enumerate(COLUMNS):
            painter.drawText(QRect(label + x * column + 8, 0, column - 12, header), Qt.AlignVCenter, title)
        for y, (name, states) in enumerate(STATES.items()):
            top = header + y * row
            painter.fillRect(0, top, width, 1, tokenColor("divider", dark))
            painter.drawText(QRect(9, top, label - 14, row), Qt.AlignVCenter, name)
            for x in states:
                painter.drawPixmap(QPoint(label + x * column + 5, top + 5), images[name, x])
    if not image.save(str(path)):
        raise OSError(f"could not save {path}")


def main():
    """Write the individual captures, labeled contact sheets, and HTML index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    target = parser.parse_args().output
    target.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, dark in (("light", False), ("dark", True)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            directory = target / variant
            directory.mkdir(exist_ok=True)
            images, rows = {}, []
            with offscreen(dpr) as app:
                app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
                for name, states in STATES.items():
                    links = []
                    for state in states:
                        image = _capture(app, name, state, dark, dpr)
                        filename = f"{name.lower().replace(' ', '_')}_{state:02d}.png"
                        if not image.save(str(directory / filename)):
                            raise OSError(f"could not save {filename}")
                        images[name, state] = image
                        links.append(f'<a href="{variant}/{filename}">{escape(COLUMNS[state])}</a>')
                    rows.append(f"<li>{escape(name)} · {' · '.join(links)}</li>")
                _sheet(target / f"sheet_{variant}.png", images, dark, dpr)
            sections.append(f'<h2>{theme.title()} {dpr}×</h2><p><a href="sheet_{variant}.png">'
                            f"Contact sheet</a></p><ul>{''.join(rows)}</ul>")
    (target / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel Graphics View</title>'
        '<h1>Kestrel Graphics View</h1>' + "".join(sections) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
