"""Event-loop timers and a monotonic elapsed-time clock."""

from enum import IntEnum
from time import monotonic_ns
import weakref

from kestrelui.core._dispatch import _signal

from .eventloop import _current_data, _routing_lock
from .object import QObject
from .qt import Qt
from .signals import Signal, _BoundSignal, _receiver_of, _weak_invoker


class QTimer(QObject):
    """Emit timeout at a specified interval while the object's event loop runs."""

    timeout = Signal()

    def __init__(self, parent=None, *, interval=0, singleShot=False, timerType=Qt.CoarseTimer):
        super().__init__(parent)
        self._timer_id = 0
        self._interval = int(interval)
        self._single_shot = bool(singleShot)
        self._timer_type = Qt.TimerType(timerType)

    def start(self, msec=None):
        """Start or restart this timer, optionally setting a new interval."""
        self._check_alive()
        if self._thread_data is not _current_data():
            return
        if msec is not None:
            self._interval = int(msec)
        type(self).stop(self)
        self._timer_id = type(self).startTimer(self, self._interval, self._timer_type)

    def stop(self):
        """Stop this timer."""
        self._check_alive()
        if self._timer_id and self._thread_data is _current_data():
            type(self).killTimer(self, self._timer_id)
            self._timer_id = 0

    def setInterval(self, msec):
        """Change the interval and restart the countdown if active."""
        self._check_alive()
        self._interval = int(msec)
        if self._timer_id:
            type(self).start(self)

    def interval(self):
        """Return the configured interval in milliseconds."""
        self._check_alive()
        return self._interval

    def setSingleShot(self, singleShot):
        """Set whether the timer stops before its first timeout."""
        self._check_alive()
        self._single_shot = bool(singleShot)

    def isSingleShot(self):
        """Return whether the timer is configured to time out once."""
        self._check_alive()
        return self._single_shot

    def isActive(self):
        """Return whether the timer is running."""
        self._check_alive()
        return bool(self._timer_id)

    def remainingTime(self):
        """Return milliseconds until the next timeout, or -1 if inactive."""
        self._check_alive()
        return self._thread_data._remaining(self._timer_id)

    def timerId(self):
        """Return the running timer's ID, or -1 if inactive."""
        self._check_alive()
        return self._timer_id or -1

    def setTimerType(self, timerType):
        """Set the requested timer type."""
        self._check_alive()
        self._timer_type = Qt.TimerType(timerType)

    def timerType(self):
        """Return the requested timer type."""
        self._check_alive()
        return self._timer_type

    def timerEvent(self, event):
        """Emit a timeout for this QTimer's active timer."""
        self._check_alive()
        if self._timer_id and event.timerId() == self._timer_id:
            if self._single_shot:
                type(self).stop(self)
            _signal(self, "timeout").emit()

    @staticmethod
    def singleShot(msec, *args):
        """Schedule a callable or bound signal to run once after msec milliseconds."""
        if len(args) == 1:
            slot = args[0]
        elif len(args) == 2:
            Qt.TimerType(args[0])
            slot = args[1]
        else:
            raise TypeError("singleShot expects a callable or a timer type and callable")
        receiver = None
        if isinstance(slot, _BoundSignal):
            receiver = slot._source()
            callback = slot.emit
        elif callable(slot):
            receiver = _receiver_of(slot)
            callback = slot
            if receiver is not None:
                resolve = _weak_invoker(slot, receiver, lambda _: None)

                def callback():
                    method = resolve()
                    if method is not None:
                        method()
        else:
            raise TypeError("singleShot expects a callable or bound signal")
        msec = int(msec)
        if msec < 0:
            return
        with _routing_lock:
            if receiver is not None:
                receiver._check_alive()
            data = _current_data() if receiver is None else receiver._thread_data
            data._add_timer(receiver, msec, callback)


