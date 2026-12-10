"""Capture graphics chrome and LCD segment styles at both display scales."""

from html import escape
from pathlib import Path

from examples.p17_surface3 import build_demo
from kestrelui.QtCore import QPoint, QPointF, QRect, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import QTest, offscreen
from tools.gallery.p17_surface3 import save


OUTPUT = Path(__file__).resolve().parents[2] / "tmp/gallery/p18_finish"


def contact_sheet(rows, palette, dpr):
    """Lay out one row per control and one column per recorded state."""
    images = [image for row in rows for _, image in row]
    width = max(shot.width() // dpr for shot in images) + 16
    heights = [max(shot.height() // dpr for _, shot in row) + 32 for row in rows]
    columns = max(map(len, rows))
    sheet = QImage(columns * width * dpr, sum(heights) * dpr, QImage.Format_RGB32)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    with QPainter(sheet) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        y = 0
        for row, height in zip(rows, heights):
            for col, (label, image) in enumerate(row):
                x = col * width + 8
                painter.drawText(QPoint(x, y + 20), label)
                painter.drawPixmap(QPoint(x, y + 26), image)
            y += height
    return sheet


def capture_window(window, view, panel):
    """Grab the graphic window with enough margin to see its frame."""
    frame = view.mapFromScene(panel.windowFrameGeometry()).boundingRect()
    origin = view.viewport().mapTo(window, frame.topLeft())
    return window.grab(QRect(origin, frame.size()).adjusted(-4, -4, 4, 4))


def main():
    """Capture native theme variants and write an index for review."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            suffix = f"{theme}_{dpr}x"
            with offscreen(dpr=dpr) as app:
                if theme == "dark":
                    app.setPalette(kestrelDarkPalette())
                window, view, panel, *_, lcd = build_demo()
                window.show()
                view.setFocus()
                app.processEvents()
                scene = view.scene()
                scene.setActiveWindow(None)
                frames = [("Inactive window", capture_window(window, view, panel))]
                scene.setActiveWindow(panel)
                frames.append(("Active window", capture_window(window, view, panel)))
                pos = view.mapFromScene(panel.mapToScene(QPointF(panel.rect().right() - 13, -14))).toPoint()
                QTest.mouseMove(view.viewport(), pos)
                QTest.mousePress(view.viewport(), pos=pos)
                frames.append(("Close pressed", capture_window(window, view, panel)))
                away = view.mapFromScene(panel.mapToScene(QPointF(40, -14))).toPoint()
                QTest.mouseMove(view.viewport(), away)
                QTest.mouseRelease(view.viewport(), pos=away)
                assert panel.isVisible() and panel.isActiveWindow()
                panel.setLayoutDirection(Qt.RightToLeft)
                panel.setWindowTitle("ملاحظات المسح")
                frames.append(("RTL title", capture_window(window, view, panel)))

                displays = []
                for label, style in (("Filled LCD", lcd.Filled), ("Outline LCD", lcd.Outline), ("Flat LCD", lcd.Flat)):
                    lcd.setSegmentStyle(style)
                    displays.append((label, lcd.grab()))
                lcd.setEnabled(False)
                displays.append(("Disabled LCD", lcd.grab()))

                for label, image in frames + displays:
                    filename = f'{label.lower().replace(" ", "_")}_{suffix}.png'
                    save(image, OUTPUT / filename)
                    links.append((f"{label} {suffix}", filename))
                filename = f"sheet_{suffix}.png"
                save(contact_sheet((frames, displays), app.palette(), dpr), OUTPUT / filename)
                links.append((f"Contact sheet {suffix}", filename))
    entries = "\n".join(f'<li><a href="{file}">{escape(label)}</a></li>' for label, file in links)
    (OUTPUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Graphics window and LCD gallery</title>'
        f"<h1>Graphics window and LCD gallery</h1><ul>{entries}</ul>\n", encoding="utf-8",
    )


if __name__ == "__main__":
    main()
