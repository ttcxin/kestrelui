"""Verify P4 focus, chrome and mnemonics through the presented window frame."""

import pytest

from kestrelui.core import QPoint, QRect, Qt
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow, offscreen_fixture  # noqa: F401
from kestrelui.widgets import (
    QAbstractScrollArea, QAbstractSpinBox, QCheckBox, QComboBox, QDial, QDoubleSpinBox,
    QFrame, QGroupBox, QLineEdit, QMainWindow, QPlainTextEdit, QPushButton, QRadioButton,
    QScrollArea, QScrollBar, QSlider, QSpinBox, QSplitter, QStyle, QStyleOptionGroupBox,
    QTabBar, QTabWidget, QTextEdit, QToolButton,
    QWidget,
)
from kestrelui.widgets.style.kestrel import _base


def _host():
    host = QWidget()
    host.resize(240, 160)
    anchor = QWidget(host)
    anchor.setFocusPolicy(Qt.TabFocus)
    anchor.setGeometry(0, 0, 1, 1)
    return host, anchor


def _pixels(image, rect, dpr=1):
    crop = QRect(rect.x() * dpr, rect.y() * dpr, rect.width() * dpr, rect.height() * dpr)
    return bytes(image.copy(crop).constBits())


def _assert_outline_axes_unchanged(before, after, outline, dpr=1):
    center = outline.center()
    # The bounding-box corners can contain the outside of a rounded outline.
    horizontal = QRect(outline.x(), center.y(), outline.width(), 1)
    vertical = QRect(center.x(), outline.y(), 1, outline.height())
    for axis in (horizontal, vertical):
        assert _pixels(before, axis, dpr) == _pixels(after, axis, dpr)


def _group_indicator(group):
    option = QStyleOptionGroupBox()
    group.initStyleOption(option)
    return group.style().subControlRect(QStyle.CC_GroupBox, option, QStyle.SC_GroupBoxCheckBox, group)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("kind", [QLineEdit, QAbstractSpinBox, QSpinBox, QDoubleSpinBox, QComboBox,
                                  "editable combo", QPushButton])
def test_full_height_chrome_and_external_overlay(offscreen, kind):
    host, anchor = _host()
    field = QComboBox(host) if kind == "editable combo" else kind(host)
    if kind == "editable combo":
        field.setEditable(True)
    field.setGeometry(24, 32, 144, field.sizeHint().height())
    assert field.height() == 32
    host.show()
    offscreen.processEvents()
    dpr = int(host.devicePixelRatio())
    x = 96 * dpr
    ring_y = 30 * dpr
    before = grabWindow(host)
    assert before.pixelColor(x, ring_y) == tokenColor("window")
    for y in (32, 64):
        edge = y * dpr if y == 32 else y * dpr - 1
        assert before.pixelColor(x, edge) == tokenColor("border")

    assert anchor.hasFocus()
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert field.hasFocus()
    focused = grabWindow(host)
    assert focused.pixelColor(x, ring_y) != tokenColor("window")
    assert focused.pixelColor(x, 31 * dpr) == tokenColor("window")
    text_input = isinstance(field, (QLineEdit, QAbstractSpinBox)) or kind == "editable combo"
    if not text_input and kind is not QComboBox:
        _assert_outline_axes_unchanged(focused, before, field.geometry(), dpr)
    QTest.mouseClick(field, pos=QPoint(56, 16))
    assert field.hasFocus()
    pointer = grabWindow(host)
    if text_input:
        assert pointer.pixel(x, ring_y) == focused.pixel(x, ring_y)
    else:
        assert pointer.pixel(x, ring_y) == before.pixel(x, ring_y)


