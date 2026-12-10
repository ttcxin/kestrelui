"""Thread objects and synchronization primitives for the core event system."""

from enum import IntEnum
import threading
from time import sleep

from kestrelui.core._dispatch import _signal, _virtual

from .eventloop import QEventLoop, ThreadData, _current_data, _local, _report_exception, _routing_lock
from .events import QEvent
from .object import QObject
from .signals import Signal


def _thread_for_data(data):
    with _routing_lock:
        if data.thread is None:
            adopted = QThread.__new__(QThread)
            QObject.__init__(adopted)
            adopted._thread_data = data
            adopted._init_thread(data, data.python_thread)
            data.thread = adopted
        return data.thread


class QThread(QObject):
    """Run Python work and an optional event loop in a separate thread."""

    class Priority(IntEnum):
        """Scheduling preference requested by the caller."""

        IdlePriority = 0
        LowestPriority = 1
        LowPriority = 2
        NormalPriority = 3
        HighPriority = 4
        HighestPriority = 5
        TimeCriticalPriority = 6
        InheritPriority = 7

    locals().update(Priority.__members__)

    started = Signal()
    finished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._init_thread(ThreadData())
        self._worker_data.thread = self

    @staticmethod
    def create(function, *args, **kwargs):
        """Return a thread that calls function with the supplied arguments."""
        thread = QThread()
        thread.run = lambda: function(*args, **kwargs)
        return thread

    def _init_thread(self, data, adopted=None):
        self._worker_data = data
        self._python_thread = adopted
        self._state = threading.RLock()
        self._loop = None
        self._exit_code = None
        self._running = adopted is not None
        self._finished = False
        self._interrupt = False
        self._adopted = adopted is not None
        self._priority = self.InheritPriority

    def start(self, priority=Priority.InheritPriority):
        """Start the worker and record its requested scheduling priority."""
        self._check_alive()
        priority = self.Priority(priority)
        with self._state:
            if self._running or self._adopted:
                return
            self._running = True
            self._finished = False
            self._interrupt = False
            self._exit_code = None
            self._priority = priority
            # Qt workers do not participate in Python's interpreter shutdown join.
            thread = threading.Thread(target=self._bootstrap, name=type(self).objectName(self) or None,
                                      daemon=True)
            self._python_thread = thread
            try:
                thread.start()
            except BaseException:
                self._running = False
                self._python_thread = None
                raise

    def priority(self):
        """Return the running worker's requested priority."""
        self._check_alive()
        with self._state:
            return self._priority if self._running else self.InheritPriority

    def setPriority(self, priority):
        """Record a scheduling preference on a running worker."""
        self._check_alive()
        priority = self.Priority(priority)
        with self._state:
            if self._running and priority != self.InheritPriority:
                self._priority = priority

    def _bootstrap(self):
        _local.data = self._worker_data
        self._worker_data.python_thread = threading.current_thread()
        try:
            _signal(self, "started").emit()
            _virtual(self, "run")()
        except BaseException:
            _report_exception()
        finally:
            try:
                try:
                    if not self._deleted:
                        _signal(self, "finished").emit()
                except BaseException:
                    _report_exception()
                finally:
                    self._worker_data._send_posted(event_type=QEvent.DeferredDelete)
            finally:
                with self._state:
                    self._running = False
                    self._finished = True

    def run(self):
        """Run the worker event loop by default. Override this to do other work."""
        type(self).exec(self)

    def exec(self):
        """Run the worker event loop until exit and return its exit code."""
        self._check_alive()
        if _current_data() is not self._worker_data:
            raise RuntimeError("QThread.exec must run in its worker thread")
        with self._state:
            if self._loop is not None:
                raise RuntimeError("QThread event loop is already running")
            loop = self._loop = QEventLoop()
            if self._exit_code is not None:
                loop.exit(self._exit_code)
                self._exit_code = None
        try:
            return loop.exec()
        finally:
            with self._state:
                self._loop = None

    exec_ = exec

    def exit(self, returnCode=0):
        """Stop the worker event loop with the specified code."""
        self._check_alive()
        with self._state:
            if self._loop is not None:
                self._loop.exit(returnCode)
            elif self._running:
                self._exit_code = int(returnCode)

    def quit(self):
        """Stop the worker event loop with code zero."""
        type(self).exit(self)

    def wait(self, msecs=None):
        """Join the worker, returning False on timeout or a self-join."""
        self._check_alive()
        with self._state:
            worker = self._python_thread
        if worker is None:
            return True
        if worker is threading.current_thread():
            return False
        timeout = None if msecs is None or msecs < 0 or msecs >= 0xFFFFFFFF else msecs / 1000
        worker.join(timeout)
        return not worker.is_alive()

    def isRunning(self):
        """Return whether the worker is running."""
        self._check_alive()
        if self._adopted:
            return self._python_thread.is_alive()
        return self._running

    def loopLevel(self):
        """Return the number of active event loops in this thread."""
        self._check_alive()
        return self._worker_data.loop_level

    def isFinished(self):
        """Return whether the worker run has finished."""
        self._check_alive()
        if self._adopted:
            return not self._python_thread.is_alive()
        return self._finished

    def requestInterruption(self):
        """Set a cooperative interruption flag on an active worker."""
        self._check_alive()
        with self._state:
            if self._running:
                self._interrupt = True

    def isInterruptionRequested(self):
        """Return whether interruption was requested for the current run."""
        self._check_alive()
        return self._running and self._interrupt

    @staticmethod
    def currentThread():
        """Return the wrapper for the calling thread."""
        return _thread_for_data(_current_data())

    @staticmethod
    def currentThreadId():
        """Return the calling thread's Python identifier."""
        return threading.get_ident()

    @staticmethod
    def sleep(secs):
        """Suspend the calling thread for the given number of seconds."""
        sleep(secs)

    @staticmethod
    def msleep(msecs):
        """Suspend the calling thread for the given number of milliseconds."""
        sleep(msecs / 1000)

    @staticmethod
    def usleep(usecs):
        """Suspend the calling thread for the given number of microseconds."""
        sleep(usecs / 1_000_000)


