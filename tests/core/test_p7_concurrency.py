"""Deterministic locking tests and a bounded real worker-pool run."""

from threading import Event, Lock, Thread
from time import monotonic

import pytest

from kestrelui.QtCore import (
    QDeadlineTimer, QEventLoop, QEventLoopLocker, QReadLocker, QReadWriteLock,
    QRecursiveMutex, QRunnable, QSemaphore, QSemaphoreReleaser, QThread,
    QThreadPool, QWriteLocker, Qt, delete,
)


@pytest.mark.parametrize("initial", [0, 1, 2, 3, 5, 12])
@pytest.mark.parametrize("request_count", [0, 1, 2, 3, 4, 5, 12, 13])
def test_semaphore_acquires_multiple_permits_atomically(initial, request_count):
    semaphore = QSemaphore(initial)
    assert semaphore.tryAcquire(request_count, 0) == (request_count <= initial)
    assert semaphore.available() == initial - (request_count if request_count <= initial else 0)
    semaphore.release(request_count)
    assert semaphore.tryAcquire(request_count)
    assert semaphore.available() == initial - (request_count if request_count <= initial else 0)


def test_semaphore_timeout_and_scope_release():
    semaphore = QSemaphore(2)
    semaphore.acquire(2)
    assert not semaphore.tryAcquire(1, 10)
    with QSemaphoreReleaser(semaphore, 2) as releaser:
        assert releaser.semaphore() is semaphore
    assert semaphore.available() == 2
    with QSemaphoreReleaser(semaphore) as disarmed:
        assert disarmed.cancel() is semaphore
    assert semaphore.available() == 2


@pytest.mark.parametrize("worker_count", [1, 2, 4, 8])
def test_pool_bounded_concurrency(worker_count):
    pool = QThreadPool()
    pool.setMaxThreadCount(worker_count)
    gate, saturated = Event(), Event()
    lock = Lock()
    running, order = [], []

    def worker(number):
        with lock:
            running.append(number)
            order.append(number)
            if len(running) == worker_count:
                saturated.set()
        try:
            assert gate.wait(2)
        finally:
            with lock:
                running.remove(number)

    try:
        for index in range(100):
            pool.start(QRunnable.create(lambda number=index: worker(number)))
        assert saturated.wait(2)
        assert len(order) == pool.activeThreadCount() == worker_count
        assert not pool.tryStart(lambda: None)
        assert not pool.waitForDone(0)
    finally:
        gate.set()
    assert pool.waitForDone(3000)
    assert sorted(order) == list(range(100))
    assert pool.activeThreadCount() == 0
    delete(pool)


def test_pool_priority_clear_reservation_and_expiry():
    pool = QThreadPool()
    assert pool is not pool.globalInstance()
    assert pool.globalInstance() is pool.globalInstance()
    pool.reserveThread()
    assert pool.activeThreadCount() == 1
    pool.releaseThread()
    pool.setMaxThreadCount(1)
    pool.setExpiryTimeout(25)
    assert pool.expiryTimeout() == 25
    running, gate = Event(), Event()
    done = []

    def first():
        running.set()
        assert gate.wait(2)

    assert pool.tryStart(first)
    try:
        assert running.wait(2)
        pool.start(lambda: done.append("cleared"))
        pool.clear()
        pool.start(lambda: done.append("low"), -1)
        pool.start(lambda: done.append("high"), 2)
        pool.start(lambda: done.append("high second"), 2)
    finally:
        gate.set()
    assert pool.waitForDone(1000)
    assert done == ["high", "high second", "low"]
    delete(pool)


def test_read_write_lock_allows_two_readers_then_exclusive_writer():
    lock = QReadWriteLock()
    entered = [Event(), Event()]
    release = [Event(), Event()]
    writer_entered, writer_release = Event(), Event()

    def read(index):
        with QReadLocker(lock) as locker:
            assert locker.readWriteLock() is lock
            entered[index].set()
            assert release[index].wait(2)

    def write():
        with QWriteLocker(lock):
            writer_entered.set()
            assert writer_release.wait(2)

    readers = [Thread(target=read, args=(index,)) for index in range(2)]
    writer = Thread(target=write)
    for reader in readers:
        reader.start()
    try:
        assert all(event.wait(1) for event in entered)
        assert not lock.tryLockForWrite(10)
        writer.start()
        release[0].set()
        readers[0].join(1)
        assert not writer_entered.is_set()
        release[1].set()
        assert writer_entered.wait(1)
        assert not lock.tryLockForRead(10)
        assert not lock.tryLockForWrite(10)
    finally:
        for event in [*release, writer_release]:
            event.set()
        for thread in [*readers, writer]:
            if thread.ident is not None:
                thread.join(2)


@pytest.mark.parametrize("exclusive", [True, False])
def test_recursive_rw_lock(exclusive):
    lock = QReadWriteLock(QReadWriteLock.Recursive)
    acquire = lock.tryLockForWrite if exclusive else lock.tryLockForRead
    assert acquire() and acquire()
    lock.unlock()
    lock.unlock()
    assert lock.tryLockForWrite()
    lock.unlock()


def test_recursive_mutex_excludes_another_thread():
    lock = QRecursiveMutex()
    lock.lock()
    assert lock.tryLock()
    results = []
    thread = Thread(target=lambda: results.append(lock.tryLock(10)))
    thread.start()
    thread.join(2)
    assert results == [False]
    lock.unlock()
    lock.unlock()


def test_qthread_create_passes_arguments_and_affinity():
    observed = []
    worker = QThread.create(lambda value, named: observed.append((value, named, QThread.currentThread())),
                            10, named="data")
    worker.start()
    assert worker.wait(1000)
    assert observed == [(10, "data", worker)]
    assert worker.isFinished()


@pytest.mark.parametrize("kind", [Qt.PreciseTimer, Qt.CoarseTimer, Qt.VeryCoarseTimer])
@pytest.mark.parametrize("duration", [0, -1, QDeadlineTimer.Forever, 2000])
def test_deadline_semantics(kind, duration):
    deadline = QDeadlineTimer(duration, kind)
    assert deadline.timerType() == kind
    if duration is QDeadlineTimer.Forever or duration == -1:
        assert deadline.isForever()
        assert deadline.remainingTime() == -1 and not deadline.hasExpired()
    elif duration:
        assert 0 < deadline.remainingTime() <= duration
        assert deadline.deadline() >= round(monotonic() * 1000)
    else:
        assert deadline.remainingTime() == 0 and deadline.hasExpired()
    assert QDeadlineTimer(deadline).deadline() == deadline.deadline()


def test_last_loop_locker_quits_the_loop(app):
    loop = QEventLoop()
    first, second = QEventLoopLocker(loop), QEventLoopLocker(loop)
    with first:
        pass
    assert not loop._pending_exit
    with second:
        pass
    assert loop.exec() == 0
