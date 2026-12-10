"""Ordered locale and platform file variants."""

from functools import lru_cache
import os
import platform
import posixpath
import sys

from .locale import QLocale
from .object import QObject
from .resource import QResource
from .url import QUrl


@lru_cache(maxsize=1)
def _environment_selectors():
    return tuple(filter(None, os.environ.get("QT_FILE_SELECTORS", "").split(",")))


def _platform_selectors():
    if sys.platform == "win32":
        return ["windows"]
    if sys.platform == "darwin":
        return ["osx", "darwin", "mac", "macos", "unix"]
    if sys.platform.startswith("linux"):
        try:
            distribution = platform.freedesktop_os_release().get("ID")
        except OSError:
            distribution = None
        return [*([distribution] if distribution else []), "linux", "unix"]
    return [sys.platform, "unix"]


class QFileSelector(QObject):
    """Choose a file variant from nested +selector directories."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._extra = []

    def extraSelectors(self):
        """Return the application-supplied selectors in priority order."""
        return list(self._extra)

    def setExtraSelectors(self, list):
        """Set selectors that have priority over environment and system values."""
        self._extra = [str(item) for item in list]

    def allSelectors(self):
        """Return the complete selector priority list."""
        locale = QLocale().name()
        language = locale.partition("_")[0]
        automatic = [] if os.environ.get("QT_NO_BUILTIN_SELECTORS") else [
            locale, language, *_platform_selectors()]
        return list(dict.fromkeys((*self._extra, *_environment_selectors(), *automatic)))

    def select(self, filePath):
        """Find a variant of a local file or resource, preserving URL metadata."""
        if isinstance(filePath, QUrl):
            if filePath.scheme() not in ("file", "qrc"):
                return QUrl(filePath)
            local = filePath.isLocalFile()
            path = filePath.toLocalFile() if local else ":" + filePath.path()
            selected = type(self).select(self, path)
            result = QUrl(filePath)
            if selected != path:
                result.setPath(QUrl.fromLocalFile(selected).path() if local else selected[1:])
            return result
        path = os.fspath(filePath)
        is_resource = path.startswith((":/", ":\\"))
        if is_resource:
            path = path.replace("\\", "/")
        paths = posixpath if is_resource else os.path
        exists = (lambda name: QResource(name).isValid()) if is_resource else os.path.isfile
        is_dir = QResource._is_directory if is_resource else os.path.isdir
        if not exists(path):
            return path
        directory, basename = paths.split(path)
        selectors = tuple(token for token in type(self).allSelectors(self)
                          if token and token not in (".", "..") and "/" not in token and "\\" not in token)

        def find(folder, remaining):
            for index, token in enumerate(remaining):
                child = paths.join(folder, "+" + token)
                if not is_dir(child):
                    continue
                match = find(child, remaining[:index] + remaining[index + 1:])
                if match is not None:
                    return match
            candidate = paths.join(folder, basename)
            return candidate if exists(candidate) else None

        return find(directory, selectors) or path
