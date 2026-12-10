"""Render the release examples' README images at device pixel ratio 2."""

from pathlib import Path
import sys

from kestrelui.QtGui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, grabWindow, offscreen


ROOT = Path(__file__).resolve().parents[2]


def main():
    """Render the table and preferences examples in both Kestrel palettes."""
    sys.path.insert(0, str(ROOT / "examples" / "pyqt5_style"))
    from settings_dialog import Preferences
    from table_editor import TableEditor

    output = ROOT / "docs" / "screenshots"
    output.mkdir(parents=True, exist_ok=True)
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for name, constructor in (("table_editor", TableEditor), ("settings_dialog", Preferences)):
            with offscreen(dpr=2) as app:
                app.setPalette(palette())
                window = constructor()
                window.show()
                app.processEvents()
                if isinstance(window, TableEditor):
                    index = window.proxy.index(2, 0)
                    QTest.mouseClick(window.table.viewport(), pos=window.table.visualRect(index).center())
                image = grabWindow(window)
                path = output / f"{name}_{theme}_2x.png"
                if (image.width() != 2 * window.width() or image.height() != 2 * window.height()
                        or not image.save(str(path))):
                    raise RuntimeError(f"Could not save DPR 2 screenshot: {path}")


if __name__ == "__main__":
    main()
