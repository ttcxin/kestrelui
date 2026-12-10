"""Same-user POSIX shared memory and file-backed counting semaphores."""

import errno
import hashlib
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from enum import IntEnum
from multiprocessing import resource_tracker, shared_memory
from pathlib import Path

from .object import QObject

try:
    import fcntl
except ImportError:
    fcntl = None


def _ipc_location(key, kind):
    if fcntl is None:
        raise OSError(errno.ENOSYS, "Kestrel IPC requires POSIX flock")
    uid = os.getuid()
    root = Path(tempfile.gettempdir()) / f"kestrelui-ipc-{uid}"
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if root.is_symlink() or info.st_uid != uid or info.st_mode & 0o077:
        raise PermissionError("Kestrel's IPC directory must be private to the current user")
    digest = hashlib.sha256(f"{uid}:{key}".encode()).hexdigest()
    return root / f"{kind}-{digest}", "kestrel_" + digest[:20]


def _lock_file(path):
    return open(path, "a+b")


@contextmanager
def _exclusive(path):
    with _lock_file(path) as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


class _IpcErrors:
    def _set_error(self, code, message=""):
        self._error, self._error_string = code, message
        return code == self.NoError

    def _os_error(self, error):
        code = self.UnknownError
        if isinstance(error, FileNotFoundError):
            code = self.NotFound
        elif isinstance(error, FileExistsError):
            code = self.AlreadyExists
        elif isinstance(error, PermissionError):
            code = self.PermissionDenied
        elif isinstance(error, MemoryError) or getattr(error, "errno", None) in (errno.ENOMEM, errno.ENOSPC):
            code = self.OutOfResources
        return self._set_error(code, str(error))

    def error(self):
        """Return the most recent operation's error code."""
        return self._error

    def errorString(self):
        """Return a description of the most recent error."""
        return self._error_string


