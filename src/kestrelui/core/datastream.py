"""Binary streams for the supported Qt 5 wire types."""

import math
import struct
from datetime import date, datetime, time
from enum import IntEnum

from .variant import QVariant
from .bitarray import QBitArray
from .buffer import QBuffer
from .bytearray import QByteArray
from .datetime import QDate, QDateTime, QTime, QTimeZone
from .geometry import QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .iodevice import QIODevice
from .qt import Qt
from .url import QUrl

_NULL = 0xFFFFFFFF
_GEOMETRY = {
    "QPoint": (QPoint, "ii", ("x", "y")),
    "QPointF": (QPointF, "dd", ("x", "y")),
    "QSize": (QSize, "ii", ("width", "height")),
    "QSizeF": (QSizeF, "dd", ("width", "height")),
    "QRect": (QRect, "iiii", ("left", "top", "right", "bottom")),
    "QRectF": (QRectF, "dddd", ("x", "y", "width", "height")),
}


class QDataStream:
    """Read and write typed binary values over a byte array or QIODevice."""

    class Version(IntEnum):
        """Qt 5 binary format version markers and their aliases."""

        Qt_5_0 = 13
        Qt_5_1 = 14
        Qt_5_2 = Qt_5_3 = 15
        Qt_5_4 = Qt_5_5 = 16
        Qt_5_6 = Qt_5_7 = Qt_5_8 = Qt_5_9 = Qt_5_10 = Qt_5_11 = 17
        Qt_5_12 = 18
        Qt_5_13 = Qt_5_14 = Qt_5_15 = 19
        Qt_1_0 = 1
        Qt_2_0 = 2
        Qt_2_1 = 3
        Qt_3_0 = 4
        Qt_3_1 = 5
        Qt_3_3 = 6
        Qt_4_0 = 7
        Qt_4_1 = 7
        Qt_4_2 = 8
        Qt_4_3 = 9
        Qt_4_4 = 10
        Qt_4_5 = 11
        Qt_4_6 = 12
        Qt_4_7 = 12
        Qt_4_8 = 12
        Qt_4_9 = 12

    class ByteOrder(IntEnum):
        """Byte order for multibyte values."""

        BigEndian = 0
        LittleEndian = 1

    class Status(IntEnum):
        """The first stream error since construction or reset."""

        Ok = 0
        ReadPastEnd = 1
        ReadCorruptData = 2
        WriteFailed = 3

    class FloatingPointPrecision(IntEnum):
        """Width used for both float and double stream operations."""

        SinglePrecision = 0
        DoublePrecision = 1

    locals().update(Version.__members__)
    BigEndian, LittleEndian = ByteOrder
    Ok, ReadPastEnd, ReadCorruptData, WriteFailed = Status
    SinglePrecision, DoublePrecision = FloatingPointPrecision

    def __init__(self, device=None, mode=None):
        self._version = self.Qt_5_15
        self._order = self.BigEndian
        self._precision = self.DoublePrecision
        self._status = self.Ok
        if device is not None and not isinstance(device, QIODevice):
            device = QBuffer(device)
            device.open(QIODevice.ReadOnly if mode is None else mode)
        self._device = device
        self._variant_depth = 0

    def version(self):
        """Return the selected stream format version."""
        return self._version

    def setVersion(self, version):
        """Select a supported Qt 5 stream format version."""
        self._version = self.Version(version)

    def byteOrder(self):
        """Return the byte order used on the wire."""
        return self._order

    def setByteOrder(self, order):
        """Change the byte order used on subsequent operations."""
        self._order = self.ByteOrder(order)

    def floatingPointPrecision(self):
        """Return the configured floating-point width."""
        return self._precision

    def setFloatingPointPrecision(self, precision):
        """Select the wire width of floating-point values."""
        self._precision = self.FloatingPointPrecision(precision)

    def status(self):
        """Return the sticky stream status."""
        return self._status

    def setStatus(self, status):
        """Record a status if no previous operation recorded an error."""
        if self._status == self.Ok:
            self._status = self.Status(status)

    def resetStatus(self):
        """Clear the sticky status."""
        self._status = self.Ok

    def atEnd(self):
        """Return whether the device has no further bytes."""
        return self._device is None or self._device.atEnd()

    def device(self):
        """Return the current input or output device."""
        return self._device

    def setDevice(self, device):
        """Set the device without changing the stream configuration."""
        self._device = device

    def writeRawData(self, data):
        """Write bytes without a length prefix and return the count."""
        if self._status != self.Ok:
            return -1
        data = bytes(data)
        count = -1 if self._device is None else self._device.write(data)
        if count != len(data):
            self.setStatus(self.WriteFailed)
        return count

    def readRawData(self, length):
        """Return up to the requested number of bytes without length decoding."""
        if length < 0:
            raise ValueError("negative read length")
        if self._status != self.Ok:
            return b""
        parts = []
        if self._device is not None:
            while length:
                size = min(length, 65536)
                chunk = bytes(self._device.read(size))
                parts.append(chunk)
                length -= len(chunk)
                if not chunk:
                    break
        if length:
            self.setStatus(self.ReadPastEnd)
        return b"".join(parts)

    def _format(self, fields):
        order = "<" if self._order == self.LittleEndian else ">"
        width = "f" if self._precision == self.SinglePrecision else "d"
        return order + fields.replace("d", width)

    def _write(self, fields, *values):
        self.writeRawData(struct.pack(self._format(fields), *values))

    def _read(self, fields):
        pattern = self._format(fields)
        size = struct.calcsize(pattern)
        data = self.readRawData(size)
        return struct.unpack(pattern, data if len(data) == size else bytes(size))

    def writeInt8(self, value):
        """Write a signed eight-bit integer."""
        self._write("b", value)

    def readInt8(self):
        """Read a signed eight-bit integer."""
        return self._read("b")[0]

    def writeUInt8(self, value):
        """Write an unsigned eight-bit integer."""
        self._write("B", value)

    def readUInt8(self):
        """Read an unsigned eight-bit integer."""
        return self._read("B")[0]

    def writeInt16(self, value):
        """Write a signed sixteen-bit integer."""
        self._write("h", value)

    def readInt16(self):
        """Read a signed sixteen-bit integer."""
        return self._read("h")[0]

    def writeUInt16(self, value):
        """Write an unsigned sixteen-bit integer."""
        self._write("H", value)

    def readUInt16(self):
        """Read an unsigned sixteen-bit integer."""
        return self._read("H")[0]

    def writeInt32(self, value):
        """Write a signed thirty-two-bit integer."""
        self._write("i", value)

    def readInt32(self):
        """Read a signed thirty-two-bit integer."""
        return self._read("i")[0]

    writeInt = writeInt32
    readInt = readInt32

    def writeUInt32(self, value):
        """Write an unsigned thirty-two-bit integer."""
        self._write("I", value)

    def readUInt32(self):
        """Read an unsigned thirty-two-bit integer."""
        return self._read("I")[0]

    def writeInt64(self, value):
        """Write a signed sixty-four-bit integer."""
        self._write("q", value)

    def readInt64(self):
        """Read a signed sixty-four-bit integer."""
        return self._read("q")[0]

    def writeUInt64(self, value):
        """Write an unsigned sixty-four-bit integer."""
        self._write("Q", value)

    def readUInt64(self):
        """Read an unsigned sixty-four-bit integer."""
        return self._read("Q")[0]

    def writeBool(self, value):
        """Write a one-byte boolean."""
        self.writeUInt8(bool(value))

    def readBool(self):
        """Read a one-byte boolean."""
        return bool(self.readUInt8())

    def writeDouble(self, value):
        """Write a floating-point number with the configured precision."""
        self._write("d", value)

    def readDouble(self):
        """Read a floating-point number with the configured precision."""
        return self._read("d")[0]

    @staticmethod
    def _as_float(value):
        try:
            return struct.unpack("=f", struct.pack("=f", value))[0]
        except OverflowError:
            return math.copysign(math.inf, value)

    def writeFloat(self, value):
        """Round to single precision, then write using the configured width."""
        self.writeDouble(self._as_float(value))

    def readFloat(self):
        """Read from the configured width and round to single precision."""
        return self._as_float(self.readDouble())

    def _write_bytes(self, data):
        self.writeUInt32(_NULL if data is None else len(data))
        if data:
            self.writeRawData(data)

    def _read_bytes(self, alignment=1):
        size = self.readUInt32()
        if size == _NULL or self._status != self.Ok:
            return None
        if size % alignment:
            self.setStatus(self.ReadCorruptData)
            return None
        data = self.readRawData(size)
        return data if self._status == self.Ok else None

    def writeBytes(self, data):
        """Write a byte buffer with its unsigned 32-bit length prefix."""
        self._write_bytes(bytes(data))

    def readBytes(self):
        """Read a length-prefixed byte buffer."""
        return self._read_bytes() or b""

    def writeQByteArray(self, data):
        """Write a length-prefixed byte array, preserving its null state."""
        self._write_bytes(None if data is None or isinstance(data, QByteArray) and data.isNull()
                          else bytes(data))

    def readQByteArray(self):
        """Read a byte array, including an optional null marker."""
        return QByteArray(self._read_bytes())

    def _string_codec(self):
        return "utf-16-le" if self._order == self.LittleEndian else "utf-16-be"

    def writeQString(self, text):
        """Write UTF-16 with a byte count, accepting None for a null string."""
        self._write_bytes(None if text is None else text.encode(self._string_codec(), "surrogatepass"))

    def readQString(self):
        """Read a UTF-16 string, returning None for a null value."""
        data = self._read_bytes(2)
        return None if data is None else data.decode(self._string_codec(), "surrogatepass")

    def writeQStringList(self, values):
        """Write a sequence of strings preceded by its element count."""
        items = tuple(values)
        if any(value is not None and not isinstance(value, str) for value in items):
            raise TypeError("QStringList elements must be strings or None")
        self.writeUInt32(len(items))
        for value in items:
            if self._status != self.Ok:
                break
            self.writeQString(value)

    def readQStringList(self):
        """Read a length-prefixed sequence of strings."""
        return self._read_list(self.readQString)

    def _read_list(self, read_item):
        length = self.readUInt32()
        result = []
        for _ in range(length):
            if self._status != self.Ok:
                break
            result.append(read_item())
        return result if self._status == self.Ok else []

    def writeQDate(self, value):
        """Write the Gregorian date's Julian day number as a signed 64-bit integer."""
        self.writeInt64(QDate(value).toJulianDay())

    def readQDate(self):
        """Read a signed 64-bit Julian day as a date."""
        number = self.readInt64()
        return QDate.fromJulianDay(number) if self._status == self.Ok else QDate()

    def writeQTime(self, value):
        """Write the unsigned millisecond count or the null time marker."""
        value = QTime(value)
        self.writeUInt32(value.msecsSinceStartOfDay() if value.isValid() else _NULL)

    def readQTime(self):
        """Read the millisecond count as a time of day."""
        number = self.readUInt32()
        return QTime.fromMSecsSinceStartOfDay(number) if self._status == self.Ok else QTime()

    def writeQDateTime(self, value):
        """Write a date, time, and version-appropriate time specification."""
        value = QDateTime(value)
        spec = value.timeSpec()
        wall_time = value.toUTC() if self._version == self.Qt_5_0 and value.isValid() else value
        self.writeQDate(wall_time.date())
        self.writeQTime(wall_time.time())
        if self._version == self.Qt_5_1:
            self.writeInt8(2 if spec in (Qt.UTC, Qt.TimeZone, Qt.OffsetFromUTC) else -1)
        else:
            self.writeInt8(spec)
        if self._version >= self.Qt_5_2:
            if spec == Qt.OffsetFromUTC:
                self.writeInt32(value.offsetFromUtc())
            elif spec == Qt.TimeZone:
                self.writeQString(bytes(value.timeZone().id()).decode("utf-8"))

    def readQDateTime(self):
        """Read a date and time with the selected version's time-zone rules."""
        day, clock, spec = self.readQDate(), self.readQTime(), self.readInt8()
        if self._status != self.Ok:
            return QDateTime()
        if self._version == self.Qt_5_0:
            result = QDateTime(day, clock, Qt.UTC)
            return result.toLocalTime() if spec == Qt.LocalTime and result.isValid() else result
        if self._version == self.Qt_5_1:
            return QDateTime(day, clock, Qt.UTC if spec >= 2 else Qt.LocalTime)
        if spec == Qt.OffsetFromUTC:
            offset = self.readInt32()
            result = QDateTime(day, clock, spec, offset)
        elif spec == Qt.TimeZone:
            zone = self.readQString()
            result = QDateTime(day, clock, QTimeZone(zone))
        elif spec in (Qt.LocalTime, Qt.UTC):
            result = QDateTime(day, clock, spec)
        else:
            self.setStatus(self.ReadCorruptData)
            result = QDateTime()
        return result if self._status == self.Ok else QDateTime()

    def writeQColor(self, value):
        """Write a QColor spec byte and five unsigned 16-bit component fields."""
        from kestrelui.gui.color import QColor

        color = QColor(value)
        spec = color.spec()
        if spec == QColor.ExtendedRgb:
            r, g, b, a = color.getRgbF()
            self._write("beeeee", spec, a, r, g, b, 0)
            return
        if spec in (QColor.Hsv, QColor.Hsl):
            h, s, v, a = color.getHsvF() if spec == QColor.Hsv else color.getHslF()
            channels = (65535 if h < 0 else int(h * 36000 + 0.5),
                        int(s * 65535 + 0.5), int(v * 65535 + 0.5))
        else:
            r, g, b, a = color.getRgbF()
            channels = tuple(int(channel * 65535 + 0.5) for channel in (r, g, b))
        self._write("bHHHHH", spec, int(a * 65535 + 0.5), *channels, 0)

    def readQColor(self):
        """Read a serialized QColor, including RGB, HSV, HSL, and extended RGB."""
        from kestrelui.gui.color import QColor

        spec = self.readInt8()
        if spec == QColor.ExtendedRgb:
            a, r, g, b, _ = self._read("eeeee")
            return QColor.fromRgbF(r, g, b, a) if self._status == self.Ok else QColor()
        alpha, one, two, three, four = self._read("HHHHH")
        if self._status != self.Ok or spec == QColor.Invalid:
            return QColor()
        a = alpha / 65535
        if spec == QColor.Rgb:
            return QColor.fromRgbF(one / 65535, two / 65535, three / 65535, a)
        if spec in (QColor.Hsv, QColor.Hsl):
            ctor = QColor.fromHsvF if spec == QColor.Hsv else QColor.fromHslF
            return ctor(-1 if one == 65535 else one / 36000, two / 65535, three / 65535, a)
        if spec == QColor.Cmyk:
            k = four / 65535
            return QColor.fromRgbF(*((1 - component / 65535) * (1 - k)
                                     for component in (one, two, three)), a)
        self.setStatus(self.ReadCorruptData)
        return QColor()

    def writeQUrl(self, value):
        """Write the URL as a length-prefixed encoded byte array."""
        value = QUrl(value)
        self.writeQByteArray(None if value.isEmpty() else value.toEncoded())

    def readQUrl(self):
        """Read a URL from a length-prefixed encoded byte array."""
        return QUrl.fromEncoded(self.readQByteArray())

    def writeQBitArray(self, value):
        """Write the bit count followed by packed, least-significant-first bytes."""
        self.writeUInt32(value.size())
        self.writeRawData(value._bits.to_bytes((value.size() + 7) // 8, "little"))

    def readQBitArray(self):
        """Read a bit count followed by its packed bytes."""
        size = self.readUInt32()
        bits = int.from_bytes(self.readRawData((size + 7) // 8), "little")
        if bits.bit_length() > size:
            self.setStatus(self.ReadCorruptData)
        if self._status != self.Ok:
            return QBitArray()
        result = QBitArray(size)
        result._bits = bits
        return result

    def writeQVariant(self, value):
        """Write values from the supported built-in Qt variant type subset."""
        from kestrelui.gui.color import QColor

        if self._variant_depth >= 64:
            raise ValueError("variant lists are nested too deeply")
        value = value.value() if isinstance(value, QVariant) else value
        type_id, suffix = _variant_writer(value, QColor)
        self.writeUInt32(type_id)
        self.writeBool(value is None)
        if suffix in ("QVariantList", "QVariantMap"):
            self._variant_depth += 1
            try:
                self.writeUInt32(len(value))
                if suffix == "QVariantMap":
                    for key, item in sorted(value.items(), key=lambda pair: pair[0].encode("utf-16-be", "surrogatepass"),
                                            reverse=True):
                        self.writeQString(key)
                        self.writeQVariant(item)
                else:
                    for item in value:
                        self.writeQVariant(item)
            finally:
                self._variant_depth -= 1
        elif suffix:
            getattr(self, "write" + suffix)(value)

    def readQVariant(self):
        """Read a supported Qt variant as a Python or KestrelUI value."""
        type_id = self.readUInt32()
        self.readBool()
        if type_id == 0 or self._status != self.Ok:
            return None
        if type_id in (8, 9):
            if self._variant_depth >= 64:
                self.setStatus(self.ReadCorruptData)
                return None
            self._variant_depth += 1
            try:
                if type_id == 8:
                    item = dict(self._read_list(lambda: (self.readQString(), self.readQVariant())))
                else:
                    item = self._read_list(self.readQVariant)
            finally:
                self._variant_depth -= 1
        elif type_id in _VARIANT_SUFFIX:
            item = getattr(self, "read" + _VARIANT_SUFFIX[type_id])()
        else:
            self.setStatus(self.ReadCorruptData)
            return None
        return item if self._status == self.Ok else None


def _geometry_methods(type_name):
    cls, fields, accessors = _GEOMETRY[type_name]

    def write(self, value):
        self._write(fields, *(getattr(value, accessor)() for accessor in accessors))

    def read(self):
        values = self._read(fields)
        if self._status != self.Ok:
            return cls()
        if cls is QRect:
            value = QRect()
            value.setCoords(*values)
            return value
        return cls(*values)

    write.__name__ = "write" + type_name
    read.__name__ = "read" + type_name
    write.__doc__ = f"Write a {type_name} using the stream's byte order and precision."
    read.__doc__ = f"Read a {type_name} using the stream's byte order and precision."
    return write, read


for _type_name in _GEOMETRY:
    for _method in _geometry_methods(_type_name):
        setattr(QDataStream, _method.__name__, _method)


_VARIANT_SUFFIX = {
    1: "Bool", 2: "Int32", 3: "UInt32", 4: "Int64", 5: "UInt64", 6: "Double",
    10: "QString", 11: "QStringList", 12: "QByteArray", 13: "QBitArray", 14: "QDate",
    15: "QTime", 16: "QDateTime", 17: "QUrl", 19: "QRect", 20: "QRectF",
    21: "QSize", 22: "QSizeF", 25: "QPoint", 26: "QPointF", 67: "QColor",
}
_VARIANT_TYPES = {
    bool: 1, float: 6, str: 10, bytes: 12, bytearray: 12, QByteArray: 12, QBitArray: 13,
    date: 14, QDate: 14, time: 15, QTime: 15, datetime: 16, QDateTime: 16, QUrl: 17,
    QRect: 19, QRectF: 20, QSize: 21, QSizeF: 22, QPoint: 25, QPointF: 26,
}


def _variant_writer(value, color_type):
    if value is None:
        return 0, ""
    if isinstance(value, int) and not isinstance(value, bool):
        for low, high, kind in ((-2**31, 2**31, 2), (0, 2**32, 3),
                                (-2**63, 2**63, 4), (0, 2**64, 5)):
            if low <= value < high:
                return kind, _VARIANT_SUFFIX[kind]
        raise OverflowError("integer does not fit in a Qt variant")
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return 8, "QVariantMap"
    if isinstance(value, (list, tuple)):
        return (11, "QStringList") if all(isinstance(item, str) for item in value) else (9, "QVariantList")
    type_id = 67 if isinstance(value, color_type) else _VARIANT_TYPES.get(type(value))
    if type_id is None:
        raise TypeError(f"unsupported QVariant payload: {type(value).__name__}")
    return type_id, _VARIANT_SUFFIX[type_id]
