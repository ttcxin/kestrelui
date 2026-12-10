#!/usr/bin/env python3
"""Capture Kestrel print dialogs and preview states at both themes and DPRs."""

from argparse import ArgumentParser
from html import escape
import os
from pathlib import Path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"

from kestrelui.QtCore import QPoint, QRect, QRectF, Qt, delete
from kestrelui.QtGui import QFont, QImage, QPainter, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtPrintSupport import QPageSetupDialog, QPrintDialog, QPrinter, QPrinterInfo, QPrintPreviewDialog
from kestrelui.QtWidgets import QCheckBox, QComboBox, QDialogButtonBox, QDoubleSpinBox, QSpinBox, QToolButton
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p8_print"
COLUMNS = ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Adjusted", "RTL", "Popup", "Invalid")
ROWS = {
    "Print dialog": (QPrintDialog, COLUMNS),
    "Page setup": (QPageSetupDialog, COLUMNS),
    "Single page": (QPrintPreviewDialog, COLUMNS[:7]),
    "Facing pages": (QPrintPreviewDialog, COLUMNS[:7]),
    "All pages": (QPrintPreviewDialog, COLUMNS[:7]),
}


def _pages(printer):
    colors = ("accent", "success", "warning", "danger")
    with QPainter(printer) as painter:
        scale = printer.resolution() / 96
        painter.scale(scale, scale)
        for index, title in enumerate(("Workshop notes", "Tools and materials", "Measurements", "Follow-up")):
            if index:
                printer.newPage()
            width = printer.width() / scale
            font = QFont()
            font.setPixelSize(32)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(tokenColor("text", False))
            painter.drawText(28, 72, title)
            painter.fillRect(QRectF(28, 92, width - 56, 3), tokenColor(colors[index], False))
            font.setPixelSize(16)
            font.setWeight(QFont.Normal)
            painter.setFont(font)
            for line, text in enumerate((
                "Project record", "Preparation and observations", "Agreed measurements for the next review",
                "Items to verify before the next workshop",
            )):
                painter.drawText(28, 128 + line * 32, text)
            for row in range(5):
                y = 268 + row * 42
                painter.fillRect(QRectF(28, y, width - 56, 36),
                                 tokenColor("window" if row % 2 else "surface-sunken", False))
                painter.drawText(44, y + 24, f"Item {index * 5 + row + 1:02d}")
            painter.drawText(28, 516, f"Workshop / {index + 1}")


def _checked_capture(widget):
    capture = widget.grab()
    if capture.isNull():
        raise RuntimeError(f"Empty capture for {widget.windowTitle()}")
    return capture


def _popup_capture(dialog, combo, app, dpr):
    QTest.mouseClick(combo)
    popup = app.activePopupWidget()
    if popup is None:
        raise RuntimeError("Combo popup did not open")
    capture = _checked_capture(dialog)
    offset = dialog.mapFromGlobal(popup.mapToGlobal(QPoint()))
    full = dialog.rect().united(QRect(offset, popup.size()))
    composite = QPixmap(full.width() * dpr, full.height() * dpr)
    composite.setDevicePixelRatio(dpr)
    composite.fill(Qt.transparent)
    with QPainter(composite) as paint:
        paint.drawPixmap(-full.topLeft(), capture)
        paint.drawPixmap(offset - full.topLeft(), popup.grab())
    QTest.keyClick(combo, Qt.Key_Escape)
    return composite


