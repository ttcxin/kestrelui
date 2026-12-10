"""Capture OpenGL viewpoint states and index the external application captures."""

from argparse import ArgumentParser
from pathlib import Path

from examples.gl_layers import build
from kestrelui.QtCore import QPoint, QRect, Qt
from kestrelui.QtGui import QImage, QPainter, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen


def main():
    """Save themed contact sheets and link each captured application."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("tmp/gallery/p19_eco3"))
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    links = ["<!doctype html><meta charset=utf-8><title>OpenGL ecosystem</title><h1>OpenGL ecosystem</h1>"]
    for name, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            tag = f"{name}_{dpr}x"
            with offscreen(dpr) as app:
                app.setPalette(palette)
                window, views, menu = build()
                window.show()
                QTest.qWait(25)
                assert window.centralWidget().isValid()
                initial = window.grab().toImage()
                QTest.mouseClick(views.viewport(), Qt.LeftButton, pos=views.visualRect(views.model().index(2)).center())
                bar = window.menuBar()
                QTest.mouseClick(bar, Qt.LeftButton, pos=bar.actionGeometry(menu.menuAction()).center())
                assert menu.isVisible()
                QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(menu.actions()[0]).center())
                assert "bytes" in window.statusBar().currentMessage()
                changed = window.grab().toImage()
                assert bytes(initial.constBits()) != bytes(changed.constBits())
            sheet = QImage(1264 * dpr, 458 * dpr, QImage.Format_RGB32)
            sheet.setDevicePixelRatio(dpr)
            sheet.fill(palette.window().color())
            with QPainter(sheet) as painter:
                painter.setPen(palette.windowText().color())
                for index, (label, frame) in enumerate((("Front", initial), ("Back", changed))):
                    x = 8 + index * 628
                    painter.drawText(QRect(x, 2, 620, 28), 0, label)
                    painter.drawImage(QPoint(x, 34), frame)
                    filename = f"viewpoints_{label.lower()}_{tag}.png"
                    assert frame.save(str(output / filename))
                    links.append(f'<p><a href="{filename}">{label} · {tag}</a></p>')
            filename = f"sheet_{tag}.png"
            assert sheet.save(str(output / filename))
            links.append(f'<p><a href="{filename}">Contact sheet · {tag}</a></p>')
    links.append("<h2>Third-party workflows</h2>")
    for folder in sorted(output.iterdir()):
        if folder.is_dir():
            for image in sorted(folder.glob("*.png")):
                relative = image.relative_to(output)
                links.append(f'<p><a href="{relative}">{relative}</a></p>')
    (output / "index.html").write_text("\n".join(links) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
