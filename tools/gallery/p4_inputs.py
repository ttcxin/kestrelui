"""Render the Kite input controls at both theme and scale settings."""

from html import escape
from pathlib import Path
import os

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KITEUI_ANIMATIONS"] = "0"

from kiteui.core import QPoint, QRect, Qt
from kiteui.gui import QIcon, QImage, QPainter, QPalette, kiteDarkPalette, kiteLightPalette
from kiteui.test import QTest, offscreen
from kiteui.widgets import QAbstractSpinBox, QComboBox, QDoubleSpinBox, QLineEdit, QSpinBox, QStyle, QWidget

DESTINATION = Path("tmp/gallery/p4_inputs")
CONTROLS = (QLineEdit, QAbstractSpinBox, QSpinBox, QDoubleSpinBox, QComboBox)
COMMON = ("rest", "hover", "pressed", "focused", "disabled", "rtl")
SPIN = ("read-only", "invalid", "no-buttons")
STATES = {
    QLineEdit: (*COMMON, "empty", "read-only", "invalid", "frameless", "long-text", "placeholder", "selection",
                "clear", "password", "no-echo", "password-on-edit", "mask", "ime-preedit"),
    QAbstractSpinBox: (*COMMON, *SPIN, "empty"),
    QSpinBox: (*COMMON, *SPIN, "affixes", "special-value", "plus-minus", "wrapping", "integer-base"),
    QDoubleSpinBox: (*COMMON, *SPIN, "affixes", "special-value", "precision", "adaptive"),
    QComboBox: (*COMMON, "empty", "icon", "icon-only", "long-text", "popup", "popup-rtl", "popup-scroll",
                "editable", "editable-hover", "editable-pressed", "editable-focused", "editable-read-only",
                "editable-invalid", "editable-placeholder", "editable-icon", "editable-popup"),
}
COLUMNS = tuple(dict.fromkeys(state for cls in CONTROLS for state in STATES[cls]))


class _GalleryCombo(QComboBox):
    """Supply the keyboard focus state while this branch awaits the kernel flag."""

    _tab_focus = False

    def focusInEvent(self, event):
        self._tab_focus = event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason)
        super().focusInEvent(event)

    def initStyleOption(self, option):
        super().initStyleOption(option)
        if self._tab_focus and self.hasFocus():
            option.state |= QStyle.State_KeyboardFocusChange


def _icon(widget):
    return widget.style().standardIcon(QStyle.SP_MessageBoxInformation, widget=widget)


def _populate(widget, state):
    if isinstance(widget, QLineEdit):
        widget.setText("Kite editor")
        if state in ("empty", "placeholder", "mask", "ime-preedit"):
            widget.clear()
        if state == "placeholder":
            widget.setPlaceholderText("Search for a place")
        elif state == "long-text":
            widget.setText("A long filename that extends past both edges of this small editor.txt")
            widget.setCursorPosition(29)
        elif state == "rtl":
            widget.setText("שלום עולם 123")
        elif state == "clear":
            widget.setClearButtonEnabled(True)
        elif state == "frameless":
            widget.setFrame(False)
        elif state == "mask":
            widget.setInputMask("000.000.000.000;_")
            widget.setText("192168")
        elif state in ("password", "no-echo", "password-on-edit"):
            widget.setText("kite secret")
            widget.setEchoMode({
                "password": widget.Password, "no-echo": widget.NoEcho,
                "password-on-edit": widget.PasswordEchoOnEdit,
            }[state])
    elif isinstance(widget, QAbstractSpinBox):
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            widget.setRange(-99, 140)
            widget.setValue(42.35 if isinstance(widget, QDoubleSpinBox) else 42)
            if state == "affixes":
                widget.setPrefix("$")
                widget.setSuffix(" / item")
            elif state == "special-value":
                widget.setSpecialValueText("Automatic")
                widget.setValue(widget.minimum())
            elif state == "wrapping":
                widget.setWrapping(True)
                widget.setValue(widget.maximum())
            elif state == "integer-base":
                widget.setDisplayIntegerBase(16)
            elif state == "precision":
                widget.setDecimals(5)
            elif state == "adaptive":
                widget.setStepType(widget.AdaptiveDecimalStepType)
                widget.setValue(100)
        elif state != "empty":
            widget.lineEdit().setText("Custom value")
        if state in ("no-buttons", "plus-minus"):
            widget.setButtonSymbols(widget.NoButtons if state == "no-buttons" else widget.PlusMinus)
    elif state != "empty":
        for label in ("Harbor", "Meadow", "Summit"):
            if state in ("icon", "icon-only", "editable-icon"):
                widget.addItem(_icon(widget), label if state != "icon-only" else "")
            else:
                widget.addItem(label)
        widget.setCurrentIndex(1)
        if state in ("rtl", "popup-rtl"):
            widget.setItemText(1, "שלום עולם")
        if state == "long-text":
            widget.setItemText(1, "Meadow along a very long mountain ridge")
        if state == "popup-scroll":
            widget.addItems("Trail " + str(i) for i in range(1, 20))
            widget.insertSeparator(3)
        if state.startswith("editable"):
            widget.setEditable(True)
            if state == "editable-read-only":
                widget.lineEdit().setReadOnly(True)
            elif state == "editable-placeholder":
                widget.clearEditText()
                widget.lineEdit().setPlaceholderText("Enter a destination")
    if state in ("rtl", "popup-rtl"):
        widget.setLayoutDirection(Qt.RightToLeft)
    if state == "disabled":
        widget.setEnabled(False)
    if state == "read-only":
        widget.setReadOnly(True)
    if state in ("invalid", "editable-invalid"):
        widget.setProperty("invalid", True)


