"""Pixel coverage for Kestrel button and label rendering."""

import numpy as np
import pytest

from kestrelui.core import QPoint, Qt, delete
from kestrelui.gui import QColor, QIcon, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow, offscreen
from kestrelui.widgets import (QCheckBox, QLabel, QPushButton, QRadioButton,
                            QStyle, QStyleOption, QToolButton, QWidget)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("state,token", [
    ("rest", "surface"), ("default", "accent"), ("hover", "hover"),
    ("pressed", "pressed"), ("flat", "window"), ("disabled", "window"),
])
def test_push_button_center_pixel(dpr, dark, state, token):
    with offscreen(dpr) as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        parent = QWidget()
        parent.resize(140, 90)
        button = QPushButton(parent)
        button.setGeometry(20, 20, 70, 32)
        button.setFlat(state == "flat")
        button.setDefault(state == "default")
        button.setEnabled(state != "disabled")
        parent.show()
        app.processEvents()
        if state in ("hover", "pressed"):
            QTest.mouseMove(button)
        if state == "pressed":
            QTest.mousePress(button)
        image = button.grab().toImage()
        assert image.pixelColor(35 * dpr, 16 * dpr) == tokenColor(token, dark)


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("cls", [QCheckBox, QRadioButton])
def test_checked_indicator_pixels(dark, cls):
    with offscreen() as app:
        app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
        widget = cls()
        widget.resize(32, 32)
        widget.setChecked(True)
        image = widget.grab().toImage()
        indicator = image._rgba()[8:24, 3:19]
        assert np.any(np.all(indicator == tokenColor("accent", dark).getRgb(), axis=2))
        assert np.any(np.all(indicator == tokenColor("on-accent", dark).getRgb(), axis=2))


def test_focus_ring_is_outside_border_and_disappears(scene):
    app, host, _ = scene
    focus = QPushButton("Other", host)
    focus.setGeometry(100, 100, 80, 32)
    focus.show()
    widget = QPushButton("Run", host)
    widget.setGeometry(10, 10, 80, 32)
    widget.show()
    focus.setFocus()
    app.processEvents()

    def ring_pixel():
        app.processEvents()
        return grabWindow(host).pixelColor(40, 8)

    assert ring_pixel() == tokenColor("window")
    QTest.keyClick(focus, Qt.Key_Tab)
    assert widget.hasFocus()
    visible = ring_pixel()
    assert visible != tokenColor("window")
    image = grabWindow(host)
    for y in (10, 41):
        assert image.pixelColor(40, y) == tokenColor("border")
    for y in (6, 9, 42, 45):
        assert image.pixelColor(40, y) == tokenColor("window")
    for y in (7, 8, 43, 44):
        assert image.pixelColor(40, y) == visible
    QTest.keyClick(widget, Qt.Key_Tab)
    assert focus.hasFocus() and ring_pixel() == tokenColor("window")
    assert grabWindow(host).pixelColor(140, 98) == visible
    QTest.keyClick(focus, Qt.Key_Tab)
    assert widget.hasFocus() and ring_pixel() == visible
    QTest.mouseClick(focus)
    assert focus.hasFocus()
    assert ring_pixel() == tokenColor("window")
    QTest.mouseClick(widget)
    assert widget.hasFocus()
    assert ring_pixel() == tokenColor("window")
    QTest.mouseMove(host, QPoint(2, 2))
    QTest.keyClick(widget, Qt.Key_Tab, Qt.ShiftModifier)
    assert focus.hasFocus()
    QTest.keyClick(focus, Qt.Key_Tab)
    assert widget.hasFocus() and not widget.underMouse()
    assert ring_pixel() == visible
    QTest.mouseClick(host, pos=QPoint(2, 2))
    assert widget.hasFocus() and ring_pixel() == tokenColor("window")
    QTest.keyClick(widget, Qt.Key_Right)
    assert widget.hasFocus() and ring_pixel() == visible


