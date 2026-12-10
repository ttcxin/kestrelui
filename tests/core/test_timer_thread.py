"""Timers, cross-thread invocation, and synchronization."""

import gc
from queue import SimpleQueue
from threading import Event, Thread, get_ident
from time import monotonic, process_time
import weakref

import pytest

from kestrelui.core import (
    QBasicTimer, QCoreApplication, QElapsedTimer, QEvent, QEventLoop, QMutex, QMutexLocker, QObject,
    QThread, QTimer, QWaitCondition, Qt, Signal, SimpleEventDispatcher, isDeleted,
)


class Source(QObject):
    ready = Signal(int)


class Target(QObject):
    def __init__(self):
        super().__init__()
        self.received = []

    def receive(self, value):
        self.received.append((value, get_ident(), self.sender()))


def test_single_shot_timer_fires_once_and_is_inactive_in_slot(app):
    timer, seen = QTimer(), []
    timer.setSingleShot(True)
    timer.timeout.connect(lambda: seen.append(timer.isActive()))
    timer.start(0)
    app.processEvents()
    app.processEvents()
    assert timer.isSingleShot()
    assert seen == [False]
    assert timer.remainingTime() == -1


def test_repeating_timer_can_stop_in_its_timeout_slot(app):
    timer, seen = QTimer(), []

    def tick():
        seen.append(timer.timerId())
        if len(seen) == 3:
            timer.stop()
            app.quit()

    timer.timeout.connect(tick)
    timer.start(1)
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(app.quit)
    watchdog.start(200)
    app.exec()
    assert len(seen) == 3 and len(set(seen)) == 1
    assert not timer.isActive()


def test_timer_interval_change_restarts_active_timer(app):
    timer, seen = QTimer(), []
    timer.timeout.connect(lambda: seen.append(timer.interval()))
    timer.start(1000)
    first = timer.timerId()
    assert timer.remainingTime() > 0
    timer.setInterval(0)
    assert first != timer.timerId()
    app.processEvents()
    timer.stop()
    assert seen == [0]


def test_timer_default_and_configured_type():
    timer = QTimer()
    assert timer.interval() == 0
    assert timer.timerType() == Qt.CoarseTimer
    timer.setTimerType(Qt.PreciseTimer)
    assert timer.timerType() == Qt.PreciseTimer


def test_zero_single_shot_created_during_delivery_waits_one_iteration(app):
    seen = []

    class Receiver(QObject):
        def customEvent(self, event):
            QTimer.singleShot(0, lambda: seen.append("timer"))
            seen.append("event")

    receiver = Receiver()
    app.postEvent(receiver, QEvent(QEvent.User))
    app.processEvents()
    assert seen == ["event"]
    app.processEvents()
    assert seen == ["event", "timer"]


def test_static_single_shot_accepts_bound_signal(app):
    source, result = Source(), []
    source.ready.connect(lambda: result.append(True))
    QTimer.singleShot(0, Qt.PreciseTimer, source.ready)
    app.processEvents()
    app.processEvents()
    assert result == [True]


def test_static_single_shot_skips_deleted_receiver(app):
    target = Target()
    QTimer.singleShot(0, target.deleteLater)
    target.deleteLater()
    app.processEvents()
    assert isDeleted(target)


def test_qobject_timer_delivers_id_and_can_be_killed(app):
    class Receiver(QObject):
        seen = []

        def timerEvent(self, event):
            self.seen.append(event.timerId())
            self.killTimer(event.timerId())

    receiver = Receiver()
    timer_id = receiver.startTimer(0)
    app.processEvents()
    app.processEvents()
    assert receiver.seen == [timer_id]
    assert timer_id > 0


def test_qobject_cannot_kill_other_objects_timer(app):
    class Receiver(QObject):
        seen = 0

        def timerEvent(self, event):
            self.seen += 1

    owner, nonowner = Receiver(), QObject()
    timer_id = owner.startTimer(0)
    nonowner.killTimer(timer_id)
    app.processEvents()
    owner.killTimer(timer_id)
    assert owner.seen == 1


def test_basic_timer_stop_and_restart(app):
    class Receiver(QObject):
        seen = []

        def timerEvent(self, event):
            self.seen.append(event.timerId())

    receiver, timer = Receiver(), QBasicTimer()
    assert not timer.isActive() and timer.timerId() == 0
    timer.start(0, receiver)
    first = timer.timerId()
    timer.start(0, Qt.PreciseTimer, receiver)
    second = timer.timerId()
    app.processEvents()
    timer.stop()
    app.processEvents()
    assert receiver.seen == [second]
    assert first != second
    assert not timer.isActive()


