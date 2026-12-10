"""Directory traversal, storage capacity, and interprocess lock files."""

from enum import IntEnum, IntFlag
import ctypes
import errno
import os
from pathlib import Path
import re
import socket
import sys
from time import monotonic, sleep, time

from ._compat_bytes import _bytearray
from .paths import QDir, QFileInfo, _entries, _matches


class QDirIterator:
    """Iterate a directory tree with optional name and attribute filters."""

    class IteratorFlag(IntFlag):
        """Control recursion and traversal through directory symlinks."""
        NoIteratorFlags = 0
        FollowSymlinks = 1
        Subdirectories = 2

    IteratorFlags = IteratorFlag
    locals().update(IteratorFlag.__members__)

    def __init__(self, path, *args, **kwargs):
        if isinstance(path, QDir):
            self._path, patterns, filters = path.path(), path._patterns or [], path._filters
        else:
            self._path = QDir.cleanPath(os.fspath(path))
            patterns, filters = [], QDir.AllEntries
        if args and isinstance(args[0], (tuple, list)):
            patterns, args = args[0], args[1:]
        flags = self.NoIteratorFlags
        if len(args) == 2:
            filters, flags = args
        elif len(args) == 1:
            if isinstance(args[0], QDir.Filter):
                filters = args[0]
            else:
                flags = args[0]
        elif args:
            raise TypeError("unexpected iterator arguments")
        self._filters = kwargs.pop("filters", filters)
        self._flags = kwargs.pop("flags", flags)
        self._patterns = kwargs.pop("nameFilters", patterns)
        if kwargs:
            raise TypeError("unknown directory iterator option")
        if self._filters == QDir.NoFilter:
            self._filters = QDir.AllEntries
        self._iterator = self._walk()
        self._current = None
        self._next = next(self._iterator, None)

    def _walk(self):
        pending = [self._path]
        visited = set()
        while pending:
            folder = pending.pop()
            real = os.path.realpath(folder)
            if real in visited:
                continue
            visited.add(real)
            for name, info in _entries(folder, self._filters):
                if (self._filters & QDir.AllDirs and info.isDir()) or _matches(
                        name, self._patterns, self._filters & QDir.CaseSensitive):
                    yield name, info
            if self._flags & self.Subdirectories:
                filters = QDir.Dirs | QDir.NoDotAndDotDot | self._filters & (QDir.Hidden | QDir.NoSymLinks)
                pending.extend(info.filePath() for _, info in _entries(folder, filters)
                               if self._flags & self.FollowSymlinks or not os.path.islink(info.filePath()))

    def hasNext(self):
        """Return whether another matching entry is available."""
        return self._next is not None

    def next(self):
        """Advance and return the matching entry path, or an empty string."""
        self._current = self._next
        self._next = next(self._iterator, None)
        return self.filePath()

    def fileName(self):
        """Return the current entry's name."""
        return self._current[0] if self._current else ""

    def filePath(self):
        """Return the current entry's path."""
        return self._current[1].filePath() if self._current else ""

    def fileInfo(self):
        """Return information about the current entry."""
        return QFileInfo(self._current[1]) if self._current else QFileInfo()

    def path(self):
        """Return the starting directory."""
        return self._path


def _decode_mount(value):
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def _mounts():
    if os.name == "nt":
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        return [(f"{chr(65 + i)}:\\", "", "", ()) for i in range(26) if mask & (1 << i)]
    if sys.platform.startswith("linux"):
        try:
            with open("/proc/mounts", encoding="utf-8", errors="surrogateescape") as stream:
                parts = (line.split() for line in stream)
                return [(_decode_mount(root), _decode_mount(device), kind, flags.split(","))
                        for device, root, kind, flags, *_ in parts]
        except (OSError, ValueError):
            pass
    if sys.platform == "darwin":
        import subprocess
        try:
            lines = subprocess.check_output(["/sbin/mount"], text=True).splitlines()
            mounts = []
            for line in lines:
                device, _, descriptor = line.partition(" on ")
                root, _, options = descriptor.rpartition(" (")
                kind, *flags = options.rstrip(")").split(", ")
                if root:
                    mounts.append((root, device, kind, flags))
            return mounts
        except (OSError, subprocess.SubprocessError):
            pass
    return [(os.path.abspath(os.sep), "", "", ())]