def test_focus_overlay_tracks_geometry_and_clips_at_viewport(scene):
    app, host, _ = scene
    viewport = QWidget(host)
    viewport._clips_focus_ring = True
    viewport.setGeometry(30, 30, 150, 100)
    wrapper = QWidget(viewport)
    wrapper.setGeometry(0, 0, 150, 100)
    button = QPushButton("Run", wrapper)
    button.setGeometry(5, 0, 64, 32)
    viewport.show()
    button.setFocus(Qt.TabFocusReason)
    app.processEvents()
    window = tokenColor("window")
    frame = grabWindow(host)
    assert frame.pixelColor(60, 28) == window
    assert frame.pixelColor(60, 63) != window
    assert frame.pixelColor(100, 43) != window

    button.setGeometry(10, 20, 80, 40)
    app.processEvents()
    frame = grabWindow(host)
    assert frame.pixelColor(60, 48) != window
    assert frame.pixelColor(60, 91) != window
    # The old right ring lies beyond the original widget damage.
    assert frame.pixelColor(100, 43) == window

    wrapper.setGeometry(0, 8, 150, 92)
    button.move(10, 0)
    app.processEvents()
    frame = grabWindow(host)
    assert frame.pixelColor(60, 36) != window
    assert frame.pixelColor(60, 91) == window


def test_text_input_focus_overlay_stays_visible_after_click(scene):
    app, host, _ = scene
    field = QWidget(host)
    field._focus_ring_for_text_input = True
    field.setFocusPolicy(Qt.StrongFocus)
    field.setGeometry(12, 12, 64, 32)
    field.show()
    QTest.mouseClick(field)
    app.processEvents()
    assert field.hasFocus()
    assert grabWindow(host).pixelColor(44, 10) != tokenColor("window")


@pytest.mark.parametrize("cls", [QCheckBox, QRadioButton])
def test_choice_focus_overlay_surrounds_only_the_indicator(scene, cls):
    app, host, _ = scene
    button = cls("Choice", host)
    button.move(10, 10)
    button.resize(button.sizeHint())
    button.show()
    button.setFocus(Qt.TabFocusReason)
    app.processEvents()
    frame = grabWindow(host)
    assert frame.pixelColor(8, 26) != tokenColor("window")
    assert frame.pixelColor(40, 26 + 10) == tokenColor("window")


def test_keyboard_focus_mode_belongs_to_the_window(scene):
    app, host, _ = scene
    widget = QPushButton("First", host)
    widget.resize(widget.sizeHint())
    widget.show()
    QTest.mouseClick(widget)
    other = QPushButton("Second")
    other.show()
    app.processEvents()
    other.setFocus(Qt.ShortcutFocusReason)
    widget.setFocus()
    option = QStyleOption()
    option.initFrom(other)
    assert option.state & QStyle.State_KeyboardFocusChange
    option.initFrom(widget)
    assert not option.state & QStyle.State_KeyboardFocusChange


@pytest.mark.parametrize("platform,underlines", [("linux", True), ("win32", True), ("darwin", False)])
def test_alt_mnemonics_repaint_and_still_activate(scene, monkeypatch, platform, underlines):
    from kestrelui.gui import keysequence

    monkeypatch.setattr(keysequence, "_platform_override", platform)
    app, host, _ = scene
    button = QPushButton("&Save", host)
    button.setGeometry(10, 10, button.sizeHint().width(), button.sizeHint().height())
    label = QLabel("&Name", host)
    label.setGeometry(10, 54, 70, label.sizeHint().height())
    buddy = QWidget(host)
    buddy.setFocusPolicy(Qt.StrongFocus)
    label.setBuddy(buddy)
    for widget in (button, label, buddy):
        widget.show()
    app.processEvents()
    clicks = []
    button.clicked.connect(clicks.append)
    initial = grabWindow(host)._rgba().copy()
    assert not button.style().styleHint(QStyle.SH_UnderlineShortcut)
    QTest.keyPress(host, Qt.Key_Alt, Qt.AltModifier)
    app.processEvents()
    assert bool(button.style().styleHint(QStyle.SH_UnderlineShortcut)) is underlines
    held = grabWindow(host)._rgba()
    for native in (button, label):
        ys = slice(native.y(), native.y() + native.height())
        xs = slice(native.x(), native.x() + native.width())
        assert bool(np.any(held[ys, xs] != initial[ys, xs])) is underlines
    QTest.keyRelease(host, Qt.Key_Alt)
    app.processEvents()
    assert not button.style().styleHint(QStyle.SH_UnderlineShortcut)
    np.testing.assert_array_equal(grabWindow(host)._rgba(), initial)
    QTest.keyClick(host, Qt.Key_S, Qt.AltModifier)
    QTest.keyClick(host, Qt.Key_N, Qt.AltModifier)
    assert clicks == [False] and buddy.hasFocus()
    delete(label)
    QTest.keyPress(host, Qt.Key_Alt, Qt.AltModifier)
    QTest.keyRelease(host, Qt.Key_Alt)


