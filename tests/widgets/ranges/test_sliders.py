"""Integer range models, raw input, and linear track geometry."""

from itertools import product

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QAbstractSlider, QDial, QScrollBar, QSlider, QStyle, QStyleOptionSlider

from ._input import wheel


@pytest.mark.parametrize("cls", [QAbstractSlider, QSlider, QScrollBar, QDial])
@pytest.mark.parametrize("low,high,reading,want", [
    (0, 100, 41, 41), (0, 100, -1, 0), (0, 100, 301, 100),
    (-20, -5, -15, -15), (-20, -5, 0, -5), (-20, -5, -200, -20),
    (12, 10, 17, 12), (7, 7, 99, 7), (-(2**31), 2**31 - 1, 2**30, 2**30),
])
def test_range_clamps_both_model_positions(offscreen, cls, low, high, reading, want):
    slider = cls()
    changed = QSignalSpy(slider.rangeChanged)
    slider.setRange(low, high)
    slider.setRange(low, high)
    slider.setValue(reading)
    assert changed == [[low, max(low, high)]]
    assert slider.value() == slider.sliderPosition() == want


@pytest.mark.parametrize("cls", [QAbstractSlider, QSlider, QScrollBar, QDial])
@pytest.mark.parametrize("action,want", [
    (QAbstractSlider.SliderSingleStepAdd, 52), (QAbstractSlider.SliderSingleStepSub, 48),
    (QAbstractSlider.SliderPageStepAdd, 61), (QAbstractSlider.SliderPageStepSub, 39),
    (QAbstractSlider.SliderToMinimum, -20), (QAbstractSlider.SliderToMaximum, 100),
])
def test_actions_prepare_position_before_notifying_value(offscreen, cls, action, want):
    slider = cls()
    slider.setRange(-20, 100)
    slider.setSingleStep(2)
    slider.setPageStep(11)
    slider.setValue(50)
    sequence = []
    slider.actionTriggered.connect(lambda kind: sequence.append((kind, slider.sliderPosition(), slider.value())))
    slider.valueChanged.connect(lambda value: sequence.append((value,)))
    slider.triggerAction(action)
    assert sequence == [(int(action), want, 50), (want,)]


@pytest.mark.parametrize("cls", [QSlider, QDial, QScrollBar])
@pytest.mark.parametrize("tracking,down", tuple(product([False, True], repeat=2)))
def test_programmatic_position_signal_and_commit(offscreen, cls, tracking, down):
    slider = cls()
    slider.setTracking(tracking)
    moved, changed = QSignalSpy(slider.sliderMoved), QSignalSpy(slider.valueChanged)
    slider.setSliderDown(down)
    slider.setSliderPosition(17)
    assert moved == ([[17]] if down else [])
    assert changed == ([[17]] if tracking else [])
    slider.setSliderDown(False)
    if not down and not tracking:
        slider.triggerAction(slider.SliderMove)
    assert changed == [[17]]


@pytest.mark.parametrize("axis,direction,inverted", tuple(product(
    [Qt.Horizontal, Qt.Vertical], [Qt.LeftToRight, Qt.RightToLeft], [False, True],
)))
@pytest.mark.parametrize("arrow", [Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down])
def test_key_arrows_follow_direction(offscreen, axis, direction, inverted, arrow):
    slider = QSlider(axis)
    slider.setLayoutDirection(direction)
    slider.setInvertedControls(inverted)
    slider.setValue(50)
    slider.resize(slider.sizeHint())
    slider.show()
    slider.setFocus()
    QTest.keyClick(slider, arrow)
    if arrow in (Qt.Key_Left, Qt.Key_Right):
        adds = (arrow == Qt.Key_Right) ^ (direction == Qt.RightToLeft) ^ inverted
    else:
        adds = (arrow == Qt.Key_Up) ^ inverted
    assert slider.value() == (51 if adds else 49)


