"""Capture stylesheet controls in all four themes at two device pixel ratios."""

from hashlib import sha256
from html import escape
import os
from pathlib import Path
import sys
from time import perf_counter

os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"
os.environ["KESTRELUI_ANIMATIONS"] = "0"

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.theme_switcher import THEMES, apply_theme, build_showcase, sample
from kestrelui.core import QDate, QPoint, QRect, Qt, delete
from kestrelui.gui import QColor, QIcon, QPainter, QPixmap
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QMenu, QStyle, QStyleOptionComboBox, QStyleOptionSlider, QWidget
from tools.gallery import p9_qss_core

OUTPUT = Path(__file__).resolve().parents[2] / "tmp" / "gallery" / "p9_qss_controls"
STATES = ("Rest", "Hover", "Pressed", "Focused", "Disabled", "Unchecked", "Checked",
          "Partial", "Selected", "Open", "RTL", "Long text", "Icon", "Read-only", "Busy")
ROWS = (
    ("QCheckBox", (180, 42), ("Hover", "Pressed", "Focused", "Disabled", "Unchecked", "Checked",
                               "Partial", "RTL", "Long text", "Icon")),
    ("QRadioButton", (180, 42), ("Hover", "Pressed", "Focused", "Disabled", "Unchecked",
                                 "Checked", "RTL")),
    ("QComboBox", (180, 42), ("Hover", "Pressed", "Focused", "Disabled", "Open", "RTL", "Long text", "Icon")),
    ("QComboBox editable", (180, 42), ("Hover", "Focused", "Disabled", "Open", "RTL", "Read-only")),
    ("QSpinBox", (180, 42), ("Hover", "Pressed", "Focused", "Disabled", "RTL", "Read-only")),
    ("QDoubleSpinBox", (180, 42), ("Hover", "Pressed", "Focused", "Disabled", "RTL", "Read-only")),
    ("QDateTimeEdit", (195, 42), ("Hover", "Pressed", "Focused", "RTL", "Read-only")),
    ("QDateEdit", (180, 42), ("Hover", "Focused", "Disabled", "Open", "RTL", "Read-only")),
    ("QSlider", (195, 42), ("Hover", "Pressed", "Focused", "Disabled", "RTL")),
    ("QSlider vertical", (50, 138), ("Hover", "Pressed", "Focused", "Disabled")),
    ("QScrollBar", (185, 18), ("Hover", "Pressed", "Disabled", "RTL")),
    ("QScrollBar vertical", (18, 138), ("Hover", "Pressed", "Disabled")),
    ("QProgressBar", (195, 34), ("RTL", "Busy")),
    ("QTabWidget", (195, 110), ("Hover", "Pressed", "Focused", "Disabled", "Selected", "RTL", "Long text")),
    ("QTabBar", (195, 45), ("Hover", "Pressed", "Focused", "Disabled", "Selected", "RTL", "Icon")),
    ("QHeaderView", (195, 116), ("Hover", "Pressed", "Disabled", "RTL")),
    ("QListView", (195, 126), ("Hover", "Focused", "Disabled", "Selected", "RTL")),
    ("QTreeView", (195, 144), ("Hover", "Focused", "Disabled", "Selected", "Open", "RTL")),
    ("QTableView", (195, 135), ("Hover", "Focused", "Disabled", "Selected", "RTL")),
    ("QColumnView", (195, 124), ("Hover", "Focused", "Disabled", "Selected", "RTL")),
    ("QMenu", (195, 148), ("Hover", "Pressed", "Selected", "Open", "RTL")),
    ("QMenuBar", (195, 35), ("Hover", "Pressed", "Open", "RTL")),
    ("QToolBar", (195, 48), ("Hover", "Pressed", "Disabled", "RTL")),
    ("QToolButton", (75, 42), ("Hover", "Pressed", "Focused", "Disabled", "Open", "RTL", "Icon")),
    ("QDockWidget", (195, 74), ("Hover", "Pressed", "Disabled", "RTL", "Long text")),
    ("QToolBox", (195, 118), ("Hover", "Pressed", "Disabled", "Selected", "RTL")),
    ("QPushButton", (195, 42), ("Hover", "Focused", "Disabled", "Open", "RTL", "Icon")),
    ("QSizeGrip", (26, 26), ("RTL",)),
    ("QSplitter", (195, 42), ("Hover", "Pressed", "RTL")),
    ("QCalendarWidget", (260, 235), ("Focused", "Disabled", "Selected", "Open", "RTL")),
    ("QDial", (93, 93), ("Pressed", "Focused", "Disabled")),
    ("QLCDNumber", (126, 42), ("Disabled", "RTL")),
    ("QRubberBand", (96, 36), ()),
    ("QAbstractScrollArea", (195, 64), ("RTL",)),
)


