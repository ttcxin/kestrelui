"""Kite pixels, busy animation, and label formatting under the offscreen style."""

from itertools import product

import pytest

from kiteui.core import QPoint, Qt, setAnimationsEnabled
from kiteui.core.animation import _AnimationDriver
from kiteui.gui import QPalette
from kiteui.gui.tokens import tokenColor
from kiteui.test import QSignalSpy, QTest
from kiteui.widgets import (
    QDial, QGroupBox, QProgressBar, QScrollBar, QSlider, QSplitter,
    QStyle, QStyleOption, QTabBar, QWidget,
)


@pytest.mark.parametrize("bounds,value,expected", [
    ((0, 200), 50, ("25%", "50/200", "25 50 200")),
    ((10, 30), 15, ("25%", "15/20", "25 15 20")),
    ((-20, 20), -10, ("25%", "-10/40", "25 -10 40")),
    ((4, 4), 4, ("100%", "4/0", "100 4 0")),
    ((-8, -4), -4, ("100%", "-4/4", "100 -4 4")),
    ((0, 99), 33, ("33%", "33/99", "33 33 99")),
    ((100, 400), 100, ("0%", "100/300", "0 100 300")),
    ((0, 0), 1000, ("", "", "")),
])
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
def test_progress_formats_and_range_reset(offscreen, bounds, value, expected, orientation):
    progress = QProgressBar()
    progress.setOrientation(orientation)
    progress.setRange(*bounds)
    assert progress.text() == ""
    spy = QSignalSpy(progress.valueChanged)
    progress.setValue(value)
    progress.setValue(value)
    assert spy == [[value]]
    assert progress.text() == expected[0]
    progress.setFormat("%v/%m")
    assert progress.text() == expected[1]
    progress.setFormat("%p %v %m")
    assert progress.text() == expected[2]
    progress.reset()
    assert progress.value() == bounds[0] - 1
    assert progress.text() == "" and spy == [[value]]


@pytest.mark.parametrize("invert,orient,direction", tuple(product(
    [False, True], [Qt.Horizontal, Qt.Vertical], [Qt.LeftToRight, Qt.RightToLeft],
)))
def test_progress_chunk_uses_appearance_direction(offscreen, invert, orient, direction):
    bar = QProgressBar()
    bar.setOrientation(orient)
    bar.setTextVisible(False)
    bar.setLayoutDirection(direction)
    bar.setInvertedAppearance(invert)
    horizontal = orient == Qt.Horizontal
    bar.resize(160, 32) if horizontal else bar.resize(32, 160)
    bar.setValue(25)
    bar.show()
    image = bar.grab().toImage()
    points = ((8, 16), (151, 16)) if horizontal else ((16, 8), (16, 151))
    pixels = [image.pixelColor(*point).name() for point in points]
    high_side = invert ^ (direction == Qt.RightToLeft if horizontal else True)
    expected = [tokenColor("accent").name(), tokenColor("surface-sunken").name()]
    assert pixels == (expected[::-1] if high_side else expected)


def test_progress_injected_clock_moves_busy_chunk_and_disabled_uses_static_frame(offscreen):
    clock = [0.0]
    driver = _AnimationDriver.instance()
    driver.setClock(lambda: clock[0])
    setAnimationsEnabled(True)
    bar = QProgressBar()
    bar.resize(180, 32)
    bar.setRange(0, 0)
    try:
        bar.show()
        assert bar.text() == ""
        initial = bar.grab().toImage()
        clock[0] = 0.7
        driver._tick()
        later = bar.grab().toImage()
        accent = tokenColor("accent").name()
        assert initial.pixelColor(10, 16).name() == accent
        assert later.pixelColor(10, 16).name() != accent
        assert later.pixelColor(80, 16).name() == accent
        clock[0] = 1.4
        driver._tick()
        assert bar.grab().toImage().pixelColor(10, 16).name() == accent
        offscreen.setEffectEnabled(Qt.UI_General, False)
        assert bar.grab().toImage().pixelColor(10, 16).name() == accent
    finally:
        bar.hide()
        driver.setClock(None)
        setAnimationsEnabled(False)


def test_progress_visibility_controls_text_ink(offscreen):
    bar = QProgressBar()
    bar.resize(160, 32)
    bar.setValue(50)
    bar.show()
    shown = bar.grab().toImage()
    pen = tokenColor("text-secondary").name()
    assert pen in _colors(shown, bar.rect())
    bar.setTextVisible(False)
    hidden = bar.grab().toImage()
    assert pen not in _colors(hidden, bar.rect())
    assert bar.text() == "50%"


def _colors(image, rect):
    return {image.pixelColor(x, y).name()
            for y in range(rect.y(), rect.bottom() + 1)
            for x in range(rect.x(), rect.right() + 1)}


@pytest.mark.parametrize("orientation,inverted", tuple(product([Qt.Horizontal, Qt.Vertical], [False, True])))
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_slider_accent_on_minimum_side(offscreen, orientation, inverted, direction):
    slider = QSlider(orientation)
    horizontal = orientation == Qt.Horizontal
    slider.setLayoutDirection(direction)
    slider.setInvertedAppearance(inverted)
    slider.resize(160, 32) if horizontal else slider.resize(32, 160)
    slider.setRange(0, 100)
    slider.setValue(50)
    slider.show()
    image = slider.grab().toImage()
    points = ((25, 16), (135, 16)) if horizontal else ((16, 25), (16, 135))
    colors = [image.pixelColor(*p).name() for p in points]
    low_side_at_end = inverted ^ (direction == Qt.RightToLeft if horizontal else True)
    expected = [tokenColor("accent").name(), tokenColor("surface-sunken").name()]
    assert colors == (expected[::-1] if low_side_at_end else expected)