def _capture(app, name, state, dpr):
    cls, _ = ROWS[name]
    printer = QPrinter(QPrinterInfo())
    if cls is QPrintDialog:
        printer.setPrinterName("Workshop printer")
    dialog = cls(printer)
    preview = cls is QPrintPreviewDialog
    if preview:
        dialog.paintRequested.connect(_pages)
        dialog.resize(720, 458)
        control = dialog.findChild(QToolButton, "zoomIn")
        combo = None
    else:
        control = dialog.findChild(QDialogButtonBox, "buttonBox").button(QDialogButtonBox.Ok)
        combo = dialog.findChild(QComboBox, "printerCombo" if cls is QPrintDialog else "pageSizeCombo")
        dialog.resize(464 if cls is QPrintDialog else 640, 476 if cls is QPrintDialog else 284)
    if state == "RTL":
        dialog.setLayoutDirection(Qt.RightToLeft)
    try:
        dialog.show()
        app.processEvents()
        if preview and name != "Single page":
            mode_name = "facingPages" if name == "Facing pages" else "allPages"
            QTest.mouseClick(dialog.findChild(QToolButton, mode_name))
        if state == "Hover":
            QTest.mouseMove(control)
        elif state == "Pressed":
            QTest.mousePress(control)
        elif state == "Focused":
            QTest.keyClick(dialog, Qt.Key_Tab)
        elif state == "Disabled":
            dialog.setEnabled(False)
        elif state == "Adjusted":
            if preview:
                QTest.mouseClick(dialog.findChild(QToolButton, "landscape"))
                QTest.mouseClick(dialog.findChild(QToolButton, "fitWidth"))
            else:
                orientation = dialog.findChild(QComboBox, "orientationCombo")
                QTest.mouseClick(orientation)
                QTest.keyClick(orientation, Qt.Key_Down)
                QTest.keyClick(orientation, Qt.Key_Return)
                if cls is QPrintDialog:
                    dialog.setFromTo(2, 3)
                    dialog.findChild(QSpinBox, "copiesSpin").setValue(2)
                    QTest.mouseClick(dialog.findChild(QCheckBox, "collateCheck"))
                else:
                    dialog.findChild(QDoubleSpinBox, "leftMargin").setValue(26)
        elif state == "Invalid":
            dialog.findChild(QDoubleSpinBox, "rightMargin").setValue(800)
        elif state == "Popup":
            return _popup_capture(dialog, combo, app, dpr)
        app.processEvents()
        shot = _checked_capture(dialog)
        if state == "Pressed":
            QTest.mouseMove(control, QPoint(-8, -8))
            QTest.mouseRelease(control, pos=QPoint(-8, -8))
        return shot
    finally:
        delete(dialog)
        app.processEvents()


def _sheet(path, captures, dark, dpr):
    label_width, column_width, row_height, header = 112, 248, 172, 36
    width = label_width + column_width * len(COLUMNS)
    height = header + row_height * len(ROWS)
    sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(tokenColor("window", dark))
    font = QFont()
    font.setPixelSize(13)
    font.setWeight(QFont.DemiBold)
    with QPainter(sheet) as painter:
        painter.setFont(font)
        painter.setPen(tokenColor("text", dark))
        for x, state in enumerate(COLUMNS):
            painter.drawText(QRect(label_width + x * column_width + 8, 0, column_width - 12, header),
                             Qt.AlignVCenter, state)
        for y, (name, (_, states)) in enumerate(ROWS.items()):
            top = header + y * row_height
            painter.fillRect(0, top, width, 1, tokenColor("divider", dark))
            painter.drawText(QRect(8, top, label_width - 12, row_height), Qt.AlignVCenter, name)
            for x, state in enumerate(COLUMNS):
                if state not in states:
                    continue
                picture = captures[name, state]
                factor = min((column_width - 12) / picture.width(), (row_height - 12) / picture.height())
                w, h = int(picture.width() * factor), int(picture.height() * factor)
                dest = QRect(label_width + x * column_width + 6, top + (row_height - h) // 2, w, h)
                painter.drawPixmap(dest, picture, picture.rect())
    if not sheet.save(str(path)):
        raise OSError(f"Could not save {path}")


def main(default_output=OUTPUT):
    """Generate captures and link every state from the gallery index."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=default_output)
    target = parser.parse_args().output
    target.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, dark in (("light", False), ("dark", True)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            folder = target / variant
            folder.mkdir(exist_ok=True)
            captures, rows = {}, []
            with offscreen(dpr) as app:
                app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
                for name, (_, states) in ROWS.items():
                    links = []
                    for state in states:
                        image = _capture(app, name, state, dpr)
                        filename = f"{name.lower().replace(' ', '_')}_{state.lower()}.png"
                        if not image.save(str(folder / filename)):
                            raise OSError(f"Could not save {filename}")
                        captures[name, state] = image
                        links.append(f'<a href="{variant}/{filename}">{escape(state)}</a>')
                    rows.append(f"<li>{escape(name)} · {' · '.join(links)}</li>")
                _sheet(target / f"sheet_{variant}.png", captures, dark, dpr)
            sections.append(f'<h2>{theme.title()} {dpr}×</h2><p><a href="sheet_{variant}.png">'
                            f"Contact sheet</a></p><ul>{''.join(rows)}</ul>")
    (target / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel Print Support</title>'
        '<h1>Kestrel Print Support</h1>' + "".join(sections) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