def test_key_sequence_with_single_notification_per_action(offscreen):
    slider = QSlider(Qt.Horizontal)
    slider.setRange(0, 100)
    slider.show()
    slider.setFocus()
    spy = QSignalSpy(slider.valueChanged)
    for key in (Qt.Key_Right, Qt.Key_PageUp, Qt.Key_End, Qt.Key_Home):
        QTest.keyClick(slider, key)
    assert spy == [[1], [11], [100], [0]]


def test_action_observer_can_adjust_the_uncommitted_position(offscreen):
    slider = QSlider()
    slider.actionTriggered.connect(lambda kind: slider.setSliderPosition(25))
    spy = QSignalSpy(slider.valueChanged)
    slider.triggerAction(slider.SliderPageStepAdd)
    assert spy == [[25]]
    assert slider.value() == slider.sliderPosition() == 25


@pytest.mark.parametrize("axis,reverse,tracking", tuple(product(
    [Qt.Horizontal, Qt.Vertical], [False, True], [False, True],
)))
def test_slider_handle_drag_signals(offscreen, axis, reverse, tracking):
    slider = QSlider(axis)
    slider.resize(200, 32) if axis == Qt.Horizontal else slider.resize(32, 200)
    slider.setRange(0, 100)
    slider.setInvertedAppearance(reverse)
    slider.setTracking(tracking)
    slider.setValue(50)
    slider.show()
    trace = []
    slider.sliderPressed.connect(lambda: trace.append("pressed"))
    slider.sliderMoved.connect(lambda value: trace.append(("moved", value)))
    slider.valueChanged.connect(lambda value: trace.append(("value", value)))
    slider.sliderReleased.connect(lambda: trace.append("released"))
    handle = _part(slider, QStyle.CC_Slider, QStyle.SC_SliderHandle)
    start = handle.center()
    delta = QPoint(20, 0) if axis == Qt.Horizontal else QPoint(0, 20)
    QTest.mousePress(slider, pos=start)
    QTest.mouseMove(slider, start + delta)
    QTest.mouseMove(slider, start + delta * 2)
    assert trace[0] == "pressed"
    assert slider.isSliderDown()
    if not tracking:
        assert [name for name, _ in trace[1:]] == ["moved", "moved"]
        assert slider.value() == 50
    QTest.mouseRelease(slider, pos=start + delta * 2)
    assert not slider.isSliderDown()
    assert slider.value() == slider.sliderPosition()
    assert trace[-1] == "released" if tracking else trace[-2:] == ["released", ("value", slider.value())]


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
def test_track_press_repeats_until_release(offscreen, orientation):
    slider = QSlider(orientation)
    slider.resize(220, 32) if orientation == Qt.Horizontal else slider.resize(32, 220)
    slider.setRange(0, 100)
    slider.show()
    target = QPoint(200, 16) if orientation == Qt.Horizontal else QPoint(16, 20)
    QTest.mousePress(slider, pos=target)
    assert slider.value() == 10
    assert slider.repeatAction() == slider.SliderPageStepAdd
    QTest.qWait(360)
    assert slider.value() >= 20
    QTest.mouseRelease(slider, pos=target)
    assert slider.repeatAction() == slider.SliderNoAction
    fixed = slider.value()
    QTest.qWait(120)
    assert slider.value() == fixed


@pytest.mark.parametrize("orientation,inverted", tuple(product([Qt.Horizontal, Qt.Vertical], [False, True])))
@pytest.mark.parametrize("notches,modifier,delta", [
    ([1], Qt.NoModifier, 3), ([-1], Qt.NoModifier, -3),
    ([0.25] * 4, Qt.NoModifier, 3), ([-0.25] * 4, Qt.NoModifier, -3),
    ([1.5], Qt.NoModifier, 4), ([1], Qt.ControlModifier, 10),
    ([-0.5], Qt.ShiftModifier, -5), ([2], Qt.ShiftModifier, 20),
])
def test_fractional_wheel_preserves_steps(offscreen, orientation, inverted, notches, modifier, delta):
    slider = QSlider(orientation)
    slider.setInvertedControls(inverted)
    slider.setValue(50)
    slider.show()
    for amount in notches:
        wheel(slider, amount, modifiers=modifier)
    assert slider.value() == 50 + delta * (-1 if inverted else 1)