@pytest.mark.parametrize("axis", [Qt.Horizontal, Qt.Vertical])
def test_scrollbar_rest_hover_and_drag_tokens(offscreen, axis):
    bar = QScrollBar(axis)
    horizontal = axis == Qt.Horizontal
    bar.resize(200, 12) if horizontal else bar.resize(12, 200)
    bar.setRange(0, 1000)
    bar.setPageStep(100)
    bar.show()
    point = QPoint(12, 6) if horizontal else QPoint(6, 12)
    text = tokenColor("text").getRgb()[:3]
    window = tokenColor("window").getRgb()[:3]
    track = tokenColor("surface-sunken").getRgb()[:3]

    def matches(bg, alpha):
        actual = bar.grab().toImage().pixelColor(point).getRgb()[:3]
        expected = [round(t * alpha + b * (1 - alpha)) for t, b in zip(text, bg)]
        assert all(abs(a - e) <= 3 for a, e in zip(actual, expected))

    matches(window, 0.28)
    QTest.mouseMove(bar, point)
    matches(track, 0.40)
    QTest.mousePress(bar, pos=point)
    matches(track, 0.52)
    QTest.mouseRelease(bar, pos=point)


@pytest.mark.parametrize("flat", [False, True])
def test_group_box_uses_divider_below_title(offscreen, flat):
    box = QGroupBox("&Options")
    box.resize(230, 110)
    box.setFlat(flat)
    box.show()
    image = box.grab().toImage()
    divider = tokenColor("divider").name()
    assert box.contentsRect().top() == box._frame_top() + 12
    assert image.pixelColor(115, box._frame_top()).name() == divider
    assert (image.pixelColor(115, 109).name() == divider) is (not flat)


def test_tabs_style_selected_indicator_text_and_hover_close(offscreen):
    bar = QTabBar()
    bar.resize(300, 34)
    bar.addTab("Selected")
    bar.addTab("Other tabs")
    bar.setTabsClosable(True)
    bar.show()
    rest = bar.grab().toImage()
    assert rest.pixelColor(bar.tabRect(0).center().x(), bar.height() - 1).name() == tokenColor("accent").name()
    inactive = bar.tabRect(1).adjusted(0, 0, -24, 0)
    assert tokenColor("text-secondary").name() in _colors(rest, inactive)
    close = bar._close_rect(1)
    assert _colors(rest, close) == {bar.palette().color(QPalette.Window).name()}
    QTest.mouseMove(bar, bar.tabRect(1).center())
    hovered = bar.grab().toImage()
    assert len(_colors(hovered, close)) > 2


@pytest.mark.parametrize("control", [QSlider, QScrollBar, QDial, QGroupBox, QTabBar, QSplitter])
def test_focus_ring_requires_both_keyboard_and_focus_flags(offscreen, monkeypatch, control):
    host = QWidget()
    host.resize(260, 160)
    sentinel = QWidget(host)
    sentinel.setFocusPolicy(Qt.StrongFocus)
    sentinel.setGeometry(1, 1, 1, 1)
    if control in (QSlider, QScrollBar):
        widget = control(Qt.Horizontal, host)
    else:
        widget = control(host)
    widget.setGeometry(12, 20, 230, 100)
    target = widget
    if control == QGroupBox:
        widget.setTitle("&Options")
        widget.setCheckable(True)
    elif control == QTabBar:
        widget.resize(230, 34)
        widget.addTab("Selected")
        widget.addTab("Other")
    elif control == QSplitter:
        widget.addWidget(QWidget())
        widget.addWidget(QWidget())
        target = widget.handle(1)
    target.setFocusPolicy(Qt.StrongFocus)
    host.show()
    QTest.qWait(0)
    assert sentinel.hasFocus()
    QTest.keyClick(host, Qt.Key_Tab)
    assert target.hasFocus()

    focused = QStyle.State_HasFocus
    keyboard = QStyle.State_KeyboardFocusChange
    flags = QStyle.State_None
    init_from = QStyleOption.initFrom

    def set_focus_flags(option):
        option.state = (option.state & ~(focused | keyboard)) | flags

    def initialize(option, source):
        init_from(option, source)
        if source is target:
            set_focus_flags(option)

    monkeypatch.setattr(QStyleOption, "initFrom", initialize)
    if control == QTabBar:
        init_tab = widget.initStyleOption

        def initialize_tab(option, index):
            init_tab(option, index)
            if index == widget.currentIndex():
                set_focus_flags(option)

        monkeypatch.setattr(widget, "initStyleOption", initialize_tab)

    baseline = bytes(widget.grab().toImage().constBits())
    flags = keyboard
    assert bytes(widget.grab().toImage().constBits()) == baseline
    flags = focused
    assert bytes(widget.grab().toImage().constBits()) == baseline
    flags = focused | keyboard
    assert bytes(widget.grab().toImage().constBits()) != baseline
