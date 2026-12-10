"""Capture the compatibility corpus before and after its scripted interactions."""

import argparse
from html import escape
import os
from pathlib import Path
import runpy
import sys

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"

from kestrelui import compat
from kestrelui.QtCore import QRect, Qt
from kestrelui.QtGui import QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen


APPS = Path(__file__).resolve().parents[2] / "tests" / "compat" / "apps"
OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p10_compat"


def _save(pixmap, path):
    if not pixmap.save(str(path)):
        raise RuntimeError(f"could not write {path}")


def _render(output, theme, ratio, palette):
    suffix = f"{theme}_{ratio}x"
    sources = sorted(APPS.glob("*.py"))
    row_height, label_width, cell_width = 156, 186, 242
    width = label_width + 2 * cell_width
    sheet = QPixmap(width * ratio, (30 + row_height * len(sources)) * ratio)
    sheet.setDevicePixelRatio(ratio)
    sheet.fill(palette.color(QPalette.Window))
    entries = []
    with offscreen(ratio) as app, QPainter(sheet) as painter:
        app.setQuitOnLastWindowClosed(False)
        app.setPalette(palette)
        painter.setPen(palette.color(QPalette.WindowText))
        for column, label in enumerate(("On launch", "After interaction")):
            painter.drawText(QRect(label_width + column * cell_width, 0, cell_width, 30),
                             Qt.AlignCenter, label)
        for row, source in enumerate(sources):
            namespace = runpy.run_path(str(source))
            window = namespace["build_window"]()
            window.show()
            QTest.qWait(1)
            title = window.windowTitle()
            top = 30 + row * row_height
            painter.drawText(QRect(8, top, label_width - 10, row_height), Qt.AlignVCenter, title)
            links = []
            for column, state in enumerate(("launch", "exercised")):
                if state == "exercised":
                    namespace["exercise"](window)
                    app.processEvents()
                pixmap = window.grab()
                name = f"{source.stem}_{state}_{suffix}.png"
                _save(pixmap, output / name)
                scale = min((cell_width - 12) / pixmap.width(), (row_height - 10) / pixmap.height())
                w, h = round(pixmap.width() * scale), round(pixmap.height() * scale)
                left = label_width + column * cell_width + (cell_width - w) // 2
                painter.drawImage(QRect(left, top + (row_height - h) // 2, w, h), pixmap.toImage())
                links.append(f'<a href="{name}">{state}</a>')
            entries.append(f'<li>{escape(title)} · {" · ".join(links)}</li>')
            window.close()
            window.deleteLater()
            app.processEvents()
    sheet_name = f"sheet_{suffix}.png"
    _save(sheet, output / sheet_name)
    return [f"<h2>{theme.title()} at DPR {ratio}</h2>",
            f'<p><a href="{sheet_name}">Contact sheet</a></p>', "<ul>", *entries, "</ul>"]


def main():
    """Save all captures, contact sheets and an HTML index."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    index = ["<!doctype html>", '<meta charset="utf-8"><title>KestrelUI compatibility gallery</title>',
             "<h1>KestrelUI compatibility gallery</h1>"]
    compat.install(qtpy=False)
    argv = sys.argv
    try:
        # The preferences corpus uses an isolated INI file in scripted mode.
        sys.argv = [argv[0], "--frames", "1"]
        for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
            for ratio in (1, 2):
                index.extend(_render(args.output, theme, ratio, palette()))
    finally:
        sys.argv = argv
        compat.uninstall()
    (args.output / "index.html").write_text("\n".join(index), encoding="utf-8")


if __name__ == "__main__":
    main()
