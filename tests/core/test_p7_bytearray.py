"""Byte array value behavior and byte-encoding conversions."""

import pytest

from kestrelui.QtCore import QByteArray


@pytest.mark.parametrize("source", (
    b"", b"a", b"\x00", b"\xff", b"kit\x00e", b"\xf0\x9f\x90\xa6",
    b"@:/?#", b"\xfb\xff\xef", b"\r\n\t  ", bytes(range(256)),
))
@pytest.mark.parametrize("encoder,decoder", (
    (lambda a: a.toHex(), QByteArray.fromHex),
    (lambda a: a.toHex(b":"), QByteArray.fromHex),
    (lambda a: a.toBase64(), QByteArray.fromBase64),
    (lambda a: a.toBase64(QByteArray.Base64UrlEncoding | QByteArray.OmitTrailingEquals),
     lambda a: QByteArray.fromBase64(a, QByteArray.Base64UrlEncoding)),
    (lambda a: a.toPercentEncoding(), QByteArray.fromPercentEncoding),
    (lambda a: a.toPercentEncoding(percent=b"~", include=b"~"),
     lambda a: QByteArray.fromPercentEncoding(a, b"~")),
))
def test_encoding_round_trip(source, encoder, decoder):
    """Encodings retain every byte, including binary and reserved data."""
    encoded = encoder(QByteArray(source))
    assert isinstance(encoded, QByteArray)
    assert decoder(encoded) == source


@pytest.mark.parametrize("source,sep,split,first,last,replace", (
    (b"", b",", [b""], -1, -1, b""),
    (b"x", b",", [b"x"], -1, -1, b"x"),
    (b",", b",", [b"", b""], 0, 0, b"---"),
    (b",,", b",", [b"", b"", b""], 0, 1, b"------"),
    (b",x", b",", [b"", b"x"], 0, 0, b"---x"),
    (b"x,", b",", [b"x", b""], 1, 1, b"x---"),
    (b"x,y", b",", [b"x", b"y"], 1, 1, b"x---y"),
    (b"x,,y", b",", [b"x", b"", b"y"], 1, 2, b"x------y"),
    (b"x,y,", b",", [b"x", b"y", b""], 1, 3, b"x---y---"),
    (b",x,y", b",", [b"", b"x", b"y"], 0, 2, b"---x---y"),
    (b"ababa", b"a", [b"", b"b", b"b", b""], 0, 4, b"---b---b---"),
    (b"aba", b"b", [b"a", b"a"], 1, 1, b"a---a"),
    (b"\x00a\x00b", b"\x00", [b"", b"a", b"b"], 0, 2, b"---a---b"),
    (b"ab\x00", b"\x00", [b"ab", b""], 2, 2, b"ab---"),
    (b"\xffx\xff", b"\xff", [b"", b"x", b""], 0, 2, b"---x---"),
    (b"\xff\x80", b"\x80", [b"\xff", b""], 1, 1, b"\xff---"),
    (b"a b  c", b" ", [b"a", b"b", b"", b"c"], 1, 4, b"a---b------c"),
    (b"\r\n\n", b"\n", [b"\r", b"", b""], 1, 2, b"\r------"),
    (b"x:X", b"X", [b"x:", b""], 2, 2, b"x:---"),
    (b"a-a-a", b"-", [b"a", b"a", b"a"], 1, 3, b"a---a---a"),
))
def test_split_find_and_replace(source, sep, split, first, last, replace):
    """Split retains empties and replacement visits each occurrence once."""
    data = QByteArray(source)
    assert data.split(sep) == split
    assert data.indexOf(sep) == first
    assert data.lastIndexOf(sep) == last
    assert data.count(sep) == len(split) - 1
    assert data.replace(sep, b"---") is data
    assert data == replace


@pytest.mark.parametrize("source,base,expected", (
    (b"ff", 16, (255, True)), (b"  +42  ", 10, (42, True)),
    (b"-2147483648", 10, (-2147483648, True)), (b"2147483648", 10, (0, False)),
    (b"0xff", 0, (255, True)), (b"010", 0, (8, True)), (b"08", 0, (0, False)),
    (b"-101", 2, (-5, True)), (b"1_2", 10, (0, False)), (b"z", 36, (35, True)),
    (b"\x003", 10, (0, False)), (b"0b10", 2, (2, True)),
))
def test_integer_conversion(source, base, expected):
    """Signed parsing checks the radix, full input and range."""
    assert QByteArray(source).toInt(base) == expected
    number, ok = expected
    if ok and base:
        assert QByteArray.number(number, base).toInt(base) == expected


def test_mutation_and_copy():
    """Byte reads and independent slices retain the QByteArray shape."""
    data = QByteArray()
    assert data.isNull() and data.isEmpty()
    assert not QByteArray(b"").isNull()
    data += b"ab"
    data.prepend(QByteArray(b"!")).insert(5, b"x")
    assert data == b"!ab  x"
    assert list(data) == [b"!", b"a", b"b", b" ", b" ", b"x"]
    assert data[-1] == b"x"
    value = data[1:-1]
    assert isinstance(value, QByteArray)
    value[0] = b"c"
    assert data.left(3) == b"!ab"
    assert data.right(2) == b" x"
    assert data.mid(1, 2) == b"ab"
    assert data.mid(99).isNull()
    data.replace(1, 2, value).remove(3, 2)
    assert data == b"!cb  x"
    data.chop(2)
    data.truncate(3)
    assert data == b"!cb"
    assert data.fill(b"z", 2) * 2 == b"zzzz"
    assert b"!" + data + b"?" == b"!zz?"
    assert data.data() == bytes(data)
    assert hash(data) == hash(b"zz")
    assert data < b"zzz"
    data.clear()
    assert data.isNull()
    with pytest.raises(TypeError):
        QByteArray("text")


def test_whitespace_case_and_overlap():
    """ASCII whitespace normalization and search respect byte boundaries."""
    data = QByteArray(b"\t AAAa \xff\n")
    assert data.trimmed() == b"AAAa \xff"
    assert data.simplified().toLower() == b"aaaa \xff"
    assert data.toUpper().count(b"AA") == 3
    assert data.startsWith(b"\t ") and data.endsWith(b"\n")
    assert data.contains(bytearray(b"AA"))
    assert data.indexOf(b"A", -8) == 2
    assert data.lastIndexOf(b"A", 3) == 3
    assert QByteArray(b"abc").toHex() == b"616263"


def test_explicit_encoding_formats():
    """Encoding flags select URL-safe output, error behavior and radix."""
    assert QByteArray(b"\xfb\xff").toBase64(QByteArray.Base64UrlEncoding | QByteArray.OmitTrailingEquals) == b"-_8"
    assert QByteArray.fromBase64(b"a!GVsbG8=") == b"hello"
    assert QByteArray.fromBase64(b"a!GVsbG8=", QByteArray.AbortOnBase64DecodingErrors).isNull()
    assert QByteArray.fromHex(b":ABC-") == b"\x0a\xbc"
    assert QByteArray(b"/a").toPercentEncoding(exclude=b"/", include=b"a") == b"/%61"
    assert QByteArray().setNum(-31, 16) == b"-1f"
    assert QByteArray.number(1.25, "f", 3) == b"1.250"
    assert QByteArray(b" -2.5e1 ").toDouble() == (-25.0, True)
    assert QByteArray(b"23").toLong() == (23, True)
