"""Capture the graphics-window example in light and dark at 1x and 2x."""

from html import escape
from pathlib import Path

from examples.p17_surface3 import build_demo
from kestrelui.QtCore import QPoint, QPointF, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp/gallery/p17_surface3"


def save(image, path):
    """Write a PNG and surface any encoding errors."""
    if not image.save(str(path)):
        raise OSError(path)


def contact_sheet(shots, palette, dpr):
    """Draw a labeled overview of notebook interaction states."""
    width = max(shot.width() // dpr for _, shot in shots) + 16
    height = max(shot.height() // dpr for _, shot in shots) + 34
    columns = 3
    rows = (len(shots) + columns - 1) // columns
    sheet = QImage(columns * width * dpr, rows * height * dpr, QImage.Format_RGB32)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for i, (label, shot) in enumerate(shots):
            row, column = divmod(i, columns)
            x, y = column * width + 8, row * height
            painter.drawText(QPoint(x, y + 20), label)
            painter.drawPixmap(QPoint(x, y + 26), shot)
    return sheet


def main():
    """Drive real input before capturing each visual state."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            suffix = f"{theme}_{dpr}x"
            with offscreen(dpr=dpr) as app:
                if theme == "dark":
                    app.setPalette(kestrelDarkPalette())
                window, view, panel, title, status, body, _ = build_demo()
                window.show()
                view.setFocus()
                app.processEvents()
                shots = []

                def shot(label):
                    image = window.grab()
                    raster = image.toImage()
                    edge = view.mapFromScene(panel.mapToScene(QPointF(-3, 70))).toPoint()
                    edge = view.viewport().mapTo(window, edge)
                    palette = panel.palette()
                    outline = QPalette.Dark if panel.isActiveWindow() else QPalette.Midlight
                    group = QPalette.Disabled if not panel.isEnabled() else palette.currentColorGroup()
                    assert raster.pixelColor(edge.x() * dpr, edge.y() * dpr) == palette.color(group, outline)
                    point = view.mapFromScene(panel.mapToScene(QPointF(15, 95))).toPoint()
                    point = view.viewport().mapTo(window, point)
                    assert raster.pixelColor(point.x() * dpr, point.y() * dpr) == panel.palette().color(QPalette.Window)
                    shots.append((label, image))

                shot("Rest")
                scene = view.scene()
                scene.setActiveWindow(panel)
                shot("Active window")
                scene.setActiveWindow(None)
                shot("Inactive window")
                center = view.mapFromScene(panel.mapToScene(QPointF(60, 33))).toPoint()
                QTest.mouseMove(view.viewport(), center)
                shot("Hover")
                QTest.mousePress(view.viewport(), pos=center)
                shot("Pressed")
                QTest.mouseRelease(view.viewport(), pos=center)
                QTest.keyClick(view, Qt.Key_Tab)
                shot("Keyboard focus")
                panel.setEnabled(False)
                for widget in (title, status, body):
                    widget.setEnabled(False)
                shot("Disabled")
                panel.setEnabled(True)
                for widget in (title, status, body):
                    widget.setEnabled(True)
                body.setReadOnly(True)
                shot("Read only")
                title.clear()
                status.setCurrentIndex(-1)
                shot("Placeholders")
                panel.setLayoutDirection(Qt.RightToLeft)
                title.setLayoutDirection(Qt.RightToLeft)
                title.setText("ملاحظات المسح")
                shot("Right to left")
                panel.setWindowTitle("Marsh survey notes for the east bank recorded after the second overnight inspection")
                shot("Long title")
                old = panel.pos()
                caption = view.mapFromScene(panel.mapToScene(QPointF(52, -10))).toPoint()
                point = caption + QPoint(28, 14)
                QTest.mousePress(view.viewport(), pos=caption)
                QTest.mouseMove(view.viewport(), point)
                QTest.mouseRelease(view.viewport(), pos=point)
                assert panel.pos() == old + QPointF(28, 14)
                shot("Moved window")

                for label, image in shots:
                    filename = f'{label.lower().replace(" ", "_")}_{suffix}.png'
                    save(image, OUTPUT / filename)
                    links.append((f"{label} {suffix}", filename))
                filename = f"sheet_{suffix}.png"
                save(contact_sheet(shots, app.palette(), dpr), OUTPUT / filename)
                links.append((f"Contact sheet {suffix}", filename))
    entries = "\n".join(f'<li><a href="{file}">{escape(label)}</a></li>' for label, file in links)
    (OUTPUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Field notebook gallery</title>'
        f"<h1>Field notebook gallery</h1><ul>{entries}</ul>\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
