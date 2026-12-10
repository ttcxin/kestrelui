"""Record every descendant rectangle of a mixed form corpus after four frames."""

import argparse
from itertools import product
import json
from pathlib import Path

from kestrelui.core import Qt, delete
from kestrelui.gui import QFont
from kestrelui.test import offscreen
from kestrelui.widgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

SIZES = ((860, 490), (604, 448), (962, 530), (715, 490))


def _editor(index, label):
    if index == 0:
        return QLineEdit(label)
    if index == 1:
        editor = QComboBox()
        editor.addItems(("North", "Central", "South"))
        return editor
    if index == 2:
        editor = QSpinBox()
        editor.setValue(12)
        return editor
    return QCheckBox(label)


def _form(index, wrap, growth, variant):
    form = QFormLayout()
    form.setRowWrapPolicy(wrap)
    form.setFieldGrowthPolicy(growth)
    if index % 2:
        form.setContentsMargins(10, 4, 5, 6)
        form.setHorizontalSpacing(11)
        form.setVerticalSpacing(6)
    for row, title in enumerate(("Operator", "Operating region", "Station number", "Include completed orders")):
        label = QLabel(f"{title} {index}")
        editor = _editor(row, f"Field {row}")
        if row == 3 and variant in (1, 3):
            label.setWordWrap(True)
        if row == 2 and variant == 2:
            editor.setMaximumWidth(100)
        form.addRow(label, editor)
        if row == 1 and index == 1:
            label.hide()
    return form


def build(wrap, growth, variant):
    """Build one window from the form corpus using public widgets."""
    root = QDialog() if variant in (1, 3) else QWidget()
    if variant == 2:
        grid = QGridLayout(root)
        for index in range(4):
            grid.addLayout(_form(index, wrap, growth, variant), index // 2, index % 2)
    elif variant == 3:
        tabs = QTabWidget()
        layout = QVBoxLayout(root)
        layout.addWidget(tabs)
        for index in range(3):
            page = QWidget()
            page.setLayout(_form(index, wrap, growth, variant))
            tabs.addTab(page, f"Section {index + 1}")
        root.setLayoutDirection(Qt.RightToLeft)
    else:
        layout = QHBoxLayout(root)
        for index in range(2):
            box = QGroupBox(f"Station {index + 1}")
            box.setLayout(_form(index, wrap, growth, variant))
            layout.addWidget(box)
        if variant == 1:
            font = QFont(root.font())
            font.setPixelSize(17)
            root.setFont(font)
    return root


def snapshot(widget):
    """Include class, child order, visibility and geometry, including hidden pages."""
    return [type(widget).__name__, widget.isHidden(), widget.geometry().getRect(),
            [snapshot(child) for child in widget.children() if isinstance(child, QWidget)]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {}
    with offscreen(screen_size=(1920, 1080)) as app:
        for wrap, growth, variant in product(QFormLayout.RowWrapPolicy, QFormLayout.FieldGrowthPolicy, range(4)):
            window = build(wrap, growth, variant)
            frames = []
            for index, size in enumerate(SIZES):
                window.resize(*size)
                if not index:
                    window.show()
                app.processEvents()
                frames.append(snapshot(window))
            results[f"{wrap.name}/{growth.name}/{variant}"] = frames
            delete(window)
            app.processEvents()
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
