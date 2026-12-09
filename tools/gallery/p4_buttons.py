"""Capture P4 labels and buttons in Kite's four theme and scale combinations."""

from html import escape
import os
from pathlib import Path
from time import perf_counter

# Set these before constructing the application or loading a backend.
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KITEUI_ANIMATIONS"] = "0"

from kiteui.core import QPoint, QRect, Qt, delete
from kiteui.gui import QFont, QIcon, QPainter, QPalette, QPixmap, kiteDarkPalette, kiteLightPalette
from kiteui.test import QTest, offscreen
from kiteui.widgets import (
    QAbstractButton, QButtonGroup, QCheckBox, QLabel, QPushButton, QRadioButton,
    QStyle, QStyleOptionButton, QStylePainter, QToolButton, QToolTip, QWidget,
)


OUTPUT = Path("tmp/gallery/p4_buttons")
STATES = {
    "rest": "Rest",
    "hover": "Hover",
    "pressed": "Pressed",
    "focused": "Focused",
    "disabled": "Disabled",
    "unchecked": "Unchecked",
    "checked": "Checked",
    "partial": "Partial",
    "default": "Default",
    "flat": "Flat",
    "icon-text": "Icon + text",
    "icon-only": "Icon only",
    "text-only": "Text only",
    "text-under": "Text under icon",
    "empty": "Empty",
    "rtl": "RTL",
    "long": "Long text",
    "menu": "Menu indicator",
    "popup": "Open popup",
    "arrow": "Arrow",
    "auto-raise": "Auto raise",
    "rich": "Rich text",
    "wrapped": "Wrapped",
    "selection": "Selection",
    "pixmap": "Pixmap",
    "scaled": "Scaled pixmap",
    "frame": "Frame",
}
BUTTON_STATES = (
    "rest", "hover", "pressed", "focused", "disabled", "unchecked", "checked",
    "icon-text", "icon-only", "empty", "rtl", "long",
)
ROWS = {
    "QLabel": ("rest", "hover", "pressed", "focused", "disabled", "empty", "rtl",
               "long", "rich", "wrapped", "selection", "pixmap", "scaled", "frame"),
    "QAbstractButton": BUTTON_STATES,
    "QPushButton": BUTTON_STATES + ("default", "flat", "menu", "popup"),
    "QToolButton": BUTTON_STATES + ("text-only", "text-under", "menu", "popup", "arrow", "auto-raise"),
    "QCheckBox": BUTTON_STATES + ("partial",),
    "QRadioButton": BUTTON_STATES,
    "QButtonGroup": ("rest", "hover", "pressed", "focused", "disabled", "unchecked", "checked", "rtl"),
    "QToolTip": ("rest", "hover", "rtl", "long", "rich", "wrapped"),
}
LONG = "Keep a copy of the original document after you export the new settings"
WIDTH, HEIGHT = 176, 86


class DisplayButton(QAbstractButton):
    """A concrete example of extending the abstract button's input behavior."""

    def paintEvent(self, event):
        """Use existing push-button chrome for the abstract-button example."""
        option = QStyleOptionButton()
        self._init_button_option(option)
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_PushButton, option)


class DemoMenu(QWidget):
    """A small popup used to exercise the future menu hook."""

    def __init__(self, parent):
        super().__init__(parent, Qt.Popup)
        self.resize(128, 40)
        self.setAutoFillBackground(True)
        label = QLabel("Save as…", self)
        label.setGeometry(10, 4, 108, 30)

    def popup(self, pos):
        """Show at the point supplied by the button."""
        self.move(pos)
        self.show()


def _icon(widget):
    dpr = widget.devicePixelRatio()
    image = QPixmap(20 * dpr, 20 * dpr)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        widget.style().drawGlyph("check", painter, QRect(0, 0, 20, 20), widget.palette())
    return QIcon(image)


def _pixmap(widget):
    dpr = widget.devicePixelRatio()
    image = QPixmap(48 * dpr, 22 * dpr)
    image.setDevicePixelRatio(dpr)
    image.fill(widget.palette().color(QPalette.Highlight))
    with QPainter(image) as painter:
        widget.style().drawGlyph("info", painter, QRect(0, 0, 48, 22), widget.palette())
    return image


def _make_label(parent, state):
    label = QLabel("Project name", parent)
    if state in ("hover", "pressed", "rich"):
        label.setText('<a href="project">Project settings</a> &nbsp; <b>Draft</b>')
    elif state in ("focused", "selection"):
        label.setText("Selectable label text")
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    elif state == "rtl":
        label.setText("إعدادات المشروع")
    elif state == "long":
        label.setText(LONG)
    elif state == "wrapped":
        label.setText(LONG)
        label.setWordWrap(True)
    elif state == "empty":
        label.clear()
    elif state in ("pixmap", "scaled"):
        label.setPixmap(_pixmap(label))
        label.setScaledContents(state == "scaled")
    elif state == "frame":
        label.setFrameShape(QLabel.StyledPanel)
        label.setMargin(8)
    if state == "rest":
        label.setText("Project name")
    return label


