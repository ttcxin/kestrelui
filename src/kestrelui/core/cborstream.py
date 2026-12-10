"""Incremental CBOR token reading and device-backed CBOR writing."""

from dataclasses import dataclass
from enum import IntEnum
import struct

from .bytearray import QByteArray
from .cbor import (
    QCborError, QCborNegativeInteger, QCborSimpleType, QCborTag, QCborValue,
    QCborKnownTags, _FLOATS, _INVALID, _ParseError, _encode, _float_bytes, _head,
    _parse, _read_header,
)

_StreamType = IntEnum("Type", {
    "UnsignedInteger": 0x00, "NegativeInteger": 0x20, "ByteString": 0x40,
    "ByteArray": 0x40, "TextString": 0x60, "String": 0x60, "Array": 0x80,
    "Map": 0xa0, "Tag": 0xc0, "SimpleType": 0xe0, "HalfFloat": 0xf9,
    "Float16": 0xf9, "Float": 0xfa, "Double": 0xfb, "Invalid": 0xff,
})
_StreamType.__doc__ = "Type of the current token in a CBOR stream."


@dataclass
class _Container:
    kind: int
    remaining: int | None
    consumed: int = 0


class QCborStreamReader:
    """Read tokens and enter CBOR arrays or maps without decoding them in advance."""

    Type = _StreamType
    locals().update(Type.__members__)

    class StringResultCode(IntEnum):
        """Status returned when reading one piece of a string."""

        Error = -1
        EndOfString = 0
        Ok = 1

    locals().update(StringResultCode.__members__)

    @dataclass
    class StringResult:
        """One decoded string chunk and its read status."""

        data: object
        status: object

    def __init__(self, data=b"", len=None):
        self._device = data if hasattr(data, "readAll") or hasattr(data, "read") else None
        self._data = b"" if self._device is not None else bytes(data)[:len]
        self._position = 0
        self._containers = []
        self._root_done = False
        self._error = QCborError()
        self._string_pos = None
        self.reparse()

    def device(self):
        """Return the associated input device."""
        return self._device

    def setDevice(self, device):
        """Replace the input source and begin a new parse."""
        self.__init__(device if device is not None else b"")

    def clear(self):
        """Discard the input and reset parser state."""
        self.__init__()

    def reset(self):
        """Return the reader to the beginning of its buffered input."""
        self._position = 0
        self._containers.clear()
        self._root_done = False
        self._string_pos = None
        self.reparse()

    def addData(self, data, len=None):
        """Supply additional bytes and retry the current token if needed."""
        if self._device is not None:
            raise ValueError("addData is only available for byte-buffer input")
        self._data += bytes(data)[:len]
        self.reparse()

    def reparse(self):
        """Read available device bytes and reevaluate the current token."""
        if self._device is not None:
            read = getattr(self._device, "readAll", None)
            self._data += bytes(read() if read is not None else self._device.read())
        self._error = QCborError()
        self._header()

    def lastError(self):
        """Return the current decoder error."""
        return QCborError(self._error.c)

    def currentOffset(self):
        """Return the byte index of the current token."""
        return self._position

    def containerDepth(self):
        """Return the number of entered containers."""
        return len(self._containers)

    def parentContainerType(self):
        """Return the type of the immediately enclosing container."""
        return self.Type(self._containers[-1].kind << 5) if self._containers else self.Invalid

    def _done(self):
        if not self._containers:
            return self._root_done
        frame = self._containers[-1]
        return frame.remaining == 0 or (
            frame.remaining is None and self._data[self._position:self._position + 1] == b"\xff"
            and (frame.kind != 5 or frame.consumed % 2 == 0))

    def _header(self):
        if self._done() or self._error != QCborError.NoError:
            return None
        try:
            return _read_header(self._data, self._position)
        except _ParseError as error:
            self._error = QCborError(error.code)
            return None

    def type(self):
        """Return the type of the current token."""
        head = self._header()
        if head is None:
            return self.Invalid
        kind, _, width, _ = head
        return self.Type(0xf8 + width.bit_length() - 1) if kind == 7 and width > 1 else self.Type(kind << 5)

    def isValid(self):
        """Return whether a valid item is available."""
        return self.type() != self.Invalid

    def hasNext(self):
        """Return whether the current container has a readable element."""
        return self.isValid()

    def isContainer(self):
        """Return whether the current item is an array or map."""
        return self.type() in (self.Array, self.Map)

    def isLengthKnown(self):
        """Return whether a container or string declares a definite size."""
        header = self._header()
        return header is not None and header[0] in (2, 3, 4, 5) and header[1] is not None

    def length(self):
        """Return the byte length, item count or map pair count when known."""
        return self._header()[1] if self.isLengthKnown() else 0

    def _consume(self, position):
        self._position = position
        self._string_pos = None
        if self._containers:
            frame = self._containers[-1]
            frame.consumed += 1
            if frame.remaining is not None:
                frame.remaining -= 1
        else:
            self._root_done = True
        self._header()

    def enterContainer(self):
        """Move from a container header to its first item."""
        if not self.isContainer():
            return False
        kind, count, _, self._position = self._header()
        self._containers.append(_Container(kind, count * (1 + (kind == 5)) if count is not None else None))
        self._header()
        return True

    def leaveContainer(self):
        """Leave the current container, skipping any items still inside it."""
        if not self._containers:
            return False
        while not self._done():
            if not self.next():
                return False
        frame = self._containers.pop()
        self._consume(self._position + (frame.remaining is None))
        return self._error == QCborError.NoError

    def _read_value(self, error=None):
        if not self.isValid():
            if self._done():
                self._error = QCborError(QCborError.AdvancePastEnd)
            if error is not None:
                error.offset, error.error = self.currentOffset(), self.lastError()
            return QCborValue._from_node(_INVALID)
        try:
            node = _parse(self._data, self._position, self.containerDepth())
        except _ParseError as failure:
            self._error = QCborError(failure.code)
            if error is not None:
                error.offset, error.error = failure.offset, self.lastError()
            return QCborValue._from_node(_INVALID)
        self._consume(node.end)
        if error is not None:
            error.offset, error.error = node.end, QCborError()
        return QCborValue._from_node(node, self._data)

    def next(self, maxRecursion=10000):
        """Advance past the current token, or enter the item following a tag."""
        if self.isTag():
            self._position = self._header()[3]
            return self.isValid()
        if self.isContainer() and maxRecursion <= 0:
            self._error = QCborError(QCborError.NestingTooDeep)
            return False
        return self._read_value().isValid() and self._error == QCborError.NoError

    def toUnsignedInteger(self):
        """Return the current unsigned integer."""
        return self._header()[1] if self.isUnsignedInteger() else 0

    def toNegativeInteger(self):
        """Return the magnitude of the current negative integer."""
        return QCborNegativeInteger(self._header()[1] + 1) if self.isNegativeInteger() else 0

    def toInteger(self):
        """Return the current signed or unsigned integer as a Python int."""
        return -int(self.toNegativeInteger()) if self.isNegativeInteger() else self.toUnsignedInteger()

    def isInteger(self):
        """Return whether the current token is an integer."""
        return self.type() in (self.UnsignedInteger, self.NegativeInteger)

    def toTag(self):
        """Return the current tag number."""
        return QCborTag(self._header()[1]) if self.isTag() else QCborTag(0)

    def isSimpleType(self, type=None):
        """Return whether the current token is a simple value, optionally a given code."""
        return self.type() == self.SimpleType and (type is None or self._header()[1] == type)

    def toSimpleType(self):
        """Return the current simple value's code."""
        return QCborSimpleType(self._header()[1]) if self.isSimpleType() else QCborSimpleType.Undefined

    def isFalse(self):
        """Return whether the current token is false."""
        return self.isSimpleType(QCborSimpleType["False"])

    def isTrue(self):
        """Return whether the current token is true."""
        return self.isSimpleType(QCborSimpleType["True"])

    def isBool(self):
        """Return whether the current token is a boolean."""
        return self.isFalse() or self.isTrue()

    def isNull(self):
        """Return whether the current token is null."""
        return self.isSimpleType(QCborSimpleType.Null)

    def isUndefined(self):
        """Return whether the current token is undefined."""
        return self.isSimpleType(QCborSimpleType.Undefined)

    def toBool(self):
        """Return whether this token is the boolean true."""
        return self.isTrue()

    def toDouble(self):
        """Decode the current half-, single-, or double-precision number."""
        if self.type() not in (self.HalfFloat, self.Float, self.Double):
            return 0.
        _, _, width, end = self._header()
        return struct.unpack(">" + _FLOATS[width], self._data[self._position + 1:end])[0]

    toFloat = toFloat16 = toDouble

    def _string_header(self):
        head = self._header()
        if head is None or head[0] not in (2, 3):
            return None
        kind, size, _, body = head
        if size is not None:
            return kind, None if self._string_pos is not None else size, body
        pos = body if self._string_pos is None else self._string_pos
        if self._data[pos:pos + 1] == b"\xff":
            return kind, None, pos + 1
        chunk_kind, chunk_size, _, body = _read_header(self._data, pos)
        if chunk_kind != kind or chunk_size is None:
            raise _ParseError(QCborError.IllegalType, pos)
        return kind, chunk_size, body

    def currentStringChunkSize(self):
        """Return the byte size of the next chunk of the current string."""
        try:
            head = self._string_header()
            return head[1] or 0 if head else -1
        except _ParseError as error:
            self._error = QCborError(error.code)
            return -1

    def _read_string(self, expected):
        empty = QByteArray() if expected == 2 else ""
        try:
            head = self._string_header()
            if head is None or head[0] != expected:
                return self.StringResult(empty, self.Error)
            _, size, body = head
            if size is None:
                self._consume(body if self._header()[1] is None else self._string_pos)
                return self.StringResult(empty, self.EndOfString)
            end = body + size
            if end > len(self._data):
                raise _ParseError(QCborError.EndOfFile, len(self._data))
            payload = self._data[body:end]
            result = QByteArray(payload) if expected == 2 else payload.decode("utf-8")
            self._string_pos = end
            return self.StringResult(result, self.Ok)
        except UnicodeDecodeError:
            self._error = QCborError(QCborError.InvalidUtf8String)
        except _ParseError as error:
            self._error = QCborError(error.code)
        return self.StringResult(empty, self.Error)

    def readString(self):
        """Read the next text chunk, advancing past the string at EndOfString."""
        return self._read_string(3)

    def readByteArray(self):
        """Read the next binary chunk, advancing past the string at EndOfString."""
        return self._read_string(2)


