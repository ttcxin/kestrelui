#!/usr/bin/env python3
"""Capture window and touch example states in both themes at 1× and 2×."""

from argparse import ArgumentParser
from datetime import datetime
from html import escape
from pathlib import Path
import sys

from kestrelui.QtCore import QPoint, QRect, QSize, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QScroller, QWidget
from kestrelui.test import QTest, grabWindow, offscreen

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples"))
from touch_and_windows import ClockWindow, build_widgets


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p9_gui_b"
COLUMNS = ("Rest", "Hover", "Pressed", "Selected", "Pan / flick", "Pinch", "Disabled")
ROWS = ("Raster clock", "Embedded window", "Route image", "Waypoint list")
CELL_WIDTH, CELL_HEIGHT = 168, 126


def _captures(app, clock):
    import kestrelui.core

    window, image, view = build_widgets(app)
    app.setQuitOnLastWindowClosed(False)
    raster = ClockWindow(app.palette())
    raster.time = datetime(2026, 1, 1, 10, 8, 38)
    raster.show()
    app.processEvents()
    output = {(0, 0): grabWindow(raster)}
    host = QWidget()
    host.resize(250, 214)
    embedded = ClockWindow(app.palette())
    embedded.time = datetime(2026, 1, 1, 10, 8, 38)
    container = QWidget.createWindowContainer(embedded, host)
    container.setGeometry(12, 10, 226, 194)
    host.show()
    app.processEvents()
    output[1, 0] = container.grab().toImage()
    host.hide()
    raster.hide()
    window.show()
    app.processEvents()
    viewport = view.viewport()
    output[2, 0] = image.grab().toImage()
    output[3, 0] = view.grab().toImage()

    QTest.mouseMove(viewport, QPoint(42, 25))
    output[3, 1] = view.grab().toImage()
    QTest.mousePress(viewport, pos=QPoint(42, 25))
    output[3, 2] = view.grab().toImage()
    QTest.mouseRelease(viewport, pos=QPoint(42, 25))
    output[3, 3] = view.grab().toImage()

    device = QTest.createTouchDevice()
    origin, end = QPoint(115, 140), QPoint(165, 179)
    QTest.touchEvent(image, device).press(1, origin).commit()
    clock[0] += .08
    QTest.touchEvent(image, device).move(1, end).commit()
    QTest.touchEvent(image, device).release(1, end).commit()
    output[2, 4] = image.grab().toImage()
    QTest.touchEvent(image, device).press(1, QPoint(135, 142)).press(2, QPoint(192, 157)).commit()
    QTest.touchEvent(image, device).move(1, QPoint(90, 132)).move(2, QPoint(212, 180)).commit()
    output[2, 5] = image.grab().toImage()
    QTest.touchEvent(image, device).release(1, QPoint(90, 132)).release(2, QPoint(212, 180)).commit()

    start, finish = QPoint(42, 330), QPoint(42, 30)
    QTest.touchEvent(viewport, device).press(1, start).commit()
    clock[0] += .1
    QTest.touchEvent(viewport, device).move(1, finish).commit()
    QTest.touchEvent(viewport, device).release(1, finish).commit()
    clock[0] += .23
    app.processEvents()
    output[3, 4] = view.grab().toImage()
    QScroller.scroller(viewport).stop()
    image.setEnabled(False)
    view.setEnabled(False)
    output[2, 6] = image.grab().toImage()
    output[3, 6] = view.grab().toImage()
    kestrelui.core.delete(raster)
    return output


def _sheet(directory, name, dpr, palette, images):
    left, top = 128, 36
    width, height = left + CELL_WIDTH * len(COLUMNS), top + CELL_HEIGHT * len(ROWS)
    sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    files = []
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.Text))
        for col, heading in enumerate(COLUMNS):
            painter.drawText(QRect(left + col * CELL_WIDTH, 0, CELL_WIDTH, top), Qt.AlignCenter, heading)
        for row, heading in enumerate(ROWS):
            painter.drawText(QRect(8, top + row * CELL_HEIGHT, left - 12, CELL_HEIGHT),
                             Qt.AlignVCenter | Qt.AlignLeft, heading)
        for (row, col), image in sorted(images.items()):
            filename = f"{name}_{row + 1}_{col + 1}.png"
            assert image.save(str(directory / filename))
            files.append((filename, f"{ROWS[row]} · {COLUMNS[col]}"))
            size = image.size().scaled(QSize(CELL_WIDTH - 16, CELL_HEIGHT - 14), Qt.KeepAspectRatio)
            x = left + col * CELL_WIDTH + (CELL_WIDTH - size.width()) // 2
            y = top + row * CELL_HEIGHT + (CELL_HEIGHT - size.height()) // 2
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(QRect(QPoint(x, y), size), image)
    assert sheet.save(str(directory / f"sheet_{name}.png"))
    return files


def main():
    """Render the gallery and write a linked contact sheet index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args()
    directory = options.output
    directory.mkdir(parents=True, exist_ok=True)
    sections = []
    for dark in (False, True):
        for dpr in (1, 2):
            theme = "dark" if dark else "light"
            name = f"{theme}_{dpr}x"
            palette = kestrelDarkPalette() if dark else kestrelLightPalette()
            clock = [0.]
            with offscreen(dpr=dpr, clock=lambda: clock[0]) as app:
                app.setPalette(palette)
                captures = _captures(app, clock)
                files = _sheet(directory, name, dpr, palette, captures)
            links = "".join(f'<li><a href="{file}">{escape(label)}</a></li>' for file, label in files)
            sections.append(f'<section><h2>{theme.title()} · {dpr}×</h2>'
                            f'<a href="sheet_{name}.png"><img src="sheet_{name}.png" alt="Contact sheet"></a>'
                            f'<ul>{links}</ul></section>')
    (directory / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Touch and windows gallery</title>'
        '<style>body{font:16px system-ui;margin:2rem}img{max-width:100%}section{margin:2rem 0}</style>'
        '<h1>Touch and windows</h1>' + "".join(sections) + '</html>', encoding="utf-8")


if __name__ == "__main__":
    main()