class QStorageInfo:
    """A snapshot of a mounted volume's identity and storage capacity."""

    def __init__(self, path=None):
        self.setPath(path)

    def setPath(self, path):
        """Find the volume containing path and refresh its capacity."""
        if isinstance(path, QStorageInfo):
            self.__dict__.update(path.__dict__)
            return
        if isinstance(path, QDir):
            path = path.absolutePath()
        self._path = os.path.realpath(path) if path is not None else None
        self.refresh()

    def refresh(self):
        """Refresh the mount identity and space values."""
        self._root = self._device = self._filesystem = ""
        self._sizes = (-1, -1, -1)
        self._readonly = False
        if self._path is None or not os.path.exists(self._path):
            return
        target = os.path.normcase(self._path)
        candidates = [(root, device, kind, flags) for root, device, kind, flags in _mounts()
                      if target == os.path.normcase(root)
                      or target.startswith(os.path.normcase(root).rstrip(os.sep) + os.sep)]
        if not candidates:
            return
        self._load_mount(max(candidates, key=lambda item: len(item[0])))

    def _load_mount(self, mount):
        self._root, self._device, self._filesystem, flags = mount
        self._sizes = (-1, -1, -1)
        self._readonly = "ro" in flags or "read-only" in flags
        if os.name == "nt":
            total, free, available = (ctypes.c_ulonglong() for _ in range(3))
            kernel = ctypes.windll.kernel32
            root = ctypes.c_wchar_p(self._root)
            if kernel.GetDiskFreeSpaceExW(root, ctypes.byref(available), ctypes.byref(total), ctypes.byref(free)):
                self._sizes = total.value, free.value, available.value
            volume_flags = ctypes.c_ulong()
            if kernel.GetVolumeInformationW(root, None, 0, None, None, ctypes.byref(volume_flags), None, 0):
                self._readonly = bool(volume_flags.value & 0x80000)
        else:
            try:
                info = os.statvfs(self._root)
                self._sizes = tuple(info.f_frsize * blocks for blocks in
                                    (info.f_blocks, info.f_bfree, info.f_bavail))
                self._readonly |= bool(info.f_flag & getattr(os, "ST_RDONLY", 1))
            except OSError:
                pass

    @staticmethod
    def mountedVolumes():
        """Return the currently mounted filesystems."""
        volumes = []
        mounts = {item[0]: item for item in _mounts()}
        for path, mount in mounts.items():
            volume = QStorageInfo()
            volume._path = path
            volume._load_mount(mount)
            volumes.append(volume)
        return volumes

    @staticmethod
    def root():
        """Return the volume containing the filesystem root."""
        return QStorageInfo(os.path.abspath(os.sep))

    def rootPath(self):
        """Return the mount point."""
        return self._root

    def displayName(self):
        """Return a human-readable volume label or mount point."""
        return self._root

    def name(self):
        """Return the volume name if available."""
        return ""

    def device(self):
        """Return the device identifier as a byte array."""
        return _bytearray(os.fsencode(self._device))

    def fileSystemType(self):
        """Return the filesystem format as a byte array."""
        return _bytearray(os.fsencode(self._filesystem))

    def bytesTotal(self):
        """Return total filesystem capacity in bytes."""
        return self._sizes[0]

    def bytesFree(self):
        """Return all free bytes on the volume."""
        return self._sizes[1]

    def bytesAvailable(self):
        """Return free bytes available to this process."""
        return self._sizes[2]

    def isReadOnly(self):
        """Return whether the volume is mounted read-only."""
        return self._readonly

    def isRoot(self):
        """Return whether this is the root volume."""
        return bool(self._root) and self._root == os.path.abspath(os.sep)

    def isValid(self):
        """Return whether a mount point was found."""
        return bool(self._root)

    def isReady(self):
        """Return whether capacity information was obtained."""
        return self._sizes[0] >= 0


def _lock_signature(info):
    return info.st_dev, info.st_ino, info.st_ctime_ns


def _unlink_owned(path, signature):
    try:
        if os.name == "nt":
            if _lock_signature(os.lstat(path)) != signature:
                return False
            os.unlink(path)
        else:
            import fcntl

            descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
            try:
                # Competing stale removers lock the same inode. A second
                # remover must recheck the pathname after the first unlinks it.
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                if _lock_signature(os.lstat(path)) != signature:
                    return False
                os.unlink(path)
            finally:
                os.close(descriptor)
        return True
    except OSError:
        return False


