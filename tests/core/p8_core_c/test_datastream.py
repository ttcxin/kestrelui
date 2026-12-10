"""Byte-level Qt format fixtures and variant/device state coverage."""

from datetime import date, datetime, time, timezone
import struct

import pytest

from kestrelui.QtCore import (
    QBitArray, QBuffer, QByteArray, QDataStream as Stream, QDate, QDateTime,
    QIODevice, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QTime, QTimeZone, Qt, QUrl,
)
from kestrelui.QtGui import QColor


# Field widths and component order from the public "Serializing Qt Data Types"
# format description. Each literal records a complete serialized value.
_WIRE_VALUES = [
    ("Int8", -2, "fe"), ("UInt8", 128, "80"),
    ("Int16", -257, "feff"), ("UInt16", 0xCAFE, "cafe"),
    ("Int32", -65536, "ffff0000"), ("UInt32", 0xFEDCBA98, "fedcba98"),
    ("Int64", -2, "fffffffffffffffe"), ("UInt64", 0xFEDCBA9876543210, "fedcba9876543210"),
    ("Int", -42, "ffffffd6"), ("Bool", True, "01"), ("Bool", False, "00"),
    ("Double", 1.5, "3ff8000000000000"), ("Float", -2.75, "c006000000000000"),
    ("Bytes", b"xy\0", "00000003787900"), ("Bytes", b"", "00000000"),
    ("QByteArray", QByteArray(), "ffffffff"), ("QByteArray", QByteArray(b""), "00000000"),
    ("QByteArray", QByteArray(b"\x80"), "0000000180"),
    ("QString", None, "ffffffff"), ("QString", "", "00000000"),
    ("QString", "A", "000000020041"), ("QString", "🙂", "00000004d83dde42"),
    ("QString", "A\0Ω", "000000060041000003a9"),
    ("QStringList", ["A", "é", ""], "000000030000000200410000000200e900000000"),
    ("QDate", QDate(2024, 1, 1), "0000000000258a97"), ("QDate", QDate(), "8000000000000000"),
    ("QTime", QTime(0, 0, 1, 2), "000003ea"), ("QTime", QTime(), "ffffffff"),
    ("QTime", QTime(23, 59, 59, 999), "05265bff"),
    ("QDateTime", QDateTime(QDate(2024, 1, 1), QTime(0, 0, 1, 2), Qt.UTC), "0000000000258a97000003ea01"),
    ("QPoint", QPoint(2, -3), "00000002fffffffd"),
    ("QPointF", QPointF(0.5, -1), "3fe0000000000000bff0000000000000"),
    ("QSize", QSize(2, 3), "0000000200000003"),
    ("QSizeF", QSizeF(2.5, 3), "40040000000000004008000000000000"),
    ("QRect", QRect(1, 2, 4, 8), "00000001000000020000000400000009"),
    ("QRectF", QRectF(1, 2, 4, 8), "3ff0000000000000400000000000000040100000000000004020000000000000"),
    ("QColor", QColor(1, 2, 3, 4), "0104040101020203030000"),
    ("QUrl", QUrl("file:///a%20b"), "0000000d66696c653a2f2f2f6125323062"),
    ("QBitArray", QBitArray(9, True), "00000009ff01"),
    ("QVariant", None, "0000000001"), ("QVariant", True, "000000010001"),
    ("QVariant", 42, "00000002000000002a"),
    ("QVariant", "A", "0000000a00000000020041"),
    ("QVariant", ["A"], "0000000b0000000001000000020041"),
]


@pytest.mark.parametrize("kind,value,expected", _WIRE_VALUES)
def test_public_wire_values(kind, value, expected):
    wire = QByteArray()
    stream = Stream(wire, QIODevice.WriteOnly)
    getattr(stream, "write" + kind)(value)
    assert bytes(wire).hex() == expected
    assert stream.status() == Stream.Ok
    stream = Stream(bytes.fromhex(expected))
    result = getattr(stream, "read" + kind)()
    assert result == value
    if kind == "QByteArray":
        assert result.isNull() == value.isNull()
    assert stream.status() == Stream.Ok
    assert stream.atEnd()


@pytest.mark.parametrize("kind,value,expected", [
    ("Int16", -257, "fffe"), ("UInt32", 0x12345678, "78563412"),
    ("Int64", -3, "fdffffffffffffff"), ("UInt64", 0x123456789ABCDEF0, "f0debc9a78563412"),
    ("Double", 2.5, "0000000000000440"), ("Float", -1.5, "000000000000f8bf"),
    ("QString", "A🙂", "0600000041003dd842de"),
    ("QDate", QDate(2024, 1, 1), "978a250000000000"),
    ("QPoint", QPoint(3, -1), "03000000ffffffff"),
    ("QColor", QColor(1, 2, 3, 4), "0104040101020203030000"),
    ("QVariant", False, "010000000000"),
])
def test_little_endian(kind, value, expected):
    wire = QByteArray()
    stream = Stream(wire, QIODevice.ReadWrite)
    stream.setByteOrder(Stream.LittleEndian)
    assert stream.byteOrder() == Stream.ByteOrder.LittleEndian
    getattr(stream, "write" + kind)(value)
    assert bytes(wire).hex() == expected
    stream.device().seek(0)
    assert getattr(stream, "read" + kind)() == value


@pytest.mark.parametrize("version,number", [
    (getattr(Stream.Version, f"Qt_5_{minor}"), number)
    for minor, number in enumerate((13, 14, 15, 15, 16, 16, 17, 17, 17, 17, 17, 17, 18, 19, 19, 19))
])
def test_all_qt5_stream_versions(version, number):
    wire = QByteArray()
    stream = Stream(wire, QIODevice.ReadWrite)
    stream.setVersion(version)
    assert stream.version() == number
    stream.writeQString("Wren")
    stream.writeQDate(QDate(2024, 1, 1))
    assert bytes(wire).hex() == "00000008005700720065006e0000000000258a97"
    stream.device().seek(0)
    assert stream.readQString() == "Wren"
    assert stream.readQDate() == QDate(2024, 1, 1)


