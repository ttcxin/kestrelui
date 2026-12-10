"""Capture Designer forms at both themes and display densities."""

from html import escape
import os
from pathlib import Path
import sys
from time import perf_counter

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W, uic
from kestrelui.test import QTest, offscreen


_ROOT = Path(__file__).resolve().parents[2]
_OUTPUT = _ROOT / "tmp" / "gallery" / "p10_uic"
_FORMS = sorted((_ROOT / "tests/uic/corpus").glob("*.ui"))
_STATES = ("Rest", "Keyboard", "Disabled")


def _save(pixmap, name):
    if not pixmap.save(str(_OUTPUT / name), "PNG"):
        raise RuntimeError(f"Could not save {name}")
    return name


def _captures(app, root):
    root.resize(430, 250)
    type(root).show(root)
    app.processEvents()
    yield root.grab()
    QTest.keyClick(root, C.Qt.Key_Tab)
    yield root.grab()
    root.setEnabled(False)
    app.processEvents()
    yield root.grab()


def _display_name(path):
    return path.stem.split("_", 1)[-1].replace("_", " ").capitalize()


def _contact_sheet(app, theme, dpr):
    label_width, cell_width, cell_height, heading = 166, 230, 141, 30
    width = label_width + cell_width * len(_STATES)
    height = heading + cell_height * len(_FORMS)
    sheet = G.QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    palette = app.palette()
    sheet.fill(palette.color(G.QPalette.Window))
    rows = []
    with G.QPainter(sheet) as painter:
        painter.setPen(palette.color(G.QPalette.WindowText))
        painter.setFont(app.font())
        for col, state in enumerate(_STATES):
            painter.drawText(C.QRect(label_width + col * cell_width, 0, cell_width, heading),
                             C.Qt.AlignCenter, state)
        for index, source in enumerate(_FORMS):
            root = uic.loadUi(source)
            y = heading + index * cell_height
            name = _display_name(source)
            painter.fillRect(C.QRect(0, y, width, 1), palette.color(G.QPalette.Mid))
            painter.drawText(C.QRect(8, y, label_width - 12, cell_height), C.Qt.AlignVCenter, name)
            links = []
            for col, (state, shot) in enumerate(zip(_STATES, _captures(app, root))):
                filename = _save(shot, f"{theme}_{dpr}x_{source.stem}_{state.lower()}.png")
                links.append(f'<a href="{filename}">{state}</a>')
                thumb = shot.scaled((cell_width - 8) * dpr, (cell_height - 8) * dpr,
                                    C.Qt.KeepAspectRatio, C.Qt.SmoothTransformation)
                thumb.setDevicePixelRatio(dpr)
                x = label_width + col * cell_width
                painter.drawPixmap(C.QPoint(x + (cell_width - thumb.width() // dpr) // 2,
                                            y + (cell_height - thumb.height() // dpr) // 2), thumb)
            rows.append(f"<tr><th>{escape(name)}</th><td>{' · '.join(links)}</td></tr>")
            C.delete(root)
    return _save(sheet, f"sheet_{theme}_{dpr}x.png"), "".join(rows)


def _example_states(app, theme, dpr):
    from app import FieldNotes

    root = FieldNotes()
    root.show()
    app.processEvents()
    prefix = f"{theme}_{dpr}x_example"
    _save(root.grab(), f"{prefix}_rest.png")
    QTest.mouseMove(root.aboutButton)
    _save(root.grab(), f"{prefix}_hover.png")
    QTest.mousePress(root.aboutButton)
    _save(root.grab(), f"{prefix}_pressed.png")
    QTest.mouseRelease(root.aboutButton, pos=C.QPoint(-1, -1))
    QTest.keyClick(root, C.Qt.Key_Tab)
    _save(root.grab(), f"{prefix}_keyboard.png")
    root.subjectEdit.setReadOnly(True)
    root.subjectEdit.setText("Documented observation")
    _save(root.grab(), f"{prefix}_readonly.png")
    root.setLayoutDirection(C.Qt.RightToLeft)
    app.processEvents()
    _save(root.grab(), f"{prefix}_rtl.png")
    QTest.mouseClick(root.aboutButton)
    dialog = next(widget for widget in W.QApplication.topLevelWidgets()
                  if isinstance(widget, W.QDialog) and widget.isVisible())
    _save(dialog.grab(), f"{prefix}_dialog.png")
    C.delete(root)
    return " · ".join(f'<a href="{prefix}_{key}.png">{label}</a>' for key, label in (
        ("rest", "Rest"), ("hover", "Hover"), ("pressed", "Pressed"), ("keyboard", "Keyboard"),
        ("readonly", "Read-only"), ("rtl", "Right to left"), ("dialog", "Compiled dialog")))


def main():
    """Write the themed captures, contact sheets, and gallery index."""
    start = perf_counter()
    _OUTPUT.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(_ROOT / "examples/designer_app"))
    sections = []
    for theme, palette in (("light", G.kestrelLightPalette), ("dark", G.kestrelDarkPalette)):
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                app.setPalette(palette())
                links = _example_states(app, theme, dpr)
                sheet, rows = _contact_sheet(app, theme, dpr)
            label = f"{theme.capitalize()} at {dpr}×"
            sections.append(f'<section><h2>{label}</h2><p>{links} · <a href="{sheet}">Contact sheet</a></p>'
                            f'<table>{rows}</table></section>')
    index = ('<!doctype html><html lang="en"><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">'
             '<title>Designer forms gallery</title>'
             '<style>body{font:16px system-ui;margin:2rem}th{text-align:left;padding-right:1rem}'
             'section{margin-bottom:2rem}</style><h1>Designer forms</h1>')
    (_OUTPUT / "index.html").write_text(index + "\n".join(sections), encoding="utf-8")
    print(f"Wrote {_OUTPUT} in {perf_counter() - start:.2f} s")


if __name__ == "__main__":
    main()
