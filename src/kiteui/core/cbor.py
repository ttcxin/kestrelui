"""CBOR values, containers, and wire encoding based on RFC 8949."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum, IntFlag
import base64
import json
import math
import struct

from .bytearray import QByteArray
from .datetime import QDateTime
from .json import QJsonValue
from .qt import Qt
from .regularexpression import QRegularExpression
from .systemvalues import QUuid
from .url import QUrl
from .variant import _unwrap_variant


class QCborError:
    """Status returned by a CBOR decoder."""

    class Code(IntEnum):
        """CBOR parse and I/O status codes."""

        NoError = 0
        UnknownError = 1
        AdvancePastEnd = 3
        InputOutputError = 4
        GarbageAtEnd = 256
        EndOfFile = 257
        UnexpectedBreak = 258
        UnknownType = 259
        IllegalType = 260
        IllegalNumber = 261
        IllegalSimpleType = 262
        InvalidUtf8String = 516
        DataTooLarge = 1024
        NestingTooDeep = 1025
        UnsupportedType = 1026

    locals().update(Code.__members__)

    def __init__(self, code=NoError):
        self.c = self.Code(code)

    def toString(self):
        """Describe the status in English."""
        return {
            self.NoError: "No error", self.EndOfFile: "Incomplete CBOR item",
            self.GarbageAtEnd: "Extra bytes after the CBOR item",
            self.InvalidUtf8String: "Invalid UTF-8 in a CBOR text string",
        }.get(self.c, self.c.name)

    def __int__(self):
        return int(self.c)

    def __eq__(self, other):
        return self.c == (other.c if isinstance(other, QCborError) else other)


@dataclass
class QCborParserError:
    """Error code and byte offset filled in by QCborValue.fromCbor."""

    offset: int = 0
    error: QCborError = field(default_factory=QCborError)

    def errorString(self):
        """Return the decoder's description of the error."""
        return self.error.toString()


class _OpenEnum(IntEnum):
    @classmethod
    def _missing_(cls, value):
        if isinstance(value, int) and cls._allows(value):
            member = int.__new__(cls, value)
            member._name_, member._value_ = None, value
            return member


QCborSimpleType = _OpenEnum("QCborSimpleType", {"False": 20, "True": 21, "Null": 22, "Undefined": 23, "False_": 20, "True_": 21})
QCborSimpleType.__doc__ = "Known and application-defined CBOR simple values."
QCborSimpleType._allows = staticmethod(lambda value: 0 <= value < 256 and not 24 <= value <= 31)
# Enum needs a member to support arbitrary tag construction.
QCborTag = _OpenEnum("QCborTag", {"DateTime": 0})
QCborTag.__doc__ = "An unsigned 64-bit CBOR tag number."
QCborTag._allows = staticmethod(lambda value: 0 <= value < 2**64)


class QCborKnownTags(IntEnum):
    """Common tags registered for CBOR values."""

    DateTime = 0
    DateTimeString = 0
    UnixTime_t = 1
    PositiveBignum = 2
    NegativeBignum = 3
    Decimal = 4
    Bigfloat = 5
    COSE_Encrypt0 = 16
    COSE_Mac0 = 17
    COSE_Sign1 = 18
    ExpectedBase64url = 21
    ExpectedBase64 = 22
    ExpectedBase16 = 23
    EncodedCbor = 24
    Url = 32
    Base64url = 33
    Base64 = 34
    RegularExpression = 35
    MimeMessage = 36
    Uuid = 37
    COSE_Encrypt = 96
    COSE_Mac = 97
    COSE_Sign = 98
    Signature = 55799


class QCborNegativeInteger(int):
    """Magnitude of a negative integer for the streaming API."""

    def __new__(cls, magnitude):
        if not 1 <= magnitude <= 2**64:
            raise ValueError("negative integer magnitude is outside CBOR range")
        return super().__new__(cls, magnitude)


@dataclass(frozen=True, slots=True)
class _Node:
    kind: int
    value: object
    start: int = -1
    end: int = -1
    width: int = 0
    indefinite: bool = False


_SIMPLE = 7
_FLOAT = 8
_UNDEFINED = _Node(_SIMPLE, 23)
_INVALID = _Node(-1, None)
_UINT_LIMIT = 2**64
_NOT_GIVEN = object()
_WIDTHS = {24: 1, 25: 2, 26: 4, 27: 8}
_FLOATS = {2: "e", 4: "f", 8: "d"}


