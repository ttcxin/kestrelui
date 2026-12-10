"""Capture localized spin-box states on the in-process offscreen platform."""

from html import escape
from pathlib import Path

from kestrelui.QtCore import QLocale, QPoint, QRect, Qt
from kestrelui.QtGui import QImage, QPainter, QPalette
from kestrelui.gui import kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QDoubleSpinBox, QLineEdit, QSpinBox, QStyle, QWidget
from kestrelui.test import QTest, offscreen


DESTINATION = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p7_core_a"
CONTROLS = (QSpinBox, QDoubleSpinBox)
STATES = (
    "rest", "hover", "pressed", "focused", "disabled", "read-only",
    "invalid", "rtl", "ungrouped", "affixes", "long-text", "special-value", "no-buttons",
)


def _capture(app, control, state):
    stage = QWidget()
    stage.setLocale(QLocale("ar_EG" if state == "rtl" else "de_DE"))
    stage.resize(220, 110)
    sink = QLineEdit(stage)
    sink.setGeometry(12, 62, 184, 32)
    spin = control(stage)
    spin.setRange(-1000000000, 1000000000)
    spin.setGroupSeparatorShown(state != "ungrouped")
    spin.setValue(1234567.89 if control is QDoubleSpinBox else 1234567)
    if state == "rtl":
        spin.setLayoutDirection(Qt.RightToLeft)
    elif state == "disabled":
        spin.setEnabled(False)
    elif state == "read-only":
        spin.setReadOnly(True)
    elif state == "invalid":
        spin.setProperty("invalid", True)
    elif state in ("affixes", "long-text"):
        spin.setPrefix("€ " if state == "affixes" else "Zwischensumme ohne Versandkosten ")
        spin.setSuffix(" / Stück")
    elif state == "special-value":
        spin.setSpecialValueText("Automatisch")
        spin.setValue(spin.minimum())
    elif state == "no-buttons":
        spin.setButtonSymbols(spin.NoButtons)
    spin.setGeometry(12, 12, 184, spin.sizeHint().height())
    stage.show()
    stage.activateWindow()
    sink.setFocus()
    app.processEvents()
    QTest.mouseMove(stage, pos=QPoint(208, 100))
    point = spin.style().subControlRect(QStyle.CC_SpinBox, spin._style_option(),
                                        QStyle.SC_SpinBoxUp, spin).center()
    if state == "hover":
        QTest.mouseMove(spin, pos=point)
    elif state == "pressed":
        QTest.mousePress(spin, pos=point)
    elif state == "focused":
        QTest.keyClick(sink, Qt.Key_Tab)
        if not spin.hasFocus():
            raise RuntimeError("Tab did not focus the spin box")
    elif state == "invalid":
        QTest.mouseClick(spin, pos=QPoint(90, 16))
    pixmap = stage.grab(spin.geometry().adjusted(-3, -3, 3, 3))
    if state == "pressed":
        QTest.mouseRelease(spin, pos=point)
    stage.close()
    stage.deleteLater()
    app.processEvents()
    return pixmap


def _render(theme, dpr, palette):
    row_label, cell_width, row_height = 144, 202, 50
    width, height = row_label + cell_width * len(STATES), 32 + row_height * len(CONTROLS)
    name = f"{theme}_{dpr}x"
    sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    sheet.setDevicePixelRatio(dpr)
    sheet.fill(palette.color(QPalette.Window))
    paths = []
    with offscreen(dpr) as app:
        app.setPalette(palette)
        with QPainter(sheet) as painter:
            painter.setPen(palette.color(QPalette.WindowText))
            for column, state in enumerate(STATES):
                x = row_label + cell_width * column
                painter.drawText(QRect(x, 0, cell_width, 30), Qt.AlignCenter, state.replace("-", " "))
            for row, control in enumerate(CONTROLS):
                top = 32 + row_height * row
                painter.drawText(QRect(12, top, row_label - 12, 32), Qt.AlignVCenter, control.__name__)
                for column, state in enumerate(STATES):
                    pixmap = _capture(app, control, state)
                    path = f"{name}_{control.__name__}_{state}.png"
                    if not pixmap.save(str(DESTINATION / path), "PNG"):
                        raise RuntimeError(f"Could not save {path}")
                    paths.append(path)
                    painter.drawPixmap(QPoint(row_label + cell_width * column, top), pixmap)
    sheet_name = f"sheet_{name}.png"
    if not sheet.save(str(DESTINATION / sheet_name), "PNG"):
        raise RuntimeError(f"Could not save {sheet_name}")
    return sheet_name, paths


def main():
    """Write the gallery's four contact sheets and linked individual captures."""
    DESTINATION.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette())):
        for dpr in (1, 2):
            sheet, paths = _render(theme, dpr, palette)
            entries = "\n".join(f'<li><a href="{escape(path)}">{escape(path[:-4])}</a></li>' for path in paths)
            sections.append(f'<h2>{theme.title()} {dpr}×</h2><p><a href="{sheet}">Contact sheet</a></p><ul>{entries}</ul>')
    html = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Localized spin boxes</title>'
            "<h1>Localized spin boxes</h1>" + "\n".join(sections) + "</html>\n")
    (DESTINATION / "index.html").write_text(html, encoding="utf-8")
    print(DESTINATION)


if __name__ == "__main__":
    main()
