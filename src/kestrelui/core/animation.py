"""Event-loop driven animations, interpolation, and animation groups."""

from bisect import bisect_right
from enum import IntEnum
import os
from time import monotonic
import weakref

from kestrelui.core._dispatch import _class_method, _signal, _virtual

from .application import QCoreApplication
from .easing import QEasingCurve
from .eventloop import _current_data, _report_exception
from .events import QEvent
from .geometry import QLine, QLineF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, _round
from .object import QObject, _read_named_property, _write_named_property, delete
from .qt import Qt
from .signals import Signal
from .timer import QTimer

_animations_enabled = os.environ.get("KESTRELUI_ANIMATIONS") != "0"
_finish_event = QEvent.Type(QEvent.registerEventType())


def setAnimationsEnabled(enabled):
    """Set whether subsequent starts animate over time or jump to completion."""
    global _animations_enabled
    _animations_enabled = bool(enabled)


class _AnimationDriver:
    """Advance the running animations in one affinity thread."""

    def __init__(self):
        self._clock = monotonic
        self._running = {}
        self._callbacks = {}
        self._timer = QTimer()
        self._timer.setInterval(16)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    @classmethod
    def instance(cls):
        """Return the shared driver for the calling thread."""
        data = _current_data()
        if not hasattr(data, "_animation_driver"):
            data._animation_driver = cls()
        return data._animation_driver

    @classmethod
    def setClock(cls, fn):
        """Install a seconds-based clock for this thread, or reset with None."""
        driver = cls.instance()
        driver._clock = monotonic if fn is None else fn
        now = driver._timestamp()
        for animation in driver._running:
            driver._running[animation] = (now, animation.currentTime())

    def _timestamp(self):
        app = QCoreApplication.instance()
        clock = app._clock if self._clock is monotonic and hasattr(app, "_clock") else self._clock
        return round(clock() * 1_000_000)

    def _add(self, animation):
        self._running[animation] = (self._timestamp(), animation.currentTime())
        if not self._timer.isActive():
            self._timer.start()

    def _remove(self, animation):
        self._running.pop(animation, None)
        if not self._running and not self._callbacks:
            self._timer.stop()

    def _add_tick(self, callback):
        self._callbacks[callback] = None
        if not self._timer.isActive():
            self._timer.start()

    def _remove_tick(self, callback):
        self._callbacks.pop(callback, None)
        if not self._running and not self._callbacks:
            self._timer.stop()

    def _tick(self):
        now = self._timestamp()
        for animation, anchor in tuple(self._running.items()):
            if self._running.get(animation) is not anchor:
                continue
            start, position = anchor
            elapsed = max(0, now - start) // 1000
            if animation.direction() == animation.Backward:
                elapsed = -elapsed
            try:
                animation._seek(position + elapsed, finish=True)
            except Exception:
                _report_exception()
        for callback in tuple(self._callbacks):
            if callback in self._callbacks:
                try:
                    callback(now / 1_000_000)
                except Exception:
                    _report_exception()


class _FinishEvent(QEvent):
    def __init__(self, delete_after):
        super().__init__(_finish_event)
        self.delete_after = delete_after


