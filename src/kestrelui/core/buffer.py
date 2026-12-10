"""A random-access in-memory byte device."""

from kestrelui.core._dispatch import _signal, _virtual

from ._compat_bytes import _bytearray
from ._posted_call import _post_call
from .iodevice import QIODevice
from .object import QObject


class QBuffer(QIODevice):
    """Read and write a mutable byte array as a device."""

    def __init__(self, byteArray=None, parent=None):
        if isinstance(byteArray, QObject):
            parent, byteArray = byteArray, None
        super().__init__(parent)
        self._storage = self._backing_array(byteArray)
        self._cursor = 0
        self._bytes_written = 0
        self._notification_pending = False

    @staticmethod
    def _backing_array(data):
        if data is None:
            candidate = _bytearray(b"")
            return bytearray() if isinstance(candidate, bytes) else candidate
        return bytearray(data) if isinstance(data, bytes) else data

    def _replace(self, start, end, data):
        try:
            self._storage[start:end] = data
        except (AttributeError, TypeError):
            self._storage.replace(start, end - start, data)

    def setBuffer(self, byteArray):
        """Replace the backing array when the device is closed."""
        if not type(self).isOpen(self):
            self._storage = self._backing_array(byteArray)

    def setData(self, data):
        """Replace the byte contents when the device is closed."""
        if not type(self).isOpen(self):
            self._replace(0, _virtual(self, "size")(), bytes(data))

    def buffer(self):
        """Return the mutable backing array."""
        return self._storage

    def data(self):
        """Return a snapshot of the byte contents."""
        return _bytearray(bytes(self._storage))

    def open(self, mode):
        """Open the byte array at its beginning or in append mode."""
        mode = self.OpenMode(mode)
        if mode & (self.Append | self.Truncate):
            mode |= self.WriteOnly
        if not mode & self.ReadWrite:
            return False
        if mode & self.Truncate:
            self._replace(0, _virtual(self, "size")(), b"")
        self._cursor = len(self._storage) if mode & self.Append else 0
        return super().open(mode)

    def pos(self):
        """Return the next byte position."""
        return self._cursor - len(self._pending) if type(self).isOpen(self) else 0

    def size(self):
        """Return the number of bytes stored."""
        return len(self._storage)

    def seek(self, pos):
        """Move the cursor, extending writable buffers with zero bytes."""
        if not type(self).isOpen(self) or pos < 0 or (pos > _virtual(self, "size")() and not type(self).isWritable(self)):
            return False
        if pos > _virtual(self, "size")():
            self._replace(_virtual(self, "size")(), _virtual(self, "size")(), bytes(pos - _virtual(self, "size")()))
        self._pending.clear()
        self._cursor = pos
        return True

    def readData(self, maxlen):
        """Read raw bytes from the backing array."""
        end = min(self._cursor + maxlen, _virtual(self, "size")())
        data = bytes(self._storage[self._cursor:end])
        self._cursor = end
        return data

    def writeData(self, data):
        """Write raw bytes into the backing array."""
        if type(self).openMode(self) & self.Append:
            self._cursor = _virtual(self, "size")()
        end = self._cursor + len(data)
        self._replace(self._cursor, min(end, _virtual(self, "size")()), data)
        self._cursor = end
        return len(data)

    def _notify_write(self, count):
        if type(self).signalsBlocked(self):
            return
        self._bytes_written += count
        if not self._notification_pending:
            self._notification_pending = True
            _post_call(self, self._emit_written)

    def _emit_written(self):
        count, self._bytes_written = self._bytes_written, 0
        self._notification_pending = False
        _signal(self, "bytesWritten").emit(count)
        if not self._deleted:
            _signal(self, "readyRead").emit()
