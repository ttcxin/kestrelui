"""Qt 5 metatype identifiers and explicit wrappers for Python role values."""

import ctypes
from datetime import date, datetime, time
from enum import IntEnum, IntFlag as _IntFlag
import math
import re

from .bitarray import QBitArray
from .bytearray import QByteArray
from .geometry import QLine, QLineF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .datetime import QDate, QDateTime, QTime
from .qt import Qt
from .url import QUrl


_Type = IntEnum("Type", {
    **{name: number for number, name in enumerate(
        """UnknownType Bool Int UInt LongLong ULongLong Double QChar QVariantMap
        QVariantList QString QStringList QByteArray QBitArray QDate QTime QDateTime QUrl
        QLocale QRect QRectF QSize QSizeF QLine QLineF QPoint QPointF QRegExp QVariantHash
        QEasingCurve QUuid VoidStar Long Short Char ULong UShort UChar Float QObjectStar
        SChar QVariant QModelIndex Void QRegularExpression QJsonValue QJsonObject
        QJsonArray QJsonDocument QByteArrayList QPersistentModelIndex Nullptr
        QCborSimpleType QCborValue QCborArray QCborMap""".split())},
    **{name: number for number, name in enumerate(
        """QFont QPixmap QBrush QColor QPalette QIcon QImage QPolygon QRegion QBitmap
        QCursor QKeySequence QPen QTextLength QTextFormat QMatrix QTransform QMatrix4x4
        QVector2D QVector3D QVector4D QQuaternion QPolygonF QColorSpace""".split(), 64)},
    "QSizePolicy": 121, "User": 1024,
    'FirstGuiType': 64,
    'LastCoreType': 55,
})
_Type.__doc__ = "Built-in Qt 5 metatype identifiers."
_VariantType = IntEnum("Type", {
    **{member.name: member.value for member in _Type},
    **{member.name[1:].removeprefix("Variant") or "Variant": member.value
       for member in _Type if member.name.startswith("Q")},
    "Invalid": 0, "UserType": 1024,
})
_VariantType.__doc__ = "QVariant's legacy names for built-in metatypes."
_NAMES = {member.value: member.name for member in _Type if 0 < member < _Type.User}
_NAMES.update(dict(zip((1, 2, 3, 4, 5, 6, *range(31, 41), 43, 51),
                       ("bool", "int", "uint", "qlonglong", "qulonglong", "double",
                        "void*", "long", "short", "char", "ulong", "ushort", "uchar",
                        "float", "QObject*", "signed char", "void", "std::nullptr_t"))))
_IDS = {name: id_ for id_, name in _NAMES.items()}
_IDS.update({"unsigned int": 3, "long long": 4, "unsigned long long": 5, "qint64": 4,
             "quint64": 5, "unsigned long": 35, "unsigned short": 36, "unsigned char": 37,
             "QList<QVariant>": 9, "QMap<QString,QVariant>": 8, "QHash<QString,QVariant>": 28})
_PTR = ctypes.sizeof(ctypes.c_void_p)
_LONG = ctypes.sizeof(ctypes.c_long)
_SIZES = {1: 1, 2: 4, 3: 4, 4: 8, 5: 8, 6: 8, 7: 2, 9: _PTR, 14: 8,
          15: 4, 19: 16, 20: 32, 21: 8, 22: 16, 23: 16, 24: 32, 25: 8, 26: 16,
          30: 16, 32: _LONG, 33: 2, 34: 1, 35: _LONG, 36: 2, 37: 1, 38: 4, 40: 1,
          42: 8 + 2 * _PTR, 43: 0, 67: 16, 80: 88, 82: 8, 83: 12, 84: 16, 85: 16}