def _make_button(kind, parent, state):
    if kind == "QPushButton":
        button = QPushButton("&Save", parent)
    elif kind == "QToolButton":
        button = QToolButton(parent)
        button.setText("&Save")
        button.setIcon(_icon(button))
    elif kind == "QCheckBox":
        button = QCheckBox("&Remember", parent)
    elif kind == "QRadioButton":
        button = QRadioButton("&Standard", parent)
    else:
        button = DisplayButton(parent)
        button.setText("&Run")
    if state in ("unchecked", "checked", "partial"):
        button.setCheckable(True)
        button.setChecked(state == "checked")
        if state == "partial":
            button.setCheckState(Qt.PartiallyChecked)
    if state == "default":
        button.setDefault(True)
    if state == "flat":
        button.setFlat(True)
    if state in ("icon-text", "icon-only", "rtl"):
        button.setIcon(_icon(button))
    if state in ("icon-only", "empty"):
        button.setText("")
    if state == "empty":
        button.setIcon(QIcon())
    if state == "rtl":
        button.setText("إعدادات")
    if state == "long":
        button.setText(LONG)
    if isinstance(button, QToolButton):
        if state in ("icon-text", "rtl", "long"):
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        elif state == "text-under":
            button.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        elif state == "text-only":
            button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        elif state == "arrow":
            button.setArrowType(Qt.DownArrow)
        elif state == "auto-raise":
            button.setAutoRaise(True)
    menu = None
    if state in ("popup", "menu"):
        menu = DemoMenu(parent)
        button.setMenu(menu)
        if isinstance(button, QToolButton):
            button.setPopupMode(QToolButton.InstantPopup if state == "popup" else QToolButton.MenuButtonPopup)
    return button, menu


def _setup_group(parent, state):
    group = QButtonGroup(parent)
    first, second = QRadioButton("Basic", parent), QRadioButton("Pro", parent)
    first.setGeometry(2, 4, 70, 32)
    second.setGeometry(76, 4, 62, 32)
    group.addButton(first, 1)
    group.addButton(second, 2)
    if state in ("rest", "checked"):
        second.setChecked(True)
    if state == "disabled":
        parent.setDisabled(True)
    if state == "rtl":
        first.setText("أساسي")
        second.setText("متقدم")
        parent.setLayoutDirection(Qt.RightToLeft)
    return first


def _show_tooltip(app, parent, state, clock):
    text = {
        "rest": "Keyboard shortcut",
        "hover": "The pointer is resting on this control",
        "rtl": "إعدادات المشروع",
        "long": LONG,
        "rich": "<b>Save</b> the changes",
        "wrapped": LONG + ". " + LONG + ".",
    }[state]
    if state == "hover":
        parent.setToolTip(text)
        QTest.mouseMove(parent)
        clock[0] += .701
        app.processEvents()
    else:
        QToolTip.showText(parent.mapToGlobal(QPoint(8, 8)), text, parent)
    tooltip = next(w for w in app.topLevelWidgets() if w.windowType() == Qt.ToolTip and w.isVisible())
    image = tooltip.grab()
    QToolTip.hideText()
    return image