def test_basic_timer_stops_reporting_active_when_receiver_is_deleted(app):
    receiver, timer = QObject(), QBasicTimer()
    timer.start(100, receiver)
    receiver.deleteLater()
    app.processEvents()
    assert not timer.isActive()


def test_collected_basic_timer_leaves_no_live_schedule(app):
    class Receiver(QObject):
        ticks = 0

        def timerEvent(self, event):
            self.ticks += 1

    receiver, timer = Receiver(), QBasicTimer()
    timer.start(0, receiver)
    del timer
    gc.collect()
    app.processEvents()
    assert receiver.ticks == 0


def test_active_repeating_timer_does_not_recursively_fire_in_nested_pump(app):
    timer, seen = QTimer(), []

    def tick():
        seen.append(1)
        if len(seen) == 1:
            app.processEvents()

    timer.timeout.connect(tick)
    timer.start(0)
    app.processEvents()
    timer.stop()
    assert seen == [1]


def test_elapsed_timer_start_invalidate_and_clock_type():
    timer = QElapsedTimer()
    assert not timer.isValid()
    timer.start()
    assert timer.isValid()
    assert timer.clockType() == QElapsedTimer.MonotonicClock
    assert timer.isMonotonic()
    timer.invalidate()
    assert not timer.isValid()


def test_elapsed_timer_uses_monotonic_nanoseconds(monkeypatch):
    from kestrelui.core import timer as timer_module

    readings = iter((1_000_000, 2_999_999, 5_000_000, 6_000_000))
    monkeypatch.setattr(timer_module, "monotonic_ns", lambda: next(readings))
    elapsed = QElapsedTimer()
    elapsed.start()
    assert elapsed.nsecsElapsed() == 1_999_999
    assert elapsed.restart() == 4
    assert elapsed.elapsed() == 1


def test_elapsed_timer_difference_and_expiration(monkeypatch):
    from kestrelui.core import timer as timer_module

    readings = iter((0, 1_250_000_000, 1_500_000_000))
    monkeypatch.setattr(timer_module, "monotonic_ns", lambda: next(readings))
    first, second = QElapsedTimer(), QElapsedTimer()
    first.start()
    second.start()
    assert first.msecsTo(second) == 1250
    assert second.secsTo(first) == -1
    assert first < second
    assert first.hasExpired(1400)
    assert not first.hasExpired(-1)


@pytest.mark.perf
def test_idle_application_loop_uses_little_cpu(app, perf_budget):
    QTimer.singleShot(500, app.quit)
    cpu_start, start = process_time(), monotonic()
    assert app.exec() == 0
    cpu = process_time() - cpu_start
    assert monotonic() - start >= 0.49
    assert cpu < 0.05 * perf_budget


@pytest.mark.perf
def test_simple_dispatcher_wakes_blocked_native_wait_within_50_ms(perf_budget):
    dispatcher = SimpleEventDispatcher()
    entering, done = Event(), Event()
    clock = []

    def wait():
        entering.set()
        dispatcher.processNative(None)
        clock.append(monotonic())
        done.set()

    waiter = Thread(target=wait, daemon=True)
    waiter.start()
    assert entering.wait(1)
    start = monotonic()
    dispatcher.wakeUp()
    assert done.wait(1)
    waiter.join(1)
    assert clock[0] - start < 0.05 * perf_budget


@pytest.mark.perf
def test_dispatcher_preserves_wakeup_before_wait(perf_budget):
    dispatcher = SimpleEventDispatcher()
    dispatcher.wakeUp()
    start = monotonic()
    assert dispatcher.processNative(0.5) is False
    assert monotonic() - start < 0.05 * perf_budget


def test_qthread_runs_and_reports_current_wrapper():
    seen = []

    class Worker(QThread):
        def run(self):
            seen.append((QThread.currentThread(), QThread.currentThreadId()))

    worker = Worker()
    assert not worker.isRunning() and not worker.isFinished()
    worker.start()
    assert worker.wait(1000)
    assert worker.isFinished() and not worker.isRunning()
    assert seen[0][0] is worker
    assert seen[0][1] != get_ident()


def test_qthread_self_join_returns_false():
    seen = []

    class Worker(QThread):
        def run(self):
            seen.append(self.wait())

    worker = Worker()
    worker.start()
    assert worker.wait(1000)
    assert seen == [False]


