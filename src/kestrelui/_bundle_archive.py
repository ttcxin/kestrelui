"""Read names and small metadata records from PyInstaller archives."""

from contextlib import contextmanager
import marshal
import struct
import sys
import zlib

_MAGIC = b"MEI\x0c\x0b\x0a\x0b\x0e"
_COOKIE = struct.Struct("!8sIIII64s")
_ENTRY = struct.Struct("!IIIIBc")
_LIMIT = 32 * 1024 * 1024


def _read(file, offset, size):
    if offset < 0 or not 0 <= size <= _LIMIT:
        raise ValueError("invalid or oversized archive metadata")
    file.seek(offset)
    data = file.read(size)
    if len(data) != size:
        raise ValueError("truncated archive metadata")
    return data


def _archive_bounds(file):
    file_size = file.seek(0, 2)
    end = file_size
    while end:
        start = max(0, end - 65536)
        block = _read(file, start, end - start)
        position = block.rfind(_MAGIC)
        while position >= 0:
            cookie = start + position
            if cookie + _COOKIE.size <= file_size:
                _, size, toc_offset, toc_size, _, python_library = _COOKIE.unpack(
                    _read(file, cookie, _COOKIE.size)
                )
                archive_start = cookie + _COOKIE.size - size
                # The marker can occur inside unrelated executables or after
                # the true cookie. Require a consistent table location.
                if (archive_start >= 0 and toc_size and python_library.strip(b"\0")
                        and archive_start + toc_offset + toc_size == cookie):
                    return archive_start, toc_offset, toc_size
            position = block.rfind(_MAGIC, 0, position)
        if not start:
            return None
        end = start + len(_MAGIC) - 1
    return None


def _pyz_names(file, start, length):
    header = _read(file, start, 12)
    offset = int.from_bytes(header[8:], "big")
    if header[:4] != b"PYZ\0" or not 12 <= offset < length:
        raise ValueError("invalid PyInstaller PYZ table")
    data = _read(file, start + offset, length - offset)
    # Only the TOC is deserialized. Bytecode and executable files are never loaded.
    entries = marshal.loads(data, allow_code=False) if sys.version_info >= (3, 13) else marshal.loads(data)
    if not isinstance(entries, (dict, list)):
        raise ValueError("invalid PyInstaller PYZ entries")
    for name in dict(entries):
        if not isinstance(name, str):
            raise ValueError("invalid PyInstaller PYZ module name")
        yield name


@contextmanager
def archive_entries(path):
    """Yield (name, read_metadata) pairs, or None for a non-PyInstaller file."""
    with path.open("rb") as file:
        bounds = _archive_bounds(file)
        if bounds is None:
            yield None
            return
        start, toc_offset, toc_size = bounds
        toc = _read(file, start + toc_offset, toc_size)

        def entries():
            position = 0
            while position < len(toc):
                if position + _ENTRY.size > len(toc):
                    raise ValueError("truncated PyInstaller table entry")
                step, offset, length, expanded, compressed, kind = _ENTRY.unpack_from(toc, position)
                end = position + step
                if not position + _ENTRY.size < end <= len(toc) or offset + length > toc_offset:
                    raise ValueError("invalid PyInstaller table entry")
                name = toc[position + _ENTRY.size:end].rstrip(b"\0").decode("utf-8")
                position = end
                if kind == b"o":
                    continue
                yield name, lambda: _entry_data(file, start + offset, length, expanded, compressed)
                if kind == b"z":
                    if compressed:
                        raise ValueError("unsupported compressed PyInstaller PYZ")
                    for module in _pyz_names(file, start + offset, length):
                        yield module, None

        yield entries()


def _entry_data(file, offset, length, expanded, compressed):
    if expanded > _LIMIT:
        raise ValueError("oversized PyInstaller metadata record")
    data = _read(file, offset, length)
    if compressed:
        inflater = zlib.decompressobj()
        data = inflater.decompress(data, expanded + 1)
        if not inflater.eof:
            raise ValueError("invalid compressed PyInstaller metadata record")
    if len(data) != expanded:
        raise ValueError("invalid PyInstaller metadata size")
    return data
