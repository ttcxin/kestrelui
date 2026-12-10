"""Formatted Unicode text over byte-oriented devices."""

import codecs
from enum import IntEnum

from .buffer import QBuffer
from .iodevice import QIODevice
from .textcodec import QTextCodec


class QTextStream:
    """Read Unicode lines and write formatted text to a device or byte array."""

    class FieldAlignment(IntEnum):
        """Position text within its field."""
        AlignLeft = 0
        AlignRight = 1
        AlignCenter = 2
        AlignAccountingStyle = 3

    class RealNumberNotation(IntEnum):
        """Choose the representation of floating point numbers."""
        SmartNotation = 0
        FixedNotation = 1
        ScientificNotation = 2

    locals().update(FieldAlignment.__members__)
    locals().update(RealNumberNotation.__members__)

    def __init__(self, device=None, openMode=QIODevice.ReadWrite):
        self._device = None
        self._width = 0
        self._pad = " "
        self._alignment = self.AlignRight
        self._precision = 6
        self._notation = self.SmartNotation
        self._base = 0
        self.setCodec("UTF-8")
        if isinstance(device, QIODevice) or device is None:
            self._device = device
        else:
            self._device = QBuffer(device)
            self._device.open(openMode)

    def device(self):
        """Return the byte device associated with the stream."""
        return self._device

    def setDevice(self, device):
        """Flush the current stream and select a new device."""
        self.flush()
        self._device = device
        self._reset_codec()

    def setCodec(self, codec):
        """Choose a QTextCodec or a Python codec by name."""
        if isinstance(codec, QTextCodec):
            self._codec = codec._codec
        else:
            name = bytes(codec).decode("ascii") if not isinstance(codec, str) else codec
            self._codec = codecs.lookup(name)
        self._reset_codec()

    setEncoding = setCodec

    def _reset_codec(self):
        self._decoder = self._codec.incrementaldecoder(errors="replace")
        self._encoder = self._codec.incrementalencoder(errors="replace")
        if self._device is not None and self._device.pos() > 0 and self._codec.name == "utf-16":
            self._encoder.setstate(0)
        self._decoded = ""

    def __lshift__(self, value):
        if callable(value) and value in _MANIPULATORS:
            return value(self)
        if self._device is None:
            return self
        if isinstance(value, int):
            base = self._base or 10
            if base in (2, 8, 10, 16):
                value = format(value, {2: "b", 8: "o", 10: "d", 16: "x"}[base])
            else:
                digits = "0123456789abcdefghijklmnopqrstuvwxyz"
                number, negative = abs(value), value < 0
                parts = []
                while number:
                    number, remainder = divmod(number, base)
                    parts.append(digits[remainder])
                value = ("-" if negative else "") + ("".join(reversed(parts)) or "0")
        elif isinstance(value, float):
            value = format(value, f".{self._precision}{'gfe'[self._notation]}")
        else:
            value = str(value)
        if self._alignment == self.AlignLeft:
            value = value.ljust(self._width, self._pad)
        elif self._alignment == self.AlignCenter:
            value = value.center(self._width, self._pad)
        elif self._alignment == self.AlignAccountingStyle and value.startswith(("-", "+")):
            value = value[:1] + value[1:].rjust(max(0, self._width - 1), self._pad)
        else:
            value = value.rjust(self._width, self._pad)
        self._device.write(self._encoder.encode(value))
        return self

    def readLine(self, maxlen=0):
        """Read up to maxlen characters, dropping a trailing line terminator."""
        result = []
        if self._device is None:
            return ""
        while not maxlen or len(result) < maxlen:
            if not self._decoded:
                data = bytes(self._device.read(1))
                self._decoded = self._decoder.decode(data, final=not data)
                if not data and not self._decoded:
                    break
                if not self._decoded:
                    continue
            char, self._decoded = self._decoded[0], self._decoded[1:]
            if char == "\n":
                if result and result[-1] == "\r":
                    result.pop()
                break
            result.append(char)
        return "".join(result)

    def readAll(self):
        """Decode and consume all remaining bytes."""
        if self._device is None:
            return ""
        result = self._decoded + self._decoder.decode(bytes(self._device.readAll()), final=True)
        self._decoded = ""
        return result

    def atEnd(self):
        """Return whether the stream has reached the end of its device."""
        return not self._decoded and (self._device is None or self._device.atEnd())

    def pos(self):
        """Return the current byte position."""
        return self._device.pos() if self._device is not None else -1

    def seek(self, pos):
        """Seek to a byte position and reset the codec state."""
        if self._device is None or not self._device.seek(pos):
            return False
        self._reset_codec()
        if pos and self._codec.name == "utf-16":
            # UTF-16's byte order is established by the header at offset zero.
            self._device.seek(0)
            header = bytes(self._device.read(2))
            if header in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
                self._decoder.decode(header)
            self._device.seek(pos)
        return True

    def flush(self):
        """Flush the output device if it buffers writes."""
        method = getattr(self._device, "flush", None)
        if method is not None:
            method()

    def setFieldWidth(self, width):
        """Set the minimum width of subsequent formatted fields."""
        self._width = int(width)

    def fieldWidth(self):
        """Return the current minimum field width."""
        return self._width

    def setPadChar(self, char):
        """Set the single character used to pad fields."""
        if len(char) != 1:
            raise ValueError("expected one pad character")
        self._pad = char

    def padChar(self):
        """Return the padding character."""
        return self._pad

    def setFieldAlignment(self, alignment):
        """Set the positioning of values within padded fields."""
        self._alignment = self.FieldAlignment(alignment)

    def fieldAlignment(self):
        """Return the current field alignment."""
        return self._alignment

    def setRealNumberPrecision(self, precision):
        """Set the floating-point precision."""
        self._precision = max(0, int(precision))

    def realNumberPrecision(self):
        """Return the floating-point precision."""
        return self._precision

    def setRealNumberNotation(self, notation):
        """Set the floating-point notation."""
        self._notation = self.RealNumberNotation(notation)

    def realNumberNotation(self):
        """Return the floating-point notation."""
        return self._notation

    def setIntegerBase(self, base):
        """Set the radix for integer formatting, with zero using decimal."""
        if base != 0 and not 2 <= base <= 36:
            raise ValueError("invalid integer base")
        self._base = int(base)

    def integerBase(self):
        """Return the configured radix."""
        return self._base


def endl(stream):
    """Write a newline and flush the stream."""
    if stream.device() is not None:
        stream.device().write(stream._encoder.encode("\n"))
    stream.flush()
    return stream


def flush(stream):
    """Flush the stream and return it."""
    stream.flush()
    return stream


def fixed(stream):
    """Use fixed-point notation."""
    stream.setRealNumberNotation(stream.FixedNotation)
    return stream


def scientific(stream):
    """Use scientific notation."""
    stream.setRealNumberNotation(stream.ScientificNotation)
    return stream


def hex(stream):
    """Format integers in base sixteen."""
    stream.setIntegerBase(16)
    return stream


def dec(stream):
    """Format integers in base ten."""
    stream.setIntegerBase(10)
    return stream


_MANIPULATORS = (endl, flush, fixed, scientific, hex, dec)


class QTextStreamManipulator:
    """Apply a text-stream formatting operation with a stored argument."""

    def __init__(self, operation, value):
        self._operation = operation
        self._value = value

    def exec(self, stream):
        """Apply the operation to a stream and return the stream."""
        self._operation(stream, self._value)
        return stream

    __call__ = exec