@pytest.mark.parametrize("kind", [
    QCheckBox, QRadioButton, QToolButton, QSlider, QScrollBar, QDial, QGroupBox,
    QTabBar, QTabWidget, QSplitter, QAbstractScrollArea, QScrollArea,
])
def test_tab_and_click_focus_ring_shapes(offscreen, kind):
    host, anchor = _host()
    if kind in (QSlider, QScrollBar, QSplitter):
        widget = kind(Qt.Horizontal, host)
    elif kind in (QCheckBox, QRadioButton):
        widget = kind("Choice", host)
    else:
        widget = kind(host)
    widget.setGeometry(24, 28, 168, 80)
    target = widget
    if kind in (QCheckBox, QRadioButton, QToolButton, QSlider):
        widget.resize(168 if kind is not QToolButton else 32, 32)
    if kind is QScrollBar:
        widget.resize(168, 12)
        widget.setFocusPolicy(Qt.StrongFocus)
    if kind is QDial:
        widget.resize(80, 80)
    if isinstance(widget, (QSlider, QScrollBar, QDial)):
        widget.setRange(0, 100)
        widget.setValue(50)
    if kind is QGroupBox:
        widget.setTitle("&Options")
        widget.setCheckable(True)
    if kind is QTabBar:
        widget.resize(168, 34)
        widget.addTab("First")
        widget.addTab("Second")
    elif kind is QTabWidget:
        widget.addTab(QWidget(), "First")
        widget.addTab(QWidget(), "Second")
        target = widget.tabBar()
    elif kind is QSplitter:
        widget.addWidget(QWidget())
        widget.addWidget(QWidget())
        target = widget.handle(1)
        target.setFocusPolicy(Qt.StrongFocus)

    host.show()
    offscreen.processEvents()
    if kind in (QCheckBox, QRadioButton):
        outline = QRect(0, 8, 16, 16)
    elif kind is QSlider:
        outline = target._handle_rect()
    elif kind is QDial:
        outline = QRect(36, 10, 8, 8)
    elif kind is QGroupBox:
        outline = _group_indicator(target)
    elif isinstance(target, QTabBar):
        outline = target.tabRect(0)
    else:
        outline = target.rect()

    # Keep the hover state the same through both captures. A secondary click
    # changes the window's focus mode without toggling or moving the control.
    QTest.mouseMove(target)
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert target.hasFocus()
    keyboard = grabWindow(host)
    QTest.mouseClick(target, Qt.RightButton)
    pointer = grabWindow(host)
    outline.translate(target.mapTo(host, QPoint()))
    _assert_outline_axes_unchanged(keyboard, pointer, outline)
    ring_bounds = outline.adjusted(-3, -3, 3, 3)
    assert _pixels(keyboard, ring_bounds) != _pixels(pointer, ring_bounds)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_overlay_skips_degenerate_and_fully_clipped_focus_targets(offscreen):
    host, anchor = _host()
    viewport = QWidget(host)
    viewport.setGeometry(24, 28, 160, 100)
    button = QPushButton("Visible", viewport)
    button.setGeometry(-64, 8, 64, 32)
    host.show()
    offscreen.processEvents()
    assert anchor.hasFocus()
    dpr = int(host.devicePixelRatio())
    corner = QRect(0, 0, 8, 8)
    left_of_viewport = QRect(18, 28, 6, 44)
    assert grabWindow(host).pixelColor(2 * dpr, 0) == tokenColor("window")
    before = grabWindow(host)
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert button.hasFocus()
    assert _pixels(grabWindow(host), corner, dpr) == _pixels(before, corner, dpr)
    assert _pixels(grabWindow(host), left_of_viewport, dpr) == _pixels(before, left_of_viewport, dpr)
    button.move(0, 8)
    offscreen.processEvents()
    assert _pixels(grabWindow(host), left_of_viewport, dpr) != _pixels(before, left_of_viewport, dpr)
    button.move(-64, 8)
    offscreen.processEvents()
    assert _pixels(grabWindow(host), left_of_viewport, dpr) == _pixels(before, left_of_viewport, dpr)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("kind", [QPlainTextEdit, QTextEdit])