class QAbstractAnimation(QObject):
    """Track state, direction, and repeated time for an animation."""

    class State(IntEnum):
        """Playback states."""

        Stopped = 0
        Paused = 1
        Running = 2

    class Direction(IntEnum):
        """Direction of motion along the timeline."""

        Forward = 0
        Backward = 1

    class DeletionPolicy(IntEnum):
        """Lifetime policy for a started animation."""

        KeepWhenStopped = 0
        DeleteWhenStopped = 1

    locals().update(State.__members__)
    locals().update(Direction.__members__)
    locals().update(DeletionPolicy.__members__)

    finished = Signal()
    stateChanged = Signal(State, State)
    currentLoopChanged = Signal(int)
    directionChanged = Signal(Direction)

    def __init__(self, parent=None):
        self._state = self.Stopped
        self._direction = self.Forward
        self._loop_count = 1
        self._loop = self._loop_time = self._time = 0
        self._policy = self.KeepWhenStopped
        self._driver = None
        self._revision = 0
        self._run = 0
        self._instant = False
        super().__init__(parent)

    def group(self):
        """Return the animation group that owns this animation."""
        parent = type(self).parent(self)
        return parent if isinstance(parent, QAnimationGroup) else None

    def duration(self):
        """Return milliseconds in one loop, or -1 for an open-ended loop."""
        raise NotImplementedError

    def totalDuration(self):
        """Return the duration of all loops, or -1 if unbounded."""
        self._check_alive()
        duration = _virtual(self, "duration")()
        if self._loop_count == 0 or duration == 0:
            return 0
        if duration < 0 or self._loop_count < 0:
            return -1
        return duration * self._loop_count

    def loopCount(self):
        """Return the number of loops, with -1 meaning infinite."""
        self._check_alive()
        return self._loop_count

    def setLoopCount(self, loopCount):
        """Set the number of times the animation will play."""
        self._check_alive()
        count = int(loopCount)
        if count < -1:
            raise ValueError("loop count must be at least -1")
        self._loop_count = count

    def currentLoop(self):
        """Return the zero-based loop index."""
        self._check_alive()
        return self._loop

    def currentLoopTime(self):
        """Return milliseconds within the current loop."""
        self._check_alive()
        return self._loop_time

    def currentTime(self):
        """Return milliseconds across all loops."""
        self._check_alive()
        return self._time

    def setCurrentTime(self, msecs):
        """Seek to a time in milliseconds across all loops."""
        self._check_alive()
        self._seek(msecs, finish=True)
        if self._driver is not None:
            self._driver._add(self)

    def _seek(self, msecs, *, finish=False, instant=False):
        duration = _virtual(self, "duration")()
        total = type(self).totalDuration(self)
        position = max(0, int(msecs))
        if total >= 0:
            position = min(position, total)
        previous_loop = self._loop
        if duration <= 0:
            loop, local = 0, position
        elif total >= 0 and position == total and total > 0:
            loop, local = self._loop_count - 1, duration
        else:
            loop, local = divmod(position, duration)
            if self._direction == self.Backward and loop and local == 0:
                loop, local = loop - 1, duration
        if instant and total < 0 and self._direction == self.Forward:
            local = max(0, duration)

        self._time, self._loop, self._loop_time = position, loop, local
        self._revision += 1
        revision = self._revision
        previous_instant, self._instant = self._instant, instant
        try:
            _virtual(self, "updateCurrentTime")(local)
        finally:
            self._instant = previous_instant
        if self._deleted or self._revision != revision:
            return
        if loop != previous_loop:
            _signal(self, "currentLoopChanged").emit(loop)
        if self._deleted or self._revision != revision:
            return
        terminal = position == (0 if self._direction == self.Backward else total)
        if finish and terminal and self._state != self.Stopped:
            self._stop(completed=True)

    def state(self):
        """Return the current playback state."""
        self._check_alive()
        return self._state

    def direction(self):
        """Return the current playback direction."""
        self._check_alive()
        return self._direction

    def setDirection(self, direction):
        """Set the playback direction while preserving the current position."""
        self._check_alive()
        direction = self.Direction(direction)
        if direction != self._direction:
            self._direction = direction
            if self._driver is not None:
                self._driver._add(self)
            _virtual(self, "updateDirection")(direction)
            if not self._deleted and self._direction == direction:
                _signal(self, "directionChanged").emit(direction)

    def _set_state(self, state):
        old = self._state
        if state == old:
            return
        self._revision += 1
        self._state = state
        _virtual(self, "updateState")(state, old)
        if not self._deleted and self._state == state:
            _signal(self, "stateChanged").emit(state, old)

    def _attach_driver(self):
        if self._thread_data is _current_data() and not self._parked:
            self._driver = _AnimationDriver.instance()
            self._driver._add(self)

    def _detach_driver(self):
        if self._driver is not None:
            self._driver._remove(self)
            self._driver = None

    def start(self, policy=DeletionPolicy.KeepWhenStopped):
        """Start at the first point in the playback direction."""
        self._check_alive()
        policy = self.DeletionPolicy(policy)
        if self._state == self.Running or self._loop_count == 0 or self._destroying:
            return
        if self._state == self.Paused:
            type(self).stop(self)
            if self._deleted or self._state != self.Stopped:
                return
        self._run += 1
        run = self._run
        self._policy = policy
        total = type(self).totalDuration(self)
        immediate = not _animations_enabled or total == 0
        if immediate:
            position = 0 if self._direction == self.Backward else max(_virtual(self, "duration")(), total)
        else:
            position = 0
            if self._direction == self.Backward:
                position = max(0, total if total >= 0 else _virtual(self, "duration")())
        self._set_state(self.Running)
        if self._deleted or self._state != self.Running or self._run != run:
            return
        self._seek(position, instant=immediate)
        if self._deleted or self._state != self.Running or self._run != run:
            return
        if immediate:
            self._stop(completed=True, deferred=True)
        else:
            self._attach_driver()

    def setPaused(self, paused):
        """Pause or resume playback."""
        (_class_method(self, 'pause') if paused else _class_method(self, "resume"))()

    def pause(self):
        """Suspend playback at the current time."""
        self._check_alive()
        if self._state == self.Running:
            self._detach_driver()
            self._set_state(self.Paused)

    def resume(self):
        """Resume a paused animation from the current time."""
        self._check_alive()
        if self._state == self.Paused:
            self._set_state(self.Running)
            if not self._deleted and self._state == self.Running:
                self._attach_driver()

    def stop(self):
        """Stop playback and retain the current time."""
        self._check_alive()
        self._stop()

    def _stop(self, *, completed=False, deferred=False):
        if self._state == self.Stopped:
            return
        policy, self._policy = self._policy, self.KeepWhenStopped
        discard = policy == self.DeleteWhenStopped
        self._detach_driver()
        self._set_state(self.Stopped)
        if self._deleted:
            return
        if completed and deferred:
            QCoreApplication.postEvent(self, _FinishEvent(discard))
        else:
            if completed:
                _signal(self, "finished").emit()
            if discard and not self._deleted:
                type(self).deleteLater(self)

    def event(self, event):
        """Deliver queued completion and detach the driver before migration."""
        if event.type() == _finish_event:
            _signal(self, "finished").emit()
            if event.delete_after and not self._deleted:
                type(self).deleteLater(self)
            return True
        if event.type() == QEvent.ThreadChange and self._driver is not None:
            type(self).stop(self)
        return super().event(event)

    def _destroy(self):
        self._detach_driver()
        super()._destroy()

    def updateCurrentTime(self, currentTime):
        """Apply the new time within the current loop."""

    def updateState(self, newState, oldState):
        """React to a change of playback state."""

    def updateDirection(self, direction):
        """React to a change of playback direction."""


