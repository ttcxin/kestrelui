"""Thread-local event queues, timer scheduling, and event loops."""

from abc import ABC, abstractmethod
from enum import IntFlag
from enum import IntFlag
from itertools import count
from threading import Condition, Lock, RLock, current_thread, local
from time import monotonic
import sys
import weakref

from .events import QEvent, QTimerEvent, _DeferredDeleteEvent, _MetaCallEvent


class AbstractEventDispatcher(ABC):
    """Bridge an event loop to a platform-specific source of native events."""

    @abstractmethod
    def processNative(self, timeout):
        """Service native events, waiting at most timeout seconds or indefinitely."""

    @abstractmethod
    def wakeUp(self):
        """Interrupt a wait, even if it has yet to begin."""


class SimpleEventDispatcher(AbstractEventDispatcher):
    """Wait for work on a condition variable without a native event source."""

    def __init__(self):
        self._condition = Condition()
        self._woken = False

    def processNative(self, timeout):
        """Wait for a wakeup or deadline and return False."""
        with self._condition:
            self._condition.wait_for(lambda: self._woken, timeout)
            self._woken = False
        return False

    def wakeUp(self):
        """Notify the waiter or preserve a wakeup for its next wait."""
        with self._condition:
            self._woken = True
            self._condition.notify()


_local = local()


_routing_lock = RLock()
_event_sequence = count()
_timer_sequence = count()
_timer_ids = count(1)


class _PostedEvent:
    __slots__ = ("receiver", "event", "priority", "sequence")

    def __init__(self, receiver, event, priority):
        self.receiver = receiver
        self.event = event
        self.priority = priority
        self.sequence = next(_event_sequence)


class _Timer:
    __slots__ = ("owner", "callback", "interval", "deadline", "sequence", "active", "lifetime")

    def __init__(self, owner, interval, callback, lifetime, now):
        self.owner = owner._timer_ref if owner is not None else None
        self.lifetime = weakref.ref(lifetime) if lifetime is not None else None
        self.callback = callback
        self.interval = interval
        self.deadline = now + interval
        self.sequence = next(_timer_sequence)
        self.active = False


def _report_exception():
    exc_info = sys.exc_info()
    try:
        sys.excepthook(*exc_info)
    except BaseException:
        sys.__excepthook__(*sys.exc_info())
        sys.__excepthook__(*exc_info)


