"""Mutable byte arrays and Qt-style byte encodings."""

import base64
from enum import IntFlag
from functools import total_ordering
import math
import re
from urllib.parse import unquote_to_bytes


_UNRESERVED = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"


def _bytes(value):
    if isinstance(value, (bytes, bytearray, QByteArray)):
        return bytes(value)
    raise TypeError("expected bytes, bytearray or QByteArray")


def _char(value):
    value = _bytes(value)
    if len(value) != 1:
        raise ValueError("expected exactly one byte")
    return value


@total_ordering
class QByteArray:
    """Mutable bytes accepting bytes, bytearray, or QByteArray.

    Hashes are derived from the current value. Keep the array unchanged while
    it is a dictionary key or set member.
    """

    class Base64Option(IntFlag):
        """Alphabet, padding, and error handling for base64 conversions."""

        Base64Encoding = 0
        Base64UrlEncoding = 1
        KeepTrailingEquals = 0
        OmitTrailingEquals = 2
        IgnoreBase64DecodingErrors = 0
        AbortOnBase64DecodingErrors = 4

    Base64Options = Base64Option
    Base64Encoding = Base64Option.Base64Encoding
    Base64UrlEncoding = Base64Option.Base64UrlEncoding
    KeepTrailingEquals = Base64Option.KeepTrailingEquals
    OmitTrailingEquals = Base64Option.OmitTrailingEquals
    IgnoreBase64DecodingErrors = Base64Option.IgnoreBase64DecodingErrors
    AbortOnBase64DecodingErrors = Base64Option.AbortOnBase64DecodingErrors

    def __init__(self, data=None, size_or_ch=None):
        if size_or_ch is None:
            raw = b"" if data is None else _bytes(data)
        elif isinstance(data, int):
            raw = _char(size_or_ch) * max(data, 0)
        else:
            raw = _bytes(data)
            if size_or_ch >= 0:
                raw = raw[:size_or_ch]
        self._data = bytearray(raw)
        self._null = data is None or isinstance(data, QByteArray) and data.isNull()

    def __buffer__(self, flags):
        """Expose writable byte storage to the Python 3.12 buffer protocol."""
        return memoryview(self._data)

    def resize(self, size):
        """Change the byte count, zero-filling newly allocated bytes."""
        if size < 0:
            raise ValueError("negative byte-array size")
        if size < len(self):
            del self._data[size:]
        elif size > len(self):
            self._data.extend(bytes(size - len(self)))
            self._null = False

    def __bytes__(self):
        return bytes(self._data)

    def __len__(self):
        return len(self._data)

    def __getitem__(self, index):
        value = self._data[index]
        return QByteArray(value) if isinstance(index, slice) else bytes((value,))

    def __setitem__(self, index, value):
        if isinstance(index, slice):
            self._data[index] = _bytes(value)
        else:
            self._data[index] = _char(value)[0]
        self._null = False

    def __iter__(self):
        return (bytes((byte,)) for byte in self._data)

    def __contains__(self, value):
        return self.contains(value)

    def __repr__(self):
        return f"kestrelui.QtCore.QByteArray({bytes(self)!r})"

    def __eq__(self, other):
        if isinstance(other, (QByteArray, bytes, bytearray)):
            return bytes(self) == _bytes(other)
        return NotImplemented

    def __lt__(self, other):
        if isinstance(other, (QByteArray, bytes, bytearray)):
            return bytes(self) < _bytes(other)
        return NotImplemented

    def __hash__(self):
        return hash(bytes(self))

    def __add__(self, other):
        return QByteArray(bytes(self) + _bytes(other))

    def __radd__(self, other):
        return QByteArray(_bytes(other) + bytes(self))

    def __iadd__(self, other):
        return self.append(other)

    def __mul__(self, count):
        return QByteArray(self._data * count)

    __rmul__ = __mul__

    def data(self):
        """Return an immutable snapshot of the buffer."""
        return bytes(self)

    def size(self):
        """Return the byte count."""
        return len(self)

    length = size

    def count(self, sub=None):
        """Return the size or the number of possibly overlapping matches."""
        if sub is None:
            return len(self)
        sub = _bytes(sub)
        if not sub:
            return len(self) + 1
        count, index = 0, self._data.find(sub)
        while index != -1:
            count += 1
            index = self._data.find(sub, index + 1)
        return count

    def isEmpty(self):
        """Return whether there are zero bytes."""
        return not self._data

    def isNull(self):
        """Return whether the array has null storage."""
        return self._null

    def append(self, value, ch=None):
        """Add bytes or repeated copies of one byte at the end."""
        raw = _bytes(value) if ch is None else _char(ch) * max(0, value)
        if raw:
            self._data.extend(raw)
            self._null = False
        return self

    def prepend(self, value):
        """Insert bytes at the beginning."""
        return self.insert(0, value)

    def insert(self, index, value, ch=None):
        """Insert bytes, padding a position past the end with spaces."""
        raw = _bytes(value) if ch is None else _char(ch) * max(0, value)
        if index >= 0 and raw:
            self._data.extend(b" " * max(0, index - len(self)))
            self._data[index:index] = raw
            self._null = False
        return self

    def remove(self, index, length):
        """Remove up to length bytes starting at a nonnegative position."""
        if index >= 0 and length > 0:
            del self._data[index:index + length]
        return self

    def replace(self, *args):
        """Replace a range or all nonoverlapping occurrences of a byte string."""
        if len(args) == 2:
            before, after = map(_bytes, args)
            self._data = self._data.replace(before, after)
        elif len(args) == 3:
            index, length, value = args
            raw = _bytes(value)
            if index < 0 or length < 0:
                return self
            if index > len(self):
                return self.insert(index, raw)
            self._data[index:index + length] = raw
        else:
            raise TypeError("replace expects (before, after) or (index, length, after)")
        if self._data:
            self._null = False
        return self

    def chop(self, length):
        """Remove up to length bytes from the end."""
        if length > 0:
            self.truncate(max(0, len(self) - length))

    def truncate(self, index):
        """Discard bytes at or beyond the given position."""
        del self._data[max(0, index):]

    def fill(self, ch, size=-1):
        """Set all bytes to ch, optionally resizing first."""
        self._data[:] = _char(ch) * (len(self) if size < 0 else size)
        if size >= 0:
            self._null = False
        return self

    def clear(self):
        """Restore the null empty state."""
        self._data.clear()
        self._null = True

    def left(self, length):
        """Copy up to length leading bytes."""
        return QByteArray(self) if length < 0 or length >= len(self) else self[:length]

    def right(self, length):
        """Copy up to length trailing bytes."""
        return QByteArray(self) if length < 0 or length >= len(self) else self[len(self) - length:]

    def mid(self, pos, length=-1):
        """Copy a range, with negative length extending through the end."""
        if pos > len(self) or pos < 0 and 0 <= length <= -pos:
            return QByteArray()
        end = None if length < 0 else pos + length
        return self[max(pos, 0):end]

    def startsWith(self, value):
        """Return whether the buffer starts with value."""
        return self._data.startswith(_bytes(value))

    def endsWith(self, value):
        """Return whether the buffer ends with value."""
        return self._data.endswith(_bytes(value))

    def contains(self, value):
        """Return whether the buffer includes value."""
        return self.indexOf(value) != -1

    def indexOf(self, value, from_=0):
        """Find the first match at or after the offset, or return -1."""
        if from_ < 0:
            from_ = max(0, len(self) + from_)
        return self._data.find(_bytes(value), from_)

    def lastIndexOf(self, value, from_=-1):
        """Find the last match at or before the offset, or return -1."""
        value = _bytes(value)
        if from_ < 0:
            if from_ == -1 and not value:
                return len(self)
            from_ += len(self)
        if from_ < 0:
            return -1
        return self._data.rfind(value, 0, from_ + len(value))

    def split(self, sep):
        """Split on one byte, retaining empty fields."""
        return [QByteArray(part) for part in self._data.split(_char(sep))]

    def trimmed(self):
        """Remove leading and trailing ASCII whitespace from a copy."""
        return QByteArray(self._data.strip()) if self else QByteArray(self)

    def simplified(self):
        """Trim and collapse ASCII whitespace to single spaces."""
        return QByteArray(b" ".join(self._data.split())) if self else QByteArray(self)

    def toUpper(self):
        """Return an ASCII uppercase copy."""
        return QByteArray(self._data.upper()) if self else QByteArray(self)

    def toLower(self):
        """Return an ASCII lowercase copy."""
        return QByteArray(self._data.lower()) if self else QByteArray(self)

    def toHex(self, separator=None):
        """Encode each byte as two lowercase hexadecimal digits."""
        if separator is not None and separator != b"\x00":
            sep = _char(separator)
            return QByteArray(sep.join(f"{byte:02x}".encode() for byte in self._data))
        return QByteArray(self._data.hex().encode())

    @staticmethod
    def fromHex(hexEncoded):
        """Decode hexadecimal digits, ignoring other bytes and padding odd input."""
        digits = re.sub(rb"[^0-9a-fA-F]", b"", _bytes(hexEncoded))
        return QByteArray(bytes.fromhex((b"0" * (len(digits) % 2) + digits).decode()))

    def toBase64(self, options=Base64Encoding):
        """Encode with the requested base64 alphabet and padding."""
        encode = base64.urlsafe_b64encode if options & self.Base64UrlEncoding else base64.b64encode
        raw = encode(self._data)
        return QByteArray(raw.rstrip(b"=") if options & self.OmitTrailingEquals else raw)

    @staticmethod
    def fromBase64(base64Encoded, options=Base64Encoding):
        """Decode base64, accepting missing padding and optionally rejecting invalid input."""
        raw = _bytes(base64Encoded)
        url = options & QByteArray.Base64UrlEncoding
        alphabet = rb"A-Za-z0-9_\-" if url else rb"A-Za-z0-9+/"
        strict = options & QByteArray.AbortOnBase64DecodingErrors
        if strict:
            if not re.fullmatch(rb"[" + alphabet + rb"]*={0,2}", raw) or b"=" in raw and len(raw) % 4:
                return QByteArray()
        else:
            raw = re.sub(rb"[^" + alphabet + rb"]", b"", raw)
            if len(raw) % 4 == 1:
                raw = raw[:-1]
        try:
            return QByteArray(base64.b64decode(raw + b"=" * (-len(raw) % 4), b"-_" if url else None, validate=True))
        except ValueError:
            return QByteArray()

    def toPercentEncoding(self, exclude=b"", include=b"", percent=b"%"):
        """Encode bytes using an optional safe set, forced set and escape byte."""
        prefix = _char(percent)
        safe = set(_UNRESERVED + _bytes(exclude)) - set(_bytes(include) + prefix)
        return QByteArray(b"".join(bytes((byte,)) if byte in safe else
                                    prefix + f"{byte:02X}".encode() for byte in self._data))

    @staticmethod
    def fromPercentEncoding(input, percent=b"%"):
        """Decode escaped bytes, leaving malformed escapes as supplied."""
        raw, prefix = _bytes(input), _char(percent)
        if prefix == b"%":
            return QByteArray(unquote_to_bytes(raw))
        return QByteArray(re.sub(re.escape(prefix) + rb"([0-9a-fA-F]{2})",
                                 lambda match: bytes.fromhex(match[1].decode()), raw))

    @staticmethod
    def number(value, base=10, precision=6):
        """Format an integer in a radix or a float with a format letter."""
        if isinstance(value, float):
            fmt = base if isinstance(base, (str, bytes)) else "g"
            if isinstance(fmt, bytes):
                fmt = fmt.decode("ascii")
            return QByteArray(format(value, f".{precision if precision >= 0 else 6}{fmt}").encode())
        if not 2 <= base <= 36:
            base = 10
        number = abs(value)
        digits = bytearray()
        alphabet = b"0123456789abcdefghijklmnopqrstuvwxyz"
        while number:
            number, digit = divmod(number, base)
            digits.append(alphabet[digit])
        return QByteArray((b"-" if value < 0 else b"") + (digits[::-1] or b"0"))

    def setNum(self, value, base=10, precision=6):
        """Replace the contents with the given number and return this array."""
        self._data = self.number(value, base, precision)._data
        self._null = False
        return self

    def _integer(self, base, bits):
        raw = bytes(self).strip()
        unsigned = raw.lstrip(b"+-")
        if base == 0:
            base = 16 if unsigned.lower().startswith(b"0x") else 8 if unsigned.startswith(b"0") else 10
        if not 2 <= base <= 36 or not re.fullmatch(rb"[+-]?[0-9A-Za-z]+", raw):
            return 0, False
        try:
            value = int(raw, base)
        except ValueError:
            return 0, False
        return (value, True) if -(1 << (bits - 1)) <= value < (1 << (bits - 1)) else (0, False)

    def toInt(self, base=10):
        """Parse a signed 32-bit value, returning (value, success)."""
        return self._integer(base, 32)

    def toLong(self, base=10):
        """Parse a signed C long, returning (value, success)."""
        from struct import calcsize
        return self._integer(base, calcsize("l") * 8)

    def toDouble(self):
        """Parse a byte string as a decimal float, returning (value, success)."""
        raw = bytes(self).strip()
        if not re.fullmatch(rb"(?:[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[+-]?inf|nan)", raw, re.I):
            return 0.0, False
        value = float(raw)
        return value, not (math.isinf(value) and b"inf" not in raw.lower())