class QMetaType:
    """Look up built-in metatypes by name or Qt 5 identifier."""

    Type = _Type
    locals().update(Type.__members__)


    class TypeFlag(_IntFlag):
        """Describe how a built-in value is stored and reflected."""

        NeedsConstruction = 1
        NeedsDestruction = 2
        MovableType = 4
        PointerToQObject = 8
        IsEnumeration = 16
        SharedPointerToQObject = 32
        WeakPointerToQObject = 64
        TrackingPointerToQObject = 128
        WasDeclaredAsMetaType = 256
        IsGadget = 512
        PointerToGadget = 1024

    TypeFlags = TypeFlag
    locals().update(TypeFlag.__members__)

    def __init__(self, typeId=UnknownType):
        self._id = int(typeId)

    def id(self):
        """Return this object's stored metatype ID."""
        return self._id

    @staticmethod
    def type(typeName):
        """Return the ID for a built-in type name, or UnknownType."""
        if isinstance(typeName, bytes):
            typeName = typeName.decode("ascii", errors="replace")
        name = re.sub(r"\s*([*,<>])\s*", r"\1", str(typeName).strip())
        return _Type(_IDS.get(name, 0))


    def name(self):
        """Return the identifier's registered name as a byte array."""
        name = QMetaType.typeName(self) if self._id != self.User else "PyQt_PyObject"
        return QByteArray(name.encode() if name else b"")

    def flags(self):
        """Return storage and reflection flags for this identifier."""
        return self.typeFlags(self._id)

    @classmethod
    def typeFlags(cls, type):
        """Return flags describing the supplied identifier's representation."""
        type = int(type)
        if type == cls.QObjectStar:
            return cls.PointerToQObject | cls.MovableType
        if type == cls.User:
            return cls.NeedsConstruction | cls.NeedsDestruction | cls.WasDeclaredAsMetaType
        if type not in _NAMES or type == cls.Void:
            return cls.TypeFlags(0)
        if type in _NUMERIC or type in (cls.VoidStar, cls.Nullptr):
            return cls.MovableType
        flags = cls.NeedsConstruction | cls.NeedsDestruction | cls.MovableType
        return flags | cls.IsGadget if type == cls.QFont else flags

    @classmethod
    def metaObjectForType(cls, type):
        """Return metadata for built-in types with a reflection object."""
        from .object import QObject

        if type == cls.QObjectStar:
            return QObject.staticMetaObject
        if type == cls.QFont:
            from kestrelui.gui.font import QFont
            from .metaobject import _meta_for_class

            return _meta_for_class(QFont)
        return None

    def typeName(self):
        """Return the registered name for an ID, or None."""
        return _NAMES.get(self._id if isinstance(self, QMetaType) else self)

    def isRegistered(self):
        """Return whether the identifier represents a known built-in."""
        return QMetaType.typeName(self) is not None

    def isValid(self):
        """Return whether this object describes a known type."""
        return self.isRegistered()

    def sizeOf(self):
        """Return the nominal Qt value size in bytes, or zero for unknown types."""
        id_ = self._id if isinstance(self, QMetaType) else self
        return _SIZES.get(id_, _PTR if id_ in _NAMES else 0)


_T = _Type
_PYTHON = {bool: _T.Bool, int: _T.Int, str: _T.QString, float: _T.Double,
           bytes: _T.QByteArray, bytearray: _T.QByteArray, list: _T.QVariantList,
           tuple: _T.QVariantList, dict: _T.QVariantMap, date: _T.QDate,
           time: _T.QTime, datetime: _T.QDateTime}
_INT_BITS = {_T.Int: (32, True), _T.UInt: (32, False), _T.LongLong: (64, True),
             _T.ULongLong: (64, False), _T.Long: (_LONG * 8, True), _T.ULong: (_LONG * 8, False),
             _T.Short: (16, True), _T.UShort: (16, False), _T.Char: (8, True),
             _T.SChar: (8, True), _T.UChar: (8, False)}
_NUMERIC = {*_INT_BITS, _T.Bool, _T.Double, _T.Float}
_TEXT = {_T.QString, _T.QByteArray}
_DATES = {_T.QDate: QDate, _T.QTime: QTime, _T.QDateTime: QDateTime}


def _target(type_):
    if isinstance(type_, QMetaType):
        return type_.id()
    if isinstance(type_, type):
        return _PYTHON.get(type_, QMetaType.type(type_.__name__))
    if isinstance(type_, (str, bytes)):
        return QMetaType.type(type_)
    return int(type_)


def _convertible(src, dst):
    if src == dst:
        return src != _T.UnknownType
    if src in _NUMERIC | _TEXT and dst in _NUMERIC | _TEXT:
        return True
    if src in _DATES:
        return dst == _T.QString or (src, dst) in {
            (_T.QDateTime, _T.QDate), (_T.QDateTime, _T.QTime), (_T.QDate, _T.QDateTime)}
    if src in {_T.QVariantList, _T.QStringList}:
        return dst in {_T.QVariantList, _T.QStringList} or src == _T.QStringList and dst == _T.QString
    if src in {_T.QVariantMap, _T.QVariantHash}:
        return dst in {_T.QVariantMap, _T.QVariantHash}
    if src in {_T.QColor, _T.QUrl}:
        return dst == _T.QString
    return src == _T.QString and dst in {*_DATES, _T.QColor, _T.QUrl, _T.QStringList}