def _process_gone(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except OSError as error:
            return error.errno == errno.ESRCH
        return False
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel.OpenProcess
    open_process.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    open_process.restype = wintypes.HANDLE
    handle = open_process(0x1000, False, pid)
    if not handle:
        return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER
    try:
        result = wintypes.DWORD()
        return bool(kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(result))
                    and result.value != 259)  # STILL_ACTIVE
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


class QLockFile:
    """Coordinate processes using exclusive creation of a lock file."""

    class LockError(IntEnum):
        """The outcome of the most recent acquisition attempt."""
        NoError = 0
        LockFailedError = 1
        PermissionError = 2
        UnknownError = 3

    locals().update(LockError.__members__)

    def __init__(self, fileName):
        self._path = os.path.abspath(fileName)
        self._stale_time = 30000
        self._owned = None
        self._error = self.NoError

    def __del__(self):
        if getattr(self, "_owned", None) is not None:
            self.unlock()

    def staleLockTime(self):
        """Return the age in milliseconds used to recognize stale locks."""
        return self._stale_time

    def setStaleLockTime(self, milliseconds):
        """Set the age threshold, with zero disabling the age check."""
        self._stale_time = max(0, int(milliseconds))

    def error(self):
        """Return the most recent acquisition status."""
        return self._error

    def isLocked(self):
        """Return whether this instance acquired the lock."""
        return self._owned is not None

    def lock(self):
        """Wait until the lock can be acquired."""
        return self.tryLock(-1)

    def tryLock(self, timeout=0):
        """Acquire the lock within timeout milliseconds, or indefinitely if negative."""
        deadline = None if timeout < 0 else monotonic() + timeout / 1000
        while True:
            if not self.isLocked() and self._acquire():
                return True
            if self._error not in (self.NoError, self.LockFailedError):
                return False
            self._error = self.LockFailedError
            if not self.isLocked() and self._remove_stale(force=False):
                continue
            remaining = None if deadline is None else deadline - monotonic()
            if remaining is not None and remaining <= 0:
                return False
            sleep(0.05 if remaining is None else min(0.05, remaining))

    def _acquire(self):
        try:
            with open(self._path, "xb") as file:
                try:
                    text = f"{os.getpid()}\n{Path(sys.argv[0]).name}\n{socket.gethostname()}\n"
                    file.write(text.encode())
                    file.flush()
                except OSError:
                    _unlink_owned(self._path, _lock_signature(os.fstat(file.fileno())))
                    raise
                self._owned = _lock_signature(os.fstat(file.fileno()))
        except FileExistsError:
            self._error = self.LockFailedError
            return False
        except PermissionError:
            self._error = self.PermissionError
            return False
        except OSError:
            self._error = self.UnknownError
            return False
        self._error = self.NoError
        return True

    def _inspect(self):
        with open(self._path, encoding="utf-8") as file:
            info = os.fstat(file.fileno())
            pid, app, host = (file.readline(4096).rstrip("\n") for _ in range(3))
        try:
            pid = int(pid)
        except ValueError:
            pid = 0
        return info, pid, app, host

    def getLockInfo(self):
        """Return success, PID, hostname, and application name."""
        try:
            _, pid, app, host = self._inspect()
            return bool(pid), pid, host, app
        except (OSError, UnicodeError):
            return False, 0, "", ""

    def _remove_stale(self, *, force):
        try:
            info, pid, _, host = self._inspect()
        except (OSError, UnicodeError):
            return False
        stale = self._stale_time and (time() - info.st_mtime) * 1000 > self._stale_time
        if 0 < pid <= 2**31 - 1 and host == socket.gethostname():
            stale = stale or _process_gone(pid)
        return bool(force or stale) and _unlink_owned(self._path, _lock_signature(info))

    def removeStaleLockFile(self):
        """Remove the lock file after the caller has verified it is stale."""
        return not self.isLocked() and self._remove_stale(force=True)

    def unlock(self):
        """Remove the lock file if it still belongs to this instance."""
        if self.isLocked():
            _unlink_owned(self._path, self._owned)
            self._owned = None