def test_narrow_plain_label_clips_the_original_prefix(scene):
    _, host, _ = scene
    label = QLabel("WWWWWWWW never fits here", host)
    label.setTextFormat(Qt.PlainText)
    label.resize(label.sizeHint())
    original = label.grab().toImage()._rgba()
    width = label.fontMetrics().horizontalAdvance("WWW")
    label.setFixedWidth(width)
    clipped = label.grab().toImage()._rgba()
    assert np.any(clipped != tokenColor("window").getRgb())
    np.testing.assert_array_equal(clipped, original[:, :width])
    assert label.text() == "WWWWWWWW never fits here"


def test_push_text_minimum_width_and_padding(scene):
    _, host, _ = scene
    button = QPushButton("Save", host)
    assert (button.sizeHint().width(), button.sizeHint().height()) == (64, 32)
    text = "Export all documents"
    button.setText(text)
    assert button.sizeHint().width() == button.fontMetrics().size(Qt.TextHideMnemonic, text).width() + 28


@pytest.mark.parametrize("auto_raise", [False, True])
def test_tool_button_fills_and_checked_icon(scene, auto_raise):
    _, host, _ = scene
    tool = QToolButton(host)
    tool.setAutoRaise(auto_raise)
    tool.setCheckable(True)
    icon = QPixmap(16, 16)
    icon.fill(QColor("red"))
    tool.setIcon(QIcon(icon))
    tool.resize(tool.sizeHint())
    tool.show()

    def pixel(x, y):
        return tool.grab().toImage().pixelColor(x, y)

    assert pixel(16, 5) == tokenColor("window")
    QTest.mouseMove(tool)
    assert pixel(16, 5) == tokenColor("hover")
    QTest.mousePress(tool)
    assert pixel(16, 5) == tokenColor("pressed")
    QTest.mouseRelease(tool)
    QTest.mouseMove(host, QPoint(80, 80))
    assert tool.isChecked()
    assert pixel(16, 5) != tokenColor("window")
    assert pixel(16, 16) == tokenColor("accent")
    tool.setDisabled(True)
    assert pixel(16, 5) == tokenColor("window")


def test_disabled_label_ink_uses_palette_role(scene):
    _, host, _ = scene
    label = QLabel("Disabled example", host)
    label.resize(label.sizeHint())
    label.setDisabled(True)
    image = label.grab().toImage()._rgba()
    darkest = image.reshape(-1, 4)[image[:, :, 0].argmin()]
    expected = np.array(tokenColor("text-disabled").getRgb())
    assert np.all(np.abs(darkest.astype(int) - expected) <= 8)


@pytest.mark.parametrize("arrow", [Qt.UpArrow, Qt.RightArrow, Qt.DownArrow, Qt.LeftArrow])
def test_tool_button_arrow_and_auto_raise(scene, arrow):
    _, host, _ = scene
    tool = QToolButton(host)
    tool.setAutoRaise(True)
    tool.setArrowType(arrow)
    tool.resize(tool.sizeHint())
    tool.show()
    image = tool.grab().toImage()
    assert image.pixelColor(1, 1) == host.palette().color(QPalette.Window)
    assert np.any(np.any(image._rgba()[8:24, 8:24] != host.palette().color(QPalette.Window).getRgb(), axis=2))


