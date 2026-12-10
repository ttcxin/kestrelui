#!/usr/bin/env python3
"""Capture document controls and item-view helpers with Kestrel at both scales."""

from html import escape
import os
from pathlib import Path

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

from kestrelui.core import QDate, QDateTime, QLocale, QPoint, QRect, QRectF, QTime, Qt, delete
from kestrelui.gui import QFont, QImage, QPainter, QStandardItem, QStandardItemModel
from kestrelui.gui.palette import kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import (
    QCalendarWidget, QColumnView, QDateEdit, QDateTimeEdit, QFileIconProvider, QLabel, QMdiArea,
    QPlainTextEdit, QTimeEdit, QUndoCommand, QUndoStack, QUndoView, QWidget,
)


OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p7_widgets_b"
STATES = {
    "QUndoView": ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Empty", "RTL", "Long title"),
    "QMdiArea": ("Rest", "Tabbed", "Maximized", "Minimized", "Empty", "RTL"),
    "QMdiSubWindow": ("Active", "Inactive", "Button hover", "Button pressed", "System menu", "Long title", "Disabled"),
    "QColumnView": ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Preview", "RTL", "Long title", "Empty"),
    "QDateEdit": ("Rest", "Year focus", "Month focus", "Day focus", "Read-only", "Disabled", "Popup", "RTL"),
    "QTimeEdit": ("Rest", "Hour focus", "Minute focus", "Second focus", "Read-only", "Disabled", "AM/PM"),
    "QDateTimeEdit": ("Rest", "Date focus", "Time focus", "Read-only", "Disabled", "Popup", "RTL"),
    "QCalendarWidget": ("Rest", "Today ring", "Selected day", "Disabled days", "Grid", "Navigation hover",
                        "Navigation pressed", "Keyboard focus", "RTL"),
}


def _history(host, state):
    stack = QUndoStack(host)
    stack.push(QUndoCommand("Open draft"))
    stack.setClean()
    stack.push(QUndoCommand("A long title for a set of changes to the current draft" if state == "Long title"
                            else "Rename draft"))
    if state == "Empty":
        stack.clear()
    view = QUndoView(stack, host)
    view.setCleanIcon(QFileIconProvider().icon(QFileIconProvider.File))
    view.setGeometry(4, 4, 310, 132)
    target = view.viewport()
    return view, target, QPoint(52, 40)


def _mdi(host, state, single):
    area = QMdiArea(host)
    area.setGeometry(4, 4, 470, 216)
    area.setTabsClosable(True)
    area.setTabsMovable(True)
    if state == "Empty":
        return area, area, QPoint()
    documents = []
    for n, title in enumerate(("Field notes", "Draft reply", "Schedule")):
        editor = QPlainTextEdit()
        editor.setWindowTitle(title if state != "Long title" else "Notes for an extended review of document history")
        editor.setPlainText(("Review material\n\nAdd findings to the next draft.", "Reply to open questions.\n",
                             "Tuesday\nReview the schedule.")[n])
        document = area.addSubWindow(editor)
        document.show()
        documents.append(document)
        if single and state != "Inactive":
            break
    if single:
        doc = documents[0]
        doc.setGeometry(20, 16, 360, 166)
        if state == "Inactive":
            documents[-1].setGeometry(402, 16, 300, 166)
        if state == "Disabled":
            doc.setDisabled(True)
        button = doc._buttons[0 if state == "System menu" else -1]
        return doc, button, button.rect().center()
    if state == "Tabbed":
        area.setViewMode(area.TabbedView)
    elif state == "Maximized":
        documents[-1].showMaximized()
    elif state == "Minimized":
        documents[-1].showMinimized()
    else:
        for index, doc in enumerate(documents):
            doc.setGeometry(18 + 48 * index, 12 + 28 * index, 270, 130)
    return area, area, QPoint()


