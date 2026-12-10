"""Deliver descriptor readiness through the owning QObject event queue."""

from enum import IntEnum
import os
import select
import socket
from threading import Lock, Thread
from weakref import ref

from kestrelui.core._dispatch import _signal

from .application import QCoreApplication
from .eventloop import _current_data
from .events import QEvent
from .object import QObject
from .signals import Signal


class _Type(IntEnum):
    """Descriptor readiness conditions a socket notifier can observe."""

    Read = 0
    Write = 1
    Exception = 2


class _Activation(QEvent):
    def __init__(self, generation):
        super().__init__(QEvent.SockAct)
        self.generation = generation


class _ReadinessMonitor:
    def __init__(self):
        self._lock = Lock()
        self._entries = {}
        self._reader, self._writer = socket.socketpair()
        self._reader.setblocking(False)
        self._writer.setblocking(False)
        Thread(target=self._run, name="kestrelui-socket-readiness", daemon=True).start()

    def _wake(self):
        try:
            self._writer.send(b"\0")
        except BlockingIOError:
            pass

    def watch(self, notifier):
        fd, kind, generation = notifier.socket(), notifier.type(), notifier._generation
        key = id(notifier)

        with self._lock:
            self._entries[key] = ref(notifier), fd, kind, generation
        self._wake()

    def remove(self, notifier):
        with self._lock:
            self._entries.pop(id(notifier), None)
        self._wake()

    def _run(self):
        while True:
            with self._lock:
                self._entries = {key: entry for key, entry in self._entries.items() if entry[0]() is not None}
                snapshot = self._entries.copy()
            if hasattr(select, "poll"):
                ready, invalid = self._poll(snapshot)
            else:
                ready, invalid = self._select(snapshot)
            with self._lock:
                batch = []
                for key, entry in snapshot.items():
                    _, fd, kind, _ = entry
                    if self._entries.get(key) is entry and (fd in invalid or (fd, kind) in ready):
                        del self._entries[key]
                        if fd not in invalid:
                            batch.append(entry)
            for pointer, _, _, generation in batch:
                receiver = pointer()
                if receiver is not None and not receiver._destroying and not receiver._deleted:
                    try:
                        QCoreApplication.postEvent(receiver, _Activation(generation))
                    except RuntimeError:
                        # Destruction can win the race before the event is queued.
                        pass
            receiver = None

    def _drain(self):
        try:
            while self._reader.recv(4096):
                pass
        except BlockingIOError:
            pass

    def _poll(self, entries):
        poller = select.poll()
        wake_fd = self._reader.fileno()
        masks = {wake_fd: select.POLLIN}
        flags = (select.POLLIN, select.POLLOUT, select.POLLPRI)
        for _, fd, kind, _ in entries.values():
            masks[fd] = masks.get(fd, 0) | flags[kind]
        for fd, mask in masks.items():
            poller.register(fd, mask)
        ready, invalid = set(), set()
        for fd, mask in poller.poll(500 if entries else None):
            if fd == wake_fd:
                self._drain()
                continue
            if mask & select.POLLNVAL:
                invalid.add(fd)
                continue
            # EOF and errors are readable/writable so the application can handle them.
            if mask & (select.POLLHUP | select.POLLERR):
                mask |= select.POLLIN | select.POLLOUT
                if not any(entry[1] == fd and entry[2] != _Type.Exception for entry in entries.values()):
                    invalid.add(fd)
            ready.update((fd, kind) for kind, flag in enumerate(flags) if mask & flag)
        return ready, invalid

    def _select(self, entries):
        watches = [{self._reader.fileno()}, set(), set()]
        for _, fd, kind, _ in entries.values():
            watches[kind].add(fd)
        try:
            activity = select.select(*watches, 0.5 if entries else None)
        except (OSError, ValueError):
            invalid = set()
            for fd in set.union(*watches) - {self._reader.fileno()}:
                try:
                    select.select([fd], [], [], 0)
                except (OSError, ValueError):
                    invalid.add(fd)
            if not invalid:
                # The Windows select socket count limit can reject a whole set.
                ready = set()
                for fd in set.union(*watches):
                    activity = select.select(*([fd] if fd in group else [] for group in watches), 0)
                    ready.update((value, kind) for kind, group in enumerate(activity) for value in group)
                if not ready:
                    select.select([self._reader], [], [], 0.01)
                if (self._reader.fileno(), _Type.Read) in ready:
                    self._drain()
                return ready, set()
            return set(), invalid
        ready = {(fd, kind) for kind, group in enumerate(activity) for fd in group}
        if (self._reader.fileno(), _Type.Read) in ready:
            self._drain()
        return ready, set()


