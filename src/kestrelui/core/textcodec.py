"""Qt-style names and stateful conversion for standard Python text codecs."""

import codecs
import locale
import re
import sys
from contextvars import ContextVar

from ._signedflag import _SignedFlag
from ._compat_bytes import _bytearray

# Canonical display names, Python codec names, and IANA MIBenum identifiers.
_CODECS = (
    ("UTF-8", "utf-8", 106, ("utf8",)),
    ("UTF-16", "utf-16", 1015, ()),
    ("UTF-16BE", "utf-16-be", 1013, ()),
    ("UTF-16LE", "utf-16-le", 1014, ()),
    ("UTF-32", "utf-32", 1017, ()),
    ("UTF-32BE", "utf-32-be", 1018, ()),
    ("UTF-32LE", "utf-32-le", 1019, ()),
    ("US-ASCII", "ascii", 3, ("ASCII",)),
    ("ISO-8859-1", "latin-1", 4, ("latin1", "CP819", "IBM819")),
    ("Shift_JIS", "shift_jis", 17, ("SJIS", "MS_Kanji")),
    ("EUC-JP", "euc_jp", 18, ()),
    ("ISO-2022-JP", "iso2022_jp", 39, ()),
    ("EUC-KR", "euc_kr", 38, ()),
    ("GB18030", "gb18030", 114, ()),
    ("GBK", "gbk", 113, ("CP936",)),
    ("GB2312", "gb2312", 2025, ()),
    ("Big5", "big5", 2026, ()),
    ("Big5-HKSCS", "big5hkscs", 2101, ()),
    ("KOI8-R", "koi8-r", 2084, ("KOI8R",)),
    ("KOI8-U", "koi8-u", 2088, ()),
    ("IBM866", "cp866", 2086, ("CP866",)),
    ("IBM850", "cp850", 2009, ("CP850",)),
    ("IBM437", "cp437", 2011, ("CP437",)),
    ("macintosh", "mac_roman", 2027, ("MacRoman",)),
    ("TIS-620", "tis-620", 2259, ()),
    *((f"ISO-8859-{number}", f"iso8859-{number}", mib, ())
      for number, mib in ((2, 5), (3, 6), (4, 7), (5, 8), (6, 9), (7, 10), (8, 11),
                          (9, 12), (10, 13), (13, 109), (14, 110), (15, 111), (16, 112))),
    *((f"windows-{number}", f"cp{number}", number - 1250 + 2250, (f"CP{number}",))
      for number in range(1250, 1259)),
)

_UNICODE = {
    "utf-8": (codecs.BOM_UTF8, "utf-8"),
    "utf-16": (codecs.BOM_UTF16, "utf-16-" + ("le" if sys.byteorder == "little" else "be")),
    "utf-16-le": (codecs.BOM_UTF16_LE, "utf-16-le"),
    "utf-16-be": (codecs.BOM_UTF16_BE, "utf-16-be"),
    "utf-32": (codecs.BOM_UTF32, "utf-32-" + ("le" if sys.byteorder == "little" else "be")),
    "utf-32-le": (codecs.BOM_UTF32_LE, "utf-32-le"),
    "utf-32-be": (codecs.BOM_UTF32_BE, "utf-32-be"),
}
_active_converter = ContextVar("kestrelui_codec_converter")


def _conversion_error(error):
    converter = _active_converter.get()
    converter._failed = True
    null = bool(converter._flags & QTextCodec.ConvertInvalidToNull)
    if isinstance(error, UnicodeDecodeError):
        return ("\0" if null else "\ufffd", error.end)
    replacement = "\0" if null else "?"
    return replacement * (error.end - error.start), error.end


codecs.register_error("kestrelui_qtextcodec", _conversion_error)


