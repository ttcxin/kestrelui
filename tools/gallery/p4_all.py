"""Capture the complete P4 gallery and a keyboard-focused form at both DPRs."""

from dataclasses import dataclass
from html import escape
from pathlib import Path
from time import perf_counter

import p4_buttons as buttons
import p4_inputs as inputs
import p4_ranges as ranges

from kestrelui.core import QPoint, QRect, Qt, delete
from kestrelui.gui import QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QRadioButton, QSlider, QSpinBox, QWidget,
)

OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p4"
LABEL_WIDTH = 152
HEADER_HEIGHT = 32


@dataclass
class Section:
    title: str
    columns: dict
    rows: list
    capture: object

    def width(self):
        return LABEL_WIDTH + sum(width for _, width in self.columns.values())

    def height(self):
        return HEADER_HEIGHT + sum(height for _, height, _ in self.rows)


def _sections(app, clock):
    return (
        Section("Buttons and labels",
                {key: (title, buttons.COLUMN_WIDTHS[key]) for key, title in buttons.STATES.items()},
                [(name, buttons.ROW_HEIGHT, {state: buttons.STATES[state] for state in states})
                 for name, states in buttons.ROWS.items()],
                lambda name, state: buttons._capture(app, name, state, clock)),
        Section("Inputs",
                {key: (key.replace("-", " ").capitalize(), 196) for key in inputs.COLUMNS},
                [(cls, 304 if cls is QComboBox else 56,
                  {state: state.replace("-", " ").capitalize() for state in inputs.STATES[cls]})
                 for cls in inputs.CONTROLS],
                lambda cls, state: inputs._capture(app, cls, state)),
        Section("Ranges and containers",
                {key: (title, 248) for key, title in enumerate(ranges.COLUMNS)},
                [(name, 136, states) for name, states in ranges.STATES],
                lambda name, state: ranges._capture(app, name, state)),
    )


def _form(app):
    host = QWidget()
    anchor = QWidget(host)
    anchor.setGeometry(0, 0, 1, 1)
    anchor.setFocusPolicy(Qt.TabFocus)
    form = QFormLayout(host)
    form.setContentsMargins(8, 8, 8, 8)
    form.setSpacing(8)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    edit = QLineEdit("Weekly digest")
    combo = QComboBox()
    combo.addItems(["Email", "Desktop", "Both"])
    spin = QSpinBox()
    spin.setValue(7)
    for title, field in (("Name", edit), ("Delivery", combo), ("Repeat days", spin)):
        label = QLabel(title)
        label.setFixedWidth(88)
        field.setFixedHeight(32)
        form.addRow(label, field)
    check = QCheckBox("Include a summary")
    check.setChecked(True)
    form.addRow(check)
    radios = QHBoxLayout()
    daily, weekly = QRadioButton("Daily"), QRadioButton("Weekly")
    daily.setFixedWidth(64)
    weekly.setChecked(True)
    radios.addWidget(daily)
    radios.addWidget(weekly)
    radios.addStretch()
    form.addRow(radios)
    slider = QSlider(Qt.Horizontal)
    slider.setValue(55)
    slider.setFixedHeight(32)
    form.addRow("Volume", slider)
    progress = QProgressBar()
    progress.setValue(68)
    progress.setFixedHeight(32)
    form.addRow("Progress", progress)
    actions = QHBoxLayout()
    actions.addStretch()
    ok, cancel = QPushButton("OK"), QPushButton("Cancel")
    ok.setFixedWidth(72)
    cancel.setFixedWidth(72)
    ok.setDefault(True)
    actions.addWidget(ok)
    actions.addWidget(cancel)
    form.addRow(actions)
    host.resize(392, 328)
    host.show()
    app.processEvents()
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert edit.hasFocus()
    assert all(field.geometry().topLeft() == QPoint(104, 8 + row * 40)
               for row, field in enumerate((edit, combo, spin)))
    image = host.grab()
    delete(host)
    return image


def _save(picture, filename):
    if not picture.save(str(OUTPUT / filename), "PNG"):
        raise RuntimeError(f"Could not save {filename}")