def _capture(app, kind, state, clock):
    parent = QWidget()
    parent.setGeometry(120, 110, 148, 74)
    anchor = QWidget(parent)
    anchor.setFocusPolicy(Qt.StrongFocus)
    anchor.setGeometry(0, 0, 1, 1)
    group_example = kind == "QButtonGroup"
    menu = None
    if kind == "QToolTip":
        parent.show()
        app.processEvents()
        image = _show_tooltip(app, parent, state, clock)
        delete(parent)
        return image

    if kind == "QLabel":
        widget = _make_label(parent, state)
    elif group_example:
        widget = _setup_group(parent, state)
        parent.resize(140, 40)
    else:
        widget, menu = _make_button(kind, parent, state)
    if not group_example:
        if state == "rtl":
            widget.setLayoutDirection(Qt.RightToLeft)
        if state == "disabled":
            widget.setDisabled(True)
        hint = widget.sizeHint()
        width, height = hint.width(), hint.height()
        if kind == "QLabel":
            width = 132
            height = widget.heightForWidth(width) if state == "wrapped" else 32
            if state == "focused":
                widget.setMargin(6)
        elif state == "long":
            width = 124
        widget.setGeometry(6, 5, min(136, max(1, width)), max(1, height))
    parent.show()
    app.processEvents()
    if state == "focused":
        if kind == "QLabel":
            QTest.mouseClick(widget, pos=QPoint(12, 16))
        else:
            QTest.keyClick(anchor, Qt.Key_Tab)
        assert widget.hasFocus()
    if state in ("hover", "pressed", "selection", "popup"):
        QTest.mouseMove(widget, QPoint(min(12, widget.width() - 1), widget.height() // 2))
    if state == "pressed":
        QTest.mousePress(widget, pos=QPoint(12, widget.height() // 2))
    if state == "selection":
        QTest.mousePress(widget, pos=QPoint(3, 16))
        QTest.mouseMove(widget, QPoint(72, 16))
        QTest.mouseRelease(widget, pos=QPoint(72, 16))
    if state == "popup":
        QTest.mouseClick(widget)
        assert menu is not None and menu.isVisible()
        main, popup = widget.grab(), menu.grab()
        dpr = main.devicePixelRatio()
        image = QPixmap(max(main.width(), popup.width()), main.height() + popup.height())
        image.setDevicePixelRatio(dpr)
        image.fill(widget.palette().color(QPalette.Window))
        with QPainter(image) as painter:
            painter.drawPixmap(0, 0, main)
            painter.drawPixmap(0, round(main.height() / dpr), popup)
        menu.close()
    else:
        image = (parent if group_example else widget).grab()
    if state == "pressed":
        QTest.mouseRelease(widget)
    delete(parent)
    return image


def _save(pixmap, filename):
    if not pixmap.save(OUTPUT / filename, "PNG"):
        raise RuntimeError(f"could not write {filename}")


def _sheet(app, theme, dpr, clock):
    margin, name_width, header_height = 8, 114, 28
    width = name_width + WIDTH * len(STATES)
    height = header_height + HEIGHT * len(ROWS)
    palette = app.palette()
    sheet = QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    assets = {}
    with QPainter(sheet) as painter:
        painter.setFont(QFont(app.font()))
        painter.setPen(palette.color(QPalette.WindowText))
        for column, title in enumerate(STATES.values()):
            painter.drawText(QRect(name_width + column * WIDTH, 0, WIDTH, header_height),
                             Qt.AlignCenter, title)
        for row, (kind, states) in enumerate(ROWS.items()):
            y = header_height + row * HEIGHT
            painter.fillRect(QRect(0, y, width, 1), palette.color(QPalette.Mid))
            painter.drawText(QRect(margin, y, name_width - margin, HEIGHT), Qt.AlignVCenter, kind)
            for column, state in enumerate(STATES):
                x = name_width + column * WIDTH
                painter.fillRect(QRect(x, y, 1, HEIGHT), palette.color(QPalette.Mid))
                if state not in states:
                    continue
                original = _capture(app, kind, state, clock)
                filename = f"{theme}_{dpr}x_{kind}_{state}.png"
                _save(original, filename)
                assets[kind, state] = filename
                pixmap = original
                if original.width() > (WIDTH - 2 * margin) * dpr or original.height() > (HEIGHT - 2 * margin) * dpr:
                    pixmap = original.scaled((WIDTH - 2 * margin) * dpr, (HEIGHT - 2 * margin) * dpr,
                                             Qt.KeepAspectRatio, Qt.SmoothTransformation)
                painter.drawPixmap(QPoint(x + (WIDTH - round(pixmap.width() / dpr)) // 2,
                                          y + (HEIGHT - round(pixmap.height() / dpr)) // 2), pixmap)
    name = f"sheet_{theme}_{dpr}x.png"
    _save(sheet, name)
    return name, assets


def main():
    """Write four contact sheets, the original grabs, and an HTML index."""
    started = perf_counter()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kiteLightPalette), ("dark", kiteDarkPalette)):
        for dpr in (1, 2):
            clock = [0.]
            with offscreen(dpr, clock=lambda: clock[0]) as app:
                app.setPalette(palette())
                # The inner capture code also advances the injected application clock.
                sheet, assets = _sheet(app, theme, dpr, clock)
            rows = []
            for kind, states in ROWS.items():
                links = " · ".join(f'<a href="{assets[kind, state]}">{escape(STATES[state])}</a>'
                                   for state in states)
                rows.append(f"<tr><th>{kind}</th><td>{links}</td></tr>")
            label = f"{theme.capitalize()} at {dpr}×"
            sections.append(f'<section><h2>{label}</h2><p><a href="{sheet}">Open contact sheet</a></p>'
                            f'<div class="sheet"><img src="{sheet}" alt="{label} contact sheet"></div>'
                            f'<table>{"".join(rows)}</table></section>')
    page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Kite P4 buttons</title>
<style>body{font:16px system-ui;margin:2rem;color:#1a1d21}section{margin:2rem 0}
.sheet{overflow:auto;border:1px solid #d3d7de}.sheet img{display:block;max-height:716px}
th,td{text-align:left;padding:6px 12px 6px 0;vertical-align:top}a{color:#2756c8}</style>
<h1>Kite labels, buttons, and tooltips</h1>
"""
    (OUTPUT / "index.html").write_text(page + "\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} in {perf_counter() - started:.2f} s")


if __name__ == "__main__":
    main()
