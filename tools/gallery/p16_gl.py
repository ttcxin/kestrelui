#!/usr/bin/env python3
"""Capture the cube widget and window at DPR 1 and 2 in both themes."""

from argparse import ArgumentParser
from pathlib import Path

from examples.opengl_cube import CubeDrawing, build, cube_format
from kestrelui.QtCore import QPoint, QRect
from kestrelui.QtGui import QImage, QOpenGLWindow, QPainter, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import offscreen


class CubeWindow(CubeDrawing, QOpenGLWindow):
    """The cube rendered directly in a top-level GL window."""


def main():
    """Save the captures, contact sheets and linked index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).resolve().parents[2] / "tmp/gallery/p16_gl")
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            name = f"{theme}_{dpr}x"
            captures = {}
            with offscreen(dpr) as app:
                app.setPalette(palette)
                widget, cube, slider = build()
                window = CubeWindow()
                window.setFormat(cube_format())
                window.resize(480, 390)
                window.angle = cube.angle
                widget.show()
                window.show()
                app.processEvents()
                assert cube.isValid() and window.isValid()
                for label, angle in (("initial", cube.angle), ("rotated", 131)):
                    slider.setValue(angle)
                    window.angle = angle
                    window.update()
                    app.processEvents()
                    captures["widget_" + label] = widget.grab().toImage()
                    captures["window_" + label] = window.grabFramebuffer()
            sheet = QImage(1000 * dpr, 860 * dpr, QImage.Format_RGB32)
            sheet.setDevicePixelRatio(dpr)
            sheet.fill(palette.window().color())
            links = []
            with QPainter(sheet) as painter:
                painter.setPen(palette.windowText().color())
                for index, (stem, image) in enumerate(captures.items()):
                    filename = f"{stem}_{name}.png"
                    assert image.save(str(output / filename))
                    title = stem.replace("_", " ").title()
                    links.append(f'<a href="{filename}">{title}</a>')
                    x, y = 10 + index // 2 * 495, 12 + index % 2 * 430
                    painter.drawText(QRect(x, y, 480, 25), 0, title)
                    painter.drawImage(QPoint(x, y + 25), image)
            filename = f"sheet_{name}.png"
            assert sheet.save(str(output / filename))
            sections.append(f'<h2>{theme.title()} · {dpr}×</h2><ul><li>' + '</li><li>'.join(links)
                            + f'</li></ul><a href="{filename}"><img width="1000" src="{filename}"></a>')
    (output / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>OpenGL gallery</title>'
        '<h1>OpenGL cube</h1>' + "".join(sections) + '</html>', encoding="utf-8")


if __name__ == "__main__":
    main()