class QBasicTimer:
    """Manage a single timer ID that delivers events to a QObject."""

    __slots__ = ("_id", "_receiver", "__weakref__")

    def __init__(self):
        self._id = 0
        self._receiver = None

    def start(self, msec, *args):
        """Start the timer for a receiver, optionally choosing a timer type."""
        if len(args) == 1:
            receiver = args[0]
            timer_type = Qt.CoarseTimer
        elif len(args) == 2:
            timer_type, receiver = args
        else:
            raise TypeError("start expects a receiver or timer type and receiver")
        Qt.TimerType(timer_type)
        self.stop()
        if receiver is not None:
            self._id = receiver._start_timer(msec, lifetime=self)
            self._receiver = weakref.ref(receiver) if self._id else None

    def stop(self):
        """Stop the timer if it is active."""
        if self._receiver is not None:
            with _routing_lock:
                receiver = self._receiver()
                if receiver is not None:
                    receiver._thread_data._remove_timer(self._id)
            self._receiver = None
            self._id = 0

    def isActive(self):
        """Return whether the receiver still owns an active timer."""
        receiver = self._receiver() if self._receiver is not None else None
        return receiver is not None and receiver._thread_data._remaining(self._id) >= 0

    def timerId(self):
        """Return the timer ID or zero if inactive."""
        return self._id if self.isActive() else 0


def _milliseconds(nanoseconds):
    milliseconds = abs(nanoseconds) // 1_000_000
    return -milliseconds if nanoseconds < 0 else milliseconds


class QElapsedTimer:
    """Measure elapsed time without depending on the wall clock."""

    __slots__ = ("_start",)

    class ClockType(IntEnum):
        """Clock identifiers for elapsed time sources."""

        SystemTime = 0
        MonotonicClock = 1
        TickCounter = 2
        MachAbsoluteTime = 3
        PerformanceCounter = 4

    SystemTime = ClockType.SystemTime
    MonotonicClock = ClockType.MonotonicClock
    TickCounter = ClockType.TickCounter
    MachAbsoluteTime = ClockType.MachAbsoluteTime
    PerformanceCounter = ClockType.PerformanceCounter

    def __init__(self):
        self._start = None

    @staticmethod
    def clockType():
        """Return the clock type used by this implementation."""
        return QElapsedTimer.MonotonicClock

    @staticmethod
    def isMonotonic():
        """Return True because the clock cannot move backward."""
        return True

    def isValid(self):
        """Return whether the timer holds a start timestamp."""
        return self._start is not None

    def invalidate(self):
        """Clear the start timestamp."""
        self._start = None

    def start(self):
        """Record the current monotonic timestamp."""
        self._start = monotonic_ns()

    def restart(self):
        """Restart and return elapsed milliseconds since the previous start."""
        previous = self._timestamp()
        self._start = monotonic_ns()
        return _milliseconds(self._start - previous)

    def _timestamp(self):
        if self._start is None:
            raise RuntimeError("elapsed timer has not been started")
        return self._start

    def nsecsElapsed(self):
        """Return nanoseconds since the timer was started."""
        return monotonic_ns() - self._timestamp()

    def elapsed(self):
        """Return whole milliseconds since the timer was started."""
        return _milliseconds(self.nsecsElapsed())

    def hasExpired(self, timeout):
        """Return whether elapsed time exceeds the timeout in milliseconds."""
        return timeout >= 0 and self.elapsed() > timeout

    def msecsSinceReference(self):
        """Return the start timestamp in milliseconds on the monotonic clock."""
        return _milliseconds(self._timestamp())

    def msecsTo(self, other):
        """Return milliseconds from this timer's start to the other's start."""
        return _milliseconds(other._timestamp() - self._timestamp())

    def secsTo(self, other):
        """Return whole seconds from this timer's start to the other's start."""
        difference = other._timestamp() - self._timestamp()
        return (1 if difference >= 0 else -1) * (abs(difference) // 1_000_000_000)

    def __eq__(self, other):
        if not isinstance(other, QElapsedTimer):
            return NotImplemented
        return self._start == other._start

    def __lt__(self, other):
        if not isinstance(other, QElapsedTimer):
            return NotImplemented
        return self._timestamp() < other._timestamp()
