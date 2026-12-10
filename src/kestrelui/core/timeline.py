"""Timer-driven progress, value and frame interpolation."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal

from .easing import QEasingCurve
from .object import QObject
from .signals import Signal
from .timer import QTimer


class QTimeLine(QObject):
    """Advance a time interval and map it to an eased value and frame."""

    class State(IntEnum):
        """The current lifecycle of the timeline."""
        NotRunning = 0
        Paused = 1
        Running = 2

    class Direction(IntEnum):
        """Choose the direction in which time advances."""
        Forward = 0
        Backward = 1

    class CurveShape(IntEnum):
        """Legacy names for built-in progress curves."""
        EaseInCurve = 0
        EaseOutCurve = 1
        EaseInOutCurve = 2
        LinearCurve = 3
        SineCurve = 4
        CosineCurve = 5

    locals().update(State.__members__)
    locals().update(Direction.__members__)
    locals().update(CurveShape.__members__)

    _curves = (QEasingCurve.InCurve, QEasingCurve.OutCurve, QEasingCurve.InOutSine,
               QEasingCurve.Linear, QEasingCurve.SineCurve, QEasingCurve.CosineCurve)

    valueChanged = Signal(float)
    frameChanged = Signal(int)
    stateChanged = Signal(State)
    finished = Signal()

    def __init__(self, duration=1000, parent=None):
        super().__init__(parent)
        self._duration = 1000
        type(self).setDuration(self, duration)
        self._start = self._end = self._time = 0
        self._curveshape = self.EaseInOutCurve
        self._easing = QEasingCurve(QEasingCurve.InOutSine)
        self._direction = self.Forward
        self._state = self.NotRunning
        self._loops = 1
        self._completed = 0
        self._origin = 0.0
        self._offset = 0
        self._generation = 0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

    def duration(self):
        """Return the length of one traversal in milliseconds."""
        return self._duration

    def setDuration(self, duration):
        """Set the length of each traversal in milliseconds."""
        if duration > 0:
            self._duration = int(duration)

    def setFrameRange(self, startFrame, endFrame):
        """Set the frame values at the beginning and end."""
        self._start, self._end = int(startFrame), int(endFrame)

    def startFrame(self):
        """Return the first frame."""
        return self._start

    def setStartFrame(self, frame):
        """Set the first frame."""
        self._start = int(frame)

    def endFrame(self):
        """Return the last frame."""
        return self._end

    def setEndFrame(self, frame):
        """Set the final frame."""
        self._end = int(frame)

    def curveShape(self):
        """Return the closest legacy curve shape for the configured easing."""
        return self._curveshape

    def setCurveShape(self, shape):
        """Select a legacy built-in curve."""
        self._curveshape = self.CurveShape(shape)
        self._easing = QEasingCurve(self._curves[shape])

    def easingCurve(self):
        """Return a copy of the configured easing curve."""
        return QEasingCurve(self._easing)

    def setEasingCurve(self, curve):
        """Set the easing curve used to map time to value."""
        self._easing = QEasingCurve(curve)
        try:
            self._curveshape = self.CurveShape(self._curves.index(self._easing.type()))
        except ValueError:
            self._curveshape = self.EaseInOutCurve

    def direction(self):
        """Return the direction of time progression."""
        return self._direction

    def setDirection(self, direction):
        """Change direction without jumping to a different current time."""
        direction = self.Direction(direction)
        if direction != self._direction:
            self._direction = direction
            self._anchor()

    def toggleDirection(self):
        """Reverse the direction of time progression."""
        type(self).setDirection(self, self.Backward if self._direction == self.Forward else self.Forward)

    def loopCount(self):
        """Return the number of traversals, with zero meaning unlimited."""
        return self._loops

    def setLoopCount(self, count):
        """Set how many traversals are run before the timeline finishes."""
        self._loops = max(0, int(count))

    def updateInterval(self):
        """Return the timer interval in milliseconds."""
        return self._timer.interval()

    def setUpdateInterval(self, interval):
        """Set the polling interval in milliseconds."""
        self._timer.setInterval(max(0, int(interval)))

    def state(self):
        """Return the timeline's current state."""
        return self._state

    def _set_state(self, state):
        if self._state != state:
            self._state = state
            _signal(self, "stateChanged").emit(state)

    def currentTime(self):
        """Return the current millisecond position in one traversal."""
        return self._time

    def currentValue(self):
        """Return the interpolated value at the current time."""
        return type(self).valueForTime(self, self._time)

    def currentFrame(self):
        """Return the frame at the current time."""
        return type(self).frameForTime(self, self._time)

    def valueForTime(self, msec):
        """Map a millisecond position to its eased value."""
        return self._easing.valueForProgress(min(1.0, max(0.0, msec / self._duration)))

    def frameForTime(self, msec):
        """Interpolate the frame for a millisecond position."""
        return self._start + int((self._end - self._start) * type(self).valueForTime(self, msec))

    def _update(self, msec):
        old_value, old_frame = type(self).currentValue(self), type(self).currentFrame(self)
        self._time = max(0, min(self._duration, int(msec)))
        value, frame = type(self).currentValue(self), type(self).currentFrame(self)
        if value != old_value:
            _signal(self, "valueChanged").emit(value)
        if frame != old_frame and not self._deleted:
            _signal(self, "frameChanged").emit(frame)

    def _anchor(self):
        self._origin = self._thread_data._timer_clock()
        self._offset = self._time if self._direction == self.Forward else self._duration - self._time

    def setCurrentTime(self, msec):
        """Move to a millisecond position and emit any changes."""
        self._update(msec)
        self._anchor()

    def start(self):
        """Start at the beginning in the configured direction."""
        if self._state == self.Running:
            return
        self._generation += 1
        generation = self._generation
        self._completed = 0
        self._update(0 if self._direction == self.Forward else self._duration)
        if self._deleted or generation != self._generation:
            return
        self._anchor()
        self._timer.start()
        self._set_state(self.Running)

    def stop(self):
        """Stop the timeline without emitting finished."""
        self._generation += 1
        self._timer.stop()
        self._set_state(self.NotRunning)

    def setPaused(self, paused):
        """Pause an active timeline or continue a paused one."""
        if paused and self._state == self.Running:
            self._timer.stop()
            self._set_state(self.Paused)
        elif not paused and self._state == self.Paused:
            type(self).resume(self)

    def resume(self):
        """Continue a stopped or paused timeline at its current position."""
        if self._state != self.Running:
            self._anchor()
            self._timer.start()
            self._set_state(self.Running)

    def _tick(self):
        generation = self._generation
        now = self._thread_data._timer_clock()
        elapsed = self._offset + round((now - self._origin) * 1000)
        loops, position = divmod(max(0, elapsed), self._duration)
        complete = self._loops and self._completed + loops >= self._loops
        if loops:
            self._completed += loops
            self._offset, self._origin = position, now
        if complete:
            position = self._duration
        self._update(position if self._direction == self.Forward else self._duration - position)
        if complete and not self._deleted and generation == self._generation and self._state == self.Running:
            type(self).stop(self)
            _signal(self, "finished").emit()
