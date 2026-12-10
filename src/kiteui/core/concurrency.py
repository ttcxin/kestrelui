"""Worker pools, lock helpers and monotonic deadlines."""

from enum import IntEnum
import heapq
from itertools import count
import os
import threading
from time import monotonic
from weakref import ref

from .application import QCoreApplication
from .eventloop import _report_exception
from .localeventloop import QEventLoop
from .object import QObject
from .qt import Qt
from .thread import QMutex, QMutexLocker, QThread


def _timeout(msecs):
    return None if msecs is None or msecs < 0 else msecs / 1000


class QRunnable:
    """A unit of work submitted to a thread pool."""

    _auto_delete = True

    def run(self):
        """Execute the task, as implemented by a subclass."""
        raise NotImplementedError

    @staticmethod
    def create(function):
        """Wrap a no-argument callable as a runnable."""
        return _CallableRunnable(function)

    def autoDelete(self):
        """Return whether the pool releases ownership after execution."""
        return self._auto_delete

    def setAutoDelete(self, autoDelete):
        """Set the ownership policy before submitting the runnable."""
        self._auto_delete = bool(autoDelete)


class _CallableRunnable(QRunnable):
    def __init__(self, function):
        if not callable(function):
            raise TypeError("expected a callable")
        self._function = function

    def run(self):
        self._function()


class QThreadPool(QObject):
    """Execute queued work with bounded concurrency and reusable idle workers."""

    _global = None
    _global_lock = threading.Lock()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._condition = threading.Condition()
        self._queue = []
        self._sequence = count()
        self._maximum = os.cpu_count() or 1
        self._expiry = 30000
        self._workers = set()
        self._retired = set()
        self._active = self._reserved = 0
        self._stopping = False

    @staticmethod
    def globalInstance():
        """Return the process-wide thread pool."""
        with QThreadPool._global_lock:
            if QThreadPool._global is None or QThreadPool._global._deleted:
                QThreadPool._global = QThreadPool()
            return QThreadPool._global

    def _limit(self):
        return max(1, self._maximum - self._reserved)

    def _dispatch(self):
        desired = min(self._limit(), self._active + len(self._queue))
        while len(self._workers) - len(self._retired) < desired:
            worker = threading.Thread(target=self._work, daemon=True)
            self._workers.add(worker)
            try:
                worker.start()
            except BaseException:
                self._workers.discard(worker)
                raise
        self._condition.notify_all()

    def _work(self):
        worker = threading.current_thread()
        with self._condition:
            expiry = _timeout(self._expiry)
        while True:
            with self._condition:
                def available():
                    return self._queue and self._active < self._limit()

                ready = self._condition.wait_for(
                    lambda: worker in self._retired or available(), expiry)
                if not ready or worker in self._retired:
                    self._workers.discard(worker)
                    self._retired.discard(worker)
                    self._condition.notify_all()
                    return
                _, _, runnable = heapq.heappop(self._queue)
                self._active += 1
            try:
                runnable.run()
            except BaseException:
                _report_exception()
            finally:
                del runnable
                with self._condition:
                    self._active -= 1
                    self._condition.notify_all()

    def start(self, runnable, priority=0):
        """Queue a runnable or callable, scheduling higher priorities first."""
        if not isinstance(runnable, QRunnable):
            runnable = QRunnable.create(runnable)
        with self._condition:
            self._check_alive()
            if self._stopping:
                return
            heapq.heappush(self._queue, (-int(priority), next(self._sequence), runnable))
            self._dispatch()

    def tryStart(self, runnable):
        """Start a task only if there is capacity for immediate execution."""
        with self._condition:
            if self._stopping or self._active + len(self._queue) >= self._limit():
                return False
            self.start(runnable)
            return True

    def maxThreadCount(self):
        """Return the configured worker limit."""
        return self._maximum

    def setMaxThreadCount(self, maxThreadCount):
        """Set the limit on concurrent pool work."""
        with self._condition:
            self._maximum = int(maxThreadCount)
            self._dispatch()

    def activeThreadCount(self):
        """Return active workers plus slots reserved by the caller."""
        with self._condition:
            return self._active + self._reserved

    def reserveThread(self):
        """Account for a thread doing external work."""
        with self._condition:
            self._reserved += 1

    def releaseThread(self):
        """Release a reservation and allow queued work to use the capacity."""
        with self._condition:
            self._reserved -= 1
            self._dispatch()

    def expiryTimeout(self):
        """Return the idle expiry interval in milliseconds."""
        return self._expiry

    def setExpiryTimeout(self, expiryTimeout):
        """Set the idle expiry for newly created workers."""
        self._expiry = int(expiryTimeout)

    def clear(self):
        """Discard work that has not started."""
        with self._condition:
            queued, self._queue = self._queue, []
            self._condition.notify_all()
        queued.clear()

    def waitForDone(self, msecs=-1):
        """Wait until all queued and running work is finished."""
        with self._condition:
            timeout = _timeout(msecs)
            started = monotonic()
            if not self._condition.wait_for(lambda: not self._queue and not self._active, timeout):
                return False
            workers = set(self._workers)
            self._retired.update(workers)
            self._condition.notify_all()
            remaining = None if timeout is None else max(0, timeout - (monotonic() - started))
            if remaining == 0:
                return True
            return self._condition.wait_for(lambda: not workers & self._workers, remaining)

    def _destroy(self):
        with self._condition:
            self._stopping = True
        self.waitForDone()
        with self._condition:
            self._condition.notify_all()
        super()._destroy()


