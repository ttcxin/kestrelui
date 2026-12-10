"""Byte I/O shared by files, buffers, and sequential devices."""

from enum import IntFlag
import os

from kestrelui.core._dispatch import _signal, _virtual

from ._compat_bytes import _bytearray
from .object import QObject
from .signals import Signal


_WINDOWS_NEWLINES = os.linesep == "\r\n"


class QIODevice(QObject):
    """Read or write bytes through a random-access or sequential device."""

    class OpenModeFlag(IntFlag):
        """Flags defining how a device is opened."""
        NotOpen = 0
        ReadOnly = 1
        WriteOnly = 2
        ReadWrite = 3
        Append = 4
        Truncate = 8
        Text = 16
        Unbuffered = 32
        NewOnly = 64
        ExistingOnly = 128

    OpenMode = OpenModeFlag
    locals().update(OpenModeFlag.__members__)
    readyRead = Signal()
    bytesWritten = Signal(int)
    aboutToClose = Signal()
    readChannelFinished = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = self.NotOpen
        self._error_string = ""
        self._closing_device = False
        self._pending = bytearray()

    def open(self, mode):
        """Record the open mode for an initialized device."""
        self._mode = self.OpenMode(mode)
        self._pending.clear()
        return True

    def close(self):
        """Emit aboutToClose and close the device."""
        if type(self).isOpen(self) and not self._closing_device:
            self._closing_device = True
            try:
                _signal(self, "aboutToClose").emit()
                self._mode = self.NotOpen
                self._pending.clear()
            finally:
                self._closing_device = False

    def openMode(self):
        """Return the current open mode."""
        return self._mode

    def isOpen(self):
        """Return whether the device is open."""
        return self._mode != self.NotOpen

    def isReadable(self):
        """Return whether the mode enables reading."""
        return bool(self._mode & self.ReadOnly)

    def isWritable(self):
        """Return whether the mode enables writing."""
        return bool(self._mode & self.WriteOnly)

    def isSequential(self):
        """Return whether the device has no random-access positions."""
        return False

    def setTextModeEnabled(self, enabled):
        """Enable or disable platform newline conversion."""
        if type(self).isOpen(self):
            self._mode = self._mode | self.Text if enabled else self._mode & ~self.Text

    def isTextModeEnabled(self):
        """Return whether platform newline conversion is enabled."""
        return bool(self._mode & self.Text)

    def readData(self, maxlen):
        """Read raw bytes. Override this method in a custom device."""
        return b""

    def writeData(self, data):
        """Write raw bytes. Override this method in a custom device."""
        return -1

    def _fill(self, maximum):
        try:
            chunk = _virtual(self, "readData")(maximum)
        except OSError as error:
            self._error_string = str(error)
            return False
        if chunk:
            self._pending.extend(bytes(chunk))
        return bool(chunk)

    def _read(self, maximum, *, line=False, peek=False):
        if not type(self).isReadable(self) or maximum == 0:
            return b""
        translate = type(self).isTextModeEnabled(self) and _WINDOWS_NEWLINES
        if maximum < 0 and not line:
            while self._fill(65536):
                pass
            data = bytes(self._pending)
            if not peek:
                self._pending.clear()
            return data.replace(b"\r", b"") if translate else data
        while True:
            newline = self._pending.find(b"\n") + 1 if line else 0
            limit = newline or len(self._pending)
            if not translate:
                limit = min(limit, maximum) if maximum >= 0 else limit
            raw = self._pending[:limit]
            data = bytes(raw.replace(b"\r", b"")) if translate else bytes(raw)
            if newline or 0 <= maximum <= len(data):
                if 0 <= maximum < len(data):
                    remaining = maximum
                    for index, byte in enumerate(raw):
                        if byte != 13:
                            remaining -= 1
                        if remaining == 0:
                            limit = index + 1
                            break
                    data = data[:maximum]
                break
            request = 8192 if maximum < 0 else maximum - len(data)
            if not self._fill(request):
                break
        if not peek:
            del self._pending[:limit]
        return data

    def read(self, maxlen):
        """Consume up to maxlen bytes."""
        return _bytearray(self._read(maxlen))

    def readAll(self):
        """Consume all currently readable bytes."""
        return _bytearray(self._read(-1))

    def readLine(self, maxlen=0):
        """Read a line including its trailing newline, if present."""
        return _bytearray(self._read(maxlen or -1, line=True))

    def peek(self, maxlen):
        """Read up to maxlen bytes without consuming them."""
        return _bytearray(self._read(maxlen, peek=True))

    def write(self, data):
        """Write data and return the input byte count, or -1 on failure."""
        if not type(self).isWritable(self):
            return -1
        data = bytes(data)
        if self._pending and not _virtual(self, "isSequential")() and not _virtual(self, "seek")(_virtual(self, "pos")()):
            return -1
        raw = data.replace(b"\n", b"\r\n") if type(self).isTextModeEnabled(self) and _WINDOWS_NEWLINES else data
        try:
            count = _virtual(self, "writeData")(raw)
        except OSError as error:
            self._error_string = str(error)
            return -1
        if raw != data and count == len(raw):
            count = len(data)
        if count > 0:
            self._notify_write(count)
        return count

    def _notify_write(self, count):
        _signal(self, "bytesWritten").emit(count)

    def getChar(self):
        """Return a success flag and one byte."""
        data = bytes(type(self).read(self, 1))
        return bool(data), data

    def putChar(self, char):
        """Write a single byte and return whether it succeeded."""
        if isinstance(char, int):
            char = bytes((char,))
        return len(char) == 1 and type(self).write(self, char) == 1

    def ungetChar(self, char):
        """Put one byte back at the front of the read buffer."""
        if isinstance(char, int):
            char = bytes((char,))
        if type(self).isReadable(self) and len(char) == 1:
            self._pending[:0] = char

    def pos(self):
        """Return the device position, or zero for a sequential device."""
        return 0

    def seek(self, pos):
        """Set the position of a random-access device."""
        return False

    def reset(self):
        """Seek to the beginning of the device."""
        return _virtual(self, "seek")(0)

    def size(self):
        """Return the known byte size of the device."""
        return _virtual(self, "bytesAvailable")() if _virtual(self, "isSequential")() else 0

    def atEnd(self):
        """Return whether no bytes can currently be read."""
        return _virtual(self, "bytesAvailable")() <= 0

    def bytesAvailable(self):
        """Return the number of bytes that can currently be read."""
        return len(self._pending) if _virtual(self, "isSequential")() else max(0, _virtual(self, "size")() - _virtual(self, "pos")())

    def bytesToWrite(self):
        """Return bytes still queued for writing."""
        return 0

    def canReadLine(self):
        """Return whether a complete line is ready."""
        return b"\n" in type(self).peek(self, _virtual(self, "bytesAvailable")())

    def errorString(self):
        """Return the most recent I/O error description."""
        return self._error_string or "Unknown error"

    def setErrorString(self, error):
        """Record an I/O error description."""
        self._error_string = str(error)
