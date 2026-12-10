"""Codec state and digest snapshots against independently calculated values."""

import hashlib
import hmac
from functools import partial

import pytest

from kestrelui.QtCore import (
    QBuffer, QByteArray, QCryptographicHash as Hash, QIODevice,
    QMessageAuthenticationCode as MAC, QTextCodec, QTextStream,
)

_ENCODINGS = [
    ("UTF-8", 106, "AéΩ🌈", "utf-8"), ("UTF-16", 1015, "AéΩ🌈", "utf-16"),
    ("UTF-32", 1017, "AéΩ🌈", "utf-32"), ("Latin-1", 4, "cafétéria", "latin-1"),
    ("Shift_JIS", 17, "日本語カタカナ", "shift_jis"), ("GBK", 113, "你好，世界", "gbk"),
    ("Big5", 2026, "繁體中文", "big5"), ("KOI8-R", 2084, "Привет", "koi8-r"),
    ("Windows-1252", 2252, "Piñata €", "cp1252"), ("EUC-KR", 38, "한글", "euc_kr"),
    ("ISO-2022-JP", 39, "日本語", "iso2022_jp"), ("ISO-8859-15", 111, "Mélange €", "iso8859-15"),
]


@pytest.mark.parametrize("name,mib,text,python_codec", _ENCODINGS)
def test_roundtrip_and_mib(name, mib, text, python_codec):
    codec = QTextCodec.codecForName(name.encode())
    assert codec is QTextCodec.codecForMib(mib)
    assert mib in QTextCodec.availableMibs()
    assert codec.name() in QTextCodec.availableCodecs()
    assert codec.canEncode(text)
    assert codec.toUnicode(codec.fromUnicode(text)) == text
    assert bytes(codec.fromUnicode(text)) == text.encode(python_codec)


@pytest.mark.parametrize("name,mib,text,python_codec", _ENCODINGS)
@pytest.mark.parametrize("chunk_width", [1, 2, 3, 4])
def test_incremental_decoding(name, mib, text, python_codec, chunk_width):
    decoder = QTextCodec.codecForName(name).makeDecoder()
    data = text.encode(python_codec)
    actual = "".join(decoder.toUnicode(data[i:i + chunk_width]) for i in range(0, len(data), chunk_width))
    assert actual == text
    assert not decoder.hasFailure()


@pytest.mark.parametrize("name,text", [("utf8", "aΩ"), ("utf-16", "aΩ"), ("utf-32", "aΩ"), ("shift_jis", "日本")])
def test_incremental_encoder_suppresses_header_on_request(name, text):
    codec = QTextCodec.codecForName(name)
    encoder = codec.makeEncoder(QTextCodec.IgnoreHeader)
    decoder = codec.makeDecoder(QTextCodec.IgnoreHeader)
    assert "".join(decoder.toUnicode(encoder.fromUnicode(char)) for char in text) == text


def test_invalid_substitution_locale_and_textstream():
    codec = QTextCodec.codecForName("utf8")
    decoder = codec.makeDecoder(QTextCodec.ConvertInvalidToNull)
    assert decoder.toUnicode(b"A\xfe") == "A\0"
    assert decoder.hasFailure()
    latin = QTextCodec.codecForName("latin1")
    encoder = latin.makeEncoder(QTextCodec.ConvertInvalidToNull)
    assert bytes(encoder.fromUnicode("Ωé")) == b"\0\xe9"
    assert encoder.hasFailure()
    assert not latin.canEncode("Ω")
    try:
        QTextCodec.setCodecForLocale(latin)
        assert QTextCodec.codecForLocale() is latin
        data = QByteArray()
        device = QBuffer(data)
        assert device.open(QIODevice.ReadWrite)
        stream = QTextStream(device)
        stream.setCodec(latin)
        stream << "é"
        stream.flush()
        assert bytes(data) == b"\xe9"
        assert stream.seek(0)
        assert stream.readAll() == "é"
    finally:
        QTextCodec.setCodecForLocale(None)
    assert QTextCodec.codecForName("unknown") is None
    assert QTextCodec.codecForMib(-100) is None