def _snapshot(app, cls, state, destination):
    stage = QWidget()
    stage.resize(248, 175)
    stage.move(100, 100)
    sink = QLineEdit(stage)
    sink.setGeometry(12, 120, 180, sink.sizeHint().height())
    widget = (_GalleryCombo if cls is QComboBox else cls)(stage)
    _populate(widget, state)
    widget.setGeometry(12, 50, 180, widget.sizeHint().height())
    stage.show()
    stage.activateWindow()
    sink.setFocus()
    app.processEvents()
    QTest.mouseMove(stage, pos=QPoint(235, 160))
    point = QPoint(widget.width() - 15, widget.height() // 2)
    if isinstance(widget, QAbstractSpinBox):
        option = widget._style_option()
        part = QStyle.SC_SpinBoxUp
        point = widget.style().subControlRect(QStyle.CC_SpinBox, option, part, widget).center()
    if state in ("hover", "editable-hover"):
        QTest.mouseMove(widget, pos=point)
    elif state in ("pressed", "editable-pressed"):
        QTest.mousePress(widget, pos=point)
    elif state in ("focused", "editable-focused"):
        QTest.keyClick(sink, Qt.Key_Tab)
        if not widget.hasFocus() or widget.underMouse():
            raise RuntimeError(f"Tab did not focus {cls.__name__} with the pointer outside it")
    elif state in ("invalid", "editable-invalid", "selection", "ime-preedit", "password-on-edit"):
        QTest.mouseClick(widget, pos=QPoint(65, 16))
        if state == "selection":
            QTest.keyClick(widget, Qt.Key_Home)
            QTest.keyClick(widget, Qt.Key_Right, Qt.ShiftModifier | Qt.ControlModifier)
        elif state == "ime-preedit":
            QTest.inputMethod(widget, preedit="ni", cursor=1)
        elif state == "password-on-edit":
            QTest.keyClicks(widget, "Typing now")
    popup = None
    if state.startswith("popup") or state == "editable-popup":
        QTest.keyClick(sink, Qt.Key_Tab)
        QTest.keyClick(widget, Qt.Key_F4)
        popup = app.activePopupWidget()
        if popup is None:
            raise RuntimeError(f"The popup for {state} did not open")
        if state == "popup-scroll":
            QTest.keyClick(popup, Qt.Key_PageDown)
    pixmap = (popup or widget).grab()
    if not pixmap.save(str(destination), "PNG"):
        raise RuntimeError(f"Failed to save {destination}")
    if state in ("pressed", "editable-pressed"):
        QTest.mouseRelease(widget, pos=point)
    stage.close()
    stage.deleteLater()
    app.processEvents()
    return pixmap


def _render(theme, dpr, colors):
    label_width, cell_width = 144, 192
    row_heights = (48, 48, 48, 48, 300)
    width = label_width + cell_width * len(COLUMNS)
    height = 32 + sum(row_heights)
    key = f"{theme}_{dpr}x"
    paths = []
    with offscreen(dpr) as app:
        app.setPalette(colors)
        sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(dpr)
        sheet.fill(colors.color(QPalette.Window))
        with QPainter(sheet) as painter:
            painter.setPen(colors.color(QPalette.WindowText))
            for column, state in enumerate(COLUMNS):
                x = label_width + cell_width * column
                painter.drawText(QRect(x, 0, cell_width - 12, 30), Qt.AlignCenter, state.replace("-", " "))
            for row, cls in enumerate(CONTROLS):
                top = 32 + sum(row_heights[:row])
                painter.drawText(QRect(12, top, label_width - 12, 32), Qt.AlignVCenter, cls.__name__)
                for state in STATES[cls]:
                    filename = f"{key}_{cls.__name__}_{state}.png"
                    pixmap = _snapshot(app, cls, state, DESTINATION / filename)
                    x = label_width + cell_width * COLUMNS.index(state)
                    painter.drawPixmap(QPoint(x, top), pixmap)
                    paths.append(filename)
        sheet_name = f"sheet_{key}.png"
        if not sheet.save(str(DESTINATION / sheet_name), "PNG"):
            raise RuntimeError(f"Failed to save {sheet_name}")
    return sheet_name, paths


def main():
    """Write state captures, contact sheets and a linked HTML index."""
    DESTINATION.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, colors in (("light", kiteLightPalette()), ("dark", kiteDarkPalette())):
        for dpr in (1, 2):
            sheet, paths = _render(theme, dpr, colors)
            items = "\n".join(
                f'<li><a href="{escape(path)}">{escape(path.removesuffix(".png"))}</a></li>' for path in paths
            )
            sections.append(f'<h2>{theme.title()} at {dpr}×</h2><p><a href="{sheet}">Contact sheet</a></p><ul>{items}</ul>')
    index = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kite input controls</title>'
    index += "<h1>Kite input controls</h1>" + "\n".join(sections) + "</html>\n"
    (DESTINATION / "index.html").write_text(index, encoding="utf-8")
    print(DESTINATION)


if __name__ == "__main__":
    main()
