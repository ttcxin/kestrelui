#!/usr/bin/env python3
"""Capture P4 range and container widgets on the in-process offscreen platform."""

from dataclasses import dataclass
from html import escape
import os
from pathlib import Path
from unittest.mock import patch

# Force headless operation when the gallery is run directly.
os.environ.pop("DISPLAY", None)
os.environ.pop("WAYLAND_DISPLAY", None)
os.environ["SDL_VIDEODRIVER"] = "offscreen"

from kiteui.core import QPoint, QRect, QRectF, Qt, delete, setAnimationsEnabled
from kiteui.core.animation import _AnimationDriver
from kiteui.gui import QFont, QIcon, QImage, QPainter, QPalette, QPixmap
from kiteui.gui.palette import kiteDarkPalette, kiteLightPalette
from kiteui.gui.tokens import tokenColor
from kiteui.test import QTest, offscreen
from kiteui.widgets import (
    QAbstractScrollArea, QAbstractSlider, QDial, QGroupBox, QProgressBar, QScrollArea,
    QScrollBar, QSlider, QSplitter, QStackedWidget, QStyle, QStyleOption, QStyleOptionFocusRect,
    QStylePainter, QTabBar, QTabWidget, QVBoxLayout, QWidget,
)


OUTPUT = Path("tmp/gallery/p4_ranges")
COLUMNS = (
    "Rest", "Hover", "Pressed", "Keyboard focus", "Disabled",
    "Vertical", "RTL", "Alternate", "Alternate 2", "Overflow / elided", "Icon / no text", "Empty",
)
STATES = (
    ("QAbstractSlider", {0: "Integer readout", 3: "Keyboard step", 4: "Disabled model", 7: "Inverted keys"}),
    ("QSlider", {0: "Half fill", 1: "Handle hover", 2: "Drag halo", 3: "Focus ring", 4: "Disabled",
                 5: "Vertical ticks", 6: "RTL", 7: "Inverted appearance", 8: "Both-side ticks", 11: "Minimum"}),
    ("QScrollBar", {0: "Rest thumb", 1: "Widened thumb", 2: "Dragging thumb", 3: "With focus policy",
                    4: "Disabled", 5: "Vertical", 6: "RTL", 7: "Large page", 11: "No scroll range"}),
    ("QAbstractScrollArea", {0: "Both bars", 1: "Bar hover", 2: "Bar drag", 4: "Disabled",
                             7: "Always off", 8: "Always on and corner"}),
    ("QScrollArea", {0: "Both bars", 1: "Bar hover", 2: "Bar drag", 3: "Focus reveals child", 4: "Disabled",
                     6: "RTL bars", 7: "Resizable child", 8: "Margins and corner", 11: "No child"}),
    ("QProgressBar", {0: "47 percent", 4: "Disabled", 5: "Vertical label", 6: "RTL",
                      7: "Busy at 0 ms", 8: "Busy at 700 ms", 9: "Custom format", 10: "Text hidden", 11: "Reset"}),
    ("QGroupBox", {0: "Framed title", 1: "Checkbox hover", 2: "Checkbox pressed", 3: "Checkbox focus",
                   4: "Disabled", 6: "RTL title", 7: "Checked", 8: "Unchecked", 9: "Flat frame", 11: "No title"}),
    ("QTabBar", {0: "Selected baseline", 1: "Close glyph on hover", 2: "Tab held", 3: "Tab focus",
                 4: "Disabled tab", 6: "RTL with close glyphs", 7: "Movable tabs", 8: "Non-expanding",
                 9: "Overflow and elision", 10: "Tab icon", 11: "No tabs"}),
    ("QTabWidget", {0: "First page", 1: "Hovered tab", 2: "Tab held", 3: "Keyboard selection", 4: "Disabled",
                    6: "RTL", 7: "Document mode", 8: "Corner widget", 9: "Overflow", 10: "Tab icon", 11: "No pages"}),
    ("QSplitter", {0: "Horizontal panes", 1: "Divider hover", 2: "Deferred resize preview",
                   3: "Divider focus", 4: "Disabled", 5: "Vertical panes", 6: "RTL", 7: "Collapsed first pane", 8: "Wide divider"}),
    ("QSplitterHandle", {0: "Invisible divider", 1: "Accent line", 2: "Held divider",
                         3: "Divider focus", 4: "Disabled",
                         5: "Vertical splitter divider"}),
    ("QStackedWidget", {0: "First page", 4: "Disabled", 7: "Second page", 8: "Third page", 11: "Empty stack"}),
    ("QDial", {0: "Open arc", 1: "Dial hover", 2: "Pressed dial", 3: "Focus ring", 4: "Disabled",
               7: "Wrapping", 8: "Notches", 11: "Minimum"}),
)


