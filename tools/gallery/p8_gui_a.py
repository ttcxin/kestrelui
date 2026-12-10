#!/usr/bin/env python3
"""Capture static SVG and movie display states at both themes and DPRs."""

from argparse import ArgumentParser
from html import escape
from io import BytesIO
import os
from pathlib import Path
from runpy import run_path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_NO_ANIMATIONS"] = "1"

from kestrelui.QtCore import QPoint, QRectF, QSize, Qt, delete
from kestrelui.QtGui import QMovie, QPainter, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtSvg import QGraphicsSvgItem, QSvgRenderer, QSvgWidget
from kestrelui.QtWidgets import QGraphicsScene, QGraphicsView, QLabel, QWidget
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p8_gui_a"
WIDTH, HEIGHT = 192, 128
EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "media_viewer.py"
STATES = {
    "SVG widget": ("Rest", "Disabled", "Empty", "Cropped"),
    "Graphics SVG item": ("Rest", "Disabled", "Empty", "Element", "Selected"),
    "Movie label": ("Playing", "Paused", "Empty", "Aligned", "Disabled"),
}
COLUMNS = tuple(dict.fromkeys(state for states in STATES.values() for state in states))
ART = b"""<svg xmlns="http://www.w3.org/2000/svg" width="192" height="128" viewBox="0 0 192 128">
<g id="art"><rect x="12" y="12" width="168" height="104" rx="6" fill="#172a47"/>
<circle cx="134" cy="48" r="21" fill="#fbc483"/>
<path d="M12 102 L58 54 L110 102 L139 79 L180 111 V116 H12 Z" fill="#628dc8"/></g>
</svg>"""


def _capture(app, control, state, dpr, demo_gif):
    stage = QWidget()
    stage.resize(WIDTH, HEIGHT)
    if control == "SVG widget":
        preview = QSvgWidget(stage)
        if state != "Empty":
            preview.load(ART)
        if state == "Cropped":
            preview.renderer().setViewBox(QRectF(96, 20, 68, 66))
    elif control == "Graphics SVG item":
        scene = QGraphicsScene(stage)
        scene.setSceneRect(0, 0, WIDTH, HEIGHT)
        preview = QGraphicsView(scene, stage)
        preview.setFrameShape(preview.NoFrame)
        preview.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        preview.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        renderer = QSvgRenderer(ART if state != "Empty" else b"", stage)
        item = QGraphicsSvgItem()
        item.setSharedRenderer(renderer)
        scene.addItem(item)
        if state in ("Element", "Selected"):
            item.setElementId("art")
            item.setPos(12, 12)
            item.setScale(.8)
        item.setFlag(item.ItemIsSelectable, state == "Selected")
        item.setEnabled(state != "Disabled")
    else:
        preview = QLabel(stage)
        movie = QMovie(BytesIO(demo_gif()), b"gif", stage)
        if state != "Empty":
            preview.setMovie(movie)
            if state == "Aligned":
                movie.setScaledSize(QSize(96, 64))
            movie.start()
            if state != "Playing":
                movie.jumpToNextFrame()
                movie.setPaused(True)
        preview.setScaledContents(state != "Aligned")
        preview.setAlignment(Qt.AlignRight | Qt.AlignBottom if state == "Aligned" else Qt.AlignCenter)
    preview.resize(WIDTH, HEIGHT)
    preview.setEnabled(state != "Disabled")
    stage.show()
    app.processEvents()
    if state == "Selected":
        point = preview.mapFromScene(40., 40.)
        QTest.mouseClick(preview.viewport(), Qt.LeftButton, pos=QPoint(point))
        assert item.isSelected()
    result = stage.grab()
    assert result.width() == WIDTH * dpr and result.height() == HEIGHT * dpr
    delete(stage)
    return result


def _make_sheet(captures, dark, dpr):
    gap, label_width, header = 8, 136, 26
    width = label_width + (WIDTH + gap) * len(COLUMNS) + gap
    height = header + (HEIGHT + gap) * len(STATES) + gap
    sheet = QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(tokenColor("window", dark))
    with QPainter(sheet) as painter:
        painter.setPen(tokenColor("text", dark))
        for col, state in enumerate(COLUMNS):
            painter.drawText(label_width + gap + (WIDTH + gap) * col, 18, state)
        for row, control in enumerate(STATES):
            y = header + (HEIGHT + gap) * row
            painter.drawText(gap, y + 20, control)
            for col, state in enumerate(COLUMNS):
                if (control, state) in captures:
                    painter.drawPixmap(label_width + gap + (WIDTH + gap) * col, y, captures[control, state])
    return sheet


def main():
    """Save widget captures, labeled sheets, and an HTML index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    demo_gif = run_path(str(EXAMPLE))["demo_gif"]
    lines = ["<!doctype html><html lang='en'><meta charset='utf-8'>",
             "<title>Media gallery</title><h1>Media gallery</h1>"]
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            lines.append(f"<h2>{theme.title()} · {dpr}×</h2>")
            tag = f"{theme}_{dpr}x"
            dark = theme == "dark"
            captures = {}
            with offscreen(dpr) as app:
                app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
                for control, states in STATES.items():
                    for state in states:
                        name = f"{tag}_{control.lower().replace(' ', '_')}_{state.lower()}.png"
                        pixmap = _capture(app, control, state, dpr, demo_gif)
                        captures[control, state] = pixmap
                        assert pixmap.save(args.output / name)
                        label = escape(f"{control}, {state}")
                        lines.append(f'<a href="{name}">{label}</a><br>')
                sheet_name = f"sheet_{tag}.png"
                assert _make_sheet(captures, dark, dpr).save(args.output / sheet_name)
                lines.append(f'<p><a href="{sheet_name}">Contact sheet</a></p>')
    (args.output / "index.html").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