def test_frameless_central_text_editor_does_not_ring_over_toolbar(offscreen, kind):
    window = QMainWindow()
    toolbar = window.addToolBar("Formatting")
    editor = kind("Document")
    window.setCentralWidget(editor)
    window.resize(320, 240)
    window.show()
    QTest.mouseClick(editor.viewport(), pos=QPoint(20, 16))
    assert editor.hasFocus()

    dpr = int(window.devicePixelRatio())
    x = window.width() // 2 * dpr
    y = (editor.y() - 2) * dpr
    assert toolbar.geometry().contains(QPoint(x // dpr, y // dpr))
    assert grabWindow(window).pixelColor(x, y) != tokenColor("window")
    editor.setFrameShape(QFrame.NoFrame)
    offscreen.processEvents()
    assert editor.hasFocus()
    assert grabWindow(window).pixelColor(x, y) == tokenColor("window")
    editor.setFrameShape(QFrame.StyledPanel)
    offscreen.processEvents()
    assert grabWindow(window).pixelColor(x, y) != tokenColor("window")


@pytest.mark.parametrize(("platform", "underlines"), [("linux", True), ("win", True), ("mac", False)])
def test_group_and_tab_mnemonics_repaint_on_alt(offscreen, monkeypatch, platform, underlines):
    monkeypatch.setattr(_base, "_platform", lambda: platform)
    host, anchor = _host()
    tab = QTabBar(host)
    tab.setGeometry(24, 24, 180, 34)
    tab.addTab("&First")
    tab.addTab("&Second")
    group = QGroupBox("&Options", host)
    group.setGeometry(24, 76, 180, 64)
    host.show()
    offscreen.processEvents()
    before = grabWindow(host)
    QTest.keyPress(anchor, Qt.Key_Alt)
    during = grabWindow(host)
    QTest.keyRelease(anchor, Qt.Key_Alt)
    after = grabWindow(host)
    for rect in (tab.geometry(), group.geometry()):
        assert (_pixels(before, rect) != _pixels(during, rect)) is underlines
        assert _pixels(before, rect) == _pixels(after, rect)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_group_box_and_checkbox_share_indicator_pixels(offscreen):
    host, _ = _host()
    group = QGroupBox("&Options", host)
    group.setGeometry(24, 24, 180, 56)
    group.setCheckable(True)
    group.setChecked(False)
    choice = QCheckBox("&Options", host)
    choice.setGeometry(24, 96, 180, 32)
    host.show()
    offscreen.processEvents()
    dpr = int(host.devicePixelRatio())
    results = []
    for widget, rect in ((group, _group_indicator(group)), (choice, QRect(0, 8, 16, 16))):
        def indicator():
            return _pixels(widget.grab().toImage(), rect, dpr)

        QTest.mouseMove(host, pos=QPoint(220, 144))
        rest = indicator()
        QTest.mouseMove(widget, rect.center())
        hover = indicator()
        QTest.mousePress(widget, pos=rect.center())
        pressed = indicator()
        QTest.mouseRelease(widget, pos=rect.center())
        QTest.mouseMove(host, pos=QPoint(220, 144))
        checked = indicator()
        assert widget.isChecked()
        assert len({rest, hover, pressed, checked}) == 4
        results.append((rest, hover, pressed, checked))
    for group_pixels, checkbox_pixels in zip(*results):
        # Device transforms can quantize edge coverage differently.
        deltas = [abs(a - b) for a, b in zip(group_pixels, checkbox_pixels)]
        assert max(deltas) <= 12 and sum(deltas) < len(deltas)


def test_cached_slider_overlay_follows_keyboard_handle_movement(offscreen):
    host, anchor = _host()
    slider = QSlider(Qt.Horizontal, host)
    slider.setGeometry(24, 32, 168, 32)
    slider.setRange(0, 100)
    slider.setValue(25)
    host.show()
    offscreen.processEvents()
    before = grabWindow(host)
    old_handle = slider._handle_rect().translated(slider.pos())
    QTest.keyClick(anchor, Qt.Key_Tab)
    assert slider.hasFocus()
    old_pixel = old_handle.topLeft() + QPoint(9, -2)
    assert grabWindow(host).pixel(old_pixel) != before.pixel(old_pixel)
    QTest.keyClick(slider, Qt.Key_End)
    assert slider.value() == 100
    new_handle = slider._handle_rect().translated(slider.pos())
    new_pixel = new_handle.topLeft() + QPoint(9, -2)
    after = grabWindow(host)
    assert after.pixel(old_pixel) == before.pixel(old_pixel)
    assert after.pixel(new_pixel) != before.pixel(new_pixel)


@pytest.mark.parametrize("container", [QAbstractScrollArea, "replacement viewport", QTabWidget])
def test_focus_overlay_is_clipped_by_range_container(offscreen, container):
    host, anchor = _host()
    widget = QAbstractScrollArea(host) if container == "replacement viewport" else container(host)
    widget.setGeometry(24, 28, 168, 108)
    if isinstance(widget, QTabWidget):
        content = QWidget()
        widget.addTab(content, "First")
    else:
        if container == "replacement viewport":
            widget.setViewport(QWidget())
        content = widget.viewport()
    button = QPushButton("Inside", content)
    button.setGeometry(0, 16, 80, 32)
    host.show()
    offscreen.processEvents()
    before = grabWindow(host)
    assert anchor.hasFocus()
    QTest.keyClick(anchor, Qt.Key_Tab)
    QTest.keyClick(widget, Qt.Key_Tab)
    assert button.hasFocus()
    origin = button.mapTo(host, QPoint())
    side = origin + QPoint(-2, 16)
    top = origin + QPoint(40, -2)
    after = grabWindow(host)
    assert after.pixel(side) == before.pixel(side)
    assert after.pixel(top) != before.pixel(top)