@dataclass
class _Sample:
    widget: QWidget
    target: QWidget | None = None
    point: QPoint | None = None
    capture: QWidget | None = None


class _Panel(QWidget):
    """A small labelled surface used as example page or pane content."""

    def __init__(self, text, parent=None, *, striped=False):
        super().__init__(parent)
        self._caption = text
        self._striped = striped

    def paintEvent(self, event):
        """Draw sample content in palette colors."""
        palette = self.palette()
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), palette.color(QPalette.Base))
            if self._striped:
                for y in range(14, self.height(), 24):
                    painter.fillRect(8, y, self.width() - 16, 1, palette.color(QPalette.Mid))
            painter.setPen(palette.color(QPalette.WindowText))
            painter.drawText(self.rect().adjusted(8, 5, -8, -4), Qt.AlignCenter, self._caption)
        if self.hasFocus():
            _draw_focus(self)


class _RangeReadout(QAbstractSlider):
    """Expose the abstract model through a small keyboard-driven readout."""

    def paintEvent(self, event):
        """Print the model value and its focus state."""
        with QPainter(self) as painter:
            painter.setPen(self.palette().color(QPalette.WindowText))
            painter.drawText(self.rect(), Qt.AlignCenter, f"Value {self.value()} / {self.maximum()}")
        if self.hasFocus():
            _draw_focus(self)


def _draw_focus(widget):
    option = QStyleOptionFocusRect()
    option.initFrom(widget)
    flags = QStyle.State_HasFocus | QStyle.State_KeyboardFocusChange
    if option.state & flags == flags:
        with QStylePainter(widget) as painter:
            painter.drawPrimitive(QStyle.PE_FrameFocusRect, option)


def _linear(host, name, column):
    classes = {"QAbstractSlider": _RangeReadout, "QSlider": QSlider, "QScrollBar": QScrollBar, "QDial": QDial}
    cls = classes[name]
    vertical = column == 5
    if cls in (QSlider, QScrollBar):
        w = cls(Qt.Vertical if vertical else Qt.Horizontal, host)
    else:
        w = cls(host)
    maximum = 0 if cls is QScrollBar and column == 11 else 100
    w.setRange(0, maximum)
    w.setValue(0 if column == 11 else 47)
    if cls is _RangeReadout:
        w.resize(176, 32)
        w.setInvertedControls(column == 7)
    elif cls is QSlider:
        if vertical or column == 8:
            w.setTickPosition(w.TicksBothSides)
            w.setTickInterval(10)
        w.setInvertedAppearance(column == 7)
        w.resize(44, 100) if vertical else w.resize(180, w.sizeHint().height())
    elif cls is QScrollBar:
        w.setPageStep(80 if column == 7 else 25)
        w.resize(12, 100) if vertical else w.resize(180, 12)
        if column == 3:
            w.setFocusPolicy(Qt.StrongFocus)
    else:
        w.resize(94, 94)
        w.setWrapping(column == 7)
        w.setNotchesVisible(column in (7, 8))
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    return _Sample(w)


