"""A QObject-owned event loop over the thread-local dispatcher."""

from threading import Lock
from time import monotonic

from .eventloop import _ProcessEventsFlag, _current_data
from .object import QObject


class QEventLoop(QObject):
    """Run and control a local event loop in the constructing thread."""

    ProcessEventsFlag = _ProcessEventsFlag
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
        if self.isRunning():
            self.exit()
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

    exec_ = exec

    def exit(self, returnCode=0):
        """Exit this loop, or save the exit code for its next exec call."""
        with self._state_lock:
            self._code = int(returnCode)
            self._pending_exit = not self._executing
            self._running = False
        self.wakeUp()

    def quit(self):
        """Exit this loop with code zero."""
        self.exit()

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
