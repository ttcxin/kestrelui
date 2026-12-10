"""Capture the traffic-light example in light and dark at DPR 1 and 2."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.state_machine import build_traffic_light
from kestrelui.core import QPoint, Qt, delete
from kestrelui.gui import QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen

DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p8_core_d"
STATES = ("stop", "caution", "go", "paused", "resumed", "hover", "pressed", "focused", "rtl")


def capture(theme, palette, dpr):
    """Capture chart phases and the existing controls' interactive states."""
    width, height = 356, 268
    sheet = QImage(width * len(STATES) * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Base))
    files = []
    with offscreen(dpr) as app, QPainter(sheet) as painter:
        app.setPalette(palette)
        window, machine, pause, advance, timer = build_traffic_light()
        timer.setInterval(60_000)
        window.show()
        machine.start()
        for index, state in enumerate(STATES):
            if state in ("caution", "go"):
                QTest.mouseClick(advance)
            elif state in ("paused", "resumed"):
                QTest.mouseClick(pause)
            elif state == "hover":
                QTest.mouseMove(pause)
            elif state == "pressed":
                QTest.mousePress(pause)
            elif state == "focused":
                QTest.mouseRelease(pause)
                QTest.keyClick(pause, Qt.Key_Tab)
            elif state == "rtl":
                window.setLayoutDirection(Qt.RightToLeft)
            app.processEvents()
            pixmap = window.grab()
            name = f"{state}_{theme}_{dpr}x.png"
            if not pixmap.save(str(DESTINATION / name)):
                raise RuntimeError(f"could not save {name}")
            files.append(name)
            x = index * width + 8
            painter.setPen(palette.color(QPalette.Text))
            painter.drawText(x, 22, state.title())
            painter.drawPixmap(QPoint(x, 34), pixmap)
        delete(window)
    name = f"sheet_{theme}_{dpr}x.png"
    if not sheet.save(str(DESTINATION / name)):
        raise RuntimeError(f"could not save {name}")
    return name, files


def main():
    """Write PNGs and an index for the captured variants."""
    DESTINATION.mkdir(parents=True, exist_ok=True)
    index = ["<!doctype html>", '<html lang="en"><meta charset="utf-8">',
             "<title>Traffic light gallery</title><h1>Traffic light</h1>"]
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            sheet, files = capture(theme, palette, dpr)
            index.append(f'<h2>{theme.title()} · DPR {dpr}</h2><a href="{sheet}">Contact sheet</a><ul>')
            for state, name in zip(STATES, files, strict=True):
                index.append(f'<li><a href="{name}">{state.title()}</a></li>')
            index.append("</ul>")
    (DESTINATION / "index.html").write_text("\n".join(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