class QReadWriteLock:
    """Allow multiple readers or one exclusive writer, with writer preference."""

    class RecursionMode(IntEnum):
        """Control repeated acquisition in the same locking mode."""
        NonRecursive = 0
        Recursive = 1

    locals().update(RecursionMode.__members__)

    def __init__(self, recursionMode=NonRecursive):
        self._recursive = recursionMode == self.Recursive
        self._condition = threading.Condition()
        self._readers = {}
        self._writer = None
        self._depth = self._waiting_writers = 0

    def _read(self, timeout):
        owner = threading.get_ident()
        with self._condition:
            if self._recursive and owner in self._readers:
                self._readers[owner] += 1
                return True
            if not self._condition.wait_for(
                    lambda: self._writer is None and not self._waiting_writers and owner not in self._readers,
                    timeout):
                return False
            self._readers[owner] = 1
            return True

    def _write(self, timeout):
        owner = threading.get_ident()
        with self._condition:
            if self._recursive and self._writer == owner:
                self._depth += 1
                return True
            self._waiting_writers += 1
            try:
                if not self._condition.wait_for(lambda: self._writer is None and not self._readers, timeout):
                    return False
                self._writer = owner
                self._depth = 1
                return True
            finally:
                self._waiting_writers -= 1
                self._condition.notify_all()

    def lockForRead(self):
        """Acquire a shared read lock, waiting if necessary."""
        self._read(None)

    def lockForWrite(self):
        """Acquire an exclusive write lock, waiting if necessary."""
        self._write(None)

    def tryLockForRead(self, timeout=0):
        """Try to acquire a read lock before the timeout in milliseconds."""
        return self._read(_timeout(timeout))

    def tryLockForWrite(self, timeout=0):
        """Try to acquire a write lock before the timeout in milliseconds."""
        return self._write(_timeout(timeout))

    def unlock(self):
        """Release one acquisition by the calling thread."""
        owner = threading.get_ident()
        with self._condition:
            if self._writer == owner:
                self._depth -= 1
                if self._depth == 0:
                    self._writer = None
            elif owner in self._readers:
                if self._readers[owner] == 1:
                    del self._readers[owner]
                else:
                    self._readers[owner] -= 1
            else:
                raise RuntimeError("calling thread does not hold the lock")
            self._condition.notify_all()


class _ReadWriteLocker(QMutexLocker):
    def readWriteLock(self):
        """Return the associated read/write lock."""
        return self.mutex()


class QReadLocker(_ReadWriteLocker):
    """Acquire and release a shared read lock using a context manager."""

    def relock(self):
        """Acquire the read lock if it is currently released."""
        if self._mutex is not None and not self._locked:
            self._mutex.lockForRead()
            self._locked = True


class QWriteLocker(_ReadWriteLocker):
    """Acquire and release an exclusive write lock using a context manager."""

    def relock(self):
        """Acquire the write lock if it is currently released."""
        if self._mutex is not None and not self._locked:
            self._mutex.lockForWrite()
            self._locked = True


class QRecursiveMutex(QMutex):
    """A mutex that permits repeated acquisitions by its owning thread."""

    def __init__(self):
        super().__init__(self.Recursive)