class ThreadData:
    """Own the dispatcher and pending work associated with one thread."""

    def __init__(self):
        self.dispatcher = SimpleEventDispatcher()
        self._public_dispatcher = None
        self.depth = 0
        self.loop_level = 0
        self.thread = None
        self.python_thread = None
        self._lock = _routing_lock
        self._pending = []
        self._batches = []
        self._timers = {}
        self._timer_clock = monotonic

    def _set_timer_clock(self, clock):
        with self._lock:
            if clock is self._timer_clock:
                return
            difference = clock() - self._timer_clock()
            for timer in self._timers.values():
                timer.deadline += difference
            self._timer_clock = clock

    def _post(self, receiver, event, priority=0):
        record = _PostedEvent(receiver, event, priority)
        with self._lock:
            self._pending.append(record)
        self.dispatcher.wakeUp()

    def _take_matching(self, receiver_ids, event_type):
        """Detach matching work, including undelivered items in active snapshots."""
        matches = []
        for batch in (self._pending, *self._batches):
            for record in batch:
                event = record.event
                if event is None or (event_type and event.type() != event_type):
                    continue
                if receiver_ids is not None and id(record.receiver) not in receiver_ids:
                    continue
                moved = _PostedEvent.__new__(_PostedEvent)
                moved.receiver, moved.event = record.receiver, event
                moved.priority, moved.sequence = record.priority, record.sequence
                record.event = None
                matches.append(moved)
        self._pending = [record for record in self._pending if record.event is not None]
        return matches

    def _remove(self, receiver, event_type):
        refs = None if receiver is None else {id(receiver)}
        with self._lock:
            removed = self._take_matching(refs, event_type)
        for record in removed:
            if isinstance(record.event, _DeferredDeleteEvent) and record.receiver is not None:
                target = record.receiver
                if target is not None:
                    target._delete_posted = False
            if isinstance(record.event, _MetaCallEvent):
                record.event.complete()

    def _transfer(self, receivers, destination):
        with self._lock:
            records = self._take_matching({id(receiver) for receiver in receivers}, 0)
            refs = {id(receiver._timer_ref) for receiver in receivers}
            timers = {
                timer_id: timer for timer_id, timer in self._timers.items()
                if id(timer.owner) in refs
            }
            for timer_id in timers:
                del self._timers[timer_id]
        for record in records:
            if isinstance(record.event, _DeferredDeleteEvent):
                record.event.depth = 0
        with destination._lock:
            destination._pending.extend(records)
            destination._timers.update(timers)
            for timer in timers.values():
                timer.deadline = destination._timer_clock() + timer.interval
        destination.dispatcher.wakeUp()

    def _eligible(self, event):
        # A request made during delivery waits until processing returns to that
        # depth. At depth zero it can also run in the first loop or manual pump.
        # A nested pump uses its own depth and therefore cannot consume it early.
        if not isinstance(event, _DeferredDeleteEvent):
            return True
        return self.depth <= max(1, event.depth)

    def _send_posted(self, receiver=None, event_type=0, excluded=()):
        from .application import QCoreApplication

        with self._lock:
            batch = self._pending
            self._pending = []
            batch.sort(key=lambda record: (-record.priority, record.sequence))
            self._batches.append(batch)

        delivered = False
        target = None
        try:
            for record in batch:
                target = None
                with self._lock:
                    event = record.event
                    if event is None:
                        continue
                    if ((receiver is not None and record.receiver is not receiver)
                            or (event_type and event.type() != event_type)
                            or (excluded and event.type() in excluded)
                            or not self._eligible(event)):
                        continue
                    target = record.receiver
                    record.event = None
                delivered = True
                try:
                    if target is not None and not target._deleted:
                        if isinstance(event, _DeferredDeleteEvent):
                            target._delete_posted = False
                        QCoreApplication.sendEvent(target, event)
                    elif record.receiver is None and isinstance(event, _MetaCallEvent):
                        event.invoke()
                except BaseException:
                    _report_exception()
                finally:
                    if isinstance(event, _MetaCallEvent):
                        event.complete()
        finally:
            with self._lock:
                self._batches.pop()
                self._pending.extend(record for record in batch if record.event is not None)
        return delivered

    def _add_timer(self, owner, interval, callback=None, lifetime=None):
        timer_id = next(_timer_ids)
        with self._lock:
            self._timers[timer_id] = _Timer(owner, interval / 1000, callback, lifetime, self._timer_clock())
        self.dispatcher.wakeUp()
        return timer_id

    def _remove_timer(self, timer_id):
        with self._lock:
            return self._timers.pop(timer_id, None) is not None

    def _clear_timers(self, owner):
        with self._lock:
            for timer_id, timer in tuple(self._timers.items()):
                if timer.owner is owner._timer_ref:
                    del self._timers[timer_id]

    def _remaining(self, timer_id):
        with self._lock:
            timer = self._timers.get(timer_id)
            if timer is None:
                return -1
            return max(0, round((timer.deadline - self._timer_clock()) * 1000))

    def _fire_timers(self, cutoff):
        from .application import QCoreApplication

        now = self._timer_clock()
        with self._lock:
            expired = [
                timer_id for timer_id, timer in self._timers.items()
                if ((timer.owner is not None and timer.owner() is None)
                    or (timer.lifetime is not None and timer.lifetime() is None))
            ]
            for timer_id in expired:
                del self._timers[timer_id]
            due = sorted(
                (timer.deadline, timer_id) for timer_id, timer in self._timers.items()
                if not timer.active and timer.sequence < cutoff and timer.deadline <= now
            )
        fired = False
        receiver = None
        for _, timer_id in due:
            receiver = None
            with self._lock:
                timer = self._timers.get(timer_id)
                if timer is None or timer.active or timer.deadline > now:
                    continue
                if timer.lifetime is not None and timer.lifetime() is None:
                    del self._timers[timer_id]
                    continue
                receiver = timer.owner() if timer.owner is not None else None
                if timer.callback is not None or receiver is None:
                    del self._timers[timer_id]
                else:
                    timer.active = True
            try:
                if timer.callback is not None and (timer.owner is None or receiver is not None):
                    fired = True
                    timer.callback()
                elif receiver is not None and not receiver._deleted:
                    fired = True
                    QCoreApplication.sendEvent(receiver, QTimerEvent(timer_id))
            except BaseException:
                _report_exception()
            finally:
                with _routing_lock:
                    destination = receiver._thread_data if receiver is not None else self
                    with destination._lock:
                        if destination is self:
                            timer.deadline = max(now + timer.interval, self._timer_clock())
                        timer.active = False
                    if destination is not self:
                        destination.dispatcher.wakeUp()
        return fired

    def _timeout(self, excluded, timers):
        with self._lock:
            if any(record.event is not None and self._eligible(record.event)
                   and (not excluded or record.event.type() not in excluded)
                   for record in self._pending):
                return 0
            deadlines = (timer.deadline for timer in self._timers.values()
                         if timers and not timer.active)
            deadline = min(deadlines, default=None)
        return None if deadline is None else max(0, deadline - self._timer_clock())

    def _iterate(self, flags, wait, loop=None):
        excluded = set()
        if flags & QEventLoop.ExcludeUserInputEvents:
            excluded.update(_input_events)
        if flags & QEventLoop.ExcludeSocketNotifiers:
            excluded.add(QEvent.SockAct)
        timers = not flags & QEventLoop.X11ExcludeTimers
        cutoff = next(_timer_sequence)
        paint_after_native = getattr(self.dispatcher, "_paint_after_native", False)
        posted_excluded = excluded | {QEvent.UpdateRequest} if paint_after_native else excluded
        delivered = self._send_posted(excluded=posted_excluded)
        fired = self._fire_timers(cutoff) if timers else False
        can_wait = wait and (not (delivered or fired) if loop is None else loop._running)
        timeout = self._timeout(excluded, timers) if can_wait else 0
        public = self._public_dispatcher
        native = (self.dispatcher.processNative(timeout) if public is None or public._deleted
                  else public._process_native(self.dispatcher, timeout))
        if paint_after_native:
            # Merge expose and input damage with the queued frame.
            delivered |= self._send_posted(event_type=QEvent.UpdateRequest)
        return delivered or fired or native


