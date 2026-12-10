"""Headless tests for animation timing, interpolation, and ownership."""

from threading import Thread
from time import monotonic

import pytest

from kestrelui.core import (
    Property, QEasingCurve, QEvent, QEventLoop, QLine, QLineF, QObject,
    QParallelAnimationGroup, QPauseAnimation, QPoint, QPointF, QPropertyAnimation,
    QRect, QRectF, QSequentialAnimationGroup, QSize, QSizeF, QTimer, Qt,
    QVariantAnimation, delete, isDeleted, registerInterpolator, setAnimationsEnabled,
)
from kestrelui.core import animation as animation_module
from kestrelui.core.animation import _AnimationDriver


@pytest.fixture
def timeline(monkeypatch):
    monkeypatch.setattr(animation_module, "_animations_enabled", True)
    driver = _AnimationDriver.instance()
    start = monotonic()
    seconds = start
    driver.setClock(lambda: seconds)

    def advance(msecs):
        nonlocal seconds
        seconds = start + msecs / 1000
        driver._tick()

    yield driver, advance

    for animation in tuple(driver._running):
        animation.stop()
    driver.setClock(None)


def variant(parent=None, duration=100):
    animation = QVariantAnimation(parent)
    animation.setDuration(duration)
    animation.setStartValue(0)
    animation.setEndValue(100)
    return animation


@pytest.mark.parametrize(("direction", "initial", "final"), [
    (QVariantAnimation.Forward, 0, 100),
    (QVariantAnimation.Backward, 100, 0),
])
def test_clock_and_direction(timeline, direction, initial, final):
    driver, advance = timeline
    animation = variant()
    animation.setDirection(direction)
    finished = []
    animation.finished.connect(lambda: finished.append(animation.state()))
    animation.start()
    assert animation.currentValue() == initial
    assert driver._timer.interval() == 16
    assert driver._timer.timerType() == Qt.PreciseTimer
    advance(50)
    assert animation.currentValue() == 50
    advance(100)
    assert animation.currentValue() == final
    assert finished == [animation.Stopped]
    assert not driver._timer.isActive()


def test_shared_driver_counts_no_timer_events_after_finishing(app, timeline):
    driver, advance = timeline
    first, second = variant(), variant()
    events = []

    class TimerSpy(QObject):
        def eventFilter(self, watched, event):
            if event.type() == QEvent.Timer:
                events.append(event.timerId())
            return False

    spy = TimerSpy()
    driver._timer.installEventFilter(spy)
    first.start()
    timer_id = driver._timer.timerId()
    second.start()
    assert driver._timer.timerId() == timer_id
    advance(100)
    loop = QEventLoop()
    QTimer.singleShot(500, loop.quit)
    loop.exec()
    assert events == []
    assert not driver._timer.isActive()


def test_real_event_loop_delivers_ticks(timeline):
    driver, _ = timeline
    driver.setClock(None)
    animation = variant(duration=25)
    loop = QEventLoop()
    completed = []
    animation.finished.connect(lambda: completed.append(animation.currentValue()))
    animation.finished.connect(loop.quit)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(loop.quit)
    watchdog.start(1000)
    animation.start()
    loop.exec()
    watchdog.stop()
    assert completed == [100]


def test_driver_is_per_thread(timeline):
    driver, _ = timeline
    seen = []

    def check_worker():
        worker_driver = _AnimationDriver.instance()
        seen.extend((worker_driver, _AnimationDriver.instance()))

    thread = Thread(target=check_worker)
    thread.start()
    thread.join()
    assert seen[0] is seen[1]
    assert seen[0] is not driver


def test_loop_count_and_pause_resume(timeline):
    driver, advance = timeline
    animation = variant()
    animation.setLoopCount(2)
    loops = []
    animation.currentLoopChanged.connect(loops.append)
    assert animation.totalDuration() == 200
    animation.start()
    advance(125)
    assert (animation.currentLoop(), animation.currentLoopTime(), animation.currentValue()) == (1, 25, 25)
    animation.setPaused(True)
    assert not driver._timer.isActive()
    advance(400)
    assert animation.currentTime() == 125
    animation.setPaused(False)
    advance(475)
    assert animation.currentValue() == 100
    assert animation.state() == animation.Stopped
    assert loops == [1]


def test_infinite_repeat_and_zero_loop_count(timeline):
    _, advance = timeline
    animation = variant()
    animation.setLoopCount(0)
    animation.start()
    assert animation.state() == animation.Stopped
    animation.setLoopCount(-1)
    animation.start()
    advance(225)
    assert animation.totalDuration() == -1
    assert animation.currentLoop() == 2
    assert animation.currentValue() == 25
    assert animation.state() == animation.Running


