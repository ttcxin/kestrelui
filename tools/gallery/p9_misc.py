"""Render the updated toolbox style path in both Kestrel themes and DPRs."""

import argparse
from html import escape
import os
from pathlib import Path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui.QtCore import QRect, Qt
from kestrelui.QtGui import QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import offscreen
from p7_widgets_a import STATES, _capture


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p9_misc"
CONTROL = "QToolBox"
STATES = STATES[CONTROL]


def _save(image, path):
    if not image.save(str(path)):
        raise RuntimeError(f"Could not save {path}")


def _render(output, theme, ratio, palette):
    suffix = f"{theme}_{ratio}x"
    width, height = 176, 142
    sheet = QPixmap((100 + width * len(STATES)) * ratio, height * ratio)
    sheet.setDevicePixelRatio(ratio)
    sheet.fill(palette.color(QPalette.Window))
    entries = []
    with offscreen(ratio, screen_size=(1100, 760)) as app, QPainter(sheet) as painter:
        app.setQuitOnLastWindowClosed(False)
        app.setPalette(palette)
        painter.setPen(palette.color(QPalette.WindowText))
        painter.drawText(10, 45, CONTROL)
        for column, state in enumerate(STATES):
            capture = _capture(app, CONTROL, state)
            name = f"toolbox_{state.replace(' ', '_')}_{suffix}.png"
            _save(capture, output / name)
            offset = 100 + column * width
            painter.drawText(QRect(offset, 0, width, 26), Qt.AlignCenter, state.title())
            target = QRect(offset, 26, width - 8, round((width - 8) * capture.height() / capture.width()))
            painter.drawImage(target, capture.toImage() if isinstance(capture, QPixmap) else capture)
            entries.append(f'<li><a href="{name}">{escape(state.title())}</a></li>')
    name = f"sheet_{suffix}.png"
    _save(sheet, output / name)
    return [f"<h2>{theme.title()} at DPR {ratio}</h2>", f'<p><a href="{name}">Contact sheet</a></p>',
            "<ul>", *entries, "</ul>"]


def main():
    """Save individual widget captures, contact sheets, and a linked index."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    index = ["<!doctype html>", '<meta charset="utf-8"><title>Kestrel toolbox gallery</title>',
             "<h1>Kestrel toolbox gallery</h1>"]
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for ratio in (1, 2):
            index.extend(_render(args.output, theme, ratio, palette()))
    (args.output / "index.html").write_text("\n".join(index), encoding="utf-8")


if __name__ == "__main__":
    main()