@pytest.mark.parametrize("mode", list(Qt.ToolButtonStyle))
def test_tool_button_size_relations(scene, mode):
    _, host, _ = scene
    tool = QToolButton(host)
    tool.setText("Toolbar action")
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor("red"))
    tool.setIcon(QIcon(pixmap))
    baseline = tool.sizeHint()
    tool.setToolButtonStyle(mode)
    size = tool.sizeHint()
    assert (size.width() > baseline.width()) is (mode not in (Qt.ToolButtonIconOnly, Qt.ToolButtonFollowStyle))
    if mode == Qt.ToolButtonTextUnderIcon:
        assert size.height() > baseline.height()


def test_damage_culling_keeps_disjoint_child_updates(scene):
    app, host, _ = scene
    widgets = [QPushButton(host) for _ in range(3)]
    for index, button in enumerate(widgets):
        button.setGeometry(10 + index * 100, 10, 80, 32)
        button.show()
    app.processEvents()
    original = grabWindow(host)
    widgets[0].setDefault(True)
    widgets[2].setDefault(True)
    app.processEvents()
    updated = grabWindow(host)
    for x in (45, 245):
        assert updated.pixelColor(x, 25) == tokenColor("accent")
        assert original.pixelColor(x, 25) == tokenColor("surface")
    assert updated.pixelColor(145, 25) == original.pixelColor(145, 25)


def test_entering_plain_grid_host_repaints_only_the_hovered_button(scene):
    app, host, _ = scene
    painted = []

    class Button(QPushButton):
        def paintEvent(self, event):
            painted.append(self)
            super().paintEvent(event)

    children = [Button(host) for _ in range(3)]
    for index, button in enumerate(children):
        button.setGeometry(10 + 100 * index, 10, 80, 32)
        button.show()
    app.processEvents()
    painted.clear()
    QTest.mouseMove(children[0])
    app.processEvents()
    assert painted == [children[0]]


def test_partial_presentation_keeps_the_last_snapshot_through_resize(scene):
    app, host, _ = scene
    native = host._platform_window
    canvas = native.backingStore().getCanvas()
    canvas.clear(tokenColor("accent").rgba())
    native.flush([(0, 0, 4, 4)])
    native.setGeometry(80, 80, host.width() + 1, host.height() + 1)
    assert grabWindow(host).pixelColor(0, 0) == tokenColor("accent")
    app.processEvents()
    assert grabWindow(host).width() == host.width()


def test_grid_track_measurements_are_invalidated_by_control_changes(scene):
    from kestrelui.widgets import QGridLayout

    app, host, _ = scene
    grid = QGridLayout(host)
    first, second = QPushButton("One"), QPushButton("Two")
    grid.addWidget(first, 0, 0)
    grid.addWidget(second, 0, 1)
    app.processEvents()
    before = grid.minimumSize().width()
    assert grid.sizeHint().width() == before
    second.setText("Add another attachment")
    assert grid.minimumSize().width() > before
    second.hide()
    assert grid.minimumSize().width() < before
    second.show()
    wider = grid.sizeHint().width()
    grid.setHorizontalSpacing(grid.horizontalSpacing() + 10)
    assert grid.sizeHint().width() == wider + 10


def test_hover_and_press_crossfade_using_injected_animation_clock(scene):
    from kestrelui.core import setAnimationsEnabled
    from kestrelui.core.animation import _AnimationDriver

    app, host, clock = scene
    button = QPushButton(host)
    button.setGeometry(8, 8, 80, 32)
    button.show()
    app.processEvents()
    _AnimationDriver.setClock(clock)
    setAnimationsEnabled(True)
    try:
        def center():
            return button.grab().toImage().pixelColor(40, 16)

        QTest.mouseMove(button)
        assert center() == tokenColor("surface")
        clock.ms = 60
        app.processEvents()
        intermediate = center()
        assert intermediate not in (tokenColor("surface"), tokenColor("hover"))
        clock.ms = 120
        app.processEvents()
        assert center() == tokenColor("hover")
        QTest.mousePress(button)
        app.processEvents()
        assert center() == tokenColor("hover")
        clock.ms = 180
        app.processEvents()
        assert center() not in (tokenColor("hover"), tokenColor("pressed"))
        clock.ms = 240
        app.processEvents()
        assert center() == tokenColor("pressed")
    finally:
        setAnimationsEnabled(False)
        _AnimationDriver.setClock(None)