def test_seek_reanchors_running_clock(timeline):
    _, advance = timeline
    animation = variant()
    animation.start()
    advance(10)
    animation.setCurrentTime(50)
    advance(25)
    assert animation.currentTime() == 65


def test_direction_change_reanchors_running_clock(timeline):
    _, advance = timeline
    animation = variant()
    changed = []
    animation.directionChanged.connect(changed.append)
    animation.start()
    advance(50)
    animation.setDirection(animation.Backward)
    advance(75)
    assert animation.currentValue() == 25
    assert changed == [animation.Backward]


@pytest.mark.parametrize(("factory", "a", "b", "middle"), [
    (int, 0, 11, 6),
    (float, 0.0, 11.0, 5.5),
    (QPoint, (0, 2), (6, 4), (3, 3)),
    (QPointF, (0, 2), (5, 3), (2.5, 2.5)),
    (QSize, (6, 2), (2, 4), (4, 3)),
    (QSizeF, (6, 2), (1, 3), (3.5, 2.5)),
    (QRect, (2, 4, 6, 8), (4, 6, 8, 10), (3, 5, 7, 9)),
    (QRectF, (2, 4, 6, 8), (3, 5, 7, 9), (2.5, 4.5, 6.5, 8.5)),
    (QLine, (2, 4, 6, 8), (4, 6, 8, 10), (3, 5, 7, 9)),
    (QLineF, (2, 4, 6, 8), (3, 5, 7, 9), (2.5, 4.5, 6.5, 8.5)),
])
def test_builtin_interpolation(factory, a, b, middle):
    def value(raw):
        return factory(*raw) if isinstance(raw, tuple) else factory(raw)

    animation = QVariantAnimation()
    assert animation.interpolated(value(a), value(b), .5) == value(middle)


def test_interpolator_registration_and_protocol():
    class Value:
        def __init__(self, value):
            self.value = value

        def _interpolate(self, other, t):
            return self.value + (other.value - self.value) * t

    animation = QVariantAnimation()
    first, last = Value(0), Value(10)
    assert animation.interpolated(first, last, .25) == 2.5
    registerInterpolator(Value, lambda a, b, t: a.value + b.value + t)
    try:
        assert animation.interpolated(first, last, .25) == 10.25
    finally:
        registerInterpolator(Value, None)


def test_keyframes_receive_eased_progress():
    animation = variant()
    animation.setKeyValues([(1, 100), (0, 0), (.25, 60)])
    assert animation.keyValues() == [(0, 0), (.25, 60), (1, 100)]
    animation.setEasingCurve(QEasingCurve.InQuad)
    animation.setCurrentTime(50)
    assert animation.currentValue() == 60
    animation.setKeyValueAt(.25, None)
    assert animation.keyValueAt(.25) is None
    assert animation.currentValue() == 25


class Target(QObject):
    def __init__(self):
        super().__init__()
        self._level = 10

    @Property(int)
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        self._level = value

    def brightness(self):
        return self._level

    def setBrightness(self, value):
        self._level = value


@pytest.mark.parametrize("name", ["level", b"brightness", b"dynamic"])
def test_property_writes_and_implicit_start_value(timeline, name):
    _, advance = timeline
    target = Target()
    target.setProperty("dynamic", 10)
    animation = QPropertyAnimation(target, name)
    animation.setDuration(100)
    animation.setEndValue(20)
    animation.start()
    advance(50)
    value = target.property("dynamic") if name == b"dynamic" else target.level
    assert value == 15
    assert animation.propertyName() == (name.encode() if isinstance(name, str) else name)


def test_target_deletion_stops_animation(app, timeline):
    driver, _ = timeline
    target = Target()
    animation = QPropertyAnimation(target, "level")
    animation.setEndValue(20)
    animation.start()
    target.deleteLater()
    app.processEvents()
    assert animation.targetObject() is None
    assert animation.state() == animation.Stopped
    assert not driver._timer.isActive()


@pytest.mark.parametrize("disabled", [False, True])
def test_immediate_completion_is_deferred_once(app, timeline, disabled):
    driver, _ = timeline
    target = Target()
    animation = QPropertyAnimation(target, "level")
    animation.setStartValue(10)
    animation.setEndValue(20)
    if disabled:
        setAnimationsEnabled(False)
    else:
        animation.setDuration(0)
    values, finished = [], []
    animation.valueChanged.connect(values.append)
    animation.finished.connect(lambda: finished.append(target.level))
    animation.start()
    assert target.level == 20
    assert values == [20]
    assert finished == []
    assert not driver._timer.isActive()
    app.processEvents()
    app.processEvents()
    assert finished == [20]


def test_delete_policy_and_manual_stop(app, timeline):
    animation = variant()
    completed = []
    animation.finished.connect(lambda: completed.append(True))
    animation.start(animation.DeleteWhenStopped)
    animation.stop()
    app.processEvents()
    assert isDeleted(animation)
    assert completed == []