def _scroll(host, name, column):
    true_scroll = name == "QScrollArea"
    w = (QScrollArea if true_scroll else QAbstractScrollArea)(host)
    w.resize(208, 104)
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    if column == 8:
        w.setViewportMargins(4, 4, 4, 4)
        w.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        w.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        w.setCornerWidget(_Panel(""))
    if true_scroll and column != 11:
        body = _Panel("Scrollable content" if column != 7 else "Fits the viewport", striped=True)
        body.resize(120, 68) if column == 7 else body.resize(285, 245)
        w.setWidget(body)
        if column == 7:
            w.setWidgetResizable(True)
        if column == 3:
            child = _Panel("Focused row", body)
            child.setFocusPolicy(Qt.StrongFocus)
            child.setGeometry(12, 176, 130, 30)
            child.show()
    elif not true_scroll:
        body = _Panel("Viewport", w.viewport(), striped=True)
        body.resize(195, 92)
        if column == 7:
            w.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            w.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        else:
            w.horizontalScrollBar().setRange(0, 150)
            w.verticalScrollBar().setRange(0, 180)
            w.horizontalScrollBar().setPageStep(50)
            w.verticalScrollBar().setPageStep(55)
    if column in (1, 2):
        return _Sample(w, w.verticalScrollBar())
    return _Sample(w)


def _progress(host, column):
    w = QProgressBar(host)
    w.setValue(47)
    if column == 5:
        w.setOrientation(Qt.Vertical)
        w.setTextDirection(w.BottomToTop)
        w.resize(32, 102)
    else:
        w.resize(180, 32)
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    if column in (7, 8):
        w.setRange(0, 0)
    if column == 9:
        w.setFormat("%v / %m")
    if column == 10:
        w.setTextVisible(False)
    if column == 11:
        w.reset()
    return _Sample(w)


def _group(host, column):
    w = QGroupBox("&Options" if column != 11 else "", host)
    w.resize(198, 94)
    w.setCheckable(column in (1, 2, 3, 4, 6, 7, 8))
    if column in (6, 9):
        w.setAlignment(Qt.AlignHCenter)
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    if column == 8:
        w.setChecked(False)
    if column == 9:
        w.setFlat(True)
    layout = QVBoxLayout(w)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(_Panel("Group contents"))
    return _Sample(w)


def _tabs(host, name, column):
    w = (QTabWidget if name == "QTabWidget" else QTabBar)(host)
    wid = isinstance(w, QTabWidget)
    w.resize(228, 104 if wid else 34)
    bar = w.tabBar() if wid else w
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    bar.setTabsClosable(column in (1, 6, 7))
    bar.setMovable(column == 7)
    bar.setExpanding(column != 8)
    if wid and column == 7:
        w.setDocumentMode(True)
    if wid and column == 8:
        corner = _Panel("+")
        corner.setFixedWidth(26)
        w.setCornerWidget(corner)
    if column == 11:
        return _Sample(w)
    titles = ["Overview", "Activity", "Files"]
    if column == 9:
        titles = ["Source files and generated documents", "Activity", "Files", "Settings", "Archive"]
    if column == 8 and not wid:
        titles = ["A", "B"]
    for i, title in enumerate(titles):
        args = [title]
        if column == 10 and i == 0:
            icon = w.style().standardIcon(QStyle.SP_FileIcon)
            if icon.isNull():
                image = QPixmap(12, 12)
                image.fill(Qt.transparent)
                with QPainter(image) as painter:
                    painter.fillRect(QRect(2, 2, 8, 8), w.palette().color(QPalette.Highlight))
                icon = QIcon(image)
            args.insert(0, icon)
        if wid:
            args.insert(0, _Panel(title if column != 9 else "Tab page"))
        w.addTab(*args)
    if column == 4 and not wid:
        bar.setTabEnabled(1, False)
    return _Sample(w, bar)


def _splitter(host, name, column):
    axis = Qt.Vertical if column == 5 else Qt.Horizontal
    w = QSplitter(axis, host)
    w.resize(216, 104)
    w.addWidget(_Panel("Pane A"))
    w.addWidget(_Panel("Pane B"))
    if column == 6:
        w.setLayoutDirection(Qt.RightToLeft)
    if column == 8:
        w.setHandleWidth(12)
    if column == 7:
        w.setSizes([0, 210])
    elif axis == Qt.Vertical:
        w.setSizes([44, 54])
    else:
        w.setSizes([86, 124])
    if name == "QSplitter" and column == 2:
        w.setOpaqueResize(False)
    handle = w.handle(1)
    if column == 3:
        handle.setFocusPolicy(Qt.StrongFocus)
    return _Sample(w, handle, capture=handle if name == "QSplitterHandle" else None)