def _save(pixmap, target):
    if not pixmap.save(str(target), "PNG"):
        raise RuntimeError(f"Could not save {target}")


def _combine(first, second):
    ratio = first.devicePixelRatio()
    output = QPixmap(max(first.width(), second.width()), first.height() + second.height())
    output.setDevicePixelRatio(ratio)
    output.fill(Qt.transparent)
    with QPainter(output) as painter:
        painter.drawPixmap(QPoint(), first)
        painter.drawPixmap(QPoint(0, round(first.height() / ratio)), second)
    return output


def _target(widget, label):
    if label == "QHeaderView":
        view = widget.horizontalHeader().viewport()
        return view, QPoint(24, 8)
    if label in ("QListView", "QTreeView", "QTableView"):
        view = widget.viewport()
        return view, QPoint(32, min(34, view.height() - 1))
    if label == "QTabWidget":
        return widget.tabBar(), widget.tabBar().tabRect(1).center()
    if label == "QTabBar":
        return widget, widget.tabRect(1).center()
    if label == "QSplitter":
        return widget.handle(1), widget.handle(1).rect().center()
    if label == "QDockWidget":
        return widget._close_button, widget._close_button.rect().center()
    if label == "QToolBar":
        child = widget.widgetForAction(widget.actions()[0])
        return child, child.rect().center()
    if label == "QToolBox":
        child = widget._pages[1].header
        return child, child.rect().center()
    if label.startswith(("QSlider", "QScrollBar")):
        option = QStyleOptionSlider()
        widget.initStyleOption(option)
        scroll = label.startswith("QScrollBar")
        slot = widget.style().subControlRect(SC[scroll][0], option, SC[scroll][1], widget)
        return widget, slot.center()
    if label in ("QSpinBox", "QDoubleSpinBox", "QDateTimeEdit", "QDateEdit"):
        return widget, QPoint(widget.width() - 8, 9)
    if label == "QMenu":
        return widget, widget.actionGeometry(widget.actions()[1]).center()
    if label == "QMenuBar":
        return widget, widget.actionGeometry(widget.actions()[0]).center()
    if label.startswith("QComboBox"):
        option = QStyleOptionComboBox()
        widget.initStyleOption(option)
        rect = widget.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxArrow, widget)
        return widget, rect.center()
    if label == "QToolButton":
        return widget, QPoint(widget.width() - 4, widget.height() // 2)
    return widget, widget.rect().center()


SC = {False: (QStyle.CC_Slider, QStyle.SC_SliderHandle),
      True: (QStyle.CC_ScrollBar, QStyle.SC_ScrollBarSlider)}


def _configure(widget, label, state):
    if label == "QCalendarWidget":
        widget.setSelectedDate(QDate(2026, 12, 9))
    if state == "RTL":
        widget.setLayoutDirection(Qt.RightToLeft)
    if state == "Disabled":
        widget.setEnabled(False)
    if state in ("Checked", "Unchecked"):
        widget.setChecked(state == "Checked")
    if state == "Partial":
        widget.setCheckState(Qt.PartiallyChecked)
    if state == "Read-only":
        editor = widget.lineEdit() if label.startswith("QComboBox") else widget
        editor.setReadOnly(True)
    if state == "Busy":
        widget.setRange(0, 0)
    if state == "Long text":
        title = "A long label for the current document and its edit history"
        if label == "QCheckBox":
            widget.setText(title)
        elif label.startswith("QComboBox"):
            widget.setItemText(0, title)
        elif label == "QTabWidget":
            widget.setTabText(0, title)
        elif label == "QDockWidget":
            widget.setWindowTitle(title)
    if state == "Icon":
        icon = p9_qss_core._sample_icon(p9_qss_core.THEMES["dark"])
        if label == "QTabBar":
            widget.setTabIcon(0, icon)
        elif label.startswith("QComboBox"):
            widget.setItemIcon(0, icon)
        else:
            if label == "QToolButton":
                widget.setObjectName("")
                widget.setArrowType(Qt.NoArrow)
            widget.setIcon(icon)


def _capture(app, label, width, height, state):
    host = QWidget()
    host.resize(width + 16, height + 16)
    start = QWidget(host)
    start.setGeometry(1, 1, 2, 2)
    start.setFocusPolicy(Qt.StrongFocus)
    widget = sample(label)
    owner = widget.parentWidget()
    if not isinstance(widget, QMenu):
        widget.setParent(host)
        widget.setGeometry(8, 8, width, height)
    else:
        widget.setParent(host, Qt.Popup | Qt.FramelessWindowHint)
    _configure(widget, label, state)
    host.show()
    app.processEvents()
    QTest.mouseMove(host, QPoint(2, host.height() - 2))
    if label == "QMenu":
        widget.popup(host.mapToGlobal(QPoint(8, 8)))
    target, pos = _target(widget, label)
    if state in ("Hover", "Pressed", "Open") or state == "Selected" and label in (
            "QTabBar", "QTabWidget", "QListView", "QTreeView", "QTableView"):
        QTest.mouseMove(target, pos=pos)
    if state == "Pressed":
        QTest.mousePress(target, pos=pos)
    if state == "Focused":
        start.setFocus()
        QTest.keyClick(start, Qt.Key_Tab)
    if state == "Selected":
        if label == "QMenu":
            QTest.keyClick(widget, Qt.Key_Down)
        elif label == "QCalendarWidget":
            widget.setFocus()
            QTest.keyClick(widget, Qt.Key_Right)
        elif label == "QColumnView":
            widget.setFocus()
            QTest.keyClick(widget, Qt.Key_Down)
        else:
            QTest.mouseClick(target, pos=pos)
    if state == "Open":
        if label == "QMenu":
            QTest.mouseClick(widget, pos=widget.actionGeometry(widget.actions()[3]).center())
        elif label == "QCalendarWidget":
            QTest.mouseClick(widget.findChild(QWidget, "qt_calendar_monthbutton"))
        elif label == "QTreeView":
            QTest.keyClick(widget, Qt.Key_Left)
        else:
            QTest.mouseClick(target, pos=pos)
    app.processEvents()
    popup = app.activePopupWidget()
    if label == "QHeaderView":
        pixmap = widget.horizontalHeader().grab()
    elif state == "Focused":
        pixmap = host.grab(widget.geometry().adjusted(-3, -3, 3, 3))
    else:
        pixmap = widget.grab()
    if popup is not None and popup is not widget:
        pixmap = _combine(pixmap, popup.grab())
    if state == "Pressed":
        QTest.mouseRelease(target, pos=pos)
    if popup is not None and not popup._deleted:
        popup.close()
    delete(host)
    if owner is not None:
        delete(owner)
    return pixmap


def _contact(app, theme, dpr):
    names = []
    captures = {}
    widths = [102] + [143] * len(STATES)
    row_h = [30]
    for label, (width, height), states in ROWS:
        key = label.replace(" ", "_").lower()
        captures[label] = {}
        for state in ("Rest", *states):
            image = _capture(app, label, width, height, state)
            filename = f"{theme}_{dpr}x_{key}_{state.lower().replace(' ', '_')}.png"
            _save(image, OUTPUT / filename)
            captures[label][state] = image, filename
        row_h.append(min(245, max(round(img.height() / dpr) for img, _ in captures[label].values())) + 12)
    contact = QPixmap(sum(widths) * dpr, sum(row_h) * dpr)
    contact.setDevicePixelRatio(dpr)
    contact.fill(QColor("#eef1f4"))
    with QPainter(contact) as painter:
        painter.setPen(QColor("#1c2530"))
        for column, state in enumerate(STATES, start=1):
            painter.drawText(QRect(sum(widths[:column]), 0, widths[column], row_h[0]), Qt.AlignCenter, state)
        y = row_h[0]
        for row, (label, _, _) in enumerate(ROWS, start=1):
            painter.drawText(QRect(5, y, widths[0] - 10, row_h[row]), Qt.AlignLeft | Qt.AlignVCenter, label)
            links = []
            for column, state in enumerate(STATES, start=1):
                if state not in captures[label]:
                    links.append("<td></td>")
                    continue
                image, name = captures[label][state]
                x = sum(widths[:column])
                size = image.size().scaled(QRect(0, 0, (widths[column] - 8) * dpr,
                                                  (row_h[row] - 8) * dpr).size(), Qt.KeepAspectRatio)
                w, h = round(size.width() / dpr), round(size.height() / dpr)
                painter.drawPixmap(QRect(x + (widths[column] - w) // 2, y + (row_h[row] - h) // 2, w, h), image)
                links.append(f'<td><a href="{name}">{state}</a></td>')
            y += row_h[row]
            names.append(f"<tr><th>{escape(label)}</th>{''.join(links)}</tr>")
    contact_name = f"sheet_{theme}_{dpr}x.png"
    _save(contact, OUTPUT / contact_name)
    return contact_name, names


def main():
    """Write per-state grabs, contact sheets, and the gallery index."""
    begin = perf_counter()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    parts = [
        '<!doctype html><meta charset="utf-8"><title>Stylesheet controls</title>',
        '<style>body{font:15px system-ui;margin:24px}table{border-spacing:10px 4px}'
        'th{text-align:left}.scroll{overflow:auto}img{max-width:none}</style>',
        '<h1>Stylesheet controls</h1><p><a href="core/index.html">Core button and form review</a></p>',
    ]
    for theme, key in zip(THEMES, ("light", "dark", "kestrel_midnight", "paper")):
        for dpr in (1, 2):
            with offscreen(dpr) as app:
                apply_theme(app, theme)
                showcase, _ = build_showcase(app, theme)
                showcase.show()
                app.processEvents()
                preview = f"showcase_{key}_{dpr}x.png"
                _save(showcase.grab(), OUTPUT / preview)
                delete(showcase)
                contact, rows = _contact(app, key, dpr)
                title = f"{theme} at {dpr}×"
                parts.append(f'<h2>{title}</h2><p><a href="{preview}">Showcase</a></p>'
                             f'<div class="scroll"><a href="{contact}"><img src="{contact}" '
                             f'alt="{title} contact sheet" width="1600"></a></div>'
                             f'<table>{"".join(rows)}</table>')
    p9_qss_core.OUTPUT = OUTPUT / "core"
    p9_qss_core.main()
    for theme in ("light", "dark"):
        for dpr in (1, 2):
            for widget in ("QPushButton", "QToolButton"):
                files = list((OUTPUT / "core").glob(f"*{theme}*{dpr}x*{widget}*.png"))
                states = [p for p in files if p.stem.endswith(("_rest", "_hover", "_pressed"))]
                assert len(states) == 3 and len({sha256(p.read_bytes()).digest() for p in states}) == 3
    (OUTPUT / "index.html").write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {OUTPUT} in {perf_counter() - begin:.2f} s")


if __name__ == "__main__":
    main()
