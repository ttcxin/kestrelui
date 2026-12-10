"""Cross-process shared memory lifetime and semaphore ordering."""

import os
import selectors
import subprocess
import sys
import tempfile
import uuid

import pytest

from kestrelui.QtCore import QSharedMemory, QSystemSemaphore

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Kestrel IPC uses POSIX flock")


@pytest.fixture
def ipc_key(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return uuid.uuid4().hex


@pytest.mark.parametrize("size", [1, 16, 8192])
def test_shared_memory_lifecycle(ipc_key, size):
    creator = QSharedMemory(ipc_key)
    observer = QSharedMemory(ipc_key)
    assert not observer.attach()
    assert observer.error() == QSharedMemory.NotFound
    assert not creator.create(0)
    assert creator.error() == QSharedMemory.InvalidSize
    assert creator.create(size)
    try:
        assert creator.size() == size
        assert not observer.create(size)
        assert observer.error() == observer.AlreadyExists
        assert observer.attach(QSharedMemory.ReadOnly)
        assert creator.lock()
        with creator.data() as view:
            view[-1] = 42
        assert creator.unlock()
        with observer.data() as view:
            assert view[-1] == 42 and view.readonly
        assert creator.detach()
        assert observer.isAttached()
        with observer.constData() as view:
            assert view[-1] == 42
        assert observer.detach()
        assert not creator.attach()
    finally:
        if creator.isAttached():
            creator.detach()
        if observer.isAttached():
            observer.detach()


def test_outstanding_shared_memory_view_can_be_released_and_detached(ipc_key):
    memory = QSharedMemory(ipc_key)
    assert memory.create(4)
    try:
        view = memory.data()
        assert not memory.detach()
        assert memory.error() == memory.LockError
        view[:] = b"wren"
        view.release()
        assert memory.detach()
    finally:
        if memory.isAttached():
            memory.detach()


def _start_child(code, key):
    return subprocess.Popen(
        [sys.executable, "-c", code, key],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_shared_memory_independent_interpreter(ipc_key):
    memory = QSharedMemory(ipc_key)
    assert memory.create(4)
    try:
        with memory.data() as view:
            view[:] = b"wren"
        with _start_child(
            """import sys
from kestrelui.QtCore import QSharedMemory
mem = QSharedMemory(sys.argv[1])
assert mem.attach(), mem.errorString()
assert mem.lock()
with mem.data() as view:
    assert bytes(view) == b'wren'
    view[:] = b'Wren'
assert mem.unlock()
assert mem.detach()
""", ipc_key
        ) as process:
            _, error = process.communicate(timeout=10)
            assert process.returncode == 0, error
            assert "resource_tracker" not in error
        with memory.data() as view:
            assert bytes(view) == b"Wren"
        third = QSharedMemory(ipc_key)
        assert third.attach(), third.errorString()
        assert third.detach()
    finally:
        assert memory.detach()


@pytest.mark.parametrize("initial", [0, 1, 9])
def test_system_semaphore_open_create_and_error(ipc_key, initial):
    creator = QSystemSemaphore(ipc_key, initial, QSystemSemaphore.Create)
    opener = QSystemSemaphore(ipc_key, 900)
    assert creator.error() == creator.NoError
    for _ in range(initial):
        assert opener.acquire()
    assert creator.release(2)
    assert opener.acquire() and opener.acquire()
    assert not opener.release(-1)
    assert opener.error() == opener.UnknownError
    opener.setKey(ipc_key, 2**31 - 1, QSystemSemaphore.Create)
    assert not creator.release()
    assert creator.error() == creator.OutOfResources
    assert creator.acquire()
    assert creator.release() and creator.error() == creator.NoError


def test_system_semaphore_wakes_waiting_process(ipc_key):
    semaphore = QSystemSemaphore(ipc_key, 0, QSystemSemaphore.Create)
    with _start_child(
        """import sys
from kestrelui.QtCore import QSystemSemaphore
semaphore = QSystemSemaphore(sys.argv[1], 50)
print('ready', flush=True)
assert semaphore.acquire(), semaphore.errorString()
print('acquired', flush=True)
""", ipc_key
    ) as process:
        try:
            with selectors.DefaultSelector() as ready:
                ready.register(process.stdout, selectors.EVENT_READ)
                assert ready.select(10)
                assert process.stdout.readline() == "ready\n"
                assert not ready.select(0.05)
            assert semaphore.release()
            output, error = process.communicate(timeout=10)
            assert process.returncode == 0, error
            assert output == "acquired\n"
        finally:
            if process.poll() is None:
                process.kill()
