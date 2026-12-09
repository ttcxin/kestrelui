"""Pixel coverage for Kite button and label rendering."""

import numpy as np
import pytest

from kiteui.core import QPoint, Qt
from kiteui.gui import QColor, QIcon, QPalette, QPixmap, kiteDarkPalette, kiteLightPalette
from kiteui.gui.tokens import tokenColor
from kiteui.test import QTest, grabWindow, offscreen
from kiteui.widgets import QCheckBox, QLabel, QPushButton, QRadioButton, QToolButton, QWidget


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("state,token", [
    ("rest", "surface"), ("default", "accent"), ("hover", "hover"),
    ("pressed", "pressed"), ("flat", "window"), ("disabled", "window"),
])
def test_push_button_center_pixel(dpr, dark, state, token):
    with offscreen(dpr) as app:
        app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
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
        app.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
        widget = cls()
        widget.resize(32, 32)
        widget.setChecked(True)
        image = widget.grab().toImage()
        indicator = image._rgba()[8:24, 3:19]
        assert np.any(np.all(indicator == tokenColor("accent", dark).getRgb(), axis=2))
        assert np.any(np.all(indicator == tokenColor("on-accent", dark).getRgb(), axis=2))


def test_focus_ring_is_outside_border_and_disappears(scene):
    _, host, _ = scene
    focus = QPushButton("Other", host)
    focus.setGeometry(100, 100, 80, 32)
    focus.show()
    widget = QPushButton("Run", host)
    widget.setGeometry(10, 10, 80, 32)
    widget.show()
    focus.setFocus()
    assert widget.grab().toImage().pixelColor(30, 1) == tokenColor("window")
    QTest.keyClick(focus, Qt.Key_Tab)
    assert widget.hasFocus()
    image = widget.grab().toImage()
    assert image.pixelColor(30, 1) != tokenColor("window")
    assert image.pixelColor(30, 3) == tokenColor("border")
    focus.setFocus()
    assert widget.grab().toImage().pixelColor(30, 1) == tokenColor("window")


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
    native = host.windowHandle()
    canvas = native.backingStore().getCanvas()
    canvas.clear(tokenColor("accent").rgba())
    native.flush([(0, 0, 4, 4)])
    native.setGeometry(80, 80, host.width() + 1, host.height() + 1)
    assert grabWindow(host).pixelColor(0, 0) == tokenColor("accent")
    app.processEvents()
    assert grabWindow(host).width() == host.width()


def test_grid_track_measurements_are_invalidated_by_control_changes(scene):
    from kiteui.widgets import QGridLayout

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
    from kiteui.core import setAnimationsEnabled
    from kiteui.core.animation import _AnimationDriver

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
