"""Capture stylesheet panel, slider and dock states in Paper and Kestrel Midnight."""

import argparse
from pathlib import Path

from examples.stylesheet_polish import build_window
from examples.theme_switcher import apply_theme
from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QPainter, QPalette, QPixmap
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QStyle


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tmp" / "gallery" / "p14_polish"
STATES = ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Read-only", "RTL", "Placeholder", "Popup")
ROWS = {
    "Line edit": ("Rest", "Hover", "Focused", "Disabled", "Read-only", "RTL", "Placeholder"),
    "Spin box": ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Read-only", "RTL"),
    "Date editor": ("Rest", "Hover", "Focused", "Disabled", "Read-only", "RTL", "Popup"),
    "Editable combo": ("Rest", "Hover", "Focused", "Disabled", "RTL", "Placeholder", "Popup"),
    "Slider": ("Rest", "Hover", "Pressed", "Focused", "Disabled", "RTL"),
    "Dock title": ("Rest", "Hover", "Pressed", "Disabled", "RTL"),
}


def snapshot(app, name, state):
    """Drive one control state using a fresh window and real QTest events."""
    window, controls = build_window()
    widget = controls[name]
    if state == "RTL":
        window.setLayoutDirection(Qt.RightToLeft)
    if state == "Read-only":
        widget.setReadOnly(True)
    if state == "Disabled":
        widget.setEnabled(False)
    if state == "Placeholder":
        editor = widget if name == "Line edit" else widget.lineEdit()
        editor.clear()
        editor.setPlaceholderText("Enter a component name")
    window.show()
    app.processEvents()

    local = widget.rect().center()
    if name == "Slider":
        local = widget._handle_rect().center()
    elif name == "Spin box":
        style_option = widget._style_option()
        local = widget.style().subControlRect(QStyle.CC_SpinBox, style_option,
                                              QStyle.SC_SpinBoxUp, widget).center()
    elif name == "Editable combo":
        local = widget.style().subControlRect(QStyle.CC_ComboBox, widget._style_option(),
                                              QStyle.SC_ComboBoxArrow, widget).center()
    elif name == "Date editor":
        local = widget._calendar_button.geometry().center()
    elif name == "Dock title":
        local = widget._close_button.geometry().center()

    if state in ("Hover", "Pressed"):
        QTest.mouseMove(widget, local)
    if state == "Pressed":
        QTest.mousePress(widget, Qt.LeftButton, pos=local)
    if state == "Focused":
        focus_target = widget.focusProxy() or widget
        for _ in range(len(window.findChildren(type(window.centralWidget()))) + 1):
            QTest.keyClick(window, Qt.Key_Tab)
            if focus_target.hasFocus():
                break
        else:
            raise RuntimeError(f"Tab did not focus the {name.lower()}")
    if state == "Popup":
        QTest.mouseClick(widget, Qt.LeftButton, pos=local)
    app.processEvents()

    if state == "Popup":
        popup = app.activePopupWidget()
        assert popup is not None
        shot = popup.grab()
    elif name == "Dock title":
        shot = widget.grab(widget._title_option().rect)
    elif state == "Focused":
        panel = widget.parentWidget()
        shot = panel.grab(widget.geometry().adjusted(-4, -4, 4, 4))
    else:
        shot = widget.grab()

    if state == "Pressed":
        QTest.mouseRelease(widget, Qt.LeftButton, pos=local)
    delete(window)
    return shot


def save_gallery(app, theme, dpr, output):
    """Write individual grabs and a labeled grid for this theme and density."""
    cell_width, row_height, label_width = 160, 128, 130
    sheet = QPixmap((label_width + cell_width * len(STATES)) * dpr, (28 + row_height * len(ROWS)) * dpr)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(app.palette().color(QPalette.Window))
    files = []
    with QPainter(sheet) as painter:
        painter.setPen(app.palette().color(QPalette.WindowText))
        for column, state in enumerate(STATES):
            painter.drawText(QPoint(label_width + column * cell_width + 4, 19), state)
        for row, (name, states) in enumerate(ROWS.items()):
            y = 28 + row_height * row
            painter.drawText(QPoint(10, y + 24), name)
            for state in states:
                shot = snapshot(app, name, state)
                path = f"{theme}_{dpr}x_{name.lower().replace(' ', '_')}_{state.lower()}.png"
                assert shot.save(str(output / path))
                files.append((path, f"{name} · {state}"))
                size = (shot.size() / dpr).scaled(cell_width - 8, row_height - 12, Qt.KeepAspectRatio)
                target = QRect(QPoint(label_width + STATES.index(state) * cell_width + 4, y + 6), size)
                painter.drawPixmap(target, shot)
    name = f"sheet_{theme}_{dpr}x.png"
    assert sheet.save(str(output / name))
    links = "".join(f'<li><a href="{path}">{label}</a></li>' for path, label in files)
    return f'<h2><a href="{name}">{theme.title()} · DPR {dpr}</a></h2><ul>{links}</ul>'


def main():
    """Generate light and dark contact sheets, individual PNGs and an index."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", "Paper"), ("dark", "Kestrel Midnight")):
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                apply_theme(app, palette)
                sections.append(save_gallery(app, theme, dpr, output))
    (output / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Stylesheet polish</title>'
        '<h1>Stylesheet polish</h1>' + "".join(sections), encoding="utf-8",
    )


if __name__ == "__main__":
    main()
