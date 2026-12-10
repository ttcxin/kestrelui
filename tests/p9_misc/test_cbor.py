"""RFC 8949 wire fixtures and value/stream regression coverage."""

import io
import math

import pytest

from kestrelui.QtCore import (
    QBuffer, QByteArray, QCborArray, QCborError, QCborKnownTags, QCborMap, QCborNegativeInteger,
    QCborParserError, QCborSimpleType, QCborStreamReader, QCborStreamWriter, QCborTag,
    QCborValue, QIODevice, QJsonValue, QUrl,
)


# The encoded data items in RFC 8949 Appendix A, in table order.
_RFC_WIRE = """
00 01 0a 17 1818 1819 1864 1903e8 1a000f4240 1b000000e8d4a51000
1bffffffffffffffff c249010000000000000000 3bffffffffffffffff c349010000000000000000
20 29 3863 3903e7 f90000 f98000 f93c00 fb3ff199999999999a f93e00 f97bff fa47c35000
fa7f7fffff fb7e37e43c8800759c f90001 f90400 f9c400 fbc010666666666666
f97c00 f97e00 f9fc00 fa7f800000 fa7fc00000 faff800000 fb7ff0000000000000
fb7ff8000000000000 fbfff0000000000000 f4 f5 f6 f7 f0 f8ff
c074323031332d30332d32315432303a30343a30305a c11a514b67b0 c1fb41d452d9ec200000
d74401020304 d818456449455446 d82076687474703a2f2f7777772e6578616d706c652e636f6d
40 4401020304 60 6161 6449455446 62225c 62c3bc 63e6b0b4 64f0908591
80 83010203 8301820203820405
98190102030405060708090a0b0c0d0e0f101112131415161718181819
a0 a201020304 a26161016162820203 826161a161626163
a56161614161626142616361436164614461656145
5f42010243030405ff 7f657374726561646d696e67ff 9fff
9f018202039f0405ffff 9f01820203820405ff 83018202039f0405ff 83019f0203ff820405
9f0102030405060708090a0b0c0d0e0f101112131415161718181819ff
bf61610161629f0203ffff 826161bf61626163ff bf6346756ef563416d7421ff
""".split()


@pytest.mark.parametrize("wire", _RFC_WIRE)
def test_appendix_a_reproduces_each_wire_form(wire):
    encoded = bytes.fromhex(wire)
    error = QCborParserError()
    value = QCborValue.fromCbor(encoded, error)
    assert value.isValid()
    assert error.error == QCborError.NoError and error.offset == len(encoded)
    assert bytes(value.toCbor()) == encoded
    canonical = value.toCbor(canonical=True)
    assert value == QCborValue.fromCbor(canonical)


@pytest.mark.parametrize("wire", _RFC_WIRE)
def test_appendix_a_fragmented_stream_and_writer(wire):
    encoded = bytes.fromhex(wire)
    split = len(encoded) // 2
    reader = QCborStreamReader(encoded[:split])
    error = QCborParserError()
    assert QCborValue.fromCbor(reader, error).isInvalid()
    assert error.error == QCborError.EndOfFile
    reader.addData(encoded[split:])
    item = QCborValue.fromCbor(reader, error)
    assert reader.currentOffset() == len(encoded)
    assert not reader.hasNext() and error.error == QCborError.NoError
    out = QByteArray()
    writer = QCborStreamWriter(out)
    item.toCbor(writer)
    assert bytes(out) == encoded


@pytest.mark.parametrize("wire", _RFC_WIRE)
def test_appendix_a_independent_items_can_be_nested(wire):
    data = bytes.fromhex(wire)
    reader = QCborStreamReader(b"\x82" + data + b"\x01")
    assert reader.isArray() and reader.length() == 2
    assert reader.enterContainer() and reader.parentContainerType() == reader.Array
    assert reader.currentOffset() == 1
    current = QCborValue.fromCbor(reader)
    assert bytes(current.toCbor()) == data
    assert reader.currentOffset() == len(data) + 1
    assert reader.isInteger() and reader.toUnsignedInteger() == 1
    assert reader.next() and not reader.hasNext()
    assert reader.leaveContainer()
    assert reader.containerDepth() == 0 and reader.lastError() == QCborError.NoError