class QSharedMemory(QObject, _IpcErrors):
    """A named memory segment shared between same-user Kestrel processes on POSIX."""

    class AccessMode(IntEnum):
        """Modes for accessing the segment's data."""

        ReadOnly = 0
        ReadWrite = 1

    class SharedMemoryError(IntEnum):
        """Result codes for shared-memory operations."""

        NoError = 0
        PermissionDenied = 1
        InvalidSize = 2
        KeyError = 3
        AlreadyExists = 4
        NotFound = 5
        LockError = 6
        OutOfResources = 7
        UnknownError = 8

    locals().update(AccessMode.__members__)
    locals().update(SharedMemoryError.__members__)

    def __init__(self, key="", parent=None):
        if isinstance(key, QObject):
            key, parent = "", key
        super().__init__(parent)
        self._key, self._native_key = key, False
        self._memory = self._reference = self._locked = None
        self._mode = self.ReadWrite
        self._base = None
        self._set_error(self.NoError)

    def key(self):
        """Return the configured logical key."""
        return "" if self._native_key else self._key

    def nativeKey(self):
        """Return Kestrel's backing POSIX name for the configured logical key."""
        if not self._key:
            return ""
        if self._native_key:
            return self._key
        return _ipc_location(self._key, "memory")[1] if fcntl is not None else ""

    def setKey(self, key):
        """Detach from the previous segment and set a new logical key."""
        if (self._key != key or self._native_key) and (not type(self).isAttached(self) or type(self).detach(self)):
            self._key, self._native_key = key, False

    def setNativeKey(self, key):
        """Select a literal POSIX segment name using Kestrel locking."""
        if (self._key != key or not self._native_key) and (not type(self).isAttached(self) or type(self).detach(self)):
            self._key, self._native_key = key, True

    def _connect(self, size, mode):
        if type(self).isAttached(self):
            return self._set_error(self.AlreadyExists, "Already attached to a shared segment")
        if not self._key or self._native_key and ("/" in self._key.strip("/") or not self._key.strip("/")):
            return self._set_error(self.KeyError, "Invalid shared memory key")
        try:
            name = type(self).nativeKey(self).strip("/")
            mode = self.AccessMode(mode)
            base, _ = _ipc_location(name, "memory")
            with _exclusive(base.with_suffix(".gate")):
                reference = _lock_file(base.with_suffix(".refs"))
                try:
                    fcntl.flock(reference, fcntl.LOCK_SH)
                    options = {"track": False} if sys.version_info >= (3, 13) else {}
                    memory = shared_memory.SharedMemory(name, create=size is not None, size=size or 0, **options)
                    if not options:
                        # The last Kestrel attachment handles unlinking, also for independently launched processes.
                        resource_tracker.unregister(memory._name, "shared_memory")
                except BaseException:
                    reference.close()
                    raise
        except (OSError, MemoryError, ValueError, OverflowError) as error:
            return self._os_error(error)
        self._memory, self._reference, self._mode, self._base = memory, reference, mode, base
        return self._set_error(self.NoError)

    def create(self, size, mode=ReadWrite):
        """Create a new segment of the requested size and attach to it."""
        if size <= 0:
            return self._set_error(self.InvalidSize, "Shared memory size must be positive")
        return self._connect(size, mode)

    def attach(self, mode=ReadWrite):
        """Attach to the segment currently associated with the key."""
        return self._connect(None, mode)

    def isAttached(self):
        """Return whether the object is attached to a live segment."""
        return self._memory is not None

    def size(self):
        """Return the size in bytes of the attached segment, or zero."""
        return self._memory.size if type(self).isAttached(self) else 0

    def data(self):
        """Return a view of the shared bytes, or None when detached."""
        if not type(self).isAttached(self):
            return None
        if self._memory.buf is None:
            return None
        view = memoryview(self._memory.buf)
        if self._mode == self.ReadOnly:
            return view.toreadonly()
        return view

    def constData(self):
        """Return a read-only view of the shared bytes."""
        view = type(self).data(self)
        return None if view is None else view.toreadonly()

    def lock(self):
        """Acquire the cross-process exclusive data lock."""
        if not type(self).isAttached(self):
            return self._set_error(self.LockError, "No shared segment is attached")
        if self._locked is not None:
            return True
        try:
            file = _lock_file(self._base.with_suffix(".lock"))
            try:
                fcntl.flock(file, fcntl.LOCK_EX)
            except BaseException:
                file.close()
                raise
        except OSError as error:
            return self._set_error(self.LockError, str(error))
        self._locked = file
        return self._set_error(self.NoError)

    def unlock(self):
        """Release this object's data lock."""
        if self._locked is None:
            return self._set_error(self.LockError, "No shared memory lock is held")
        self._locked.close()
        self._locked = None
        return self._set_error(self.NoError)

    def detach(self):
        """Close this attachment and unlink a segment after its final detach."""
        if not type(self).isAttached(self):
            return self._set_error(self.NotFound, "No shared segment is attached")
        if self._locked is not None:
            type(self).unlock(self)
        try:
            with _exclusive(self._base.with_suffix(".gate")):
                memory = self._memory
                memory.close()
                self._memory = None
                self._reference.close()
                self._reference = None
                with _lock_file(self._base.with_suffix(".refs")) as check:
                    try:
                        fcntl.flock(check, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        pass
                    else:
                        if sys.version_info < (3, 13):
                            resource_tracker.register(memory._name, "shared_memory")
                        try:
                            memory.unlink()
                        except FileNotFoundError:
                            if sys.version_info < (3, 13):
                                resource_tracker.unregister(memory._name, "shared_memory")
        except BufferError:
            return self._set_error(self.LockError, "Release shared memory views before detaching")
        except OSError as error:
            return self._os_error(error)
        return self._set_error(self.NoError)

    def _destroy(self):
        if type(self).isAttached(self):
            type(self).detach(self)
        super()._destroy()

    def __del__(self):
        if getattr(self, "_memory", None) is not None:
            type(self).detach(self)


class QSystemSemaphore(_IpcErrors):
    """A same-user POSIX counting semaphore backed by an atomic counter file."""

    class AccessMode(IntEnum):
        """How to initialize an existing semaphore."""

        Open = 0
        Create = 1

    class SystemSemaphoreError(IntEnum):
        """Result codes for semaphore operations."""

        NoError = 0
        PermissionDenied = 1
        KeyError = 2
        AlreadyExists = 3
        NotFound = 4
        OutOfResources = 5
        UnknownError = 6

    locals().update(AccessMode.__members__)
    locals().update(SystemSemaphoreError.__members__)

    def __init__(self, key="", initialValue=0, mode=Open):
        self._key, self._base = "", None
        self._set_error(self.NoError)
        if key:
            self.setKey(key, initialValue, mode)

    def key(self):
        """Return the configured semaphore key."""
        return self._key

    def setKey(self, key, initialValue=0, mode=Open):
        """Open an existing counter or initialize it when using Create."""
        self._key, self._base = key, None
        if not key or not 0 <= initialValue <= 2**31 - 1:
            self._set_error(self.KeyError, "Invalid semaphore key or initial count")
            return
        try:
            base, _ = _ipc_location(key, "semaphore")
            with _exclusive(base.with_suffix(".gate")):
                if mode == self.Create or not base.exists():
                    self._write_counter(base, initialValue)
        except OSError as error:
            self._os_error(error)
        else:
            self._base = base
            self._set_error(self.NoError)

    @staticmethod
    def _write_counter(path, count):
        pending = path.with_suffix(".pending")
        pending.write_text(str(count), encoding="ascii")
        os.replace(pending, path)

    def _change(self, amount):
        if self._base is None:
            if self._error == self.NoError:
                self._set_error(self.KeyError, "No semaphore key is configured")
            return False
        try:
            with _exclusive(self._base.with_suffix(".gate")):
                count = int(self._base.read_text(encoding="ascii"))
                if count + amount < 0:
                    return None
                if count + amount > 2**31 - 1:
                    return self._set_error(self.OutOfResources, "Semaphore count would overflow")
                self._write_counter(self._base, count + amount)
        except (OSError, ValueError) as error:
            return self._os_error(error)
        return self._set_error(self.NoError)

    def acquire(self):
        """Wait until a resource is available and decrement the count."""
        while True:
            acquired = self._change(-1)
            if acquired is not None:
                return acquired
            time.sleep(0.01)

    def release(self, n=1):
        """Increment the count by the given number of resources."""
        if n < 0:
            return self._set_error(self.UnknownError, "Release count must be nonnegative")
        return self._change(n)