def _columns(host, state):
    view = QColumnView(host)
    view.setGeometry(4, 4, 470, 118)
    model = QStandardItemModel(view)
    provider = QFileIconProvider()
    folder = provider.icon(provider.Folder)
    file = provider.icon(provider.File)
    design = QStandardItem(folder, "Design notes on a particularly long topic" if state == "Long title" else "Design")
    design.appendRow(QStandardItem(file, "Palette.txt"))
    design.appendRow(QStandardItem(file, "Readme.txt"))
    if state != "Empty":
        model.appendRow(design)
        model.appendRow(QStandardItem(folder, "Research"))
        model.appendRow(QStandardItem(file, "Index.txt"))
    view.setModel(model)
    if state != "Empty":
        view.setCurrentIndex(design.index())
    if state == "Preview":
        preview = QLabel("Palette.txt\n\nKestrel palette and type notes")
        preview.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        view.setPreviewWidget(preview)
        view.setCurrentIndex(design.child(0).index())
    target = view._columns[0].viewport()
    return view, target, QPoint(44, 40)


def _date_input(host, name, state):
    cls, value, pattern = {
        "QDateEdit": (QDateEdit, QDate(2025, 3, 15), "yyyy-MM-dd"),
        "QTimeEdit": (QTimeEdit, QTime(20, 35, 12), "HH:mm:ss"),
        "QDateTimeEdit": (QDateTimeEdit, QDateTime(QDate(2025, 3, 15), QTime(20, 35)), "yyyy-MM-dd HH:mm"),
    }[name]
    widget = cls(value, host)
    widget.setDisplayFormat("h:mm AP" if state == "AM/PM" else pattern)
    widget.setCalendarPopup(state == "Popup")
    widget.setReadOnly(state == "Read-only")
    widget.setGeometry(8, 8, max(156, widget.sizeHint().width()), 32)
    return widget, widget, QPoint()


def _calendar(host, state):
    widget = QCalendarWidget(host)
    widget.setLocale(QLocale("en_GB"))
    today = QDate.currentDate()
    target = today.addDays(4 if today.day() + 4 <= today.daysInMonth() else -4)
    if state == "Today ring":
        widget.setSelectedDate(target)
        widget.setSelectionMode(widget.NoSelection)
    elif state == "Rest":
        widget.setSelectedDate(QDate(2025, 3, 1))
        widget.setSelectionMode(widget.NoSelection)
    else:
        widget.setSelectedDate(target)
    if state == "Disabled days":
        widget.setDateRange(target.addDays(-3), target.addDays(4))
    elif state == "Grid":
        widget.setGridVisible(True)
    widget.setGeometry(QRect(QPoint(6, 6), widget.sizeHint()))
    return widget, widget._next, widget._next.rect().center()


def _capture(app, name, state):
    host = QWidget()
    app.setQuitOnLastWindowClosed(False)
    host.resize(478, 282)
    if state == "RTL":
        host.setLayoutDirection(Qt.RightToLeft)
    if name == "QUndoView":
        widget, target, point = _history(host, state)
    elif name in ("QMdiArea", "QMdiSubWindow"):
        widget, target, point = _mdi(host, state, name == "QMdiSubWindow")
    elif name == "QColumnView":
        widget, target, point = _columns(host, state)
    elif name == "QCalendarWidget":
        widget, target, point = _calendar(host, state)
    else:
        widget, target, point = _date_input(host, name, state)
    widget.setDisabled(state == "Disabled")
    host.show()
    app.processEvents()
    if state in ("Hover", "Button hover", "Navigation hover"):
        QTest.mouseMove(target, point)
    elif state in ("Pressed", "Button pressed", "Navigation pressed"):
        QTest.mousePress(target, Qt.LeftButton, pos=point)
    elif state == "Focused":
        target.setFocus()
        QTest.keyClick(target, Qt.Key_Down)
    elif state == "System menu":
        QTest.mouseClick(target, Qt.LeftButton, pos=point)
    elif state == "Popup":
        widget.setFocus()
        QTest.keyClick(widget, Qt.Key_F4)
    elif state.endswith(" focus") and name != "QCalendarWidget":
        widget.setFocus()
        steps = {"Year focus": 0, "Month focus": 1, "Day focus": 2, "Hour focus": 0,
                 "Minute focus": 1, "Second focus": 2, "Date focus": 2, "Time focus": 3}[state]
        QTest.keyClick(widget, Qt.Key_Home)
        for _ in range(steps):
            QTest.keyClick(widget, Qt.Key_Right)
    elif state == "Keyboard focus":
        widget.setFocus()
        QTest.keyClick(widget, Qt.Key_Right)
    app.processEvents()
    popup = app.activePopupWidget()
    if popup is not None:
        image = popup.grab()
    elif name in ("QDateEdit", "QTimeEdit", "QDateTimeEdit"):
        image = host.grab(widget.geometry().adjusted(-4, -4, 4, 4))
    else:
        image = widget.grab()
    if popup is not None:
        popup.hide()
    if state in ("Pressed", "Button pressed", "Navigation pressed"):
        QTest.mouseRelease(target, Qt.LeftButton, pos=point + QPoint(1, 0))
    host.close()
    delete(host)
    app.processEvents()
    return image


