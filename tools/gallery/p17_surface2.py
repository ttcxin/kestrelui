"""Capture the surface showcase under the light and dark palettes at 1x and 2x."""

from html import escape
from pathlib import Path

from examples.p17_surface2 import build_demo
from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp/gallery/p17_surface2"


def capture(window, preview, dpr):
    """Return a snapshot of the window after verifying the gradient is visible."""
    image = preview.grab().toImage()
    colors = [image.pixelColor(x * dpr, y * dpr).getRgb()
              for x in range(0, preview.width(), 4) for y in range(0, preview.height(), 4)]
    pinks = {(r, g, b) for r, g, b, a in colors if a == 255 and r >= 242 and 145 <= g <= 214 and b >= 149}
    assert len(pinks) >= 10
    return window.grab()


def save(image, path):
    """Write a captured image or report a failed write."""
    if not image.save(str(path)):
        raise OSError(path)


def contact_sheet(shots, palette, dpr):
    """Arrange the captured states in columns with labels above each image."""
    tile_width = max(shot.width() // dpr for _, shot in shots) + 16
    tile_height = max(shot.height() // dpr for _, shot in shots) + 36
    sheet = QImage(tile_width * len(shots) * dpr, tile_height * dpr, QImage.Format_RGB32)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for i, (label, shot) in enumerate(shots):
            left = i * tile_width + 8
            painter.drawText(QPoint(left, 20), label)
            painter.drawPixmap(QPoint(left, 28), shot)
    return sheet


def main():
    """Render the existing controls as used by the sample application."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            suffix = f"{theme}_{dpr}x"
            with offscreen(dpr=dpr) as app:
                if theme == "dark":
                    app.setPalette(kestrelDarkPalette())
                window, editor, angle, preview = build_demo()
                window.show()
                app.processEvents()

                def shot(label):
                    return label, capture(window, preview, dpr)

                states = [shot("Rest")]
                QTest.keyClick(window, Qt.Key_Tab)
                states.append(shot("Keyboard focus"))
                QTest.mouseMove(editor, editor.rect().center())
                states.append(shot("Hover"))
                QTest.mousePress(angle, pos=angle.rect().center())
                states.append(shot("Pressed"))
                QTest.mouseRelease(angle, pos=angle.rect().center())
                editor.setReadOnly(True)
                states.append(shot("Read only"))
                editor.setReadOnly(False)
                editor.setText("")
                states.append(shot("Placeholder"))
                editor.setLayoutDirection(Qt.RightToLeft)
                editor.setText("لون")
                states.append(shot("RTL"))
                editor.setLayoutDirection(Qt.LeftToRight)
                editor.setText("A caption long enough to extend beyond the editable viewport")
                states.append(shot("Long text"))
                angle.setValue(90)
                states.append(shot("Rotated"))
                assert preview.pixmap().width() == 100
                editor.setEnabled(False)
                angle.setEnabled(False)
                states.append(shot("Disabled"))
                for label, image in states:
                    name = f"{label.lower().replace(' ', '_')}_{suffix}.png"
                    save(image, OUTPUT / name)
                    links.append((f"{label} {suffix}", name))
                name = f"sheet_{suffix}.png"
                save(contact_sheet(states, app.palette(), dpr), OUTPUT / name)
                links.append((f"Contact sheet {suffix}", name))
    entries = "\n".join(f'<li><a href="{name}">{escape(label)}</a></li>' for label, name in links)
    (OUTPUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Gradient sample gallery</title>'
        f'<h1>Gradient sample gallery</h1><ul>{entries}</ul>\n', encoding="utf-8",
    )


if __name__ == "__main__":
    main()