def _lerp(first, last, progress):
    return first + (last - first) * progress


def _integer_lerp(first, last, progress):
    return _round(_lerp(first, last, progress))


def _geometry_lerp(first, last, progress):
    interpolate = _integer_lerp if first._convert is int else _lerp
    return type(first)(*(interpolate(a, b, progress) for a, b in zip(first._values, last._values)))


_interpolators = {
    int: _integer_lerp,
    float: _lerp,
    **dict.fromkeys((QPoint, QPointF, QSize, QSizeF, QRect, QRectF, QLine, QLineF), _geometry_lerp),
}


def registerInterpolator(type, fn):
    """Register a three-argument interpolator for a value type, or remove it with None."""
    if fn is None:
        _interpolators.pop(type, None)
    elif callable(fn):
        _interpolators[type] = fn
    else:
        raise TypeError("interpolator must be callable")


class QVariantAnimation(QAbstractAnimation):
    """Interpolate values along an eased timeline with optional keyframes."""

    valueChanged = Signal(object)

    def __init__(self, parent=None):
        self._duration = 250
        self._keys = {}
        self._easing = QEasingCurve()
        self._value = None
        super().__init__(parent)

    def duration(self):
        """Return milliseconds per loop."""
        self._check_alive()
        return self._duration

    def setDuration(self, msecs):
        """Set the duration of one loop in milliseconds."""
        self._check_alive()
        msecs = int(msecs)
        if msecs < 0:
            raise ValueError("duration cannot be negative")
        self._duration = msecs
        type(self).setCurrentTime(self, self._time)

    def startValue(self):
        """Return the explicit key at progress zero."""
        return type(self).keyValueAt(self, 0)

    def setStartValue(self, value):
        """Set the key at progress zero."""
        type(self).setKeyValueAt(self, 0, value)

    def endValue(self):
        """Return the explicit key at progress one."""
        return type(self).keyValueAt(self, 1)

    def setEndValue(self, value):
        """Set the key at progress one."""
        type(self).setKeyValueAt(self, 1, value)

    def keyValueAt(self, step):
        """Return the explicit key at step, or None."""
        self._check_alive()
        return self._keys.get(float(step))

    def keyValues(self):
        """Return normalized key and value pairs in ascending order."""
        self._check_alive()
        return sorted(self._keys.items())

    def setKeyValueAt(self, step, value):
        """Set a normalized key, or remove it with None."""
        self._check_alive()
        step = float(step)
        if not 0 <= step <= 1:
            raise ValueError("key step must be between zero and one")
        if value is None:
            self._keys.pop(step, None)
        else:
            self._keys[step] = value
        _virtual(self, "updateCurrentTime")(self._loop_time)

    def setKeyValues(self, values):
        """Replace all keyframes with normalized step and value pairs."""
        self._check_alive()
        keys = {float(step): value for step, value in values}
        if any(not 0 <= step <= 1 for step in keys):
            raise ValueError("key step must be between zero and one")
        self._keys = {step: value for step, value in keys.items() if value is not None}
        _virtual(self, "updateCurrentTime")(self._loop_time)

    def easingCurve(self):
        """Return a copy of the easing curve."""
        self._check_alive()
        return QEasingCurve(self._easing)

    def setEasingCurve(self, easing):
        """Set the easing curve from a curve or a curve type."""
        self._check_alive()
        self._easing = QEasingCurve(easing)
        _virtual(self, "updateCurrentTime")(self._loop_time)

    def currentValue(self):
        """Return the value at the current time."""
        self._check_alive()
        return self._value

    def _effective_keys(self):
        return type(self).keyValues(self)

    def updateCurrentTime(self, currentTime):
        """Interpolate and publish the value for this time within the loop."""
        keys = self._effective_keys()
        progress = currentTime / self._duration if self._duration else int(self._direction == self.Forward)
        if self._instant:
            progress = int(self._direction == self.Forward)
        else:
            progress = self._easing.valueForProgress(progress)
        value = None
        if len(keys) == 1:
            value = keys[0][1]
        elif keys:
            index = min(len(keys) - 1, max(1, bisect_right(keys, progress, key=lambda pair: pair[0])))
            left, first = keys[index - 1]
            right, last = keys[index]
            if progress == left:
                value = first
            elif progress == right:
                value = last
            else:
                value = _virtual(self, "interpolated")(first, last, (progress - left) / (right - left))
        previous, self._value = self._value, value
        _virtual(self, "updateCurrentValue")(value)
        if not self._deleted and self._value is value:
            try:
                changed = previous is not value and bool(previous != value)
            except (TypeError, ValueError):
                changed = True
            if changed or (self._instant and value is not None):
                _signal(self, "valueChanged").emit(value)

    def updateCurrentValue(self, value):
        """Apply the interpolated value in a subclass."""

    def interpolated(self, fromValue, toValue, progress):
        """Interpolate supported values, allowing extrapolation."""
        if type(fromValue) is type(toValue):
            fn = _interpolators.get(type(fromValue))
            if fn is not None:
                return fn(fromValue, toValue, progress)
        hook = getattr(fromValue, "_interpolate", None)
        if callable(hook):
            return hook(toValue, progress)
        if type(fromValue) in (float, int) and type(toValue) in (float, int):
            return _lerp(fromValue, toValue, progress)
        return None