def test_qthread_future_exit_code_is_delivered_to_exec():
    seen = []

    class Worker(QThread):
        def run(self):
            self.exit(19)
            seen.append(self.exec_())

    worker = Worker()
    worker.start()
    assert worker.wait(1000)
    assert seen == [19]


def test_qthread_emits_started_and_finished_for_each_run():
    worker, seen = QThread(), []
    worker.started.connect(lambda: seen.append(("started", QThread.currentThread())), Qt.DirectConnection)
    worker.finished.connect(lambda: seen.append(("finished", QThread.currentThread())), Qt.DirectConnection)
    for _ in range(2):
        worker.start()
        worker.quit()
        assert worker.wait(1000)
    assert seen == [("started", worker), ("finished", worker)] * 2


def test_qthread_finished_can_delete_worker_object():
    worker, owned = QThread(), QObject()
    owned.moveToThread(worker)
    worker.finished.connect(owned.deleteLater)
    worker.start()
    worker.quit()
    assert worker.wait(1000)
    assert isDeleted(owned)


def test_qthread_wait_times_out_and_interruption_is_cooperative():
    worker = QThread()
    worker.start()
    try:
        assert worker.isRunning()
        assert not worker.wait(1)
        worker.requestInterruption()
        assert worker.isInterruptionRequested()
    finally:
        worker.quit()
        assert worker.wait(1000)
    assert not worker.isInterruptionRequested()


def test_qobject_main_thread_affinity():
    assert QObject().thread() is QThread.currentThread()


def test_move_to_thread_transfers_tree_and_queued_events(app):
    class Receiver(QObject):
        def customEvent(self, event):
            calls.append(QThread.currentThread())
            worker.quit()

    worker, calls = QThread(), []
    parent = QObject()
    child = Receiver(parent)
    app.postEvent(child, QEvent(QEvent.User))
    parent.moveToThread(worker)
    assert parent.thread() is worker and child.thread() is worker
    worker.start()
    try:
        assert worker.wait(1000)
        assert calls == [worker]
    finally:
        worker.quit()
        worker.wait(1000)


def test_move_with_parent_is_rejected():
    parent, worker = QObject(), QThread()
    child = QObject(parent)
    with pytest.raises(RuntimeError, match="parent"):
        child.moveToThread(worker)


def test_object_can_be_parked_and_reclaimed_by_current_thread(app):
    obj = QObject()
    obj.moveToThread(None)
    assert obj.thread() is None
    obj.moveToThread(QThread.currentThread())
    assert obj.thread() is QThread.currentThread()


def test_auto_connection_from_worker_delivers_in_main_loop(app):
    main_id = get_ident()
    source, target = Source(), Target()
    source.ready.connect(target.receive)
    source.ready.connect(app.quit)

    class Worker(QThread):
        def run(self):
            source.ready.emit(11)

    worker = Worker()
    worker.start()
    watchdog = QTimer()
    watchdog.setSingleShot(True)
    watchdog.timeout.connect(app.quit)
    watchdog.start(300)
    try:
        assert app.exec() == 0
        assert target.received == [(11, main_id, source)]
    finally:
        assert worker.wait(1000)


def test_blocking_queued_connection_waits_for_main_thread_slot(app):
    source = Source()
    started, entered, finished, returned = Event(), Event(), Event(), Event()
    calls = []

    class TargetWithEvents(Target):
        def receive(self, value):
            entered.set()
            calls.append(("slot", returned.is_set()))
            super().receive(value)
            finished.set()

    class Worker(QThread):
        def run(self):
            started.set()
            source.ready.emit(12)
            calls.append(("emitter", finished.is_set()))
            returned.set()

    worker, target = Worker(), TargetWithEvents()
    source.ready.connect(target.receive, Qt.BlockingQueuedConnection)
    worker.start()
    try:
        assert started.wait(1)
        assert not returned.wait(0.02)
        deadline = monotonic() + 1
        while not entered.is_set() and monotonic() < deadline:
            app.processEvents()
        assert worker.wait(1000)
        assert calls == [("slot", False), ("emitter", True)]
        assert target.received == [(12, get_ident(), source)]
    finally:
        app.removePostedEvents(target)
        worker.wait(1000)


def test_direct_connection_ignores_receiver_affinity():
    source, target = Source(), Target()

    class Worker(QThread):
        def run(self):
            source.ready.emit(15)

    worker = Worker()
    source.ready.connect(target.receive, Qt.DirectConnection)
    worker.start()
    assert worker.wait(1000)
    assert target.received[0][0] == 15
    assert target.received[0][1] != get_ident()


