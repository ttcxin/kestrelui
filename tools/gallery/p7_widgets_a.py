"""Render the everyday widget gallery on the offscreen platform."""

from html import escape
import os
from pathlib import Path
import sys

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.widgets_tour import build_wizard, splash_pixmap
from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QIcon, QImage, QKeySequence, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QApplication, QCheckBox, QCommandLinkButton, QErrorMessage, QFocusFrame, QFontComboBox,
    QKeySequenceEdit, QLabel, QLCDNumber, QLineEdit, QProgressDialog, QPushButton, QRubberBand,
    QSplashScreen, QSystemTrayIcon, QToolBox, QVBoxLayout, QWhatsThis, QWidget, QWizard,
)
from kestrelui.widgets.style import QStyle

DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p7_widgets_a"
INTERACTIVE = ("rest", "hover", "pressed", "focused", "disabled", "rtl")
STATES = {
    "QToolBox": (*INTERACTIVE, "open", "icon", "long text"),
    "QProgressDialog": (*INTERACTIVE, "no cancel", "busy"),
    "QSplashScreen": ("rest", "hover", "message", "rtl"),
    "QLCDNumber": ("rest", "disabled", "outline", "flat", "small point", "colon"),
    "QCommandLinkButton": (*INTERACTIVE, "default", "icon", "long text", "no description"),
    "QKeySequenceEdit": (*INTERACTIVE, "placeholder", "recorded", "four chords"),
    "QFontComboBox": (*INTERACTIVE, "popup", "filtered"),
    "QErrorMessage": (*INTERACTIVE, "unchecked", "rich text"),
    "QWizard": (*INTERACTIVE, "review", "required"),
    "QWizardPage": (*INTERACTIVE, "required"),
    "QRubberBand": ("rest", "line", "drag"),
    "QDesktopWidget": ("geometry",),
    "QSystemTrayIcon": ("unavailable",),
    "QWhatsThis": ("rest", "focused", "pressed", "rich text", "rtl"),
    "QFocusFrame": (*INTERACTIVE,),
}


def _stage(app, width=340, height=120):
    stage = QWidget()
    stage.resize(width, height)
    anchor = QWidget(stage)
    anchor.setFocusPolicy(Qt.TabFocus)
    anchor.setGeometry(0, 0, 1, 1)
    stage.show()
    app.processEvents()
    anchor.setFocus()
    return stage, anchor


def _show(app, window, state):
    if state == "rtl":
        window.setLayoutDirection(Qt.RightToLeft)
    window.show()
    app.processEvents()


def _input(app, target, state, *, anchor=None, point=None):
    if state == "hover":
        QTest.mouseMove(target, pos=point)
    elif state == "pressed":
        QTest.mousePress(target, pos=point)
    elif state == "focused":
        if anchor is not None:
            QTest.keyClick(anchor, Qt.Key_Tab)
        else:
            QTest.keyClick(target, Qt.Key_Tab)
    elif state == "disabled":
        target.setDisabled(True)
    app.processEvents()


