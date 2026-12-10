"""Read-only resources mounted from directories, ZIP archives, or modules."""

import os
from pathlib import Path
from struct import error as StructError, unpack_from
from threading import RLock
from zipfile import BadZipFile, ZipFile
from zlib import decompress


def _resource_name(path):
    return os.fsdecode(path).replace("\\", "/").removeprefix(":").strip("/")


class _Embedded:
    """A hashable mount whose contents are included in resource cache keys."""

    __slots__ = ("data",)

    def __init__(self, data):
        self.data = data

    def read(self, path):
        payload, compressed = self.data[path]
        return decompress(payload) if compressed else payload


    def is_directory(self, path):
        prefix = path.rstrip("/") + "/" if path else ""
        return any(name.startswith(prefix) for name in self.data)


class QResource:
    """Access a packaged file by its colon-prefixed resource path."""

    _mounts = []
    _lock = RLock()

    def __init__(self, fileName="", locale=None):
        self.setFileName(fileName)

    @classmethod
    def registerResource(cls, rccFilename, mapRoot=""):
        """Mount a Kestrel binary resource bundle, ZIP, or directory under mapRoot."""
        path = Path(os.fsdecode(rccFilename)).resolve()
        is_dir = path.is_dir()
        if not is_dir:
            try:
                with ZipFile(path):
                    pass
            except (OSError, BadZipFile):
                return False
        mount = (path, _resource_name(mapRoot), is_dir)
        with cls._lock:
            cls._mounts.append(mount)
        return True

    @classmethod
    def unregisterResource(cls, rccFilename, mapRoot=""):
        """Remove one registration of this source and prefix."""
        path, prefix = Path(os.fsdecode(rccFilename)).resolve(), _resource_name(mapRoot)
        with cls._lock:
            for index in range(len(cls._mounts) - 1, -1, -1):
                if cls._mounts[index][:2] == (path, prefix):
                    cls._mounts.pop(index)
                    return True
        return False

    @classmethod
    def _register_embedded(cls, data, token):
        with cls._lock:
            for index, (source, _, contents) in enumerate(cls._mounts):
                if source is token:
                    if contents.data is not data:
                        cls._mounts[index] = (token, "", _Embedded(data))
                    break
            else:
                cls._mounts.append((token, "", _Embedded(data)))
        return True

    @classmethod
    def _unregister_embedded(cls, token):
        with cls._lock:
            for index, (source, _, _) in enumerate(cls._mounts):
                if source is token:
                    cls._mounts.pop(index)
                    return True
        return False

    @classmethod
    def _read(cls, name):
        name = _resource_name(name)
        if ".." in name.split("/"):
            raise FileNotFoundError(name)
        with cls._lock:
            mounts = tuple(cls._mounts)
        for root, prefix, contents in reversed(mounts):
            if prefix and not name.startswith(prefix + "/"):
                continue
            relative = name[len(prefix):].lstrip("/")
            try:
                if isinstance(contents, _Embedded):
                    return contents.read(relative)
                if contents:
                    candidate = (root / relative).resolve()
                    if candidate.is_relative_to(root):
                        return candidate.read_bytes()
                else:
                    with ZipFile(root) as archive:
                        return archive.read(relative)
            except (OSError, KeyError, BadZipFile, RuntimeError):
                continue
        raise FileNotFoundError(name)

    @classmethod
    def _is_directory(cls, name):
        name = _resource_name(name)
        if ".." in name.split("/"):
            return False
        with cls._lock:
            mounts = tuple(cls._mounts)
        for root, prefix, contents in reversed(mounts):
            if prefix and not name.startswith(prefix + "/") and name != prefix:
                if not name or prefix.startswith(name + "/"):
                    return True
                continue
            relative = name[len(prefix):].lstrip("/")
            try:
                directory = relative.rstrip("/") + "/" if relative else ""
                if isinstance(contents, _Embedded):
                    if any(entry.startswith(directory) for entry in contents.data):
                        return True
                elif contents:
                    candidate = (root / relative).resolve()
                    if candidate.is_relative_to(root) and candidate.is_dir():
                        return True
                else:
                    with ZipFile(root) as archive:
                        if any(entry.startswith(directory) for entry in archive.namelist()):
                            return True
            except (OSError, BadZipFile, RuntimeError):
                continue
        return False

    def setFileName(self, fileName):
        """Select the resource to access."""
        self._name = os.fsdecode(fileName)

    def fileName(self):
        """Return the selected name."""
        return self._name

    def absoluteFilePath(self):
        """Return the colon-prefixed path."""
        return ":/" + _resource_name(self._name)

    def isValid(self):
        """Return whether the selected file can be read."""
        return self.data() is not None

    def data(self):
        """Return the resource bytes, or None if it cannot be read."""
        try:
            return self._read(self._name)
        except FileNotFoundError:
            return None

    def size(self):
        """Return the uncompressed file size in bytes."""
        return len(self.data() or b"")


def _decode_resource_data(version, tree, names, payloads):
    stride = {1: 14, 2: 22}[version]
    count, remainder = divmod(len(tree), stride)
    if not count or remainder:
        raise ValueError("incomplete resource tree")
    files = {}
    visited = set()
    pending = [(0, "")]
    while pending:
        index, prefix = pending.pop()
        if index in visited or index >= count:
            raise ValueError("invalid resource tree link")
        visited.add(index)
        offset, flags = unpack_from(">IH", tree, index * stride)
        fields = index * stride + 6
        path = prefix
        if index:
            length, = unpack_from(">H", names, offset)
            start = offset + 6
            end = start + 2 * length
            if end > len(names):
                raise ValueError("incomplete resource name")
            name = names[start:end].decode("utf-16-be")
            if not name or name in (".", "..") or any(ch in name for ch in ("/", chr(92), chr(0))):
                raise ValueError("invalid resource name")
            path += name
        if flags == 2:
            children, first = unpack_from(">II", tree, fields)
            if first + children > count:
                raise ValueError("invalid resource child range")
            parent = path + "/" if path else ""
            pending.extend((child, parent) for child in range(first + children - 1, first - 1, -1))
        elif index and flags in (0, 1):
            territory, language, start = unpack_from(">HHI", tree, fields)
            length, = unpack_from(">I", payloads, start)
            start += 4
            end = start + length
            if end > len(payloads) or (flags and length < 4):
                raise ValueError("incomplete resource payload")
            if not territory and language <= 1:
                files[path] = (payloads[start + 4 * flags:end], bool(flags))
        else:
            raise ValueError("unsupported resource flags")
    return files


_compiled_resources = {}


def qRegisterResourceData(version, tree, names, data):
    """Register resource data emitted by a Qt 5 Python resource compiler."""
    try:
        key = (version, bytes(tree), bytes(names), bytes(data))
        with QResource._lock:
            if key not in _compiled_resources:
                files = _decode_resource_data(*key)
                token = object()
                QResource._register_embedded(files, token)
                _compiled_resources[key] = token
    except (KeyError, StructError, TypeError, ValueError):
        return False
    return True


def qUnregisterResourceData(version, tree, names, data):
    """Unregister a matching compiled resource collection."""
    key = (version, bytes(tree), bytes(names), bytes(data))
    with QResource._lock:
        token = _compiled_resources.pop(key, None)
        return token is not None and QResource._unregister_embedded(token)