class QSemaphore:
    """A counting semaphore that can acquire several permits atomically."""

    def __init__(self, n=0):
        self._count = self._validate(n)
        self._condition = threading.Condition()

    @staticmethod
    def _validate(n):
        if n < 0:
            raise ValueError("negative semaphore count")
        return int(n)

    def acquire(self, n=1):
        """Wait until n permits can be acquired together."""
        self.tryAcquire(n, -1)

    def tryAcquire(self, n=1, timeout=0):
        """Acquire n permits within timeout milliseconds if possible."""
        n = self._validate(n)
        with self._condition:
            if not self._condition.wait_for(lambda: self._count >= n, _timeout(timeout)):
                return False
            self._count -= n
            return True

    def release(self, n=1):
        """Release or create n permits."""
        with self._condition:
            self._count += self._validate(n)
            self._condition.notify_all()

    def available(self):
        """Return the number of available permits."""
        with self._condition:
            return self._count


class QSemaphoreReleaser:
    """Release permits to a semaphore on context exit or destruction."""

    def __init__(self, semaphore=None, n=1):
        self._n = QSemaphore._validate(n)
        self._semaphore = semaphore

    def semaphore(self):
        """Return the semaphore scheduled for release."""
        return self._semaphore

    def cancel(self):
        """Disarm the release and return the previous semaphore."""
        semaphore, self._semaphore = getattr(self, "_semaphore", None), None
        return semaphore

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._release()

    def __del__(self):
        self._release()

    def _release(self):
        semaphore = self.cancel()
        if semaphore is not None:
            semaphore.release(self._n)


class QDeadlineTimer:
    """Represent a monotonic deadline with millisecond or nanosecond access."""

    class ForeverConstant(IntEnum):
        """Select a deadline that will never expire."""
        Forever = 0

    Forever = ForeverConstant.Forever

    def __init__(self, msecs=0, timerType=Qt.CoarseTimer):
        if isinstance(msecs, QDeadlineTimer):
            self._deadline, self._type = msecs._deadline, msecs._type
        else:
            if isinstance(msecs, Qt.TimerType):
                timerType, msecs = msecs, 0
            self.setRemainingTime(msecs, timerType)

    def setRemainingTime(self, msecs, timerType=Qt.CoarseTimer):
        """Set a deadline relative to now, with -1 representing forever."""
        self._type = timerType
        self._deadline = None if msecs is self.Forever or msecs == -1 else monotonic() + msecs / 1000

    def setPreciseRemainingTime(self, secs, nsecs=0, timerType=Qt.CoarseTimer):
        """Set a relative deadline with nanosecond components."""
        self._type = timerType
        self._deadline = None if secs == -1 else monotonic() + secs + nsecs / 1e9

    def setDeadline(self, msecs, timerType=Qt.CoarseTimer):
        """Set an absolute monotonic deadline in milliseconds."""
        self._type = timerType
        self._deadline = None if msecs >= 2**63 - 1 else msecs / 1000

    def deadline(self):
        """Return the absolute monotonic deadline in milliseconds."""
        return 2**63 - 1 if self._deadline is None else round(self._deadline * 1000)

    def remainingTime(self):
        """Return milliseconds remaining, or -1 for an unlimited deadline."""
        nanos = self.remainingTimeNSecs()
        return -1 if nanos < 0 else (nanos + 999999) // 1000000

    def remainingTimeNSecs(self):
        """Return nanoseconds remaining, or -1 for an unlimited deadline."""
        return -1 if self._deadline is None else max(0, round((self._deadline - monotonic()) * 1e9))

    def isForever(self):
        """Return whether this deadline has no expiration."""
        return self._deadline is None

    def hasExpired(self):
        """Return whether the deadline has been reached."""
        return self.remainingTimeNSecs() == 0

    def timerType(self):
        """Return the requested timer precision."""
        return self._type

    def setTimerType(self, timerType):
        """Change the requested timer precision."""
        self._type = timerType


class QEventLoopLocker:
    """Keep an application, thread or local loop alive until its last locker leaves."""

    _guard = threading.RLock()

    def __init__(self, target=None):
        target = QCoreApplication.instance() if target is None else target
        if target is not None and not isinstance(target, (QCoreApplication, QThread, QEventLoop)):
            raise TypeError("expected an application, QThread or QEventLoop")
        self._target = ref(target) if target is not None else None
        if target is not None:
            with self._guard:
                target._quit_locks = getattr(target, "_quit_locks", 0) + 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._release()

    def __del__(self):
        self._release()

    def _release(self):
        target_ref, self._target = getattr(self, "_target", None), None
        target = target_ref() if target_ref is not None else None
        if target is not None and not getattr(target, "_deleted", False):
            with self._guard:
                target._quit_locks -= 1
                if target._quit_locks == 0 and getattr(target, "_quit_lock_enabled", True):
                    target.quit()