def _text(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value).removesuffix(".0")
    if isinstance(value, (bytes, bytearray, QByteArray)):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, (QDate, QTime, QDateTime)):
        return value.toString(Qt.ISODate)
    if isinstance(value, QUrl):
        return value.toString()
    if type(value).__name__ == "QColor":
        return value.name()
    if isinstance(value, list):
        return value[0] if len(value) == 1 else ""
    return str(value)


def _convert(value, dst):
    if dst == _T.QString:
        return _text(value)
    if dst == _T.QByteArray:
        return QByteArray(_text(value).encode("utf-8"))
    if dst == _T.Bool:
        if isinstance(value, (str, bytes, bytearray, QByteArray)):
            return _text(value).casefold() not in ("", "0", "false")
        return bool(value)
    if isinstance(value, (bytes, bytearray, QByteArray)):
        value = _text(value)
    if dst in _INT_BITS:
        if isinstance(value, str) and not re.fullmatch(r"[+-]?[0-9]+", value.strip()):
            raise ValueError("expected decimal integer")
        if isinstance(value, float):
            value = math.floor(value + .5) if value >= 0 else math.ceil(value - .5)
        number = int(value)
        bits, signed = _INT_BITS[dst]
        if not -(2**(bits - 1)) * signed <= number < 2**(bits - signed):
            raise OverflowError("value does not fit the target integer type")
        return number
    if dst in (_T.Double, _T.Float):
        number = float(value)
        return ctypes.c_float(number).value if dst == _T.Float else number
    if dst in _DATES:
        if isinstance(value, str):
            result = _DATES[dst].fromString(value, Qt.ISODate)
            if not result.isValid():
                raise ValueError("invalid ISO date or time")
            return result
        if isinstance(value, QDateTime):
            return value.date() if dst == _T.QDate else value.time()
        return QDateTime(value, QTime(0, 0), Qt.LocalTime)
    if dst == _T.QColor:
        from kestrelui.gui.color import QColor

        result = QColor(value)
        if not result.isValid():
            raise ValueError("invalid color")
        return result
    if dst == _T.QUrl:
        return QUrl(value)
    if dst == _T.QStringList:
        return [value] if isinstance(value, str) else [QVariant(item).toString() for item in value]
    return value