class QPropertyAnimation(QVariantAnimation):
    """Animate a named property of a QObject without owning the target."""

    def __init__(self, target=None, propertyName=b"", parent=None):
        if isinstance(target, QObject) and not propertyName and parent is None:
            # The one-QObject overload constructs an animation with a parent.
            parent, target = target, None
        self._target_ref = None
        self._target_connection = None
        self._name = b""
        self._default = None
        super().__init__()
        type(self).setPropertyName(self, propertyName)
        type(self).setTargetObject(self, target)
        if parent is not None:
            type(self).setParent(self, parent)

    def targetObject(self):
        """Return the live target object, if any."""
        self._check_alive()
        target = self._target_ref() if self._target_ref is not None else None
        return target if target is not None and not target._deleted else None

    def setTargetObject(self, target):
        """Replace the object whose property is animated while stopped."""
        self._check_alive()
        if self._state != self.Stopped or type(self).targetObject(self) is target:
            return
        if target is not None:
            if not isinstance(target, QObject):
                raise TypeError("target must be a QObject or None")
            target._check_alive()
        old = type(self).targetObject(self)
        if old is not None:
            old.destroyed.disconnect(self._target_connection)
        self._target_ref = weakref.ref(target) if target is not None else None
        self._target_connection = _signal(target, "destroyed").connect(self._target_destroyed) if target is not None else None
        self._default = None

    def _target_destroyed(self, target):
        if type(self).targetObject(self) is target:
            self._target_ref = None
            self._target_connection = None
            self._default = None
            type(self).stop(self)

    def propertyName(self):
        """Return the target property name as bytes."""
        self._check_alive()
        return self._name

    def setPropertyName(self, name):
        """Set the target property name while stopped."""
        self._check_alive()
        if self._state == self.Stopped:
            if isinstance(name, str):
                name = name.encode()
            if not isinstance(name, bytes):
                raise TypeError("property name must be str or bytes")
            name.decode()
            self._name = name
            self._default = None

    def _effective_keys(self):
        keys = self._keys.copy()
        if self._default is not None:
            keys.setdefault(0 if self._direction == self.Forward else 1, self._default)
        return sorted(keys.items())

    def updateState(self, newState, oldState):
        """Capture the target's starting property when playback begins."""
        if oldState == self.Stopped and newState != self.Stopped:
            target = type(self).targetObject(self)
            name = self._name.decode()
            if target is None or target._destroying or not name:
                type(self).stop(self)
                return
            self._default = _read_named_property(target, name)

    def updateCurrentValue(self, value):
        """Write the value to the target while the animation is active."""
        if self._state == self.Stopped or value is None:
            return
        target = type(self).targetObject(self)
        if target is None or target._destroying:
            type(self).stop(self)
            return
        _write_named_property(target, self._name.decode(), value)