class _ParseError(ValueError):
    def __init__(self, code, offset):
        self.code, self.offset = code, offset


def _head(kind, argument):
    if not 0 <= argument < _UINT_LIMIT:
        raise OverflowError("CBOR argument is outside unsigned 64-bit range")
    if argument < 24:
        return bytes((kind << 5 | argument,))
    width = next(width for width in _WIDTHS.values() if argument.bit_length() <= 8 * width)
    return bytes((kind << 5 | (23 + width.bit_length()),)) + argument.to_bytes(width, "big")


def _read_header(data, pos):
    if pos >= len(data):
        raise _ParseError(QCborError.EndOfFile, pos)
    kind, extra = divmod(data[pos], 32)
    width = _WIDTHS.get(extra, 0)
    end = pos + width + 1
    if end > len(data):
        raise _ParseError(QCborError.EndOfFile, len(data))
    if 28 <= extra <= 30:
        raise _ParseError(QCborError.UnknownType, pos)
    if extra == 31:
        if kind == 7:
            raise _ParseError(QCborError.UnexpectedBreak, pos)
        if not 2 <= kind <= 5:
            raise _ParseError(QCborError.IllegalType, pos)
        arg = None
    else:
        arg = int.from_bytes(data[pos + 1:end], "big") if width else extra
        if kind == 7 and extra == 24 and arg < 32:
            raise _ParseError(QCborError.IllegalSimpleType, pos)
    return kind, arg, width, end


def _parse(data, pos, depth=0):
    if depth >= 256:
        raise _ParseError(QCborError.NestingTooDeep, pos)
    kind, arg, width, end = _read_header(data, pos)
    indefinite = arg is None
    if kind in (0, 1):
        value = arg if kind == 0 else -1 - arg
    elif kind in (2, 3) and not indefinite:
        stop = end + arg
        if stop > len(data):
            raise _ParseError(QCborError.EndOfFile, len(data))
        value = data[end:stop]
        if kind == 3:
            try:
                value = value.decode("utf-8")
            except UnicodeDecodeError as error:
                raise _ParseError(QCborError.InvalidUtf8String, end + error.start) from None
        end = stop
    elif 2 <= kind <= 5:
        children = []
        count = None if indefinite else arg * (2 if kind == 5 else 1)
        while count is None or len(children) < count:
            if indefinite and end < len(data) and data[end] == 0xff:
                end += 1
                break
            if kind in (2, 3) and end < len(data):
                child_head = data[end]
                if child_head >> 5 != kind or child_head & 31 == 31:
                    raise _ParseError(QCborError.IllegalType, end)
            child = _parse(data, end, depth + 1)
            children.append(child)
            end = child.end
        if kind == 5 and len(children) % 2:
            raise _ParseError(QCborError.UnexpectedBreak, end - 1)
        value = tuple(children)
    elif kind == 6:
        child = _parse(data, end, depth + 1)
        value, end = (arg, child), child.end
    elif width > 1:
        value = struct.unpack(">" + _FLOATS[width], data[pos + 1:end])[0]
        kind = _FLOAT
    else:
        value = arg
    return _Node(kind, value, pos, end, width, indefinite)


def _string(node):
    if not node.indefinite:
        return node.value
    return (b"" if node.kind == 2 else "").join(child.value for child in node.value)


def _float_bytes(number, width):
    return bytes((0xf8 + width.bit_length() - 1,)) + struct.pack(">" + _FLOATS[width], number)


