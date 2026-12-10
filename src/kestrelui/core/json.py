"""JSON value and document wrappers with UTF-8 serialization."""

from enum import IntEnum
import json
import math
import re

from .bytearray import QByteArray, _bytes


_UNDEFINED = object()


def _variant(value):
    if isinstance(value, QJsonValue):
        return value.toVariant()
    if isinstance(value, dict):
        return {str(key): _variant(item) for key, item in value.items()
                if not isinstance(item, QJsonValue) or not item.isUndefined()}
    if isinstance(value, (list, tuple)):
        return [_variant(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    return None


class QJsonValue:
    """One typed JSON value, including the undefined sentinel."""

    class Type(IntEnum):
        """JSON value type identifiers."""

        Null = 0
        Bool = 1
        Double = 2
        String = 3
        Array = 4
        Object = 5
        Undefined = 128

    def __init__(self, value=None):
        if isinstance(value, QJsonValue):
            self._value = value._value
        elif isinstance(value, self.Type):
            self._value = {self.Bool: False, self.Double: 0, self.String: "",
                           self.Array: [], self.Object: {}, self.Undefined: _UNDEFINED}.get(value)
        else:
            self._value = _variant(value)

    @staticmethod
    def fromVariant(variant):
        """Convert a Python value into its JSON counterpart."""
        return QJsonValue(variant)

    def toVariant(self):
        """Return a detached plain Python value."""
        return _variant(self._value)

    def type(self):
        """Return the JSON type identifier."""
        if self._value is _UNDEFINED:
            return self.Undefined
        return {type(None): self.Null, bool: self.Bool, int: self.Double, float: self.Double,
                str: self.String, list: self.Array, dict: self.Object}[type(self._value)]

    def isNull(self):
        """Return whether the value is JSON null."""
        return self._value is None

    def isUndefined(self):
        """Return whether the value represents a missing field."""
        return self._value is _UNDEFINED

    def isBool(self):
        """Return whether the value is a Boolean."""
        return self.type() == self.Bool

    def isDouble(self):
        """Return whether the value is numeric."""
        return self.type() == self.Double

    def isString(self):
        """Return whether the value is a string."""
        return self.type() == self.String

    def isArray(self):
        """Return whether the value is an array."""
        return self.type() == self.Array

    def isObject(self):
        """Return whether the value is an object."""
        return self.type() == self.Object

    def toBool(self, defaultValue=False):
        """Return the Boolean or the default for another type."""
        return self._value if self.isBool() else defaultValue

    def toDouble(self, defaultValue=0.0):
        """Return the number as a float or the default for another type."""
        return float(self._value) if self.isDouble() else defaultValue

    def toInt(self, defaultValue=0):
        """Return a whole 32-bit number or the supplied default."""
        if self.isDouble() and -2**31 <= self._value < 2**31 and int(self._value) == self._value:
            return int(self._value)
        return defaultValue

    def toString(self, defaultValue=""):
        """Return the string or the supplied default."""
        return self._value if self.isString() else defaultValue

    def toArray(self, defaultValue=None):
        """Return the array as a list of JSON values."""
        return [QJsonValue(item) for item in self._value] if self.isArray() else list(defaultValue or ())

    def toObject(self, defaultValue=None):
        """Return the object as a dictionary of JSON values."""
        return {key: QJsonValue(item) for key, item in self._value.items()} if self.isObject() else dict(defaultValue or {})

    def __getitem__(self, key):
        if self.isObject() and isinstance(key, str):
            return QJsonValue(self._value[key]) if key in self._value else QJsonValue(self.Undefined)
        if self.isArray() and isinstance(key, int) and 0 <= key < len(self._value):
            return QJsonValue(self._value[key])
        return QJsonValue(self.Undefined)

    def __eq__(self, other):
        if not isinstance(other, QJsonValue):
            return NotImplemented
        if self.type() != other.type():
            return False
        if self.isArray():
            return self.toArray() == other.toArray()
        if self.isObject():
            return self.toObject() == other.toObject()
        return self._value == other._value

    def __repr__(self):
        return "kestrelui.QtCore.QJsonValue(QJsonValue.Undefined)" if self.isUndefined() else f"kestrelui.QtCore.QJsonValue({self._value!r})"


class QJsonParseError:
    """Mutable parse result containing a UTF-8 byte offset and error code."""

    class ParseError(IntEnum):
        """Syntax error classifications."""

        NoError = 0
        UnterminatedObject = 1
        MissingNameSeparator = 2
        UnterminatedArray = 3
        MissingValueSeparator = 4
        IllegalValue = 5
        TerminationByNumber = 6
        IllegalNumber = 7
        IllegalEscapeSequence = 8
        IllegalUTF8String = 9
        UnterminatedString = 10
        MissingObject = 11
        DeepNesting = 12
        DocumentTooLarge = 13
        GarbageAtEnd = 14

    def __init__(self):
        self.error = self.NoError
        self.offset = 0

    def errorString(self):
        """Describe the current error code."""
        return ("no error", "unterminated object", "missing colon after a name",
                "unterminated array", "missing comma between values", "illegal value",
                "input ended within a number", "illegal number", "illegal escape sequence",
                "invalid UTF-8 string", "unterminated string", "expected an object or array",
                "document is nested too deeply", "document is too large",
                "unexpected text after the document")[self.error]

    def _classify(self, exc, text):
        msg = exc.msg
        if msg.startswith("Unterminated string"):
            return self.UnterminatedString, len(text)
        if "escape" in msg or "control character" in msg:
            return self.IllegalEscapeSequence, exc.pos
        if msg.startswith("Extra data"):
            return self.GarbageAtEnd, exc.pos
        if "Expecting ':'" in msg:
            return self.MissingNameSeparator, exc.pos
        if "Expecting ','" in msg:
            if exc.pos == len(text):
                return (self.UnterminatedArray if _open_container(text) == "[" else self.UnterminatedObject), exc.pos
            return self.MissingValueSeparator, exc.pos
        if "property name" in msg:
            return (self.UnterminatedObject if exc.pos == len(text) else self.MissingObject), exc.pos
        if exc.pos == len(text) and _open_container(text) == "[":
            return self.UnterminatedArray, exc.pos
        if exc.pos == len(text) and _open_container(text) == "{":
            return self.UnterminatedObject, exc.pos
        return self.IllegalValue, exc.pos


def _open_container(text):
    stack = []
    for token in _JSON_TOKENS.finditer(text):
        char = token[0]
        if char in ("{", "["):
            stack.append(char)
        elif char in ("}", "]") and stack:
            stack.pop()
    return stack[-1] if stack else ""


_JSON_TOKENS = re.compile(r'"(?:[^"\\]|\\.)*"|[\[\]{}]', re.S)
_EMPTY_CONTAINER = re.compile(r'"(?:[^"\\]|\\.)*"|\{\}|\[\]')


def _invalid_constant(value):
    raise ValueError(value)


class QJsonDocument:
    """A JSON document containing a top-level object or array."""

    class JsonFormat(IntEnum):
        """Output layout for serialization."""

        Indented = 0
        Compact = 1

    Indented, Compact = JsonFormat

    def __init__(self, value=None):
        self._value = None
        if isinstance(value, QJsonDocument):
            self._value = value._value
        elif isinstance(value, dict):
            self.setObject(value)
        elif isinstance(value, (list, tuple)):
            self.setArray(value)

    def isNull(self):
        """Return whether there is no document."""
        return self._value is None

    isEmpty = isNull

    def isObject(self):
        """Return whether the root is an object."""
        return isinstance(self._value, dict)

    def isArray(self):
        """Return whether the root is an array."""
        return isinstance(self._value, list)

    def object(self):
        """Return the root object as a dictionary of JSON values."""
        return QJsonValue(self._value).toObject()

    def array(self):
        """Return the root array as a list of JSON values."""
        return QJsonValue(self._value).toArray()

    def setObject(self, object):
        """Replace the root with a dictionary."""
        if not isinstance(object, dict):
            raise TypeError("expected a dictionary")
        self._value = _variant(object)

    def setArray(self, array):
        """Replace the root with a list of values."""
        if not isinstance(array, (list, tuple)):
            raise TypeError("expected a sequence")
        self._value = _variant(array)

    @staticmethod
    def fromVariant(variant):
        """Build a document from a Python dictionary or list."""
        return QJsonDocument(variant)

    def toVariant(self):
        """Return a detached Python dictionary or list."""
        return _variant(self._value)

    @staticmethod
    def fromJson(jsonData, error=None):
        """Parse UTF-8 bytes and populate an optional QJsonParseError."""
        error = QJsonParseError() if error is None else error
        error.error, error.offset = error.NoError, 0
        raw = _bytes(jsonData)
        bom = 3 if raw.startswith(b"\xef\xbb\xbf") else 0
        try:
            text = raw[bom:].decode("utf-8")
        except UnicodeDecodeError as exc:
            error.error, error.offset = error.IllegalUTF8String, bom + exc.start
            return QJsonDocument()
        start = len(text) - len(text.lstrip(" \t\r\n"))
        if text[start:start + 1] not in ("[", "{"):
            error.error, error.offset = error.IllegalValue, bom + len(text[:start].encode())
            return QJsonDocument()
        try:
            return QJsonDocument(json.loads(text, parse_constant=_invalid_constant))
        except json.JSONDecodeError as exc:
            code, index = error._classify(exc, text)
            error.error, error.offset = code, bom + len(text[:index].encode())
        except RecursionError:
            error.error, error.offset = error.DeepNesting, len(raw)
        except ValueError:
            error.error, error.offset = error.IllegalValue, len(raw)
        return QJsonDocument()

    def toJson(self, format=Indented):
        """Serialize as a compact or four-space indented UTF-8 byte array."""
        if self._value is None:
            return QByteArray()
        if format == self.Compact:
            text = json.dumps(self._value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        else:
            text = json.dumps(self._value, ensure_ascii=False, indent=4, sort_keys=True)
            # The indented layout uses separate lines even for empty containers.
            def expand(match):
                if match[0].startswith('"'):
                    return match[0]
                line = text.rfind("\n", 0, match.start()) + 1
                indent = len(text[line:match.start()]) - len(text[line:match.start()].lstrip(" "))
                return match[0][0] + "\n" + " " * indent + match[0][1]

            text = _EMPTY_CONTAINER.sub(expand, text) + "\n"
        return QByteArray(text.encode("utf-8", errors="backslashreplace"))

    def __getitem__(self, key):
        return QJsonValue(self._value)[key]

    def __eq__(self, other):
        if not isinstance(other, QJsonDocument):
            return NotImplemented
        return QJsonValue(self._value) == QJsonValue(other._value)


for _enum in (QJsonValue, QJsonParseError):
    _members = _enum.Type if _enum is QJsonValue else _enum.ParseError
    for _name, _member in _members.__members__.items():
        setattr(_enum, _name, _member)
del _enum, _members, _name, _member