def test_mutex_try_lock_and_unlock():
    mutex = QMutex()
    assert mutex.tryLock()
    assert not mutex.tryLock(2)
    mutex.unlock()
    assert mutex.tryLock()
    mutex.unlock()


def test_recursive_mutex_can_be_reacquired():
    mutex = QMutex(QMutex.Recursive)
    mutex.lock()
    assert mutex.tryLock()
    mutex.unlock()
    mutex.unlock()


def test_mutex_locker_relocks_and_unlocks_on_exit():
    mutex = QMutex()
    with QMutexLocker(mutex) as locker:
        assert locker.mutex() is mutex
        assert not mutex.tryLock()
        locker.unlock()
        assert mutex.tryLock()
        mutex.unlock()
        locker.relock()
        assert not mutex.tryLock()
    assert mutex.tryLock()
    mutex.unlock()


def test_mutex_locker_unlocks_on_exception():
    mutex = QMutex()
    with pytest.raises(ValueError):
        with QMutexLocker(mutex):
            raise ValueError("example")
    assert mutex.tryLock()
    mutex.unlock()


def test_wait_condition_timeout_reacquires_mutex():
    mutex, condition = QMutex(), QWaitCondition()
    with QMutexLocker(mutex):
        assert not condition.wait(mutex, 2)
        assert not mutex.tryLock()


def test_wait_condition_wake_one():
    mutex, condition, started = QMutex(), QWaitCondition(), Event()
    seen = []

    def wait():
        with QMutexLocker(mutex):
            started.set()
            seen.append(condition.wait(mutex, 1000))

    worker = Thread(target=wait, daemon=True)
    worker.start()
    assert started.wait(1)
    with QMutexLocker(mutex):
        condition.wakeOne()
    worker.join(1)
    assert seen == [True]


def test_wait_condition_wake_all():
    mutex, condition = QMutex(), QWaitCondition()
    entered = [Event(), Event()]
    seen = []

    def wait(ready):
        with QMutexLocker(mutex):
            ready.set()
            seen.append(condition.wait(mutex, 1000))

    workers = [Thread(target=wait, args=(ready,), daemon=True) for ready in entered]
    for worker in workers:
        worker.start()
    assert all(ready.wait(1) for ready in entered)
    with QMutexLocker(mutex):
        condition.wakeAll()
    for worker in workers:
        worker.join(1)
    assert seen == [True, True]


def test_wait_condition_rejects_recursive_mutex():
    mutex, condition = QMutex(QMutex.Recursive), QWaitCondition()
    with QMutexLocker(mutex):
        assert not condition.wait(mutex)


@pytest.mark.perf
def test_collecting_connected_cycles_concurrently_with_posting_finishes(perf_budget):
    timeout = 4 * perf_budget
    source = Source()
    posting, stop = Event(), Event()
    collected, delivered = [], []
    errors = SimpleQueue()

    class Receiver(QObject):
        def customEvent(self, event):
            delivered.append(event.type())

        def receive(self, value):
            raise AssertionError("a garbage-collected receiver was called")

    def post_events():
        receiver = Receiver()
        while not stop.is_set():
            for _ in range(32):
                QCoreApplication.postEvent(receiver, QEvent(QEvent.User))
            QCoreApplication.sendPostedEvents()
            posting.set()

    def collect_cycles():
        assert posting.wait(timeout)
        for index in range(5000):
            receiver = Receiver()
            receiver.cycle = [receiver]
            source.ready.connect(receiver.receive)
            collected.append(weakref.ref(receiver))
            del receiver
            if index % 200 == 0:
                gc.collect()
                source.ready.emit(index)
        gc.collect()
        source.ready.emit(5000)

    def guard(target):
        try:
            target()
        except BaseException as error:
            errors.put(error)

    start = monotonic()
    poster = Thread(target=guard, args=(post_events,), daemon=True)
    collector = Thread(target=guard, args=(collect_cycles,), daemon=True)
    poster.start()
    collector.start()
    try:
        collector.join(timeout)
    finally:
        stop.set()
        poster.join(timeout / 8)
    assert not collector.is_alive() and not poster.is_alive()
    assert monotonic() - start < 1.25 * timeout
    assert len(collected) == 5000 and all(ref() is None for ref in collected)
    assert delivered
    if not errors.empty():
        raise errors.get()