@pytest.mark.parametrize(("wire", "display"), [
    ("00", str(0)), ("0a", str(10)), ("17", str(23)), ("1818", str(24)),
    ("1bffffffffffffffff", str(2**64 - 1)), ("3bffffffffffffffff", str(-(2**64))),
    ("c249010000000000000000", str(2**64)), ("c349010000000000000000", str(-(2**64) - 1)),
    ("20", str(-1)), ("3863", str(-100)), ("f90000", "0.0"), ("f98000", "-0.0"),
    ("f93e00", "1.5"), ("fa47c35000", "100000.0"), ("fb7e37e43c8800759c", "1.0e+300"),
    ("f90001", "5.960464477539063e-8"), ("f90400", "0.00006103515625"),
    ("f97c00", "Infinity"), ("f9fc00", "-Infinity"), ("f97e00", "NaN"),
    ("f4", "false"), ("f5", "true"), ("f6", "null"), ("f7", "undefined"),
    ("f0", "simple(16)"), ("f8ff", "simple(255)"), ("40", "h''"),
    ("4401020304", "h'01020304'"), ("62225c", r'"\"\\"'), ("83010203", "[1, 2, 3]"),
    ("a201020304", "{1: 2, 3: 4}"), ("5f42010243030405ff", "(_ h'0102', h'030405')"),
    ("7f657374726561646d696e67ff", '(_ "strea", "ming")'),
    ("9fff", "[_ ]"), ("bf61610161629f0203ffff", '{_ "a": 1, "b": [_ 2, 3]}'),
])
def test_diagnostic_notation(wire, display):
    value = QCborValue.fromCbor(bytes.fromhex(wire))
    assert value.toDiagnosticNotation(QCborValue.ExtendedFormat) == display


@pytest.mark.parametrize(("raw", "code", "offset"), [
    ("", QCborError.EndOfFile, 0),
    ("19aa", QCborError.EndOfFile, 2),
    ("ff", QCborError.UnexpectedBreak, 0),
    ("81ff", QCborError.UnexpectedBreak, 1),
    ("bf01ff", QCborError.UnexpectedBreak, 2),
    ("5f6161ff", QCborError.IllegalType, 1),
    ("7f7fffff", QCborError.IllegalType, 1),
    ("62c000", QCborError.InvalidUtf8String, 1),
    ("7f61c361a4ff", QCborError.InvalidUtf8String, 2),
    ("1f", QCborError.IllegalType, 0),
    ("3f", QCborError.IllegalType, 0),
    ("df", QCborError.IllegalType, 0),
    ("fc", QCborError.UnknownType, 0),
    ("f818", QCborError.IllegalSimpleType, 0),
    ("f800", QCborError.IllegalSimpleType, 0),
    ("81" * 257 + "00", QCborError.NestingTooDeep, 256),
])
def test_malformed_input_reports_offset(raw, code, offset):
    error = QCborParserError()
    assert QCborValue.fromCbor(bytes.fromhex(raw), error).isInvalid()
    assert error.error == code and error.offset == offset
    assert error.errorString()


@pytest.mark.parametrize("value", [
    None, True, False, 0, -1000, 2**63 - 1, 1.125, "日本語", 'quote"slash\\', "",
    [], {}, [1, "go", {"kept": False}], {"x": [True, None], "a": {"y": [1.25]}},
])
def test_json_compatible_values_round_trip(value):
    original = QJsonValue.fromVariant(value)
    cbor = QCborValue.fromJsonValue(original)
    decoded = QCborValue.fromCbor(cbor.toCbor(canonical=True))
    assert decoded.toJsonValue() == original