def _stack(host, column):
    w = QStackedWidget(host)
    w.resize(186, 78)
    if column != 11:
        for title in ("Summary", "Activity", "Preferences"):
            w.addWidget(_Panel(title))
        w.setCurrentIndex({7: 1, 8: 2}.get(column, 0))
    return _Sample(w)


def _build(host, name, column):
    if name in ("QAbstractSlider", "QSlider", "QScrollBar", "QDial"):
        return _linear(host, name, column)
    if name in ("QAbstractScrollArea", "QScrollArea"):
        return _scroll(host, name, column)
    if name == "QProgressBar":
        return _progress(host, column)
    if name == "QGroupBox":
        return _group(host, column)
    if name in ("QTabBar", "QTabWidget"):
        return _tabs(host, name, column)
    if name in ("QSplitter", "QSplitterHandle"):
        return _splitter(host, name, column)
    return _stack(host, column)


def _target_point(sample, name, column):
    w = sample.target or sample.widget
    if isinstance(w, (QSlider, QScrollBar)):
        return w, w._handle_rect().center()
    if isinstance(w, QGroupBox):
        return w, w._title_rect().topLeft() + QPoint(8, 8)
    if isinstance(w, QTabBar):
        return w, w.tabRect(1).center()
    if name == "QDial":
        return w, QPoint(24, 32)
    return w, sample.point or w.rect().center()


def _grab_keyboard_focus(widget):
    # Focus was reached through QTest Tab. Supply the style flag until the
    # kernel's keyboard focus reason tracking lands on this branch.
    init_from = QStyleOption.initFrom

    def _keyboard_focus(option, source):
        init_from(option, source)
        if option.state & QStyle.State_HasFocus:
            option.state |= QStyle.State_KeyboardFocusChange

    with patch.object(QStyleOption, "initFrom", _keyboard_focus):
        return widget.grab()


def _capture(app, name, column):
    clock = [0.0]
    driver = _AnimationDriver.instance()
    busy = name == "QProgressBar" and column in (7, 8)
    if busy:
        driver.setClock(lambda: clock[0])
        setAnimationsEnabled(True)
    host = QWidget()
    host.resize(265, 130)
    # A keyboard stop before the sample allows focus to be entered through QTest.
    sentinel = QWidget(host)
    sentinel.setFocusPolicy(Qt.StrongFocus)
    sentinel.setGeometry(254, 0, 1, 1)
    sample = _build(host, name, column)
    sample.widget.move(12, 12)
    if column == 4 and name != "QTabBar":
        sample.widget.setEnabled(False)
    host.show()
    QTest.qWait(0)
    target, point = _target_point(sample, name, column)
    if column in (1, 2):
        QTest.mouseMove(target, point)
    if column == 2:
        QTest.mousePress(target, pos=point)
        if name == "QSplitter":
            QTest.mouseMove(target, point + QPoint(34, 0))
    if column == 3:
        QTest.keyClick(host, Qt.Key_Tab)
        if name in ("QAbstractSlider", "QTabWidget"):
            QTest.keyClick(host, Qt.Key_Right)
        if name == "QScrollArea":
            QTest.keyClick(host, Qt.Key_Tab)
    if busy and column == 8:
        clock[0] = 0.7
        driver._tick()
    try:
        capture = sample.capture or sample.widget
        picture = _grab_keyboard_focus(capture) if column == 3 else capture.grab()
    finally:
        if column == 2:
            QTest.mouseRelease(target, pos=point)
        host.close()
        delete(host)
        app.processEvents()
        if busy:
            driver.setClock(None)
            setAnimationsEnabled(False)
    return picture