def _normalized(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


class QTextCodec:
    """Describe a text encoding and convert between Unicode and byte arrays."""

    class ConversionFlag(_SignedFlag):
        """Control Unicode headers and substitution for invalid data."""

        DefaultConversion = 0
        IgnoreHeader = 1
        ConvertInvalidToNull = -2147483648

    ConversionFlags = ConversionFlag
    DefaultConversion = ConversionFlag.DefaultConversion
    IgnoreHeader = ConversionFlag.IgnoreHeader
    ConvertInvalidToNull = ConversionFlag.ConvertInvalidToNull
    _locale_codec = None

    def __init__(self, entry):
        self._name, python_name, self._mib, self._aliases = entry
        self._codec = codecs.lookup(python_name)

    @staticmethod
    def codecForName(name):
        """Look up a canonical encoding name or a recognized alias."""
        if not isinstance(name, str):
            name = bytes(name).decode("ascii", errors="replace")
        normalized = _normalized(name)
        found = _BY_NAME.get(normalized)
        if found is not None:
            return found
        try:
            return _BY_PYTHON.get(codecs.lookup(name).name)
        except (LookupError, ValueError):
            return None

    @staticmethod
    def codecForMib(mib):
        """Look up the encoding by IANA numeric identifier."""
        return _BY_MIB.get(mib)

    @classmethod
    def codecForLocale(cls):
        """Return the override or the host's preferred encoding."""
        return (cls._locale_codec or cls.codecForName(locale.getpreferredencoding(False))
                or cls.codecForName("UTF-8"))

    @classmethod
    def setCodecForLocale(cls, codec):
        """Override the locale encoding, with None restoring the host default."""
        cls._locale_codec = codec

    @staticmethod
    def availableCodecs():
        """List registered canonical names and aliases."""
        return [name for codec in _BY_MIB.values()
                for name in [codec.name(), *codec.aliases()]]

    @staticmethod
    def availableMibs():
        """List the identifiers of all registered encodings."""
        return list(_BY_MIB)

    def name(self):
        """Return the canonical encoding name."""
        return _bytearray(self._name.encode("ascii"))

    def aliases(self):
        """Return the other registered names for this encoding."""
        return [_bytearray(alias.encode("ascii")) for alias in self._aliases]

    def mibEnum(self):
        """Return the IANA MIBenum number."""
        return self._mib

    def toUnicode(self, data):
        """Decode a complete byte array, replacing invalid sequences."""
        return QTextDecoder(self)._decode(bytes(data), final=True)

    def fromUnicode(self, text):
        """Encode complete text, replacing unrepresentable characters."""
        flags = self.IgnoreHeader if self._codec.name == "utf-8" else self.DefaultConversion
        return QTextEncoder(self, flags)._encode(text, final=True)

    def canEncode(self, text):
        """Return whether all characters can be encoded without loss."""
        try:
            self._codec.encode(text, "strict")
        except UnicodeError:
            return False
        return True

    def makeDecoder(self, flags=DefaultConversion):
        """Create a decoder that retains state across calls."""
        return QTextDecoder(self, flags)

    def makeEncoder(self, flags=DefaultConversion):
        """Create an encoder that retains state across calls."""
        return QTextEncoder(self, flags)


class _Converter:
    def __init__(self, codec, flags=QTextCodec.DefaultConversion):
        self._flags = QTextCodec.ConversionFlags(flags)
        self._failed = False
        self._codec = codec._codec
        self._header, self._body_codec = _UNICODE.get(self._codec.name, (b"", self._codec.name))
        self._converter = None

    def hasFailure(self):
        """Return whether conversion has encountered invalid input."""
        return self._failed

    def _convert(self, function, data, final):
        token = _active_converter.set(self)
        try:
            return function(data, final)
        finally:
            _active_converter.reset(token)


class QTextDecoder(_Converter):
    """Incrementally decode input, buffering incomplete byte sequences."""

    def _decode(self, data, final):
        if self._converter is None:
            data = getattr(self, "_pending", b"") + data
            if self._header and not self._flags & QTextCodec.IgnoreHeader:
                headers = [(self._header, self._body_codec)]
                if self._codec.name in ("utf-16", "utf-32"):
                    headers = [value for key, value in _UNICODE.items()
                               if key.startswith(self._codec.name + "-")]
                if not final and any(len(data) < len(mark) and mark.startswith(data) for mark, _ in headers):
                    self._pending = data
                    return ""
                for mark, codec in headers:
                    if data.startswith(mark):
                        self._body_codec, data = codec, data[len(mark):]
                        break
            self._pending = b""
            self._converter = codecs.getincrementaldecoder(self._body_codec)("kestrelui_qtextcodec")
        return self._convert(self._converter.decode, data, final)

    def toUnicode(self, data):
        """Decode a chunk, retaining unfinished sequences for the next call."""
        return self._decode(bytes(data), final=False)


class QTextEncoder(_Converter):
    """Incrementally encode text using the selected codec and flags."""

    def _encode(self, text, final):
        header = b""
        if self._converter is None:
            if not self._flags & QTextCodec.IgnoreHeader:
                header = self._header
            self._converter = codecs.getincrementalencoder(self._body_codec)("kestrelui_qtextcodec")
        return _bytearray(header + self._convert(self._converter.encode, text, final))

    def fromUnicode(self, text):
        """Encode a chunk while preserving encoder state for the next call."""
        return self._encode(text, final=False)


_BY_MIB = {entry[2]: QTextCodec(entry) for entry in _CODECS}
_BY_PYTHON = {codec._codec.name: codec for codec in _BY_MIB.values()}
_BY_NAME = {_normalized(name): codec for codec in _BY_MIB.values()
            for name in (codec._name, *codec._aliases)}