def test_sequential_group_drives_successive_children(timeline):
    driver, advance = timeline
    group = QSequentialAnimationGroup()
    first = variant(group)
    second = variant(group)
    changes = []
    group.currentAnimationChanged.connect(changes.append)
    assert group.totalDuration() == 200
    assert second.group() is group
    group.start()
    advance(150)
    assert group.currentAnimation() is second
    assert first.currentValue() == 100
    assert second.currentValue() == 50
    assert tuple(driver._running) == (group,)
    advance(200)
    assert second.currentValue() == 100
    assert changes == [first, second]
    assert not driver._timer.isActive()


def test_sequential_group_can_run_backward(timeline):
    _, advance = timeline
    group = QSequentialAnimationGroup()
    first, second = variant(group), variant(group)
    group.setDirection(group.Backward)
    group.start()
    assert group.currentAnimation() is second
    assert second.currentValue() == 100
    advance(150)
    assert second.currentValue() == 0
    assert group.currentAnimation() is first
    assert first.currentValue() == 50


def test_parallel_group_pauses_and_finishes_children(timeline):
    driver, advance = timeline
    group = QParallelAnimationGroup()
    short, long = variant(group, 50), variant(group, 100)
    assert group.duration() == 100
    group.start()
    assert tuple(driver._running) == (group,)
    advance(75)
    assert short.state() == short.Stopped
    assert short.currentValue() == 100
    assert long.currentValue() == 75
    group.pause()
    assert long.state() == long.Paused
    group.resume()
    advance(100)
    assert long.currentValue() == 100
    assert long.state() == long.Stopped


def test_group_add_pause_insert_remove_reparent_and_clear():
    group, other = QSequentialAnimationGroup(), QParallelAnimationGroup()
    pause = group.addPause(20)
    child = variant()
    group.insertAnimation(0, child)
    assert group.indexOfAnimation(pause) == 1
    assert group.duration() == 120
    other.addAnimation(child)
    assert group.animationCount() == 1
    assert other.takeAnimation(0) is child
    assert child.group() is None
    group.clear()
    assert isDeleted(pause)


def test_nested_disabled_shared_property_finishes_in_order(app, timeline):
    setAnimationsEnabled(False)
    target = Target()
    group = QSequentialAnimationGroup()
    nested = QParallelAnimationGroup(group)
    first = QPropertyAnimation(target, "level", nested)
    first.setEndValue(20)
    group.addPause(10)
    last = QPropertyAnimation(target, "level", group)
    last.setEndValue(40)
    values, finished = [], []
    first.valueChanged.connect(values.append)
    last.valueChanged.connect(values.append)
    group.finished.connect(lambda: finished.append(target.level))
    group.start()
    assert target.level == 40
    assert values == [20, 40]
    assert finished == []
    app.processEvents()
    assert finished == [40]


def test_removing_the_last_running_child_stops_the_group(timeline):
    driver, _ = timeline
    group = QSequentialAnimationGroup()
    child = QPauseAnimation(100, group)
    group.start()
    delete(child)
    assert group.currentAnimation() is None
    assert group.state() == group.Stopped
    assert not driver._timer.isActive()


def test_backward_loop_boundary_uses_end_of_previous_loop(timeline):
    _, advance = timeline
    animation = variant()
    animation.setLoopCount(2)
    animation.setDirection(animation.Backward)
    animation.start()
    advance(100)
    assert (animation.currentLoop(), animation.currentLoopTime()) == (0, 100)
    advance(200)
    assert animation.currentValue() == 0
    assert animation.state() == animation.Stopped


def test_disabled_mode_bypasses_nonterminal_easing_output(app, timeline):
    setAnimationsEnabled(False)
    animation = variant()
    animation.setEasingCurve(QEasingCurve.SineCurve)
    values = []
    animation.valueChanged.connect(values.append)
    animation.start()
    assert values == [100]
    assert animation.currentValue() == 100
    app.processEvents()


def test_disabled_infinite_child_does_not_prevent_later_children(app, timeline):
    setAnimationsEnabled(False)
    group = QSequentialAnimationGroup()
    first, last = variant(group), variant(group)
    first.setLoopCount(-1)
    group.start()
    assert first.currentValue() == last.currentValue() == 100
    assert group.currentAnimation() is last
    app.processEvents()


def test_sequential_child_finishes_at_final_boundary(timeline):
    _, advance = timeline
    group = QSequentialAnimationGroup()
    first, last = variant(group), variant(group)
    completed = []
    first.finished.connect(lambda: completed.append(first))
    last.finished.connect(lambda: completed.append(last))
    group.start()
    advance(200)
    assert completed == [first, last]