_VECTORS = [
    (Hash.Md5, b"", "d41d8cd98f00b204e9800998ecf8427e"),
    (Hash.Md5, b"abc", "900150983cd24fb0d6963f7d28e17f72"),
    (Hash.Sha1, b"", "da39a3ee5e6b4b0d3255bfef95601890afd80709"),
    (Hash.Sha1, b"abc", "a9993e364706816aba3e25717850c26c9cd0d89d"),
    (Hash.Sha256, b"", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    (Hash.Sha256, b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
    (Hash.Sha512, b"", "cf83e1357eefb8bdf1542850d66d8007d620e4050b5715dc83f4a921d36ce9ce"
                     "47d0d13c5d85f2b0ff8318d2877eec2f63b931bd47417a81a538327af927da3e"),
    (Hash.Sha512, b"abc", "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
                        "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f"),
    (Hash.Sha3_256, b"", "a7ffc6f8bf1ed76651c14756a061d662f580ff4de43b49fa82d80a4b80f8434a"),
    (Hash.Sha3_256, b"abc", "3a985da74fe225b2045c172d6bd390bd855f086e3e9d525b46bfe24511431532"),
    (Hash.Keccak_256, b"", "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
    (Hash.Keccak_256, b"abc", "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"),
    (Hash.Keccak_224, b"", "f71837502ba8e10837bdd8d365adb85591895602fc552b48b7390abd"),
    (Hash.Keccak_384, b"", "2c23146a63a29acf99e73b88f8c24eaa7dc60aa771780ccc006afbfa8fe2479b"
                         "2dd2b21362337441ac12b515911957ff"),
    (Hash.Keccak_512, b"", "0eab42de4c3ceb9235fc91acffe746b29c29a8c366b7c60e4e67c466f36a4304"
                         "c00fa9caf9d87976ba469bcbe06713b435f091ef2769fb160cdab33d3670680e"),
]


@pytest.mark.parametrize("algorithm,message,expected", _VECTORS)
def test_hash_vectors(algorithm, message, expected):
    assert bytes(Hash.hash(message, algorithm)).hex() == expected
    digest = Hash(algorithm)
    for byte in message:
        digest.addData(bytes([byte]))
        assert len(digest.result()) == Hash.hashLength(algorithm)
    assert bytes(digest.result()).hex() == expected
    digest.reset()
    assert digest.result() == Hash.hash(b"", algorithm)


_HASHLIB = [
    (Hash.Md5, hashlib.md5), (Hash.Sha1, hashlib.sha1), (Hash.Sha224, hashlib.sha224),
    (Hash.Sha256, hashlib.sha256), (Hash.Sha384, hashlib.sha384), (Hash.Sha512, hashlib.sha512),
    (Hash.Sha3_224, hashlib.sha3_224), (Hash.Sha3_256, hashlib.sha3_256),
    (Hash.Sha3_384, hashlib.sha3_384), (Hash.Sha3_512, hashlib.sha3_512),
    *((getattr(Hash, f"Blake2b_{bits}"), partial(hashlib.blake2b, digest_size=bits // 8))
      for bits in (160, 256, 384, 512)),
    *((getattr(Hash, f"Blake2s_{bits}"), partial(hashlib.blake2s, digest_size=bits // 8))
      for bits in (128, 160, 224, 256)),
]


@pytest.mark.parametrize("algorithm,factory", _HASHLIB)
@pytest.mark.parametrize("payload", [b"", bytes(range(256)), b"a" * 1000])
def test_all_hashlib_digests_and_hmac(algorithm, factory, payload):
    device = QBuffer(QByteArray(payload))
    assert device.open(QIODevice.ReadOnly)
    digest = Hash(algorithm)
    assert digest.addData(device)
    assert device.atEnd()
    assert bytes(digest.result()) == factory(payload).digest()
    mac = MAC(algorithm, b"password")
    mac.addData(payload[:3])
    mac.addData(payload[3:])
    assert bytes(mac.result()) == hmac.new(b"password", payload, factory).digest()


@pytest.mark.parametrize("size", [71, 72, 73, 103, 104, 105, 135, 136, 137, 143, 144, 145, 900])
@pytest.mark.parametrize("algorithm", [Hash.Keccak_224, Hash.Keccak_256, Hash.Keccak_384, Hash.Keccak_512])
def test_keccak_split_at_sponge_boundaries(size, algorithm):
    payload = bytes(index % 256 for index in range(size))
    digest = Hash(algorithm)
    for start in range(0, size, 7):
        digest.addData(payload[start:start + 7])
    assert digest.result() == Hash.hash(payload, algorithm)


@pytest.mark.parametrize("key,message,expected", [
    (b"\x0b" * 20, b"Hi There", "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
    (b"Jefe", b"what do ya want for nothing?", "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
])
def test_rfc4231(key, message, expected):
    assert bytes(MAC.hash(message, key, Hash.Sha256)).hex() == expected
    mac = MAC(Hash.Sha256)
    mac.setKey(key)
    mac.addData(message)
    assert bytes(mac.result()).hex() == expected


def test_md4_is_explicitly_unsupported():
    assert Hash.hashLength(Hash.Md4) == 16
    with pytest.raises(ValueError, match="unsupported"):
        Hash.hash(b"", Hash.Md4)
