"""Capture the inspector's two backgrounds in both themes at DPR 1 and 2."""

import argparse
import os
from pathlib import Path
from time import perf_counter

from examples.qss_backgrounds import build_window
from kestrelui.core import QPoint, QRect, Qt
from kestrelui.gui import QPainter, QPixmap
from kestrelui.test import QTest, offscreen


def capture(output):
    """Save individual captures, labelled contact sheets and their index."""
    start = perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    links = []
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                window, emphasize = build_window(app, theme == "dark")
                window.show()
                app.processEvents()
                normal = window.grab()
                QTest.mouseClick(emphasize, Qt.LeftButton, pos=QPoint(8, emphasize.height() // 2))
                app.processEvents()
                assert emphasize.isChecked()
                emphasized = window.grab()
                assert normal.toImage() != emphasized.toImage()
                width, height = window.width(), window.height()
                header = 28
                sheet = QPixmap((2 * width + 8) * dpr, (height + header) * dpr)
                sheet.setDevicePixelRatio(dpr)
                sheet.fill(app.palette().mid().color())
                images = (("Normal", normal), ("Emphasized", emphasized))
                with QPainter(sheet) as painter:
                    painter.setPen(app.palette().windowText().color())
                    for index, (label, image) in enumerate(images):
                        x = index * (width + 8)
                        name = f"{theme}_{dpr}x_{label.lower()}.png"
                        assert image.save(str(output / name))
                        links.append(f'<li><a href="{name}">{theme} {dpr}× {label}</a></li>')
                        painter.drawText(QRect(x, 0, width, header), Qt.AlignCenter, label)
                        painter.drawPixmap(QPoint(x, header), image)
                name = f"sheet_{theme}_{dpr}x.png"
                assert sheet.save(str(output / name))
                links.append(f'<li><a href="{name}">{theme} {dpr}× contact sheet</a></li>')
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Inspector backgrounds</title>'
        '<h1>Inspector backgrounds</h1><ul>' + "\n".join(links) + "</ul>\n", encoding="utf-8",
    )
    print(f"Wrote {output} in {perf_counter() - start:.2f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gallery", type=Path, default=Path("tmp/gallery/p19_qssbg"))
    args = parser.parse_args()
    os.environ["KESTRELUI_ANIMATIONS"] = "0"
    capture(args.gallery)