class QAnimationGroup(QAbstractAnimation):
    """Own animations whose timelines are controlled by a single group."""

    def __init__(self, parent=None):
        self._animations = []
        self._position = None
        self._position_loop = None
        super().__init__(parent)

    def animationCount(self):
        """Return the number of animations in the group."""
        self._check_alive()
        return len(self._animations)

    def animationAt(self, index):
        """Return the animation at index, or None outside the group."""
        self._check_alive()
        return self._animations[index] if 0 <= index < len(self._animations) else None

    def indexOfAnimation(self, animation):
        """Return the child's index, or -1 if it is absent."""
        self._check_alive()
        return next((i for i, child in enumerate(self._animations) if child is animation), -1)

    def addAnimation(self, animation):
        """Append an animation and take ownership of it."""
        type(self).insertAnimation(self, type(self).animationCount(self), animation)

    def insertAnimation(self, index, animation):
        """Insert an animation at index, transferring ownership if needed."""
        self._check_alive()
        if not isinstance(animation, QAbstractAnimation):
            raise TypeError("only animations can be added to a group")
        if not 0 <= index <= len(self._animations):
            raise IndexError("animation index out of range")
        previous = type(self).indexOfAnimation(self, animation)
        if previous >= 0:
            self._animations.pop(previous)
            index = min(index, len(self._animations))
        else:
            animation.setParent(self)
            if animation.parent() is not self:
                return
            self._animations.remove(animation)
        self._animations.insert(index, animation)

    def takeAnimation(self, index):
        """Detach and return the animation at index."""
        child = type(self).animationAt(self, index)
        if child is not None:
            type(child).setParent(child, None)
        return child

    def removeAnimation(self, animation):
        """Detach an animation and release ownership."""
        index = type(self).indexOfAnimation(self, animation)
        if index >= 0:
            type(self).takeAnimation(self, index)

    def clear(self):
        """Destroy every animation owned by the group."""
        self._check_alive()
        for child in tuple(self._animations):
            if not child._deleted and type(child).parent(child) is self:
                delete(child)

    def childEvent(self, event):
        """Track animation children added or removed through QObject parenting."""
        child = event.child()
        if isinstance(child, QAbstractAnimation):
            if event.type() == QEvent.ChildAdded and type(child).parent(child) is self:
                self._animations.append(child)
                if child._state != self.Stopped:
                    type(child).stop(child)
            elif event.type() == QEvent.ChildRemoved:
                self._animations[:] = [animation for animation in self._animations if animation is not child]
                if not child._deleted and child._state != self.Stopped:
                    type(child).stop(child)
                self._child_removed(child)
                if not self._animations and self._state != self.Stopped:
                    type(self).stop(self)
        super().childEvent(event)

    def _child_removed(self, child):
        pass

    def updateDirection(self, direction):
        """Apply the playback direction to each child."""
        for child in tuple(self._animations):
            if not child._deleted:
                type(child).setDirection(child, direction)

    def updateState(self, newState, oldState):
        """Propagate pauses and stops and reset traversal on a fresh start."""
        if oldState == self.Stopped:
            self._position = self._position_loop = None
        for child in tuple(self._animations):
            if child._deleted or type(child).parent(child) is not self:
                continue
            if newState == self.Stopped:
                child._stop()
            elif child._state != self.Stopped:
                child._set_state(newState)

    def updateCurrentTime(self, currentTime):
        """Drive owned animations at the current time in the group loop."""
        if self._instant:
            children = tuple(self._animations)
            if self._direction == self.Backward:
                children = reversed(children)
            for child in children:
                if self._deleted or self._state == self.Stopped:
                    break
                if child._deleted or type(child).parent(child) is not self:
                    continue
                self._instant_child(child)
                if not self._deleted and not child._deleted:
                    end = max(type(child).totalDuration(child), _virtual(child, "duration")(), 0)
                    self._drive(child, end if self._direction == self.Forward else 0, False)
            return
        if self._position_loop is not None and self._position_loop != self._loop:
            boundary = _virtual(self, "duration")() if self._loop > self._position_loop else 0
            if boundary >= 0:
                self._apply_time(boundary, self._position)
            if self._deleted:
                return
            for child in tuple(self._animations):
                if not child._deleted:
                    child._stop()
            self._position = None
        old_position = self._position
        self._position, self._position_loop = currentTime, self._loop
        self._apply_time(currentTime, old_position)

    def _instant_child(self, child):
        pass

    def _drive(self, child, time, active):
        if child._deleted or type(child).parent(child) is not self or type(child).loopCount(child) == 0:
            return
        type(child).setDirection(child, self._direction)
        if child._deleted or type(child).parent(child) is not self:
            return
        if self._state != self.Stopped:
            child._detach_driver()
            child._set_state(self._state)
            if child._deleted or child._state == self.Stopped:
                return
        child._seek(time, instant=self._instant)
        if not active and not child._deleted:
            child._stop(completed=True, deferred=self._instant)


