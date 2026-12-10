"""Capture the resizable form at three widths in both themes and scales."""

from pathlib import Path

from examples.resize_forms import build_window
from kestrelui.core import Qt, delete
from kestrelui.gui import QImage, QPainter, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QLineEdit

ROOT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p16_perf3"
WIDTHS = (680, 800, 920)


def main():
    """Write form images, labeled contact sheets, and a gallery index."""
    ROOT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for dpr in (1, 2):
            with offscreen(dpr=dpr) as app:
                app.setPalette(palette())
                host = build_window()
                host.resize(WIDTHS[0], 340)
                host.show()
                app.processEvents()
                fields = host.findChildren(QLineEdit)
                fields[0].setText("Morgan")
                fields[1].setPlaceholderText("name@example.org")
                fields[-1].setReadOnly(True)
                QTest.keyClick(fields[0], Qt.Key_Tab)
                frames = []
                for width in WIDTHS:
                    host.resize(width, 340)
                    app.processEvents()
                    label = f"{theme}_{dpr}x_{width}"
                    image = host.grab().toImage()
                    assert image.save(str(ROOT / f"{label}.png"))
                    frames.append((width, image))
                    links.append(label)
                sheet = QImage(WIDTHS[-1] * dpr, (360 * len(frames)) * dpr, QImage.Format_ARGB32)
                sheet.setDevicePixelRatio(dpr)
                sheet.fill(Qt.white)
                with QPainter(sheet) as painter:
                    for row, (width, image) in enumerate(frames):
                        painter.drawText(12, row * 360 + 15, f"{width} logical pixels")
                        painter.drawImage(0, row * 360 + 20, image)
                label = f"sheet_{theme}_{dpr}x"
                assert sheet.save(str(ROOT / f"{label}.png"))
                links.append(label)
                delete(host)
    index = "<!doctype html><meta charset=utf-8><title>Case intake forms</title><h1>Case intake forms</h1><ul>"
    index += "".join(f'<li><a href="{label}.png">{label}</a></li>' for label in links)
    (ROOT / "index.html").write_text(index + "</ul>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