def _sheet(path, dark, dpr, states, images):
    label = 148
    column = max(160, max(image.width() // dpr for image in images.values()) + 12)
    columns = max(map(len, states.values()))
    width = label + column * columns
    row_heights = {name: max(images[name, state].height() // dpr for state in values) + 36
                   for name, values in states.items()}
    image = QImage(width * dpr, sum(row_heights.values()) * dpr, QImage.Format_ARGB32)
    image.setDevicePixelRatio(dpr)
    image.fill(tokenColor("window", dark))
    font = QFont()
    font.setPixelSize(13)
    with QPainter(image) as painter:
        painter.setPen(tokenColor("text", dark))
        painter.setFont(font)
        top = 0
        for name, values in states.items():
            height = row_heights[name]
            painter.drawText(QRect(12, top, label - 16, height), Qt.AlignVCenter, name)
            for index, state in enumerate(values):
                left = label + index * column
                picture = images[name, state]
                w, h = picture.width() / dpr, picture.height() / dpr
                painter.drawText(QRect(left + 6, top + 2, column - 12, 26), Qt.AlignVCenter, state)
                painter.drawPixmap(QRectF(left + 6, top + 28, w, h), picture)
            painter.fillRect(0, top + height - 1, width, 1, tokenColor("divider", dark))
            top += height
    if not image.save(str(path)):
        raise RuntimeError(f"could not save {path}")


def main():
    """Write state captures, contact sheets, and a linked index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, palette in (("light", kestrelLightPalette), ("dark", kestrelDarkPalette)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            directory = OUTPUT / variant
            directory.mkdir(exist_ok=True)
            images, rows = {}, []
            states = STATES
            with offscreen(dpr) as app:
                app.setPalette(palette())
                for name, captures in states.items():
                    links = []
                    for state in captures:
                        capture = _capture(app, name, state)
                        filename = f"{name.lower()}_{state.lower().replace(' ', '_').replace('/', '_')}.png"
                        if not capture.save(str(directory / filename)):
                            raise RuntimeError(f"could not save {filename}")
                        images[name, state] = capture
                        links.append(f'<a href="{variant}/{filename}">{escape(state)}</a>')
                    rows.append(f'<tr><th scope="row">{escape(name)}</th><td>{" · ".join(links)}</td></tr>')
            sheet = f"sheet_{variant}.png"
            _sheet(OUTPUT / sheet, theme == "dark", dpr, states, images)
            sections.append(f'<section><h2>{theme.title()} {dpr}×</h2><a href="{sheet}">Contact sheet</a>'
                            f'<table>{"".join(rows)}</table></section>')
    (OUTPUT / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Kestrel document widgets</title>'
        '<style>body{font:16px system-ui;max-width:75rem;margin:2rem auto;padding:0 1rem}'
        'th,td{text-align:left;padding:.3rem .75rem}section{margin-block:2rem}</style>'
        '<h1>Kestrel document widgets</h1>' + "\n".join(sections) + "</html>\n", encoding="utf-8")


if __name__ == "__main__":
    main()