def _current_data():
    data = getattr(_local, "data", None)
    if data is None:
        data = _local.data = ThreadData()
        data.python_thread = current_thread()
    return data


_input_events = frozenset({
    QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick,
    QEvent.MouseMove, QEvent.Wheel, QEvent.KeyPress, QEvent.KeyRelease,
    QEvent.ContextMenu, QEvent.Shortcut, QEvent.ShortcutOverride, QEvent.InputMethod,
    QEvent.TabletMove, QEvent.TabletPress, QEvent.TabletRelease,
    QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel,
})


# The object layer uses the dispatcher above while QObject is initialized.
from .object import QObject as _QObject


class QEventLoop(_QObject):
    """Run and control a local event loop in the constructing thread."""

    class ProcessEventsFlag(IntFlag):
        """Controls for processing a round of pending work."""

        AllEvents = 0
        ExcludeUserInputEvents = 1
        ExcludeSocketNotifiers = 2
        WaitForMoreEvents = 4
        X11ExcludeTimers = 8
        EventLoopExec = 32
        DialogExec = 64

    ProcessEventsFlags = ProcessEventsFlag
    AllEvents = ProcessEventsFlag.AllEvents
    ExcludeUserInputEvents = ProcessEventsFlag.ExcludeUserInputEvents
    ExcludeSocketNotifiers = ProcessEventsFlag.ExcludeSocketNotifiers
    WaitForMoreEvents = ProcessEventsFlag.WaitForMoreEvents
    X11ExcludeTimers = ProcessEventsFlag.X11ExcludeTimers
    EventLoopExec = ProcessEventsFlag.EventLoopExec
    DialogExec = ProcessEventsFlag.DialogExec

    def __init__(self, parent=None):
        self._data = _current_data()
        self._running = False
        self._executing = False
        self._code = 0
        self._pending_exit = False
        self._state_lock = Lock()
        super().__init__(parent)

    def _destroy(self):
        if type(self).isRunning(self):
            type(self).exit(self)
        super()._destroy()

    def exec(self, flags=AllEvents):
        """Process events until exit is called and return its exit code."""
        self._check_thread()
        with self._state_lock:
            if self._executing:
                raise RuntimeError("event loop is already running")
            if self._pending_exit:
                self._pending_exit = False
                return self._code
            self._running = True
            self._executing = True
        self._data.depth += 1
        self._data.loop_level += 1
        try:
            while self._running:
                self._data._iterate(flags, True, self)
            with self._state_lock:
                return self._code
        finally:
            with self._state_lock:
                self._running = False
                self._executing = False
            self._data.depth -= 1
            self._data.loop_level -= 1

    exec_ = exec

    def exit(self, returnCode=0):
        """Exit this loop, or save the exit code for its next exec call."""
        with self._state_lock:
            self._code = int(returnCode)
            self._pending_exit = not self._executing
            self._running = False
        type(self).wakeUp(self)

    def quit(self):
        """Exit this loop with code zero."""
        type(self).exit(self)

    def isRunning(self):
        """Return whether the loop is running."""
        return self._running

    def processEvents(self, flags=AllEvents, maximumTime=None):
        """Process one round, or drain available rounds within maximumTime milliseconds."""
        self._check_thread()
        self._data.depth += 1
        try:
            if maximumTime is None:
                wait = bool(flags & self.WaitForMoreEvents)
                processed = self._data._iterate(flags, wait)
                if wait and not processed:
                    processed = self._data._iterate(flags, False)
                return processed
            deadline = monotonic() + maximumTime / 1000
            processed = self._data._iterate(flags, False)
            if processed:
                while monotonic() < deadline and self._data._iterate(flags, False):
                    pass
            return processed
        finally:
            self._data.depth -= 1

    def wakeUp(self):
        """Wake the dispatcher used by this loop."""
        self._data.dispatcher.wakeUp()

    def _check_thread(self):
        if _current_data() is not self._data:
            raise RuntimeError("event loop belongs to another thread")
