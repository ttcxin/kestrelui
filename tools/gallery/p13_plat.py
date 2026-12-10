"""Render the platform-path demo in both themes and at two pixel scales."""

from pathlib import Path

from examples.platform_readiness import build_window
from kestrelui.QtCore import QSettings, Qt
from kestrelui.QtGui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QLineEdit
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp/gallery/p13_plat"


def main():
    """Write four platform-path example captures and an index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for scale in (1, 2):
            with offscreen(scale) as app:
                app.setPalette(palette())
                settings = QSettings(OUTPUT / "preview.ini", QSettings.IniFormat)
                window = build_window(settings)
                window.show()
                app.processEvents()
                location = window.findChildren(QLineEdit)[0]
                QTest.mouseClick(location)
                QTest.keyClick(location, Qt.Key_A, Qt.ControlModifier)
                QTest.keyClicks(location, "/Applications/Kestrel.app/Contents/Resources")
                QTest.keyClick(location, Qt.Key_Return)
                app.processEvents()
                name = f"sheet_{theme}_{scale}x.png"
                if not window.grab().save(str(OUTPUT / name)):
                    raise RuntimeError(f"Could not save {name}")
                links.append(f'<li><a href="{name}">{theme.title()} at DPR {scale}</a></li>')
                window.close()
    (OUTPUT / "preview.ini").unlink(missing_ok=True)
    (OUTPUT / "index.html").write_text("\n".join([
        "<!doctype html>", '<meta charset="utf-8">', "<title>Platform paths</title>",
        "<h1>Platform paths</h1>", "<ul>", *links, "</ul>",
    ]), encoding="utf-8")


if __name__ == "__main__":
    main()