def _part(widget, control, part):
    option = QStyleOptionSlider()
    widget.initStyleOption(option)
    return widget.style().subControlRect(control, option, part, widget)


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("length,maximum,page,want", [
    (200, 1000, 100, 24), (200, 800, 200, 40), (30, 100, 3, 24),
    (20, 100, 0, 20), (200, 0, 0, 200), (180, 200, 400, 120),
])
def test_scroll_thumb_proportion_and_endpoints(offscreen, orientation, length, maximum, page, want):
    bar = QScrollBar(orientation)
    horizontal = orientation == Qt.Horizontal
    bar.resize(length, 12) if horizontal else bar.resize(12, length)
    bar.setRange(0, maximum)
    bar.setPageStep(page)
    part = _part(bar, QStyle.CC_ScrollBar, QStyle.SC_ScrollBarSlider)
    assert (part.width() if horizontal else part.height()) == want
    assert part.topLeft() == QPoint()
    bar.setValue(maximum)
    end = _part(bar, QStyle.CC_ScrollBar, QStyle.SC_ScrollBarSlider)
    assert (end.x() if horizontal else end.y()) == length - want


@pytest.mark.parametrize("axis", [Qt.Horizontal, Qt.Vertical])
def test_scrollbar_click_drag_and_wheel(offscreen, axis):
    bar = QScrollBar(axis)
    horizontal = axis == Qt.Horizontal
    bar.resize(200, 12) if horizontal else bar.resize(12, 200)
    bar.setRange(0, 1000)
    bar.setPageStep(100)
    bar.show()
    QTest.mouseClick(bar, pos=QPoint(150, 6) if horizontal else QPoint(6, 150))
    assert bar.value() == 100
    wheel(bar, -1)
    assert bar.value() == 103
    thumb = _part(bar, QStyle.CC_ScrollBar, QStyle.SC_ScrollBarSlider).center()
    target = thumb + (QPoint(50, 0) if horizontal else QPoint(0, 50))
    QTest.mousePress(bar, pos=thumb)
    QTest.mouseMove(bar, target)
    QTest.mouseRelease(bar, pos=target)
    assert abs(bar.value() - (103 + 50 * 1000 / 176)) <= 2


@pytest.mark.parametrize("axis", [Qt.Horizontal, Qt.Vertical])
def test_scrollbar_shift_click_jumps_to_thumb_center(offscreen, axis):
    bar = QScrollBar(axis)
    horizontal = axis == Qt.Horizontal
    bar.resize(200, 12) if horizontal else bar.resize(12, 200)
    bar.setRange(0, 1000)
    bar.setPageStep(100)
    bar.show()
    QTest.mouseClick(bar, modifier=Qt.ShiftModifier, pos=QPoint(100, 6) if horizontal else QPoint(6, 100))
    assert bar.value() == 500


@pytest.mark.parametrize("key", [Qt.Key_Up, Qt.Key_Right])
def test_wrapping_dial_step_and_nonwrapping_end_stop(offscreen, key):
    dial = QDial()
    dial.setRange(0, 359)
    dial.setValue(359)
    dial.show()
    dial.setFocus()
    QTest.keyClick(dial, key)
    assert dial.value() == 359
    dial.setWrapping(True)
    QTest.keyClick(dial, key)
    assert dial.value() == 0
    QTest.keyClick(dial, key)
    assert dial.value() == 1


def test_wrapping_dial_drag_crosses_the_seam(offscreen):
    dial = QDial()
    dial.resize(100, 100)
    dial.setRange(0, 359)
    dial.setWrapping(True)
    dial.show()
    positions = QSignalSpy(dial.valueChanged)
    points = [QPoint(50, 85), QPoint(15, 50), QPoint(50, 15), QPoint(85, 50), QPoint(50, 85)]
    QTest.mousePress(dial, pos=points[0])
    for point in points[1:]:
        QTest.mouseMove(dial, point)
    QTest.mouseRelease(dial, pos=points[-1])
    assert positions == [[90], [180], [270], [0]]