def _save_sheet(path, dark, dpr, pictures):
    label_width, column_width, row_height, header_height = 140, 248, 133, 48
    width = label_width + len(COLUMNS) * column_width
    height = header_height + len(STATES) * row_height
    canvas = QImage(width * dpr, height * dpr, QImage.Format_ARGB32)
    canvas.setDevicePixelRatio(dpr)
    canvas.fill(tokenColor("window", dark))
    title_font = QFont()
    title_font.setPixelSize(14)
    title_font.setWeight(QFont.DemiBold)
    caption_font = QFont()
    caption_font.setPixelSize(12)
    text, divider = tokenColor("text", dark), tokenColor("divider", dark)
    secondary = tokenColor("text-secondary", dark)
    with QPainter(canvas) as painter:
        painter.setFont(title_font)
        painter.setPen(text)
        painter.drawText(QRect(10, 0, label_width - 12, header_height),
                         Qt.AlignVCenter, "Range controls")
        for column, title in enumerate(COLUMNS):
            x = label_width + column * column_width
            painter.drawText(QRect(x + 10, 0, column_width - 20, header_height),
                             Qt.AlignVCenter, title)
        for row, (name, columns) in enumerate(STATES):
            y = header_height + row * row_height
            painter.setFont(title_font)
            painter.setPen(text)
            painter.fillRect(0, y, width, 1, divider)
            painter.drawText(QRect(10, y, label_width - 12, row_height), Qt.AlignVCenter, name)
            for column, label in columns.items():
                x = label_width + column * column_width
                picture = pictures[row, column]
                pw, ph = picture.width() / dpr, picture.height() / dpr
                target = QRectF(x + (column_width - pw) / 2, y + (106 - ph) / 2 + 4, pw, ph)
                painter.drawPixmap(target, picture)
                painter.setFont(caption_font)
                painter.setPen(secondary)
                painter.drawText(QRect(x + 8, y + 110, column_width - 16, 21),
                                 Qt.AlignHCenter | Qt.AlignVCenter, label)
    if not canvas.save(str(path)):
        raise RuntimeError(f"cannot save {path}")


def main():
    """Save the individual captures, four contact sheets, and the HTML index."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for theme, dark in (("light", False), ("dark", True)):
        for dpr in (1, 2):
            variant = f"{theme}_{dpr}x"
            directory = OUTPUT / variant
            directory.mkdir(exist_ok=True)
            pictures = {}
            rows = []
            with offscreen(dpr=dpr) as app:
                app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
                for row, (name, columns) in enumerate(STATES):
                    links = []
                    for column, label in columns.items():
                        picture = _capture(app, name, column)
                        pictures[row, column] = picture
                        filename = f"{name.lower()}_{column:02d}.png"
                        if not picture.save(str(directory / filename)):
                            raise RuntimeError(f"cannot save {variant}/{filename}")
                        links.append(f'<a href="{variant}/{filename}">{escape(label)}</a>')
                    rows.append(f'<tr><th scope="row">{name}</th><td>{" · ".join(links)}</td></tr>')
                sheet = f"sheet_{variant}.png"
                _save_sheet(OUTPUT / sheet, dark, dpr, pictures)
            sections.append(f'<section><h2>{theme.title()} {dpr}×</h2><p><a href="{sheet}">Contact sheet</a></p>'
                            f'<table>{"".join(rows)}</table></section>')
    page = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Kite range controls</title>
<style>
body { font: 16px system-ui, sans-serif; margin: 2rem auto; padding: 0 1rem; max-width: 70rem; }
th, td { text-align: left; padding: .25rem .6rem; vertical-align: top; }
h2 { margin-top: 2rem; }
</style>
<h1>Kite range controls</h1>
<p>Each contact sheet shows the controls at one theme and pixel density. The links open the original widget captures.</p>
""" + "\n".join(sections) + "\n</html>\n"
    (OUTPUT / "index.html").write_text(page, encoding="utf-8")
    print(f"Wrote the gallery to {OUTPUT}")


if __name__ == "__main__":
    main()
