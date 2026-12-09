"""Read-only resources mounted from directories or ZIP archives."""

import os
from pathlib import Path
from threading import RLock
from zipfile import BadZipFile, ZipFile


def _resource_name(path):
    return os.fsdecode(path).replace("\\", "/").removeprefix(":").strip("/")


class QResource:
    """Access a packaged file by its colon-prefixed resource path."""

    _mounts = []
    _lock = RLock()

    def __init__(self, fileName="", locale=None):
        self.setFileName(fileName)

    @classmethod
    def registerResource(cls, rccFilename, mapRoot=""):
        """Mount a directory or a ZIP below the optional resource prefix."""
        path = Path(rccFilename).resolve()
        if not path.is_dir():
            try:
                with ZipFile(path):
                    pass
            except (OSError, BadZipFile):
                return False
        mount = (path, _resource_name(mapRoot), path.is_dir())
        with cls._lock:
            cls._mounts.append(mount)
        return True

    @classmethod
    def unregisterResource(cls, rccFilename, mapRoot=""):
        """Remove one registration of this source and prefix."""
        path, prefix = Path(rccFilename).resolve(), _resource_name(mapRoot)
        with cls._lock:
            for index in range(len(cls._mounts) - 1, -1, -1):
                if cls._mounts[index][:2] == (path, prefix):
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
        for root, prefix, is_dir in reversed(mounts):
            if prefix and not name.startswith(prefix + "/"):
                continue
            relative = name[len(prefix):].lstrip("/")
            try:
                if is_dir:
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
        for root, prefix, is_dir in reversed(mounts):
            if prefix and not name.startswith(prefix + "/") and name != prefix:
                if not name or prefix.startswith(name + "/"):
                    return True
                continue
            relative = name[len(prefix):].lstrip("/")
            try:
                if is_dir:
                    candidate = (root / relative).resolve()
                    if candidate.is_relative_to(root) and candidate.is_dir():
                        return True
                else:
                    with ZipFile(root) as archive:
                        directory = relative.rstrip("/") + "/" if relative else ""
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