def _paint_section(painter, section, y, variant, palette, dpr):
    painter.setPen(palette.color(QPalette.WindowText))
    painter.drawText(QRect(8, y, LABEL_WIDTH - 12, HEADER_HEIGHT), Qt.AlignVCenter, section.title)
    x = LABEL_WIDTH
    for label, width in section.columns.values():
        painter.drawText(QRect(x, y, width, HEADER_HEIGHT), Qt.AlignCenter, label)
        x += width
    y += HEADER_HEIGHT
    rows = []
    for control, height, states in section.rows:
        name = control if isinstance(control, str) else control.__name__
        painter.fillRect(QRect(0, y, section.width(), 1), palette.color(QPalette.Mid))
        painter.drawText(QRect(8, y, LABEL_WIDTH - 12, height), Qt.AlignVCenter, name)
        links = []
        x = LABEL_WIDTH
        for state, (_, width) in section.columns.items():
            painter.fillRect(QRect(x, y, 1, height), palette.color(QPalette.Mid))
            if state in states:
                picture = section.capture(control, state)
                filename = f"{variant}_{name}_{state}.png"
                _save(picture, filename)
                w, h = picture.width() // dpr, picture.height() // dpr
                caption = isinstance(state, int)
                available = height - 22 if caption else height
                assert w <= width - 8 and h <= available - 4, filename
                painter.drawPixmap(QPoint(x + (width - w) // 2, y + (available - h) // 2), picture)
                if caption:
                    painter.drawText(QRect(x, y + available, width, 22), Qt.AlignCenter, states[state])
                links.append(f'<a href="{filename}">{escape(states[state])}</a>')
            x += width
        rows.append(f'<tr><th scope="row">{name}</th><td>{" · ".join(links)}</td></tr>')
        y += height
    return y, "".join(rows)


def _render(theme, palette, dpr):
    variant = f"{theme}_{dpr}x"
    clock = [0.0]
    form_name, sheet_name = f"form_{variant}.png", f"sheet_{variant}.png"
    with offscreen(dpr, clock=lambda: clock[0]) as app:
        app.setPalette(palette)
        form = _form(app)
        _save(form, form_name)
        sections = _sections(app, clock)
        width = max(section.width() for section in sections)
        height = 344 + sum(section.height() for section in sections)
        sheet = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
        sheet.setDevicePixelRatio(dpr)
        sheet.fill(palette.color(QPalette.Window))
        tables = []
        with QPainter(sheet) as painter:
            painter.setFont(app.font())
            painter.drawPixmap(8, 8, form)
            y = 344
            for section in sections:
                y, rows = _paint_section(painter, section, y, variant, palette, dpr)
                tables.append(f'<table><caption>{section.title}</caption>{rows}</table>')
        _save(sheet, sheet_name)
    label = f"{theme.capitalize()} at {dpr}×"
    return (f'<section><h2>{label}</h2><p><a href="{sheet_name}">Contact sheet</a> · '
            f'<a href="{form_name}">Focused form</a></p>'
            f'<a href="{form_name}"><img src="{form_name}" width="392" alt="{label} focused form"></a>'
            f'{"".join(tables)}</section>')


def main():
    """Write four contact sheets, the original captures, and an HTML index."""
    started = perf_counter()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = [_render(theme, palette, dpr)
                for theme, palette in (("light", kestrelLightPalette()), ("dark", kestrelDarkPalette()))
                for dpr in (1, 2)]
    page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Kestrel P4 gallery</title>
<style>body{font:16px system-ui;margin:2rem;max-width:80rem;color:#1a1d21}
section{margin:2rem 0}caption,th,td{text-align:left;padding:6px 12px 6px 0;vertical-align:top}
caption{font-weight:bold}a{color:#2756c8}</style>
<h1>Kestrel P4 gallery</h1>
"""
    (OUTPUT / "index.html").write_text(page + "\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} in {perf_counter() - started:.2f} s")


if __name__ == "__main__":
    main()