@pytest.mark.parametrize("order,prefix", [(Stream.BigEndian, ">"), (Stream.LittleEndian, "<")])
@pytest.mark.parametrize("mode,fmt", [(Stream.SinglePrecision, "f"), (Stream.DoublePrecision, "d")])
@pytest.mark.parametrize("method,value", [("Float", 4.5), ("Double", -2.5), ("QPointF", QPointF(1, 2))])
def test_precision_modes(order, prefix, mode, fmt, method, value):
    wire = QByteArray()
    stream = Stream(wire, QIODevice.ReadWrite)
    stream.setByteOrder(order)
    stream.setFloatingPointPrecision(mode)
    assert stream.floatingPointPrecision() == mode
    getattr(stream, "write" + method)(value)
    fields = (value.x(), value.y()) if method == "QPointF" else (value,)
    assert bytes(wire) == struct.pack(prefix + fmt * len(fields), *fields)
    stream.device().seek(0)
    assert getattr(stream, "read" + method)() == value


@pytest.mark.parametrize("value,expected", [
    (-2**31, -2**31), (2**31, 2**31), (2**63 - 1, 2**63 - 1), (2**64 - 1, 2**64 - 1),
    (1.25, 1.25), ("🙂", "🙂"), (b"abc", QByteArray(b"abc")),
    (QByteArray(), QByteArray()), (QPoint(1, 2), QPoint(1, 2)),
    (QPointF(1, 2), QPointF(1, 2)), (QSize(-1, -1), QSize(-1, -1)),
    (QSizeF(1, 2), QSizeF(1, 2)), (QRect(1, 2, -4, 8), QRect(1, 2, -4, 8)),
    (QRectF(1, 2, -4, 8), QRectF(1, 2, -4, 8)), (QColor("red"), QColor("red")),
    (date(2024, 3, 5), QDate(2024, 3, 5)), (time(1, 2, 3), QTime(1, 2, 3)),
    (datetime(2024, 3, 5, tzinfo=timezone.utc), QDateTime(QDate(2024, 3, 5), QTime(0, 0), Qt.UTC)),
    ([None, 2, ["s"], QTime()], [None, 2, ["s"], QTime()]),
    (QUrl("https://example.test/a%20b"), QUrl("https://example.test/a%20b")),
])
def test_variant_round_trip(value, expected):
    buffer = QByteArray()
    Stream(buffer, QIODevice.WriteOnly).writeQVariant(value)
    stream = Stream(buffer)
    assert stream.readQVariant() == expected and stream.atEnd()
    assert stream.status() == Stream.Ok


@pytest.mark.parametrize("zone", [Qt.LocalTime, Qt.UTC, Qt.OffsetFromUTC, QTimeZone(b"Europe/Stockholm")])
def test_date_time_specs(zone):
    value = QDateTime(QDate(2024, 1, 1), QTime(12, 30), zone, 3600)
    buffer = QByteArray()
    Stream(buffer, QIODevice.WriteOnly).writeQDateTime(value)
    reader = Stream(buffer)
    actual = reader.readQDateTime()
    assert actual == value
    assert actual.date() == value.date() and actual.time() == value.time()
    assert actual.timeSpec() == value.timeSpec() and actual.offsetFromUtc() == value.offsetFromUtc()


@pytest.mark.parametrize("kind,data,status", [
    ("Int64", b"x", Stream.ReadPastEnd),
    ("QString", b"\0\0\0\1x", Stream.ReadCorruptData),
    ("QString", b"\0\0\0\x02x", Stream.ReadPastEnd),
    ("QByteArray", b"\xff\xff\xff\xfe", Stream.ReadPastEnd),
    ("QStringList", b"\xff\xff\xff\xff", Stream.ReadPastEnd),
    ("QVariant", b"\0\0\x01\x000", Stream.ReadCorruptData),
    ("QBitArray", b"\0\0\0\x01\x80", Stream.ReadCorruptData),
])
def test_read_failures_are_sticky(kind, data, status):
    stream = Stream(data)
    getattr(stream, "read" + kind)()
    assert stream.status() == status
    stream.setStatus(Stream.WriteFailed)
    assert stream.status() == status
    stream.setDevice(Stream(b"\x05").device())
    assert stream.readUInt8() == 0
    stream.resetStatus()
    assert stream.readUInt8() == 5
    assert stream.status() == Stream.Ok


def test_raw_device_and_write_status():
    stream = Stream()
    assert stream.atEnd() and stream.device() is None
    assert stream.writeRawData(b"abc") == -1
    assert stream.status() == Stream.WriteFailed
    raw = QByteArray()
    device = QBuffer(raw)
    assert device.open(QIODevice.ReadWrite)
    stream.setDevice(device)
    stream.resetStatus()
    assert stream.writeRawData(b"abc") == 3
    assert bytes(raw) == b"abc"
    assert device.seek(0)
    assert stream.readRawData(5) == b"abc"
    assert stream.status() == Stream.ReadPastEnd


def test_float_preserves_single_precision_input_with_double_wire_width():
    wire = QByteArray()
    stream = Stream(wire, QIODevice.ReadWrite)
    stream.writeFloat(0.1)
    stream.writeDouble(0.1)
    assert bytes(wire).hex() == "3fb99999a00000003fb999999999999a"
    assert stream.device().seek(0)
    assert stream.readFloat() == struct.unpack(">f", struct.pack(">f", 0.1))[0]
    assert stream.readDouble() == 0.1