class QVariant:
    """Explicit, optionally null Qt-style wrapper for a Python value."""

    Type = _VariantType
    locals().update(Type.__members__)

    def __init__(self, value=None):
        self.setValue(value)

    def setValue(self, value):
        """Store a value and infer its metatype."""
        if isinstance(value, QVariant):
            self._id, self._value = value._id, value._value
            return
        id_ = _T.UnknownType if value is None else _PYTHON.get(type(value))
        if id_ == _T.Int:
            if not -(2**31) <= value < 2**31:
                id_ = _T.LongLong if -(2**63) <= value < 2**63 else _T.ULongLong
                if not -(2**63) <= value < 2**64:
                    id_ = _T.User
        if id_ is None:
            id_ = QMetaType.type(type(value).__name__) or _T.User
        if type(value) is date:
            value = QDate(value.year, value.month, value.day)
        elif type(value) is time:
            value = QTime(value.hour, value.minute, value.second, value.microsecond // 1000)
        elif type(value) is datetime:
            value = QDateTime(value)
        elif isinstance(value, (bytes, bytearray)):
            value = QByteArray(value)
        elif isinstance(value, (tuple, list, dict)):
            value = _unwrap_variant(value)
            if isinstance(value, tuple):
                value = list(value)
        if isinstance(value, (_Type, _VariantType)):
            id_, value = _T(value), None
        self._id, self._value = id_, value

    def value(self):
        """Return the wrapped Python or KestrelUI value."""
        if self._value is not None or not self.isValid():
            return self._value
        make_default = _DEFAULTS.get(self._id)
        return make_default() if make_default is not None else None

    @classmethod
    def fromValue(cls, value):
        """Construct a variant from a native or KestrelUI value."""
        return cls(value)

    def isValid(self):
        """Return whether the variant has a metatype."""
        return self._id != _T.UnknownType

    def isNull(self):
        """Return whether the variant has no value or contains a null Qt value."""
        if self._value is None:
            return True
        is_null = getattr(self._value, "isNull", None)
        return bool(is_null and is_null())

    def type(self):
        """Return the enum identifying the stored type."""
        return self.Type(self._id)

    def userType(self):
        """Return the numeric ID identifying the stored type."""
        return int(self._id)

    def typeName(self):
        """Return the registered type name."""
        return QMetaType.typeName(self._id) if self._id != _T.User else "PyQt_PyObject"


    @staticmethod
    def nameToType(name):
        """Resolve a registered type name to a QVariant type."""
        return QVariant.Type(QMetaType.type(name))

    @staticmethod
    def typeToName(type):
        """Return the legacy name for a QVariant type."""
        return "PyQt_PyObject" if type == QMetaType.User else QMetaType.typeName(type)

    def save(self, stream):
        """Write this variant with the stream's configured Qt format."""
        stream.writeQVariant(self)

    def load(self, stream):
        """Replace this variant with a value read from the stream."""
        result = QVariant(stream.readQVariant())
        self._id, self._value = result._id, result._value

    def clear(self):
        """Restore an invalid, null variant."""
        self._id, self._value = _T.UnknownType, None

    def swap(self, other):
        """Exchange the two wrapped values."""
        self._id, other._id = other._id, self._id
        self._value, other._value = other._value, self._value

    def canConvert(self, type):
        """Return whether the stored type can in principle convert to the target."""
        return _convertible(self._id, _target(type))

    def _as(self, dst, default):
        if self._value is None or not _convertible(self._id, dst):
            return default(), False
        try:
            return (self._value if self._id == dst else _convert(self._value, dst)), True
        except (TypeError, ValueError, OverflowError):
            return default(), False

    def convert(self, type):
        """Convert in place and leave a null target on conversion failure."""
        dst = _target(type)
        if dst not in _NAMES and dst != _T.User:
            self.clear()
            return False
        value, ok = self._as(dst, lambda: None)
        self._id, self._value = _T(dst), value
        return ok

    def toPyObject(self):
        """Return the wrapped value through the legacy accessor."""
        return self.value()

    def __eq__(self, other):
        if not isinstance(other, QVariant):
            return NotImplemented
        return self._id == other._id and self._value == other._value


def _accessor(type_, constructor, with_status=False):
    def get(self):
        value, ok = self._as(type_, constructor)
        return (value, ok) if with_status else value

    get.__doc__ = f"Convert to {QMetaType.typeName(type_)}" + (
        " and return the value with a success flag." if with_status else ".")
    return get


def _new_color():
    from kestrelui.gui.color import QColor

    return QColor()


_DEFAULTS = {}
for _name, _type, _constructor, *_status in (
    ("Int", _T.Int, int, True), ("UInt", _T.UInt, int, True),
    ("LongLong", _T.LongLong, int, True), ("ULongLong", _T.ULongLong, int, True),
    ("Double", _T.Double, float, True), ("Float", _T.Float, float, True),
    ("Bool", _T.Bool, bool), ("String", _T.QString, str), ("ByteArray", _T.QByteArray, QByteArray),
    ("List", _T.QVariantList, list), ("StringList", _T.QStringList, list),
    ("Map", _T.QVariantMap, dict), ("Hash", _T.QVariantHash, dict),
    ("Date", _T.QDate, QDate), ("Time", _T.QTime, QTime),
    ("DateTime", _T.QDateTime, QDateTime), ("Url", _T.QUrl, QUrl),
    ("BitArray", _T.QBitArray, QBitArray), ("Color", _T.QColor, _new_color),
    ("Rect", _T.QRect, QRect), ("RectF", _T.QRectF, QRectF), ("Size", _T.QSize, QSize),
    ("SizeF", _T.QSizeF, QSizeF), ("Line", _T.QLine, QLine), ("LineF", _T.QLineF, QLineF),
    ("Point", _T.QPoint, QPoint), ("PointF", _T.QPointF, QPointF),
):
    _DEFAULTS[_type] = _constructor
    _method = _accessor(_type, _constructor, bool(_status))
    _method.__name__ = _method.__qualname__ = "to" + _name
    setattr(QVariant, _method.__name__, _method)


def _unwrap_variant(value, memo=None):
    """Unwrap explicit variants at native Python API boundaries."""
    if value is None or type(value) is str:
        return value
    if isinstance(value, QVariant):
        return _unwrap_variant(value.value(), memo)
    if not isinstance(value, (list, dict, tuple)):
        return value
    if memo is None:
        memo = {}
    if id(value) in memo:
        return memo[id(value)]
    if isinstance(value, dict):
        result = memo[id(value)] = {}
        result.update((key, _unwrap_variant(item, memo)) for key, item in value.items())
    elif isinstance(value, list):
        result = memo[id(value)] = []
        result.extend(_unwrap_variant(item, memo) for item in value)
    else:
        items = tuple(_unwrap_variant(item, memo) for item in value)
        result = memo.setdefault(id(value), items)
    return result