class QMutex:
    """A mutex with an optional recursive locking mode."""

    class RecursionMode(IntEnum):
        """Control whether the owning thread can reacquire the mutex."""

        NonRecursive = 0
        Recursive = 1

    NonRecursive = RecursionMode.NonRecursive
    Recursive = RecursionMode.Recursive

    def __init__(self, mode=NonRecursive):
        self._recursive = self.RecursionMode(mode) == self.Recursive
        self._lock = threading.RLock() if self._recursive else threading.Lock()

    def lock(self):
        """Acquire the mutex, waiting if necessary."""
        self._lock.acquire()

    def unlock(self):
        """Release the mutex."""
        self._lock.release()

    def tryLock(self, timeout=0):
        """Try to acquire the mutex within timeout milliseconds."""
        if timeout < 0:
            return self._lock.acquire()
        return self._lock.acquire(timeout=timeout / 1000) if timeout else self._lock.acquire(False)


class QMutexLocker:
    """Acquire a mutex on construction and release it on context exit."""

    __slots__ = ("_mutex", "_locked")

    def __init__(self, mutex):
        self._mutex = mutex
        self._locked = False
        self.relock()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.unlock()

    def __del__(self):
        self.unlock()

    def mutex(self):
        """Return the managed mutex."""
        return self._mutex

    def unlock(self):
        """Release the mutex if this locker holds it."""
        if self._locked:
            self._mutex.unlock()
            self._locked = False

    def relock(self):
        """Reacquire the mutex if this locker has released it."""
        if self._mutex is not None and not self._locked:
            self._mutex.lock()
            self._locked = True


class QWaitCondition:
    """Wait for a notification while temporarily releasing a locked mutex."""

    def __init__(self):
        self._lock = threading.Lock()
        self._waiters = []

    def wait(self, mutex, time=None):
        """Release the mutex while waiting, then reacquire it before returning."""
        if mutex._recursive:
            return False
        timeout = None if time is None or time < 0 or time >= 0xFFFFFFFF else time / 1000
        waiter = threading.Event()
        with self._lock:
            self._waiters.append(waiter)
            try:
                mutex.unlock()
            except BaseException:
                self._waiters.remove(waiter)
                raise
        try:
            return waiter.wait(timeout)
        finally:
            with self._lock:
                if waiter in self._waiters:
                    self._waiters.remove(waiter)
            mutex.lock()

    def wakeOne(self):
        """Wake one currently registered waiter."""
        with self._lock:
            if self._waiters:
                self._waiters.pop(0).set()

    def wakeAll(self):
        """Wake every currently registered waiter."""
        with self._lock:
            for waiter in self._waiters:
                waiter.set()
            self._waiters.clear()

    notify_one = wakeOne
    notify_all = wakeAll
