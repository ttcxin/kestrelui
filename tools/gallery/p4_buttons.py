"""Capture P4 labels and buttons in Kestrel's four theme and scale combinations."""

from html import escape
import os
from pathlib import Path
from time import perf_counter

# Set these before constructing the application or loading a backend.
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui.core import QPoint, QRect, QSize, Qt, delete
from kestrelui.gui import QFont, QIcon, QPainter, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QAbstractButton, QButtonGroup, QCheckBox, QLabel, QPushButton, QRadioButton,
    QStyle, QStyleOptionButton, QStylePainter, QToolButton, QToolTip, QWidget,
)


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p4_buttons"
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
COLUMN_WIDTHS = {state: 376 if state in ("hover", "long", "wrapped") else 176 for state in STATES}
ROW_HEIGHT = 96
NAME_WIDTH = 114


class DisplayButton(QAbstractButton):
    """A concrete example of extending the abstract button's input behavior."""

    def sizeHint(self):
        """Measure the contents using the same style as the paint event."""
        option = QStyleOptionButton()
        self._init_button_option(option)
        return self.style().sizeFromContents(QStyle.CT_PushButton, option, QSize(), self)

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
        label.move(10, 4)
        label.resize(label.sizeHint())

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
        if state == "focused":
            label.setFocusPolicy(Qt.StrongFocus)
            label.setMargin(6)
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
    first.resize(first.sizeHint())
    second.resize(second.sizeHint())
    first.move(6, 4)
    second.move(first.x() + first.width() + 8, 4)
    parent.resize(second.x() + second.width() + 6, 8 + max(first.height(), second.height()))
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
    assert tooltip.size() == tooltip.sizeHint()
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
    else:
        widget, menu = _make_button(kind, parent, state)
    if not group_example:
        if state == "rtl":
            widget.setLayoutDirection(Qt.RightToLeft)
        if state == "disabled":
            widget.setDisabled(True)
        hint = widget.sizeHint()
        width, height = hint.width(), hint.height()
        if state == "long":
            width = 124
        elif state == "scaled":
            width = 132
        width = max(1, width)
        parent.resize(max(parent.width(), width + 12), max(parent.height(), height + 10))
        widget.setGeometry(6, 5, width, height)
        assert widget.height() == widget.sizeHint().height()
    parent.show()
    app.processEvents()
    if state == "focused":
        QTest.mouseMove(parent, QPoint(2, 2))
        anchor.setFocus()
        QTest.keyClick(anchor, Qt.Key_Tab)
        assert widget.hasFocus() and not widget.underMouse()
    if state in ("hover", "pressed", "selection", "popup"):
        QTest.mouseMove(widget, QPoint(min(12, widget.width() - 1), widget.height() // 2))
    if state == "pressed":
        QTest.mousePress(widget, pos=QPoint(12, widget.height() // 2))
    if state == "selection":
        y = widget.height() // 2
        QTest.mousePress(widget, pos=QPoint(3, y))
        QTest.mouseMove(widget, QPoint(72, y))
        QTest.mouseRelease(widget, pos=QPoint(72, y))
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
        if group_example:
            image = parent.grab()
        elif state == "focused":
            image = parent.grab(widget.geometry().adjusted(-3, -3, 3, 3))
        elif isinstance(widget, QToolButton):
            image = parent.grab(widget.geometry())
        else:
            image = widget.grab()
    if state == "pressed":
        QTest.mouseRelease(widget)
    delete(parent)
    return image


def _save(pixmap, filename):
    if not pixmap.save(OUTPUT / filename, "PNG"):
        raise RuntimeError(f"could not write {filename}")


def _sheet(app, theme, dpr, clock):
    margin, header_height = 8, 28
    width = NAME_WIDTH + sum(COLUMN_WIDTHS.values())
    height = header_height + ROW_HEIGHT * len(ROWS)
    palette = app.palette()
    sheet = QPixmap(width * dpr, height * dpr)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    assets = {}
    with QPainter(sheet) as painter:
        painter.setFont(QFont(app.font()))
        painter.setPen(palette.color(QPalette.WindowText))
        x = NAME_WIDTH
        for state, title in STATES.items():
            column_width = COLUMN_WIDTHS[state]
            painter.drawText(QRect(x, 0, column_width, header_height), Qt.AlignCenter, title)
            x += column_width
        for row, (kind, states) in enumerate(ROWS.items()):
            y = header_height + row * ROW_HEIGHT
            painter.fillRect(QRect(0, y, width, 1), palette.color(QPalette.Mid))
            painter.drawText(QRect(margin, y, NAME_WIDTH - margin, ROW_HEIGHT), Qt.AlignVCenter, kind)
            x = NAME_WIDTH
            for state, column_width in COLUMN_WIDTHS.items():
                painter.fillRect(QRect(x, y, 1, ROW_HEIGHT), palette.color(QPalette.Mid))
                if state in states:
                    pixmap = _capture(app, kind, state, clock)
                    filename = f"{theme}_{dpr}x_{kind}_{state}.png"
                    _save(pixmap, filename)
                    assets[kind, state] = filename
                    w, h = round(pixmap.width() / dpr), round(pixmap.height() / dpr)
                    assert w <= column_width - 2 * margin and h <= ROW_HEIGHT - 2 * margin, filename
                    painter.drawPixmap(QPoint(x + (column_width - w) // 2,
                                              y + (ROW_HEIGHT - h) // 2), pixmap)
                x += column_width
    name = f"sheet_{theme}_{dpr}x.png"
    _save(sheet, name)
    return name, assets


def main():
    """Write four contact sheets, the original grabs, and an HTML index."""
    started = perf_counter()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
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
                            f'<div class="sheet"><img src="{sheet}" width="{NAME_WIDTH + sum(COLUMN_WIDTHS.values())}" '
                            f'alt="{label} contact sheet"></div>'
                            f'<table>{"".join(rows)}</table></section>')
    page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Kestrel P4 buttons</title>
<style>body{font:16px system-ui;margin:2rem;color:#1a1d21}section{margin:2rem 0}
.sheet{overflow:auto;border:1px solid #d3d7de}.sheet img{display:block}
th,td{text-align:left;padding:6px 12px 6px 0;vertical-align:top}a{color:#2756c8}</style>
<h1>Kestrel labels, buttons, and tooltips</h1>
"""
    (OUTPUT / "index.html").write_text(page + "\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} in {perf_counter() - started:.2f} s")


if __name__ == "__main__":
    main()