def _is_token(type_):
    def test(self):
        return self.type() == type_

    test.__doc__ = f"Return whether the current token is {type_.name}."
    return test


for _name, _type in _StreamType.__members__.items():
    if not hasattr(QCborStreamReader, "is" + _name):
        setattr(QCborStreamReader, "is" + _name, _is_token(_type))


class QCborStreamWriter:
    """Append CBOR tokens to a QByteArray, bytearray or writable device."""

    def __init__(self, device):
        self.setDevice(device)

    def device(self):
        """Return the output destination."""
        return self._device

    def setDevice(self, device):
        """Change the destination and clear the container state."""
        self._device = device
        self._containers = []
        self._pending_tags = 0

    def _write(self, raw):
        if isinstance(self._device, bytearray):
            self._device.extend(raw)
        elif isinstance(self._device, QByteArray):
            self._device.append(raw)
        elif self._device.write(raw) != len(raw):
            raise OSError("could not write all CBOR bytes")

    def _append(self, raw, tag=False):
        if self._containers and self._containers[-1].remaining == 0:
            raise ValueError("too many values for the declared container length")
        self._write(raw)
        if tag:
            self._pending_tags += 1
        else:
            self._pending_tags = 0
            if self._containers:
                frame = self._containers[-1]
                frame.consumed += 1
                if frame.remaining is not None:
                    frame.remaining -= 1

    def append(self, value, len=None):
        """Append a scalar, full CBOR value, or semantic tag."""
        if isinstance(value, (QCborTag, QCborKnownTags)):
            self._append(_head(6, int(value)), tag=True)
        elif isinstance(value, QCborNegativeInteger):
            self._append(_head(1, int(value) - 1))
        else:
            value = value[:len] if len is not None else value
            self._append(bytes(QCborValue(value).toCbor()))

    def appendFloat16(self, value):
        """Write a half-precision IEEE floating point number."""
        self._append(_float_bytes(float(value), 2))

    def appendFloat(self, value):
        """Write a single-precision IEEE floating point number."""
        self._append(_float_bytes(float(value), 4))

    def appendDouble(self, value):
        """Write a double-precision IEEE floating point number."""
        self._append(_float_bytes(float(value), 8))

    def appendNull(self):
        """Write a CBOR null."""
        self.append(None)

    def appendUndefined(self):
        """Write a CBOR undefined value."""
        self.append(QCborSimpleType.Undefined)

    def _start(self, kind, count):
        self._append(bytes((kind << 5 | 31,)) if count is None else _head(kind, count))
        self._containers.append(_Container(kind, None if count is None else count * (1 + (kind == 5))))

    def _end(self, kind):
        if not self._containers:
            return False
        frame = self._containers[-1]
        if frame.kind != kind or frame.remaining not in (None, 0) or self._pending_tags:
            return False
        if kind == 5 and frame.consumed % 2:
            return False
        if frame.remaining is None:
            self._write(b"\xff")
        self._containers.pop()
        return True

    def startArray(self, count=None):
        """Write an array header, with an optional definite number of items."""
        self._start(4, count)

    def endArray(self):
        """Close an array if it contains the declared number of items."""
        return self._end(4)

    def startMap(self, count=None):
        """Write a map header, with an optional definite number of pairs."""
        self._start(5, count)

    def endMap(self):
        """Close a map if it contains complete pairs and the declared count."""
        return self._end(5)
