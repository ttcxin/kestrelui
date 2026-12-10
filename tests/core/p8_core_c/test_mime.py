"""The embedded MIME registry, extension precedence and content signatures."""

import io
import zipfile

import pytest

from kestrelui.QtCore import QBuffer, QByteArray, QFileInfo, QIODevice, QMimeDatabase, QMimeType, QUrl

_EXTENSIONS = [
    ("PNG", "image/png"), ("JpEg", "image/jpeg"), (" GIF", None), ("gif", "image/gif"),
    ("webp", "image/webp"), ("svg", "image/svg+xml"), ("pdf", "application/pdf"),
    ("zip", "application/zip"), ("gz", "application/gzip"), ("tar", "application/x-tar"),
    ("tar.gz", "application/x-compressed-tar"), ("tar.bz2", "application/x-bzip-compressed-tar"),
    ("json", "application/json"), ("xml", "application/xml"), ("html", "text/html"),
    ("css", "text/css"), ("js", "text/javascript"), ("py", "text/x-python"), ("txt", "text/plain"),
    ("csv", "text/csv"), ("md", "text/markdown"), ("mp3", "audio/mpeg"), ("mp4", "video/mp4"),
    ("wav", "audio/wav"), ("ogg", "audio/ogg"), ("odt", "application/vnd.oasis.opendocument.text"),
    ("ods", "application/vnd.oasis.opendocument.spreadsheet"), ("epub", "application/epub+zip"),
    ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ("woff2", "font/woff2"), ("toml", "application/toml"), ("SQL", "application/sql"),
    ("WASM", "application/wasm"), ("xz", "application/x-xz"), ("unrecognized", None),
]


@pytest.mark.parametrize("suffix,expected", _EXTENSIONS)
def test_file_suffix(tmp_path, suffix, expected):
    db = QMimeDatabase()
    file = tmp_path / ("report.backup." + suffix)
    mime = db.mimeTypeForFile(QFileInfo(str(file)), db.MatchExtension)
    assert db.suffixForFileName(file) == (suffix if expected else "")
    assert mime.name() == (expected or "application/octet-stream")
    assert mime.isDefault() == (expected is None)
    assert db.mimeTypesForFileName(file) == ([mime] if expected else [])


_MAGIC = [
    (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff\xe0", "image/jpeg"),
    (b"GIF89a", "image/gif"), (b"RIFF\0\0\0\0WEBP", "image/webp"),
    (b"%PDF-1.7\n", "application/pdf"), (b"PK\x05\x06" + bytes(18), "application/zip"),
    (b"\x1f\x8b\x08", "application/gzip"), (bytes(257) + b"ustar", "application/x-tar"),
    (b'{"foo": 1}', "application/json"), (b"<?xml version='1.0'?><root/>", "application/xml"),
    (b"<!DOCTYPE HTML><html>", "text/html"), (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"),
    (b"#!/usr/bin/env python3\nprint(1)", "text/x-python"),
    (b"#!/bin/bash\n", "application/x-shellscript"), (b"ID3\x04", "audio/mpeg"),
    (b"\xff\xfb\x90\x64", "audio/mpeg"), (b"\x00\x00\x00\x18ftypisom", "video/mp4"),
    (b"RIFF\0\0\0\0WAVE", "audio/wav"), (b"OggS\0\0vorbis", "audio/ogg"),
    (b"OggS\0\0OpusHead", "audio/opus"), (b"OggS\0\0theora", "video/ogg"),
    (b"\x7fELF", "application/x-executable"), (b"SQLite format 3\0", "application/x-sqlite3"),
    (b"BMxyz", "image/bmp"), (b"MM\0*", "image/tiff"), (b"\0\0\x01\0", "image/vnd.microsoft.icon"),
    (b"wOF2", "font/woff2"), (b"fLaC", "audio/flac"), (b"MThd", "audio/midi"),
    (b"\x1aE\xdf\xa3...webm", "video/webm"), (b"MZ\x90\0", "application/vnd.microsoft.portable-executable"),
    ("abc é".encode("utf-16"), "text/plain"), (b"Hello from Kestrel\n", "text/plain"),
    (b"", "application/x-zerosize"), (b"\0\1\0\6", "application/octet-stream"),
]


@pytest.mark.parametrize("data,expected", _MAGIC)
def test_content_on_disk_and_device(tmp_path, data, expected):
    db = QMimeDatabase()
    renamed = tmp_path / "file.unknown"
    renamed.write_bytes(data)
    assert db.mimeTypeForFile(renamed).name() == expected
    renamed = renamed.rename(tmp_path / "file.css")
    assert db.mimeTypeForFile(renamed, db.MatchContent).name() == expected
    assert db.mimeTypeForFile(renamed).name() == "text/css"
    device = QBuffer(QByteArray(b"prefix" + data))
    assert device.open(QIODevice.ReadOnly)
    assert device.seek(6)
    assert db.mimeTypeForData(device).name() == expected
    assert device.pos() == 6


@pytest.mark.parametrize("entry,expected", [
    ("word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ("META-INF/MANIFEST.MF", "application/java-archive"),
    ("mimetype", "application/vnd.oasis.opendocument.text"),
])
def test_zip_containers(entry, expected):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        if entry != "mimetype":
            archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr(entry, expected if entry == "mimetype" else "<doc/>")
    assert QMimeDatabase().mimeTypeForData(buffer.getvalue()).name() == expected


def test_metadata_and_url(tmp_path):
    db = QMimeDatabase()
    kind = db.mimeTypeForName("application/x-python")
    assert kind == QMimeType(kind)
    assert kind.name() == "text/x-python"
    assert kind.isValid() and not kind.isDefault() and kind.comment()
    assert kind.inherits("text/plain") and kind.inherits("application/octet-stream")
    assert not kind.inherits("application/xml")
    assert kind.parentMimeTypes() == ["text/plain"]
    assert kind.preferredSuffix() == "py" and "*.pyw" in kind.globPatterns()
    assert kind.iconName() == "text-x-python" and kind.genericIconName() == "text-x-generic"
    assert "application/x-python" in kind.aliases()
    assert not db.mimeTypeForName("made/up").isValid()
    assert len(db.allMimeTypes()) >= 60
    assert db.mimeTypeForUrl(QUrl.fromLocalFile(str(tmp_path))).name() == "inode/directory"
    assert db.mimeTypeForUrl(QUrl("https://example.test/text.py")).isDefault()
