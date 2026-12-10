"""Capture the combo delegate showcase in both palettes and both pixel ratios."""

from html import escape
from pathlib import Path

from examples.p17_surface import SWATCHES, build_demo
from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtGui import QColor, QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp/gallery/p17_surface"


def _save(pixmap, path):
    if not pixmap.save(str(path)):
        raise OSError(path)


def _sheet(tiles, palette, dpr, target):
    width, height = 276, 196
    image = QImage(width * len(tiles) * dpr, height * dpr, QImage.Format_RGBX8888)
    image.setDevicePixelRatio(dpr)
    image.fill(palette.color(QPalette.Window))
    with QPainter(image) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for i, (label, pixmap) in enumerate(tiles):
            x = i * width + 8
            painter.drawText(QPoint(x, 18), label)
            painter.drawPixmap(QPoint(x, 28), pixmap)
    _save(image, target)


def main():
    """Capture rest, keyboard focus, disabled, hover and open states."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    entries = []
    for dark in (False, True):
        for dpr in (1, 2):
            suffix = f"{'dark' if dark else 'light'}_{dpr}x"
            with offscreen(dpr) as app:
                if dark:
                    app.setPalette(kestrelDarkPalette())
                window, combo = build_demo()
                window.show()
                app.processEvents()
                tiles = [("Rest", window.grab())]
                QTest.keyClick(window, Qt.Key_Tab)
                tiles.append(("Keyboard focus", window.grab()))
                combo.setEnabled(False)
                tiles.append(("Disabled", window.grab()))
                combo.setEnabled(True)
                QTest.mouseMove(combo, combo.rect().center())
                tiles.append(("Hover", window.grab()))
                QTest.mouseClick(combo, pos=combo.rect().center())
                popup = app.activePopupWidget()
                shot = popup.grab()
                pixels = shot.toImage()
                for i, (_, color) in enumerate(SWATCHES):
                    assert pixels.pixelColor(16 * dpr, (16 + 28 * i) * dpr) == QColor(color)
                tiles.append(("Open popup", shot))
                QTest.keyClick(popup, Qt.Key_Escape)
                assert app.activePopupWidget() is None
                for label, capture in tiles:
                    name = f"{label.lower().replace(' ', '_')}_{suffix}.png"
                    _save(capture, OUTPUT / name)
                    entries.append((f"{label} {suffix}", name))
                sheet = f"sheet_{suffix}.png"
                _sheet(tiles, app.palette(), dpr, OUTPUT / sheet)
                entries.append((f"Contact sheet {suffix}", sheet))
    links = "\n".join(f'<li><a href="{name}">{escape(label)}</a></li>' for label, name in entries)
    (OUTPUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Swatch picker gallery</title>'
        f'<h1>Swatch picker gallery</h1><ul>{links}</ul>\n', encoding="utf-8",
    )


if __name__ == "__main__":
    main()