@pytest.mark.parametrize(("value", "encoded"), [
    (0., "f90000"), (-0., "f98000"), (1.5, "f93e00"), (1.1, "fb3ff199999999999a"),
    (65504., "f97bff"), (100000., "fa47c35000"), (math.inf, "f97c00"),
    (-math.inf, "f9fc00"), (math.nan, "f97e00"), (2**-24, "f90001"),
])
def test_canonical_floats_use_shortest_lossless_encoding(value, encoded):
    assert bytes(QCborValue(value).toCbor(canonical=True)).hex() == encoded


def test_deterministic_key_order_and_duplicate_rejection():
    value = QCborValue(QCborMap([("z", 0), (100, 1), (-1, 2), ("a", 3), (24, 4)]))
    assert bytes(value.toCbor(canonical=True)).hex() == "a51818041864012002616103617a00"
    assert bytes(QCborValue.fromCbor(bytes.fromhex("9f18015f41024103ffff")).toCbor(canonical=True)).hex() == "8201420203"
    duplicate = QCborValue.fromCbor(bytes.fromhex("a20102180103"))
    with pytest.raises(ValueError, match="distinct"):
        duplicate.toCbor(canonical=True)


@pytest.mark.parametrize("source", ["bytearray", "byte-array", "file", "qt-buffer"])
@pytest.mark.parametrize("definite", [False, True])
def test_writer_nested_containers_and_tags(source, definite):
    device = {"bytearray": bytearray, "byte-array": QByteArray, "file": io.BytesIO, "qt-buffer": QBuffer}[source]()
    if source == "qt-buffer":
        assert device.open(QIODevice.ReadWrite)
    writer = QCborStreamWriter(device)
    writer.startArray(4 if definite else None)
    writer.append(QCborNegativeInteger(25))
    writer.startMap(1 if definite else None)
    writer.append("name")
    writer.append(QCborTag(32))
    assert not writer.endMap()
    writer.append("https://example.com")
    assert writer.endMap()
    writer.appendFloat16(1.5)
    writer.appendUndefined()
    assert writer.endArray()
    if source in ("file", "qt-buffer"):
        device.seek(0)
    reader = QCborStreamReader(device)
    assert reader.isLengthKnown() is definite
    assert reader.enterContainer()
    assert reader.toNegativeInteger() == 25 and reader.toInteger() == -25
    assert reader.next() and reader.enterContainer()
    chunk = reader.readString()
    assert chunk.data == "name" and chunk.status == reader.Ok
    assert reader.readString().status == reader.EndOfString
    assert reader.toTag() == QCborKnownTags.Url and reader.next()
    assert reader.readString().data == "https://example.com"
    assert reader.readString().status == reader.EndOfString
    assert reader.leaveContainer() and reader.isFloat16() and reader.toFloat16() == 1.5
    assert reader.next() and reader.isUndefined() and reader.next()
    assert reader.leaveContainer()


@pytest.mark.parametrize(("wire", "is_bytes", "parts"), [
    ("5f42010243030405ff", True, [b"\x01\x02", b"\x03\x04\x05"]),
    ("7f657374726561646d696e67ff", False, ["strea", "ming"]),
    ("5fff", True, []), ("7fff", False, []), ("40", True, [b""]), ("60", False, [""]),
])
def test_stream_string_chunks(wire, is_bytes, parts):
    reader = QCborStreamReader(bytes.fromhex(wire))
    read = reader.readByteArray if is_bytes else reader.readString
    for part in parts:
        assert reader.currentStringChunkSize() == len(part)
        result = read()
        assert result.status == reader.Ok and result.data == part
    assert read().status == reader.EndOfString
    assert not reader.hasNext()


def test_detached_containers_and_recognized_tags():
    key = QCborArray([1, 2])
    table = QCborMap([(key, "value"), ("other", 3)])
    copy = table.toCborValue()
    assert table.take(key).toString() == "value"
    assert not table.contains(key) and copy.toMap().contains(key)
    value = QCborValue(QUrl("https://example.com"))
    assert value.isTag() and value.isUrl()
    assert QCborValue.fromCbor(value.toCbor()).toUrl() == value.toUrl()
    assert QCborValue(QCborSimpleType(19)).isSimpleType(QCborSimpleType(19))
