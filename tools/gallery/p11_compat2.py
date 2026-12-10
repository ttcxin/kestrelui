"""Capture the advanced compatibility apps before and after interaction."""

import argparse
from html import escape
import os
from pathlib import Path
import runpy

from kestrelui import compat
from kestrelui.QtCore import QRect, Qt
from kestrelui.QtGui import QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtTest import QTest
from kestrelui.test import offscreen


ROOT = Path(__file__).resolve().parents[2]
APPS = ROOT / "tests" / "compat" / "apps2"
OUTPUT = ROOT / "tmp" / "gallery" / "p11_compat2"


def save(pixmap, path):
    """Save a capture and fail if the PNG cannot be written."""
    if not pixmap.save(str(path)):
        raise RuntimeError(f"could not save {path}")


def captures(namespace, palette, ratio):
    """Yield the two states of one application in a fresh GUI session."""
    with offscreen(ratio) as app:
        app.setPalette(palette)
        window = namespace["Window"]()
        try:
            window.resize(520, 360)
            window.show()
            QTest.qWait(10)
            yield window.windowTitle(), "launch", window.grab()
            namespace["exercise"](window)
            yield window.windowTitle(), "exercised", window.grab()
        finally:
            window.close()


def render(output, theme, ratio, palette):
    """Draw and index one contact sheet with links to full-size captures."""
    label_width, cell_width, cell_height = 190, 242, 156
    sources = sorted(APPS.glob("*.py"))
    sheet = QPixmap((label_width + 2 * cell_width) * ratio, (30 + len(sources) * cell_height) * ratio)
    sheet.setDevicePixelRatio(ratio)
    sheet.fill(palette.color(QPalette.Window))
    suffix = f"{theme}_{ratio}x"
    entries = []
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for column, label in enumerate(("On launch", "After interaction")):
            painter.drawText(QRect(label_width + column * cell_width, 0, cell_width, 30), Qt.AlignCenter, label)
        for row, source in enumerate(sources):
            namespace = runpy.run_path(str(source))
            top = 30 + row * cell_height
            links = []
            for column, (title, state, pixmap) in enumerate(captures(namespace, palette, ratio)):
                path = output / f"{source.stem}_{state}_{suffix}.png"
                save(pixmap, path)
                scale = min((cell_width - 12) / pixmap.width(), (cell_height - 10) / pixmap.height())
                width, height = round(pixmap.width() * scale), round(pixmap.height() * scale)
                left = label_width + column * cell_width + (cell_width - width) // 2
                rect = QRect(left, top + (cell_height - height) // 2, width, height)
                painter.drawImage(rect, pixmap.toImage())
                links.append(f'<a href="{path.name}">{state}</a>')
            painter.drawText(QRect(8, top, label_width - 10, cell_height), Qt.AlignVCenter, title)
            entries.append(f'<li>{escape(title)} · {" · ".join(links)}</li>')
    sheet_name = f"sheet_{suffix}.png"
    save(sheet, output / sheet_name)
    return [f"<h2>{theme.title()} at DPR {ratio}</h2>",
            f'<p><a href="{sheet_name}">Contact sheet</a></p>', "<ul>", *entries, "</ul>"]


def main():
    """Write the light and dark captures at both display scales."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    os.environ["SDL_VIDEODRIVER"] = "offscreen"
    compat.install(qtpy=False)
    index = ["<!doctype html>", '<meta charset="utf-8"><title>Advanced compatibility gallery</title>',
             "<h1>Advanced compatibility gallery</h1>"]
    try:
        for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
            for ratio in (1, 2):
                index.extend(render(output, theme, ratio, palette()))
    finally:
        compat.uninstall()
    (output / "index.html").write_text("\n".join(index), encoding="utf-8")


if __name__ == "__main__":
    main()