def _compose(window, popup):
    bounds = window.geometry().united(popup.geometry())
    dpr = window.devicePixelRatio()
    image = QImage(round(bounds.width() * dpr), round(bounds.height() * dpr), QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(window.palette().color(QPalette.Window))
    with QPainter(image) as painter:
        for widget in (window, popup):
            painter.drawPixmap(widget.geometry().topLeft() - bounds.topLeft(), widget.grab())
    return image


def _controls(app, control, state):
    stage, anchor = _stage(app, height=226 if control == "QToolBox" else 100)
    target = None
    point = None
    x, y = 12, 16
    if control == "QToolBox":
        widget = QToolBox(stage)
        widget.setGeometry(x, y, 316, 194)
        widget.addItem(QLabel("Choose a report to preview."), "Reports")
        name = "A long section title about report export preferences and options" if state == "long text" else "Settings"
        if state == "icon":
            icon = QIcon(app.style().standardPixmap(QStyle.SP_MessageBoxInformation))
            widget.addItem(QLabel("Report export preferences"), icon, name)
        else:
            widget.addItem(QLabel("Report export preferences"), name)
        widget.show()
        if state == "open":
            widget.setCurrentIndex(1)
        target = widget.findChildren(QPushButton)[0]
    elif control == "QCommandLinkButton":
        description = "Edit the name and typeface for the report."
        if state == "long text":
            description *= 3
        widget = QCommandLinkButton("Export report", "" if state == "no description" else description, stage)
        widget.setGeometry(x, y, 316, 54)
        if state == "icon":
            widget.setIcon(QIcon(app.style().standardPixmap(QStyle.SP_MessageBoxInformation)))
        widget.setDefault(state == "default")
    elif control == "QLCDNumber":
        widget = QLCDNumber(5, stage)
        widget.setGeometry(x, y, 316, 68)
        widget.setSmallDecimalPoint(state == "small point")
        if state in ("outline", "flat"):
            widget.setSegmentStyle(widget.Outline if state == "outline" else widget.Flat)
        widget.display("12:58" if state == "colon" else 12.5)
    elif control == "QKeySequenceEdit":
        widget = QKeySequenceEdit(stage)
        widget.setGeometry(x, y, 316, 32)
        if state in ("recorded", "four chords"):
            widget.setKeySequence(QKeySequence("Ctrl+Shift+K" if state == "recorded" else
                                               "Ctrl+K, Ctrl+F, Ctrl+R, Ctrl+S"))
    else:
        widget = QFontComboBox(stage)
        widget.setGeometry(x, y, 316, 32)
        point = QPoint(widget.width() - 16, 16) if state == "hover" else None
        if state == "filtered":
            widget.setFontFilters(widget.MonospacedFonts)
    _show(app, widget, state)
    target = target or widget
    if control == "QFontComboBox" and state == "pressed":
        # The combo opens on press. Capture the popup with a row held down.
        QTest.mouseClick(widget, pos=QPoint(widget.width() - 16, 16))
        target = app.activePopupWidget()
        point = QPoint(40, 38)
    else:
        if widget.focusPolicy() or target.focusPolicy():
            QWidget.setTabOrder(anchor, target)
    _input(app, target, state, anchor=anchor, point=point)
    if state in ("popup", "filtered"):
        QTest.mouseClick(widget, pos=QPoint(widget.width() - 16, 16))
    popup = app.activePopupWidget()
    result = _compose(stage, popup) if popup is not None else stage.grab()
    if state == "pressed":
        QTest.mouseRelease(target, pos=QPoint(-6, -6))
    if popup is not None and popup.isVisible():
        popup.hide()
    delete(stage)
    return result


def _dialogs(app, control, state):
    if control == "QProgressDialog":
        dialog = QProgressDialog("Preparing report files…", "Cancel", 0, 100)
        dialog.resize(346, 126)
        dialog.setMinimumDuration(0)
        if state == "no cancel":
            dialog.setCancelButton(None)
        if state == "busy":
            dialog.setRange(0, 0)
        dialog.setValue(0 if state == "busy" else 38)
        target = dialog.findChild(QPushButton)
    elif control == "QErrorMessage":
        dialog = QErrorMessage()
        dialog.resize(346, 165)
        text = "<b>Export unavailable</b><p>The destination folder is read-only.</p>" if state == "rich text" else (
            "The destination folder is read-only.")
        dialog.showMessage(text, "export")
        target = dialog.findChild(QPushButton)
    else:
        dialog = build_wizard()
        dialog.resize(460, 286)
        dialog.show()
        app.processEvents()
        entry = dialog.currentPage().findChild(QLineEdit)
        target = entry if control == "QWizardPage" else dialog.button(QWizard.NextButton)
        if state != "required":
            QTest.keyClicks(entry, "Quarterly report")
        if state == "review":
            QTest.mouseClick(dialog.button(QWizard.NextButton))
            QTest.mouseClick(dialog.button(QWizard.NextButton))
    _show(app, dialog, state)
    if control == "QErrorMessage" and state == "unchecked":
        QTest.mouseClick(dialog.findChild(QCheckBox))
    if target is not None:
        if state == "focused" and target.hasFocus():
            QTest.keyClick(dialog, Qt.Key_Backtab, Qt.ShiftModifier)
        _input(app, target, state)
    image = dialog.currentPage().grab() if control == "QWizardPage" else dialog.grab()
    if state == "pressed" and target is not None:
        QTest.mouseRelease(target, pos=QPoint(-6, -6))
    delete(dialog)
    return image


class _BandStage(QWidget):
    def __init__(self, shape):
        super().__init__()
        self.resize(340, 110)
        self.band = QRubberBand(shape, self)
        self.origin = QPoint()

    def mousePressEvent(self, event):
        self.origin = event.pos()
        event.accept()

    def mouseMoveEvent(self, event):
        rect = QRect(self.origin, event.pos()).normalized()
        self.band.setGeometry(rect)
        self.band.show()
        event.accept()


def _utilities(app, control, state):
    if control == "QSplashScreen":
        pixmap = splash_pixmap(app.palette(), app.primaryScreen().devicePixelRatio())
        splash = QSplashScreen(pixmap)
        _show(app, splash, state)
        if state in ("message", "rtl"):
            splash.showMessage("Loading preview…" if state == "message" else "جارٍ تحميل المعاينة…",
                               Qt.AlignBottom | Qt.AlignRight, app.palette().color(QPalette.PlaceholderText))
        if state == "hover":
            QTest.mouseMove(splash)
        image = splash.grab()
        delete(splash)
        return image
    if control == "QRubberBand":
        window = _BandStage(QRubberBand.Line if state == "line" else QRubberBand.Rectangle)
        _show(app, window, state)
        if state == "drag":
            QTest.mousePress(window, pos=QPoint(56, 20))
            QTest.mouseMove(window, pos=QPoint(235, 84))
        else:
            window.band.setGeometry(56, 25, 180, 62)
            window.band.show()
        image = window.grab()
        if state == "drag":
            QTest.mouseRelease(window, pos=QPoint(235, 84))
        delete(window)
        return image

    stage, anchor = _stage(app, height=154 if control == "QWhatsThis" else 96)
    if control in ("QDesktopWidget", "QSystemTrayIcon"):
        if control == "QDesktopWidget":
            desktop = QApplication.desktop()
            geometry = desktop.availableGeometry()
            text = f"Screen {desktop.primaryScreen() + 1} · {geometry.width()} × {geometry.height()} work area"
        else:
            tray = QSystemTrayIcon(stage)
            tray.show()
            text = "System tray is unavailable on this backend"
        label = QLabel(text, stage)
        label.setGeometry(16, 16, 300, 28)
        label.show()
        image = stage.grab()
    else:
        target = QPushButton("Report options", stage) if control == "QFocusFrame" else QLineEdit("Report name", stage)
        target.setGeometry(16, 16, 220, 32)
        target.show()
        QWidget.setTabOrder(anchor, target)
        _show(app, stage, state)
        if control == "QFocusFrame":
            frame = QFocusFrame(stage)
            frame.setWidget(target)
            _input(app, target, state, anchor=anchor)
            image = stage.grab()
            if state == "pressed":
                QTest.mouseRelease(target, pos=QPoint(-6, -6))
        else:
            text = "<b>Report name</b><p>Choose a short name for the exported file.</p>"
            if state == "rtl":
                text = "<b>اسم التقرير</b><p>اختر اسماً قصيراً للملف.</p>"
            target.setWhatsThis(text)
            if state in ("rest", "pressed"):
                action = QWhatsThis.createAction(stage)
                action.trigger()
                QTest.mouseClick(target)
            else:
                QTest.keyClick(anchor, Qt.Key_Tab)
                QTest.keyClick(stage, Qt.Key_F1, Qt.ShiftModifier)
            bubble = app._whats_this_help.tips._bubble
            image = _compose(stage, bubble) if bubble is not None and bubble.isVisible() else stage.grab()
            QWhatsThis.hideText()
    delete(stage)
    return image


def _capture(app, control, state):
    if control in ("QToolBox", "QCommandLinkButton", "QLCDNumber", "QKeySequenceEdit", "QFontComboBox"):
        return _controls(app, control, state)
    if control in ("QProgressDialog", "QErrorMessage", "QWizard", "QWizardPage"):
        return _dialogs(app, control, state)
    return _utilities(app, control, state)


def _save(image, path):
    if image.isNull() or not image.save(str(path), "PNG"):
        raise RuntimeError(f"Could not save {path}")


def _render(destination, theme, dpr, palette):
    suffix = f"{theme}_{dpr}x"
    states = tuple(dict.fromkeys(state for row in STATES.values() for state in row))
    label, cell, row_height = 154, 154, 122
    width, height = label + len(states) * cell, 32 + len(STATES) * row_height
    sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    captures = {}
    with offscreen(dpr, screen_size=(1100, 760)) as app, QPainter(sheet) as painter:
        app.setQuitOnLastWindowClosed(False)
        app.setPalette(palette)
        painter.setPen(palette.color(QPalette.WindowText))
        for column, state in enumerate(states):
            painter.drawText(QRect(label + column * cell, 0, cell, 32), Qt.AlignCenter, state)
        for row, (control, available) in enumerate(STATES.items()):
            y = 32 + row * row_height
            painter.drawText(QRect(12, y, label - 12, 26), Qt.AlignVCenter, control)
            for state in available:
                image = _capture(app, control, state)
                path = f"{suffix}_{control.lower()}_{state.replace(' ', '_')}.png"
                _save(image, destination / path)
                captures[control, state] = path
                scale = min(1 / dpr, (cell - 6) / image.width(), (row_height - 10) / image.height())
                target = QRect(label + states.index(state) * cell, y,
                               round(image.width() * scale), round(image.height() * scale))
                if isinstance(image, QImage):
                    painter.drawImage(target, image)
                else:
                    painter.drawPixmap(target, image)
    contact = f"sheet_{suffix}.png"
    _save(sheet, destination / contact)
    return contact, captures


def main(destination=DESTINATION):
    """Write capture grids, individual state PNGs, and a linked index."""
    destination.mkdir(parents=True, exist_ok=True)
    index = ['<!doctype html><meta charset="utf-8"><title>Kestrel everyday widgets</title>',
             '<h1>Kestrel everyday widgets</h1><p>Desktop and tray cells show the API results in example labels.</p>']
    for theme, create_palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for dpr in (1, 2):
            contact, captures = _render(destination, theme, dpr, create_palette())
            index.append(f'<h2>{theme.title()} · DPR {dpr}</h2><p><a href="{contact}">Contact sheet</a></p><ul>')
            for (control, state), path in captures.items():
                index.append(f'<li><a href="{path}">{escape(control)} · {escape(state)}</a></li>')
            index.append("</ul>")
    (destination / "index.html").write_text("\n".join(index), encoding="utf-8")


if __name__ == "__main__":
    main()
