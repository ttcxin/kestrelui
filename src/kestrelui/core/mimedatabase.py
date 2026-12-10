"""MIME lookups using Kestrel's built-in suffix catalog and format signatures."""

import codecs
import io
import json
import os
import re
import stat
import zipfile
from enum import IntEnum

from ._mime_types import MIME_TYPES
from .iodevice import QIODevice

_DEFAULT = "application/octet-stream"
_SNIFF_BYTES = 256 * 1024
_ROWS = {name: (comment, tuple(suffixes.split()), tuple(aliases.split()), tuple(parents.split()))
         for name, comment, suffixes, aliases, parents in MIME_TYPES}
_ALIASES = {alias: name for name, _, _, aliases, _ in MIME_TYPES for alias in aliases.split()}
_SUFFIX = {suffix: name for name, _, suffixes, _, _ in MIME_TYPES for suffix in suffixes.split()}
_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"),
    (b"II*\0", "image/tiff"), (b"MM\0*", "image/tiff"), (b"BM", "image/bmp"),
    (b"\0\0\x01\0", "image/vnd.microsoft.icon"), (b"%PDF-", "application/pdf"),
    (b"%!PS", "application/postscript"), (b"{\\rtf", "application/rtf"),
    (b"\x1f\x8b", "application/gzip"), (b"BZh", "application/x-bzip2"),
    (b"\xfd7zXZ\0", "application/x-xz"), (b"7z\xbc\xaf\x27\x1c", "application/x-7z-compressed"),
    (b"Rar!\x1a\x07", "application/vnd.rar"), (b"\x28\xb5\x2f\xfd", "application/zstd"),
    (b"SQLite format 3\0", "application/x-sqlite3"), (b"\x7fELF", "application/x-executable"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "application/x-ole-storage"),
    (b"MZ", "application/vnd.microsoft.portable-executable"), (b"\0asm", "application/wasm"),
    (b"ID3", "audio/mpeg"), (b"fLaC", "audio/flac"), (b"MThd", "audio/midi"),
    (b"OTTO", "font/otf"), (b"\0\x01\0\0", "font/ttf"),
    (b"wOFF", "font/woff"), (b"wOF2", "font/woff2"),
    (b"\0\0\x01\xba", "video/mpeg"), (b"\0\0\x01\xb3", "video/mpeg"),
)
_ZIP_ROOTS = (
    ("word/", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ("xl/", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("ppt/", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
)


def _zip_type(data):
    # EPUB and OpenDocument put an uncompressed mimetype entry first.
    if data.startswith(b"PK\x03\x04") and data[8:10] == b"\0\0":
        length = int.from_bytes(data[26:28], "little")
        extra = int.from_bytes(data[28:30], "little")
        if length == 8 and data[30:38] == b"mimetype":
            start = 38 + extra
            size = int.from_bytes(data[18:22], "little")
            name = data[start:start + min(size, 128)].decode("ascii", "replace")
            if name == "application/epub+zip" or name.startswith("application/vnd.oasis.opendocument.") and name in _ROWS:
                return name
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if "META-INF/MANIFEST.MF" in names:
                return "application/java-archive"
            if "[Content_Types].xml" in names:
                for root, mime in _ZIP_ROOTS:
                    if any(name.startswith(root) for name in names):
                        return mime
    except (zipfile.BadZipFile, UnicodeError, OSError):
        pass
    # A prefix can lack the central directory. Find a name in a local header.
    if b"[Content_Types].xml" in data:
        for root, mime in _ZIP_ROOTS:
            if root.encode("ascii") in data:
                return mime
    return "application/zip"


def _text_type(data):
    codec = "utf-8-sig"
    for mark, bom_codec in ((codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"),
                            (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")):
        if data.startswith(mark):
            codec = bom_codec
            break
    try:
        text = codecs.getincrementaldecoder(codec)().decode(data, final=False)
    except UnicodeError:
        return _DEFAULT
    if not text or any(ord(char) < 32 and char not in "\t\r\n\f\b\x1b" for char in text):
        return _DEFAULT
    text = text.lstrip()
    start = text[:8192]
    if re.match(r"<(?:!doctype\s+html\b|html\b|head\b|body\b|title\b|meta\b)", start, re.I):
        return "text/html"
    if re.match(r"(?:<\?xml[^>]*\?>\s*)?(?:<!--.*?-->\s*)*<(?:\w+:)?svg\b", start, re.S):
        return "image/svg+xml"
    if re.match(r"<\?xml\b|<(?:[\w.-]+:)?[\w.-]+(?:\s|/?>)", start):
        return "application/xml"
    if text.startswith(("{", "[")):
        if text.startswith("[Desktop Entry]"):
            return "application/x-desktop"
        try:
            json.loads(text)
        except (ValueError, RecursionError):
            pass
        else:
            return "application/json"
    if text.startswith("#!"):
        header = text.partition("\n")[0]
        if re.search(r"\bpython[0-9.]*\b", header):
            return "text/x-python"
        if re.search(r"\b(?:ba|da|z|k)?sh\b", header):
            return "application/x-shellscript"
    return "text/plain"


def _sniff(data):
    if not data:
        return "application/x-zerosize"
    if data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return _zip_type(data)
    if data.startswith(b"RIFF"):
        return {b"WEBP": "image/webp", b"WAVE": "audio/wav", b"AVI ": "video/x-msvideo"}.get(data[8:12], _DEFAULT)
    if data.startswith(b"OggS"):
        return "video/ogg" if b"theora" in data[:1024] else "audio/opus" if b"OpusHead" in data[:1024] else "audio/ogg"
    if data[4:8] == b"ftyp":
        return {b"avif": "image/avif", b"avis": "image/avif", b"M4A ": "audio/mp4",
                b"qt  ": "video/quicktime"}.get(data[8:12], "video/mp4")
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm" if b"webm" in data[:1024] else "video/x-matroska"
    if data[257:262] == b"ustar":
        return "application/x-tar"
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE,
                        codecs.BOM_UTF32_BE, codecs.BOM_UTF8)):
        return _text_type(data)
    if len(data) >= 4 and data[0] == 255:
        if data[1] & 0xF6 == 0xF0:
            return "audio/aac"
        if (data[1] & 0xE0 == 0xE0 and data[1] & 0x18 != 0x08
                and data[1] & 6 and data[2] >> 4 not in (0, 15) and data[2] & 0x0C != 0x0C):
            return "audio/mpeg"
    for signature, name in _SIGNATURES:
        if data.startswith(signature):
            return name
    return _text_type(data)


class QMimeType:
    """A copyable description of a MIME type, or an invalid result."""

    def __init__(self, other=None):
        self._name = other._name if isinstance(other, QMimeType) else other if other in _ROWS else ""

    def isValid(self):
        """Return whether this type corresponds to a catalog entry."""
        return bool(self._name)

    def isDefault(self):
        """Return whether the entry represents unknown binary data."""
        return self._name == _DEFAULT

    def name(self):
        """Return the canonical MIME name."""
        return self._name

    def comment(self):
        """Return the English description."""
        return _ROWS[self._name][0] if self.isValid() else ""

    def suffixes(self):
        """Return recognized file suffixes in preference order."""
        return list(_ROWS[self._name][1]) if self.isValid() else []

    def preferredSuffix(self):
        """Return the preferred file suffix, if present."""
        return next(iter(self.suffixes()), "")

    def globPatterns(self):
        """Return filename globs derived from the suffixes."""
        return ["*." + suffix for suffix in self.suffixes()]

    def aliases(self):
        """Return alternative MIME names."""
        return list(_ROWS[self._name][2]) if self.isValid() else []

    def parentMimeTypes(self):
        """Return immediate MIME parents."""
        if not self.isValid() or self.isDefault() or self._name.startswith("inode/"):
            return []
        return list(_ROWS[self._name][3] or (_DEFAULT,))

    def allAncestors(self):
        """Return all inherited MIME names without duplicates."""
        ancestors = self.parentMimeTypes()
        for name in ancestors:
            for parent in QMimeType(name).parentMimeTypes():
                if parent not in ancestors:
                    ancestors.append(parent)
        return ancestors

    def inherits(self, mimeTypeName):
        """Check whether the type is or derives from the given MIME name."""
        name = _ALIASES.get(mimeTypeName, mimeTypeName)
        return self.isValid() and (name == self._name or name in self.allAncestors())

    def iconName(self):
        """Return the conventional desktop icon name."""
        return self._name.replace("/", "-")

    def genericIconName(self):
        """Return a generic icon name for this content category."""
        if not self.isValid():
            return ""
        if self._name == "inode/directory":
            return "folder"
        category = self._name.split("/")[0]
        return category + "-x-generic"

    def __eq__(self, other):
        if not isinstance(other, QMimeType):
            return NotImplemented
        return self._name == other._name


class QMimeDatabase:
    """Look up common content types without an operating-system MIME database."""

    class MatchMode(IntEnum):
        """Select filename matching, content matching, or both."""

        MatchDefault = 0
        MatchExtension = 1
        MatchContent = 2

    MatchDefault, MatchExtension, MatchContent = MatchMode

    def mimeTypeForName(self, nameOrAlias):
        """Look up a canonical name or alias."""
        return QMimeType(_ALIASES.get(nameOrAlias, nameOrAlias))

    def allMimeTypes(self):
        """Return all registered MIME types."""
        return [QMimeType(name) for name in sorted(_ROWS)]

    def suffixForFileName(self, fileName):
        """Return the longest known suffix, preserving the filename's case."""
        name = os.path.basename(os.fspath(fileName))
        for match in re.finditer(r"\.", name):
            suffix = name[match.end():]
            if suffix.lower() in _SUFFIX:
                return suffix
        return ""

    def mimeTypesForFileName(self, fileName):
        """Return types matching the filename suffix."""
        name = _SUFFIX.get(self.suffixForFileName(fileName).lower())
        return [QMimeType(name)] if name else []

    def mimeTypeForData(self, data):
        """Identify in-memory bytes or peek at a device without consuming it."""
        if isinstance(data, QIODevice):
            device = data
            opened = not device.isOpen() and device.open(QIODevice.ReadOnly)
            try:
                if not device.isReadable():
                    return QMimeType(_DEFAULT)
                data = device.peek(_SNIFF_BYTES)
            finally:
                if opened:
                    device.close()
        return QMimeType(_sniff(bytes(data)[:_SNIFF_BYTES]))

    def mimeTypeForFileNameAndData(self, fileName, data):
        """Prefer a recognized suffix, otherwise identify the supplied data."""
        matches = self.mimeTypesForFileName(fileName)
        return matches[0] if matches else self.mimeTypeForData(data)

    def mimeTypeForFile(self, fileName, mode=MatchDefault):
        """Identify a file from its suffix, content, or both."""
        path = fileName.filePath() if hasattr(fileName, "filePath") else os.fspath(fileName)
        if mode == self.MatchExtension:
            matches = self.mimeTypesForFileName(path)
            return matches[0] if matches else QMimeType(_DEFAULT)
        try:
            info = os.stat(path)
        except OSError:
            info = None
        if info and stat.S_ISDIR(info.st_mode):
            return QMimeType("inode/directory")
        if mode == self.MatchDefault:
            matches = self.mimeTypesForFileName(os.path.realpath(path) if os.path.islink(path) else path)
            if matches:
                return matches[0]
        if info and stat.S_ISREG(info.st_mode):
            try:
                with open(path, "rb") as stream:
                    return self.mimeTypeForData(stream.read(_SNIFF_BYTES))
            except OSError:
                pass
        return QMimeType(_DEFAULT)

    def mimeTypeForUrl(self, url):
        """Identify a local URL or use the suffix of a non-HTTP URL."""
        if url.isLocalFile():
            return self.mimeTypeForFile(url.toLocalFile())
        if url.scheme() not in ("http", "https"):
            return self.mimeTypeForFile(url.path(), self.MatchExtension)
        return QMimeType(_DEFAULT)