def _encode(node, data=b"", options=0):
    if data and node.start >= 0 and not options:
        return data[node.start:node.end]
    kind, value = node.kind, node.value
    canonical = bool(options & 16)
    if kind in (0, 1):
        return _head(kind, value if kind == 0 else -1 - value)
    if kind in (2, 3):
        if node.indefinite and not canonical:
            return bytes((kind << 5 | 31,)) + b"".join(_encode(child, data, options) for child in value) + b"\xff"
        payload = _string(node)
        if kind == 3:
            payload = payload.encode("utf-8")
        return _head(kind, len(payload)) + payload
    if kind in (4, 5):
        children = [_encode(child, data, options) for child in value]
        if kind == 5 and options & 17:
            entries = sorted(zip(children[::2], children[1::2]), key=lambda pair: pair[0])
            if canonical and any(a[0] == b[0] for a, b in zip(entries, entries[1:])):
                raise ValueError("deterministic CBOR maps require distinct encoded keys")
            children = [item for pair in entries for item in pair]
        indefinite = node.indefinite and not canonical
        head = bytes((kind << 5 | 31,)) if indefinite else _head(kind, len(children) // (1 + (kind == 5)))
        return head + b"".join(children) + (b"\xff" if indefinite else b"")
    if kind == 6:
        return _head(kind, value[0]) + _encode(value[1], data, options)
    if kind == _SIMPLE:
        return _head(kind, value) if value < 24 else bytes((0xf8, value))
    if kind == _FLOAT:
        if options & 8 and math.isfinite(value) and value.is_integer() and -_UINT_LIMIT <= value < _UINT_LIMIT:
            if value != 0 or math.copysign(1, value) > 0:
                return _encode(_make(int(value)))
        if canonical and math.isnan(value):
            return b"\xf9\x7e\x00"
        widths = (2, 4) if options & 20 else (4,) if options & 2 else ()
        for width in widths:
            try:
                encoded = _float_bytes(value, width)
            except (OverflowError, struct.error):
                continue
            restored = struct.unpack(">" + _FLOATS[width], encoded[1:])[0]
            if restored == value or math.isnan(value):
                return encoded
        return _float_bytes(value, node.width or 8)
    raise ValueError("cannot encode an invalid CBOR value")


def _make(obj):
    if isinstance(obj, QCborValue):
        return _parse(bytes(obj.toCbor()), 0) if obj._data else obj._node
    if isinstance(obj, bool):
        return _Node(_SIMPLE, 20 + int(obj))
    if isinstance(obj, QCborSimpleType):
        return _Node(_SIMPLE, int(obj))
    if obj is None:
        return _Node(_SIMPLE, 22)
    if isinstance(obj, datetime):
        obj = QDateTime(obj)
    if isinstance(obj, QDateTime):
        return _Node(6, (0, _Node(3, obj.toString(Qt.ISODateWithMs if obj.time().msec() else Qt.ISODate))))
    if isinstance(obj, QUrl):
        return _Node(6, (32, _Node(3, obj.toString())))
    if isinstance(obj, QRegularExpression):
        return _Node(6, (35, _Node(3, obj.pattern())))
    if isinstance(obj, QUuid):
        return _Node(6, (37, _Node(2, bytes(obj.toRfc4122()))))
    if isinstance(obj, int):
        if -_UINT_LIMIT <= obj < _UINT_LIMIT:
            return _Node(int(obj < 0), obj)
        magnitude = obj if obj >= 0 else -1 - obj
        return _Node(6, (2 + int(obj < 0), _Node(2, magnitude.to_bytes((magnitude.bit_length() + 7) // 8, "big"))))
    if isinstance(obj, float):
        return _Node(_FLOAT, obj)
    if isinstance(obj, str):
        return _Node(3, obj)
    if isinstance(obj, (QByteArray, bytes, bytearray, memoryview)):
        return _Node(2, bytes(obj))
    if isinstance(obj, (QCborMap, dict)):
        return _Node(5, tuple(_make(item) for pair in obj.items() for item in pair))
    if isinstance(obj, (QCborArray, list, tuple)):
        return _Node(4, tuple(map(_make, obj)))
    raise TypeError(f"unsupported CBOR value {type(obj).__name__}")


def _diagnostic(node, flags, indent=0):
    kind, value = node.kind, node.value
    if kind in (0, 1):
        return str(value)
    if kind in (2, 3):
        if node.indefinite and flags & 2:
            if not value:
                return ('h\'\'' if kind == 2 else '""') + "_"
            return "(_ " + ", ".join(_diagnostic(child, flags, indent) for child in value) + ")"
        value = _string(node)
        return f"h'{value.hex()}'" if kind == 2 else json.dumps(value, ensure_ascii=False)
    if kind in (4, 5):
        entries = [_diagnostic(child, flags, indent + 1) for child in value]
        if kind == 5:
            entries = [key + ": " + item for key, item in zip(entries[::2], entries[1::2])]
        opening, closing = "[]" if kind == 4 else "{}"
        marker = "_" if node.indefinite and flags & 2 else ""
        if flags & 1 and entries:
            prefix = "\n" + "    " * (indent + 1)
            return opening + marker + prefix + ("," + prefix).join(entries) + "\n" + "    " * indent + closing
        return opening + marker + (" " if marker else "") + ", ".join(entries) + closing
    if kind == 6:
        tag, child = value
        if tag in (2, 3) and child.kind == 2:
            return str(_python(node))
        return f"{tag}({_diagnostic(child, flags, indent)})"
    if kind == _SIMPLE:
        return {20: "false", 21: "true", 22: "null", 23: "undefined"}.get(value, f"simple({value})")
    if kind == _FLOAT:
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "-Infinity" if value < 0 else "Infinity"
        text = repr(value)
        if "e" not in text:
            return text
        mantissa, exponent = text.split("e")
        exponent = int(exponent)
        if exponent == -5:
            return (
                "-0." if value < 0 else "0.") + "0" * 4 + mantissa.lstrip("-").replace(".", "")
        if "." not in mantissa:
            mantissa += ".0"
        return f"{mantissa}e{exponent:+d}"
    return "<invalid>"


def _python(node, json_mode=False, hint=21):
    kind, value = node.kind, node.value
    if kind in (0, 1, _FLOAT):
        return value
    if kind in (2, 3):
        value = _string(node)
        if kind == 3 or not json_mode:
            return value
        if hint == 23:
            return value.hex()
        if hint == 22:
            return base64.b64encode(value).decode("ascii")
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")
    if kind == _SIMPLE:
        return False if value == 20 else True if value == 21 else None
    if kind == 4:
        return [_python(child, json_mode, hint) for child in value]
    if kind == 5:
        result = {}
        for key, child in zip(value[::2], value[1::2]):
            name = _python(key, False)
            if json_mode and not isinstance(name, str):
                name = _diagnostic(key, 0)
            try:
                result[name] = _python(child, json_mode, hint)
            except TypeError:
                result[_diagnostic(key, 0)] = _python(child, json_mode, hint)
        return result
    if kind == 6:
        tag, child = value
        if tag in (2, 3) and child.kind == 2 and not json_mode:
            magnitude = int.from_bytes(_string(child), "big")
            return magnitude if tag == 2 else -1 - magnitude
        return _python(child, json_mode, tag if tag in (21, 22, 23) else hint)
    return None


_ValueType = _OpenEnum("Type", {
    "Integer": 0, "ByteArray": 0x40, "String": 0x60, "Array": 0x80,
    "Map": 0xa0, "Tag": 0xc0, "SimpleType": 0x100,
    "False": 0x114, "True": 0x115, "Null": 0x116, "Undefined": 0x117,
    "Double": 0x202, "Invalid": -1, "DateTime": 0x10000, "Url": 0x10020,
    "RegularExpression": 0x10023, "Uuid": 0x10025,
})
_ValueType.__doc__ = "Types represented by a CBOR value."
_ValueType._allows = staticmethod(lambda value: 0x100 <= value < 0x200)


class QCborValue:
    """A CBOR data item including tags, undefined and arbitrary map keys."""

    Type = _ValueType
    locals().update(Type.__members__)

    class EncodingOption(IntFlag):
        """Transformations applied while encoding CBOR."""

        NoTransformation = 0
        SortKeysInMaps = 1
        UseFloat = 2
        UseFloat16 = 6
        UseIntegers = 8
        Canonical = 16

    class DiagnosticNotationOption(IntFlag):
        """Formatting options for CBOR diagnostic text."""

        Compact = 0
        LineWrapped = 1
        ExtendedFormat = 2

    EncodingOptions = EncodingOption
    DiagnosticNotationOptions = DiagnosticNotationOption
    locals().update(EncodingOption.__members__)
    locals().update(DiagnosticNotationOption.__members__)

    def __init__(self, value=Undefined, taggedValue=_NOT_GIVEN):
        self._data = b""
        if isinstance(value, QCborValue):
            self._node, self._data = value._node, value._data
        elif isinstance(value, (QCborTag, QCborKnownTags)) or taggedValue is not _NOT_GIVEN:
            child = _UNDEFINED if taggedValue is _NOT_GIVEN else _make(taggedValue)
            self._node = _Node(6, (int(QCborTag(value)), child))
        elif isinstance(value, _ValueType):
            defaults = {self.Integer: 0, self.ByteArray: b"", self.String: "",
                        self.Array: [], self.Map: {}, self.Double: 0.}
            if value == self.Invalid:
                self._node = _INVALID
            elif value in defaults:
                self._node = _make(defaults[value])
            elif 0x100 <= value < 0x200:
                self._node = _Node(_SIMPLE, int(QCborSimpleType(value - 0x100)))
            else:
                self._node = _UNDEFINED
        else:
            self._node = _make(_unwrap_variant(value))

    @classmethod
    def _from_node(cls, node, data=b""):
        result = cls.__new__(cls)
        result._node, result._data = node, data
        return result

    @classmethod
    def fromCbor(cls, data, error=None):
        """Decode one CBOR item and optionally populate its parse status."""
        from .cborstream import QCborStreamReader

        if isinstance(data, QCborStreamReader):
            return data._read_value(error)
        raw = bytes(data)
        try:
            node = _parse(raw, 0)
        except _ParseError as failure:
            if error is not None:
                error.offset, error.error = failure.offset, QCborError(failure.code)
            return cls._from_node(_INVALID)
        if error is not None:
            error.offset = node.end
            error.error = QCborError(QCborError.GarbageAtEnd if node.end < len(raw) else QCborError.NoError)
        return cls._from_node(node, raw)

    def toCbor(self, *args, opt=NoTransformation, canonical=False):
        """Return encoded bytes, or write into a QCborStreamWriter."""
        from .cborstream import QCborStreamWriter

        writer = args[0] if args and isinstance(args[0], QCborStreamWriter) else None
        options = args[-1] if args and args[-1] is not writer else opt
        if canonical:
            options |= self.Canonical
        raw = _encode(self._node, self._data, options)
        if writer is not None:
            writer._append(raw)
            return None
        return QByteArray(raw)

    @classmethod
    def fromJsonValue(cls, value):
        """Build a CBOR value from JSON-compatible data."""
        value = value if isinstance(value, QJsonValue) else QJsonValue.fromVariant(value)
        return cls() if value.isUndefined() else cls(value.toVariant())

    def toJsonValue(self):
        """Convert to a JSON value, using strings for binary values."""
        if self.isUndefined():
            return QJsonValue(QJsonValue.Type.Undefined)
        return QJsonValue.fromVariant(_python(self._node, True))

    @classmethod
    def fromVariant(cls, variant):
        """Convert a native Python or QVariant value to CBOR."""
        return cls(variant)

    def toVariant(self):
        """Return a Python representation of this item and its contents."""
        return _python(self._node)

    def toDiagnosticNotation(self, opts=Compact):
        """Return RFC 8949 diagnostic notation for the item."""
        return _diagnostic(self._node, opts)

    def type(self):
        """Return the CBOR type identifier."""
        kind = self._node.kind
        if kind == _SIMPLE:
            return self.Type(0x100 + self._node.value)
        if kind == 6:
            tag, child = self._node.value
            if (tag == 0 and child.kind == 3 or tag == 1 and child.kind in (0, 1, _FLOAT)):
                if self.toDateTime().isValid():
                    return self.DateTime
            if tag in (32, 35) and child.kind == 3:
                return self.Url if tag == 32 else self.RegularExpression
            if tag == 37 and child.kind == 2 and len(_string(child)) == 16:
                return self.Uuid
        return self.Type({-1: -1, 1: 0, _FLOAT: 0x202}.get(kind, kind << 5))

    def isSimpleType(self, type=None):
        """Return whether this holds a simple value, optionally of a given code."""
        return self._node.kind == _SIMPLE and (type is None or self._node.value == type)

    def toSimpleType(self, defaultValue=QCborSimpleType.Undefined):
        """Return the simple value code or the fallback."""
        return QCborSimpleType(self._node.value) if self.isSimpleType() else defaultValue

    def isBool(self):
        """Return whether this holds true or false."""
        return self.type() in (0x114, 0x115)

    def isValid(self):
        """Return whether the value is usable."""
        return self._node.kind >= 0

    def toInteger(self, defaultValue=0):
        """Return the integer value, or truncate a float toward zero."""
        if self._node.kind in (0, 1):
            return self._node.value
        if self._node.kind == _FLOAT and math.isfinite(self._node.value):
            return int(self._node.value)
        return defaultValue

    def toDouble(self, defaultValue=0.):
        """Return the value if it holds a number."""
        return float(self._node.value) if self._node.kind in (0, 1, _FLOAT) else defaultValue

    def toBool(self, defaultValue=False):
        """Return the stored boolean or the fallback."""
        return self._node.value == 21 if self.isBool() else defaultValue

    def toString(self, defaultValue=""):
        """Return the text string or the fallback."""
        return _string(self._node) if self.isString() else defaultValue

    def toByteArray(self, defaultValue=None):
        """Return the binary string or the fallback."""
        return QByteArray(_string(self._node)) if self.isByteArray() else QByteArray(defaultValue or b"")

    def toArray(self, defaultValue=None):
        """Return a detached array or the supplied fallback."""
        if not self.isArray():
            return QCborArray(defaultValue or ())
        return QCborArray(self._from_node(child, self._data) for child in self._node.value)

    def toMap(self, defaultValue=None):
        """Return a detached map or the supplied fallback."""
        if not self.isMap():
            return QCborMap(defaultValue)
        result = QCborMap()
        values = [self._from_node(child, self._data) for child in self._node.value]
        result._items = list(zip(values[::2], values[1::2]))
        return result

    def toDateTime(self, defaultValue=None):
        """Decode the standard CBOR date-time or epoch tag."""
        if self.isTag():
            tag, child = self._node.value
            if tag == 0 and child.kind == 3:
                result = QDateTime.fromString(_string(child), Qt.ISODate)
                if result.isValid():
                    return result
            if tag == 1 and child.kind in (0, 1, _FLOAT) and abs(child.value) < 1e12:
                result = QDateTime.fromMSecsSinceEpoch(round(child.value * 1000), Qt.UTC)
                if result.isValid():
                    return result
        return QDateTime() if defaultValue is None else QDateTime(defaultValue)

    def toUrl(self, defaultValue=None):
        """Decode a URL from its standard CBOR tag."""
        return QUrl(self.taggedValue().toString()) if self.isUrl() else QUrl(defaultValue or "")

    def toRegularExpression(self, defaultValue=None):
        """Decode a pattern from its CBOR regular-expression tag."""
        return (QRegularExpression(self.taggedValue().toString()) if self.isRegularExpression()
                else QRegularExpression(defaultValue or ""))

    def toUuid(self, defaultValue=None):
        """Decode a UUID from a tagged 16-byte string."""
        return QUuid.fromRfc4122(self.taggedValue().toByteArray()) if self.isUuid() else QUuid(defaultValue)

    def isTag(self):
        """Return whether this value carries a CBOR tag, including recognized tags."""
        return self._node.kind == 6

    def tag(self, defaultValue=None):
        """Return the tag number or a fallback."""
        return QCborTag(self._node.value[0]) if self.isTag() else defaultValue

    def taggedValue(self, defaultValue=None):
        """Return the item inside a tag."""
        return self._from_node(self._node.value[1], self._data) if self.isTag() else QCborValue(
            self.Undefined if defaultValue is None else defaultValue)

    def __getitem__(self, key):
        if self.isMap():
            return self.toMap()[key]
        if self.isArray() and isinstance(key, int):
            return self.toArray().at(key)
        return QCborValue()

    def __eq__(self, other):
        if not isinstance(other, QCborValue):
            return NotImplemented
        if not self.isValid() or not other.isValid():
            return self.type() == other.type()
        return self.toCbor(canonical=True) == other.toCbor(canonical=True)


def _predicate(type_):
    def test(self):
        return self.type() == type_

    test.__doc__ = f"Return whether the value has the {type_.name} type."
    return test


for _type in QCborValue.Type:
    if not hasattr(QCborValue, "is" + _type.name):
        setattr(QCborValue, "is" + _type.name, _predicate(_type))


class QCborArray:
    """Mutable array of CBOR values."""

    def __init__(self, values=()):
        self._items = [QCborValue(item) for item in values]

    def size(self):
        """Return the number of items."""
        return len(self._items)

    def isEmpty(self):
        """Return whether the array has no items."""
        return not self._items

    def clear(self):
        """Remove all items."""
        self._items.clear()

    def at(self, index):
        """Return the item, or undefined when the index is out of range."""
        return QCborValue(self._items[index]) if 0 <= index < self.size() else QCborValue()

    def first(self):
        """Return the first item or undefined."""
        return self.at(0)

    def last(self):
        """Return the last item or undefined."""
        return self.at(self.size() - 1)

    def append(self, value):
        """Add a value after the last element."""
        self._items.append(QCborValue(value))

    def prepend(self, value):
        """Add a value before the first element."""
        self.insert(0, value)

    def insert(self, index, value):
        """Insert before the given index."""
        self._items.insert(index, QCborValue(value))

    def removeAt(self, index):
        """Remove the item at the given index."""
        del self._items[index]

    def removeFirst(self):
        """Remove the first item."""
        self.removeAt(0)

    def removeLast(self):
        """Remove the last item."""
        self.removeAt(-1)

    def takeAt(self, index):
        """Remove and return the item at the given index."""
        return self._items.pop(index)

    def takeFirst(self):
        """Remove and return the first item."""
        return self.takeAt(0)

    def takeLast(self):
        """Remove and return the last item."""
        return self.takeAt(-1)

    def contains(self, value):
        """Return whether the array contains the given value."""
        return QCborValue(value) in self._items

    def toCborValue(self):
        """Return a CBOR value containing a snapshot of the array."""
        return QCborValue(self)

    def toVariantList(self):
        """Return a native Python list."""
        return [item.toVariant() for item in self]

    @classmethod
    def fromVariantList(cls, list):
        """Build an array from native values."""
        return cls(list)

    def toJsonArray(self):
        """Convert the items to a native JSON array."""
        return self.toCborValue().toJsonValue().toArray()

    @classmethod
    def fromJsonArray(cls, array):
        """Build an array from JSON-compatible data."""
        return QCborValue.fromJsonValue(array).toArray()

    __len__ = size
    __getitem__ = at

    def __setitem__(self, index, value):
        if index < 0:
            raise IndexError(index)
        item = QCborValue(value)
        self._items.extend(QCborValue() for _ in range(index + 1 - self.size()))
        self._items[index] = item

    def __iter__(self):
        return (QCborValue(item) for item in self._items)

    def __eq__(self, other):
        if not isinstance(other, QCborArray):
            return NotImplemented
        return self._items == other._items


class QCborMap:
    """Mutable map with CBOR keys and values in insertion order."""

    def __init__(self, values=None):
        self._items = []
        if values is not None:
            for key, value in (values.items() if hasattr(values, "items") else values):
                self.insert(key, value)

    def _index(self, key):
        key = QCborValue(key)
        return next((index for index, (item, _) in enumerate(self._items) if key == item), -1)

    def size(self):
        """Return the number of key/value pairs."""
        return len(self._items)

    def isEmpty(self):
        """Return whether the map has no entries."""
        return not self._items

    def clear(self):
        """Remove all entries."""
        self._items.clear()

    def keys(self):
        """Return keys in insertion order."""
        return [QCborValue(key) for key, _ in self._items]

    def items(self):
        """Return key/value pairs in insertion order."""
        return [(QCborValue(key), QCborValue(value)) for key, value in self._items]

    def contains(self, key):
        """Return whether the key occurs in the map."""
        return self._index(key) >= 0

    def value(self, key, defaultValue=QCborValue.Undefined):
        """Return the mapped value or the supplied fallback."""
        index = self._index(key)
        return QCborValue(defaultValue if index < 0 else self._items[index][1])

    def insert(self, key, value):
        """Set the value at the key, preserving the insertion position."""
        index = self._index(key)
        pair = QCborValue(key), QCborValue(value)
        if index < 0:
            self._items.append(pair)
        else:
            self._items[index] = pair

    def remove(self, key):
        """Remove a key and its associated value if present."""
        self.take(key)

    def take(self, key):
        """Remove and return the value, or return undefined."""
        index = self._index(key)
        return self._items.pop(index)[1] if index >= 0 else QCborValue()

    def toCborValue(self):
        """Return a CBOR value containing a snapshot of the map."""
        return QCborValue(self)

    def toVariantMap(self):
        """Return a native Python dictionary."""
        return self.toCborValue().toVariant()

    def toVariantHash(self):
        """Return a native Python dictionary."""
        return self.toVariantMap()

    @classmethod
    def fromVariantMap(cls, map):
        """Build a CBOR map from native values."""
        return cls(map)

    fromVariantHash = fromVariantMap

    def toJsonObject(self):
        """Convert the map to a native JSON object."""
        return self.toCborValue().toJsonValue().toObject()

    @classmethod
    def fromJsonObject(cls, object):
        """Build a CBOR map from JSON-compatible data."""
        return QCborValue.fromJsonValue(object).toMap()

    __len__ = size
    __getitem__ = value
    __setitem__ = insert
    __contains__ = contains

    def __iter__(self):
        return iter(self.keys())

    def __eq__(self, other):
        if not isinstance(other, QCborMap):
            return NotImplemented
        return self.toCborValue() == other.toCborValue()