class QSequentialAnimationGroup(QAnimationGroup):
    """Play each child in order, one at a time."""

    currentAnimationChanged = Signal(object)

    def __init__(self, parent=None):
        self._current = None
        super().__init__(parent)

    def duration(self):
        """Return the sum of the child durations, or -1 if unbounded."""
        self._check_alive()
        durations = [type(child).totalDuration(child) for child in self._animations]
        return -1 if -1 in durations else sum(durations)

    def currentAnimation(self):
        """Return the child at the current position in the timeline."""
        self._check_alive()
        if self._current is not None:
            return self._current
        return self._animations[0] if self._animations else None

    def addPause(self, msecs):
        """Append a pause and return it."""
        return type(self).insertPause(self, type(self).animationCount(self), msecs)

    def insertPause(self, index, msecs):
        """Insert a pause and return it."""
        pause = QPauseAnimation(msecs)
        type(self).insertAnimation(self, index, pause)
        return pause

    def _child_removed(self, child):
        if child is self._current:
            self._current = None
            _signal(self, "currentAnimationChanged").emit(type(self).currentAnimation(self))

    def _instant_child(self, child):
        self._set_current(child)

    def _set_current(self, child):
        if self._current is not child:
            self._current = child
            _signal(self, "currentAnimationChanged").emit(child)

    def _apply_time(self, position, previous):
        spans = []
        offset = 0
        for child in tuple(self._animations):
            duration = type(child).totalDuration(child)
            end = offset + duration if duration >= 0 else float("inf")
            spans.append((child, offset, end))
            if duration < 0:
                break
            offset = end
        if not spans:
            return
        forward = self._direction == self.Forward
        if forward:
            current = next((item[0] for item in spans if position < item[2]), spans[-1][0])
        else:
            current = next((item[0] for item in reversed(spans) if position > item[1]), spans[0][0])
        if previous is None:
            previous = 0 if forward else spans[-1][2]
            if previous == float("inf"):
                previous = position
            fresh = True
        else:
            fresh = False
        ascending = position > previous or (position == previous and forward)
        low, high = sorted((previous, position))
        for child, begin, end in spans if ascending else reversed(spans):
            if self._deleted or child._deleted or type(child).parent(child) is not self:
                continue
            if child is current:
                self._set_current(child)
                if self._deleted:
                    return
                active = position < end if forward else position > begin
                self._drive(child, position - begin, active)
            elif (low < end and begin < high
                  or (fresh or position != previous) and begin == end and low <= begin <= high
                  or child._state != self.Stopped):
                endpoint = min(end, max(begin, position))
                self._drive(child, endpoint - begin, False)


