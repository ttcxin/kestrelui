"""Capture warmed item views and interaction states at two device scales."""

from pathlib import Path

from examples.dispatch_board import build_window
from kestrelui.core import QPoint, Qt, delete
from kestrelui.gui import (QImage, QPainter, kestrelDarkPalette,
                        kestrelLightPalette)
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QListView

ROOT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p17_perf4"
STATES = ("Rest", "Hover", "Pressed", "Keyboard focus", "Disabled", "RTL", "Model update")


def capture_states(app, view):
    """Use input events and data changes to capture one view's paint states."""
    root = view.model().index(0, 0, view.rootIndex())
    index = view.model().index(1, 0, root) if view.model().hasChildren(root) else view.model().index(1, 0)
    target = view.viewport()

    def capture():
        app.processEvents()
        return view.grab().toImage()

    view.clearSelection()
    view.clearFocus()
    rest = capture()
    point = view.visualRect(index).center()
    QTest.mouseMove(target, point)
    hover = capture()
    QTest.mousePress(target, Qt.LeftButton, pos=point)
    pressed = capture()
    QTest.mouseRelease(target, Qt.LeftButton, pos=point)
    view.clearFocus()
    view.setFocus(Qt.TabFocusReason)
    QTest.keyClick(view, Qt.Key_Down)
    focused = capture()
    view.setEnabled(False)
    disabled = capture()
    view.setEnabled(True)
    view.setLayoutDirection(Qt.RightToLeft)
    rtl = capture()
    view.model().setData(index, "Updated dispatch stop with a long description", Qt.DisplayRole)
    changed = capture()
    return rest, hover, pressed, focused, disabled, rtl, changed


def main():
    """Write labeled contact sheets and individual captures for each view."""
    ROOT.mkdir(parents=True, exist_ok=True)
    links = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                app.setPalette(palette())
                host, routes, stops = build_window()
                host.resize(780, 470)
                listing = QListView()
                listing.setModel(routes.model())
                listing.setRootIndex(routes.model().index(0, 0))
                listing.resize(240, 210)
                listing.show()
                host.show()
                app.processEvents()
                groups = {}
                for name, view in (("Table", stops), ("List", listing), ("Tree", routes)):
                    groups[name] = capture_states(app, view)
                width = max(images[0].width() for images in groups.values()) // dpr + 16
                height = sum(images[0].height() // dpr + 32 for images in groups.values())
                sheet = QImage(width * len(STATES) * dpr, height * dpr, QImage.Format_ARGB32)
                sheet.setDevicePixelRatio(dpr)
                sheet.fill(palette().color(palette().Window))
                with QPainter(sheet) as painter:
                    painter.setPen(palette().color(palette().WindowText))
                    y = 0
                    for name, images in groups.items():
                        for column, (state, image) in enumerate(zip(STATES, images)):
                            label = f"{theme}_{dpr}x_{name.lower()}_{column + 1}"
                            assert image.save(str(ROOT / f"{label}.png"))
                            links.append((label, f"{theme} {dpr}× {name} — {state}"))
                            x = column * width + 8
                            painter.drawText(QPoint(x, y + 20), name + " — " + state)
                            painter.drawImage(x, y + 26, image)
                        y += images[0].height() // dpr + 32
                label = f"sheet_{theme}_{dpr}x"
                assert sheet.save(str(ROOT / f"{label}.png"))
                links.append((label, f"{theme} {dpr}× contact sheet"))
                delete(host)
                delete(listing)
    index = "<!doctype html><meta charset=utf-8><title>Dispatch board</title><h1>Dispatch board</h1><ul>"
    index += "".join(f'<li><a href="{label}.png">{caption}</a></li>' for label, caption in links)
    (ROOT / "index.html").write_text(index + "</ul>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