_monitor = None
_monitor_lock = Lock()


def _service():
    global _monitor
    with _monitor_lock:
        if _monitor is None:
            _monitor = _ReadinessMonitor()
        return _monitor


class QSocketNotifier(QObject):
    """Watch a non-owned socket or POSIX descriptor for readiness."""

    Type = _Type
    Read, Write, Exception = Type
    activated = Signal(int)

    def __init__(self, socket, type, parent=None):
        fd = socket if isinstance(socket, int) else socket.fileno()
        if not 0 <= fd <= (2 ** 31 - 1 if os.name != "nt" else 2 ** 64 - 1):
            raise ValueError("invalid socket descriptor")
        self._socket = fd
        self._type = self.Type(type)
        self._enabled = False
        self._generation = 0
        super().__init__(parent)
        self.__class__.setEnabled(self, True)

    def socket(self):
        """Return the integer descriptor under observation."""
        return self._socket

    def type(self):
        """Return the kind of readiness being monitored."""
        return self._type

    def isEnabled(self):
        """Return whether descriptor readiness is enabled."""
        return self._enabled

    def setEnabled(self, enabled):
        """Enable or disable readiness notifications."""
        self._check_alive()
        if bool(enabled) == self._enabled:
            return
        self._enabled = bool(enabled)
        self._generation += 1
        if self._enabled:
            _service().watch(self)
        else:
            _service().remove(self)

    def event(self, event):
        """Deliver readiness in this object's affinity thread."""
        if isinstance(event, _Activation):
            if self._enabled and self._generation == event.generation:
                _signal(self, "activated").emit(self._socket)
                if self._enabled and not self._deleted and self._generation == event.generation:
                    _service().watch(self)
            return True
        return super().event(event)

    def _destroy(self):
        if not self._deleted and not self._destroying:
            type(self).setEnabled(self, False)
        super()._destroy()


class QWinEventNotifier(QObject):
    """Watch a Windows waitable handle through the application event loop."""

    activated = Signal(object)

    def __init__(self, hEvent=None, parent=None):
        import sys

        if sys.platform != "win32":
            raise NotImplementedError("QWinEventNotifier requires Windows")
        from ctypes import c_uint32, c_void_p, windll
        from .timer import QTimer

        if isinstance(hEvent, QObject):
            parent, hEvent = hEvent, None
        super().__init__(parent)
        self._handle = hEvent
        self._wait = windll.kernel32.WaitForSingleObject
        self._wait.argtypes = [c_void_p, c_uint32]
        self._timer = QTimer(self)
        self._timer.setInterval(10)
        self._timer.timeout.connect(self._poll)
        type(self).setEnabled(self, hEvent is not None)

    def _poll(self):
        address = getattr(self._handle, "value", self._handle)
        if address is not None and self._wait(int(address), 0) == 0:
            _signal(self, "activated").emit(self._handle)

    def handle(self):
        """Return the Windows handle monitored by this notifier."""
        return self._handle

    def setHandle(self, hEvent):
        """Replace the handle, disabling the notifier until enabled again."""
        type(self).setEnabled(self, False)
        self._handle = hEvent

    def isEnabled(self):
        """Return whether polling is active."""
        return self._timer.isActive()

    def setEnabled(self, enable):
        """Start or stop polling the current handle."""
        if enable and self._handle is not None:
            self._timer.start()
        else:
            self._timer.stop()
