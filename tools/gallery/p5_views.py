#!/usr/bin/env python3
"""Capture model/view widgets and completion states offscreen."""

from html import escape
import os
from pathlib import Path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"

from kestrelui.core import QPoint, QRect, QRectF, QSize, Qt, delete
from kestrelui.gui import QFont, QIcon, QImage, QPainter, QPixmap, QStandardItem, QStandardItemModel
from kestrelui.gui.palette import kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QCompleter, QHeaderView, QLineEdit, QListView, QListWidget, QListWidgetItem, QTableView,
    QTableWidget, QTableWidgetItem, QTreeView, QTreeWidget, QTreeWidgetItem, QWidget,
)


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p5_views"
COLUMNS = ("Rest", "Hover", "Pressed", "Keyboard focus", "Disabled", "Checks", "RTL",
           "Long text", "Alternate", "Editor / popup", "Empty", "Icon / no text",
           "Read-only", "Invalid")
STATES = {
    "List view": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Icon view": (0, 1, 2, 3, 4, 6, 7, 9, 10, 11),
    "Tree view": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Table view": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Horizontal header": (0, 1, 2, 4, 6, 7, 10, 11),
    "Vertical header": (0, 1, 2, 4, 6, 7, 10, 11),
    "List widget": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Tree widget": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Table widget": (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    "Completer": (0, 1, 2, 3, 4, 6, 7, 9, 10, 11, 12, 13),
}


def _icon(dark, dpr):
    image = QPixmap(24 * dpr, 24 * dpr)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(tokenColor("accent", dark))
        painter.drawRoundedRect(QRect(1, 6, 22, 15), 3, 3)
        painter.drawRoundedRect(QRect(2, 3, 10, 8), 2, 2)
        painter.fillRect(2, 10, 20, 1, tokenColor("on-accent", dark))
    return QIcon(image)


def _labels(state):
    first = "A long item title that elides in this column" if state == 7 else "Artwork"
    return ["" if state == 11 else first, "Documents", "Reference", "Scripts", "Templates"]


def _standard_model(host, name, state, icon):
    is_tree = name == "Tree view"
    is_table = name in ("Table view", "Horizontal header", "Vertical header")
    count = 3 if is_table else 2 if is_tree else 1
    model = QStandardItemModel(0, count, host)
    model.setHorizontalHeaderLabels(["A column title longer than its section" if state == 7 else "File",
                                     "Type", "Status"][:count])
    if state != 10:
        for row, label in enumerate(_labels(state)):
            first = QStandardItem(label)
            if state in (5, 11) or is_tree or name == "Icon view":
                first.setIcon(icon)
            if state == 5 or is_tree:
                first.setCheckable(True)
                first.setCheckState((Qt.Checked, Qt.Unchecked, Qt.PartiallyChecked)[row % 3])
            details = [QStandardItem("Directory" if is_tree else "Text"), QStandardItem(f"Rev {row + 1}")]
            model.appendRow([first] + details[:count - 1])
            if is_tree and row in (0, 1):
                first.appendRow([QStandardItem(icon, "Child file"), QStandardItem("File")])
    return model


def _sample(host, name, state, icon):
    if name == "Completer":
        field = QLineEdit(host)
        field.resize(234, 32)
        values = ([] if state == 10 else ["alpha", "alps", "alpine range with a long display label", "beta"]
                  if state == 7 else ["alpha", "alpine", "alps", "beta"])
        completer = QCompleter(values, field)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        field.setCompleter(completer)
        field.setPlaceholderText("Search a name")
        if state == 11:
            field.setClearButtonEnabled(True)
            field.setText("Clear this")
        elif state == 12:
            field.setText("Archived filter")
            field.setReadOnly(True)
        elif state == 13:
            field.setText("Unknown value")
            field.setProperty("invalid", True)
        return field
    if name == "List widget":
        widget = QListWidget(host)
        if state != 10:
            for row, text in enumerate(_labels(state)):
                item = QListWidgetItem(icon, text, widget) if state in (5, 11) else QListWidgetItem(text, widget)
                if state == 5:
                    item.setCheckState((Qt.Checked, Qt.Unchecked, Qt.PartiallyChecked)[row % 3])
                item.setFlags(item.flags() | Qt.ItemIsEditable)
    elif name == "Tree widget":
        widget = QTreeWidget(host)
        widget.setHeaderLabels(["Item", "Kind"])
        if state != 10:
            for row, text in enumerate(_labels(state)):
                item = QTreeWidgetItem(widget, [text, "Directory"])
                item.setIcon(0, icon)
                item.setFlags(item.flags() | Qt.ItemIsEditable)
                if state == 5:
                    item.setCheckState(0, (Qt.Checked, Qt.Unchecked, Qt.PartiallyChecked)[row % 3])
                if row == 0:
                    QTreeWidgetItem(item, ["Nested entry", "File"])
                    item.setExpanded(True)
    elif name == "Table widget":
        widget = QTableWidget(0 if state == 10 else 5, 3, host)
        widget.setHorizontalHeaderLabels(["Item", "Kind", "Version"])
        if state != 10:
            for row, text in enumerate(_labels(state)):
                item = QTableWidgetItem(icon, text) if state in (5, 11) else QTableWidgetItem(text)
                if state == 5:
                    item.setCheckState((Qt.Checked, Qt.Unchecked, Qt.PartiallyChecked)[row % 3])
                widget.setItem(row, 0, item)
                widget.setItem(row, 1, QTableWidgetItem("File"))
                widget.setItem(row, 2, QTableWidgetItem(str(row + 1)))
    else:
        model = _standard_model(host, name, state, icon)
        if name.endswith("header"):
            orientation = Qt.Horizontal if name.startswith("Horizontal") else Qt.Vertical
            widget = QHeaderView(orientation, host)
            if state == 10:
                model.clear()
            if state == 11:
                model.setHeaderData(0, orientation, "", Qt.DisplayRole)
                model.setHeaderData(0, orientation, icon, Qt.DecorationRole)
            widget.setSectionsClickable(True)
            widget.setSortIndicatorShown(True)
            widget.setSortIndicator(0, Qt.AscendingOrder)
        elif name == "Tree view":
            widget = QTreeView(host)
        elif name == "Table view":
            widget = QTableView(host)
        else:
            widget = QListView(host)
            if name == "Icon view":
                widget.setViewMode(widget.IconMode)
                widget.setIconSize(QSize(24, 24))
                widget.setSpacing(4)
        widget.setModel(model)
        if name == "Tree view" and state != 10:
            widget.expand(model.index(0, 0))
    if isinstance(widget, QHeaderView):
        widget.resize(234, 30) if widget.orientation() == Qt.Horizontal else widget.resize(72, 140)
        widget.setDefaultSectionSize(78 if widget.orientation() == Qt.Horizontal else 28)
    else:
        widget.resize(234, 140)
        widget.setAlternatingRowColors(state == 8)
        if isinstance(widget, QTableView):
            widget.horizontalHeader().setDefaultSectionSize(62)
            widget.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
            if state != 10:
                widget.setSortingEnabled(True)
                widget.sortByColumn(0, Qt.AscendingOrder)
                if state in (0, 8, 9):
                    widget.setSpan(2, 1, 1, 2)
        if isinstance(widget, QTreeView):
            widget.setColumnWidth(0, 118)
    return widget


def _capture(app, name, state, dark, dpr):
    host = QWidget()
    host.resize(270, 180)
    sentinel = QWidget(host)
    sentinel.setGeometry(260, 0, 1, 1)
    sentinel.setFocusPolicy(Qt.StrongFocus)
    widget = _sample(host, name, state, _icon(dark, dpr))
    widget.move(12, 12)
    if state == 4:
        widget.setEnabled(False)
    if state == 6:
        widget.setLayoutDirection(Qt.RightToLeft)
    host.show()
    app.processEvents()
    target = widget.viewport() if hasattr(widget, "viewport") else widget
    point = QPoint(min(52, target.width() - 1), min(19, target.height() - 1))
    popup = None
    if name == "Completer":
        if state in (1, 2, 3, 6, 7, 9):
            QTest.keyClick(host, Qt.Key_Tab)
            QTest.keyClicks(widget, "al")
            popup = widget.completer().popup()
            if state in (1, 2):
                target = popup.viewport()
                point = QPoint(35, 15)
            if state == 3:
                QTest.keyClick(widget, Qt.Key_Down)
    elif state == 3 and widget.model() is not None and widget.model().rowCount():
        widget.setCurrentIndex(widget.model().index(0, 0))
        sentinel.setFocus()
        QTest.keyClick(host, Qt.Key_Tab)
    elif state == 9 and widget.model() is not None and widget.model().rowCount():
        idx = widget.model().index(0, 0)
        point = widget.visualRect(idx).center()
        QTest.mouseDClick(target, pos=point)
    if state in (1, 2):
        QTest.mouseMove(target, point)
    if state == 2:
        QTest.mousePress(target, pos=point)
    try:
        if popup is not None and popup.isVisible():
            field, choices = widget.grab(), popup.grab()
            merged = QPixmap(234 * dpr, (widget.height() + popup.height() + 3) * dpr)
            merged.setDevicePixelRatio(dpr)
            merged.fill(tokenColor("window", dark))
            with QPainter(merged) as painter:
                painter.drawPixmap(0, 0, field)
                painter.drawPixmap(0, widget.height() + 3, choices)
            return merged
        return widget.grab()
    finally:
        if state == 2:
            QTest.mouseRelease(target, pos=point)
        host.close()
        delete(host)
        app.processEvents()


def _sheet(path, dark, dpr, images):
    label, column, row_height, header = 126, 246, 152, 38
    width, height = label + column * len(COLUMNS), header + row_height * len(STATES)
    image = QImage(width * dpr, height * dpr, QImage.Format_ARGB32)
    image.setDevicePixelRatio(dpr)
    image.fill(tokenColor("window", dark))
    font = QFont()
    font.setPixelSize(13)
    font.setWeight(QFont.DemiBold)
    with QPainter(image) as painter:
        painter.setPen(tokenColor("text", dark))
        painter.setFont(font)
        for x, title in enumerate(COLUMNS):
            painter.drawText(QRect(label + x * column + 6, 0, column - 12, header), Qt.AlignVCenter, title)
        for y, name in enumerate(STATES):
            top = header + y * row_height
            painter.fillRect(0, top, width, 1, tokenColor("divider", dark))
            painter.drawText(QRect(9, top, label - 14, row_height), Qt.AlignVCenter, name)
            for x in STATES[name]:
                capture = images[name, x]
                w, h = capture.width() / dpr, capture.height() / dpr
                destination = QRectF(label + x * column + (column - w) / 2, top + (row_height - h) / 2, w, h)
                painter.drawPixmap(destination, capture)
    if not image.save(str(path)):
        raise RuntimeError(f"could not save {path}")


def main():
    """Write all captures, four contact sheets and an HTML index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, dark in (("light", False), ("dark", True)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            directory = OUTPUT / variant
            directory.mkdir(exist_ok=True)
            images, rows = {}, []
            with offscreen(dpr) as app:
                app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
                for name, states in STATES.items():
                    links = []
                    for state in states:
                        picture = _capture(app, name, state, dark, dpr)
                        filename = f"{name.lower().replace(' ', '_')}_{state:02d}.png"
                        if not picture.save(str(directory / filename)):
                            raise RuntimeError(f"could not save {filename}")
                        images[name, state] = picture
                        links.append(f'<a href="{variant}/{filename}">{escape(COLUMNS[state])}</a>')
                    rows.append(f'<tr><th scope="row">{escape(name)}</th><td>{" · ".join(links)}</td></tr>')
                sheet = f"sheet_{variant}.png"
                _sheet(OUTPUT / sheet, dark, dpr, images)
            sections.append(f'<section><h2>{theme.title()} {dpr}×</h2><a href="{sheet}">Contact sheet</a>'
                            f'<table>{"".join(rows)}</table></section>')
    (OUTPUT / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel item views</title>'
        '<style>body{font:16px system-ui;max-width:75rem;margin:2rem auto;padding:0 1rem}'
        'th,td{text-align:left;padding:.3rem .75rem}section{margin-block:2rem}</style>'
        '<h1>Kestrel item views</h1>' + "\n".join(sections) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