class QParallelAnimationGroup(QAnimationGroup):
    """Play all children concurrently on a common timeline."""

    def duration(self):
        """Return the maximum child duration, or -1 if unbounded."""
        self._check_alive()
        durations = [type(child).totalDuration(child) for child in self._animations]
        return -1 if -1 in durations else max(durations, default=0)

    def _apply_time(self, position, previous):
        for child in tuple(self._animations):
            if self._deleted or child._deleted or type(child).parent(child) is not self:
                continue
            end = type(child).totalDuration(child)
            if end < 0:
                self._drive(child, position, True)
                continue
            if self._direction == self.Forward:
                active = position < end
                crossed = previous is None or (previous < end <= position)
            else:
                active = 0 < position <= end
                crossed = previous is None and position <= end or (
                    previous is not None and position < end <= previous)
            if active or crossed or child._state != self.Stopped:
                self._drive(child, min(position, end), active)


class QPauseAnimation(QAbstractAnimation):
    """Occupy a fixed amount of time without changing a value."""

    def __init__(self, msecs=250, parent=None):
        if isinstance(msecs, QObject) and parent is None:
            parent, msecs = msecs, 250
        self._duration = int(msecs)
        if self._duration < 0:
            raise ValueError("duration cannot be negative")
        super().__init__(parent)

    def duration(self):
        """Return the pause length in milliseconds."""
        self._check_alive()
        return self._duration

    def setDuration(self, msecs):
        """Set the pause length in milliseconds."""
        self._check_alive()
        msecs = int(msecs)
        if msecs < 0:
            raise ValueError("duration cannot be negative")
        self._duration = msecs
