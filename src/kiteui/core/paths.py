"""Portable filesystem and standard-location helpers."""

from enum import IntEnum, IntFlag
from fnmatch import fnmatchcase
import os
from pathlib import Path
import shutil
import stat
import sys

from .application import QCoreApplication
from .datetime import QDateTime
from .settings import _config_dir


class QDir:
    """Subset of QDir for path manipulation and filtered directory listings."""

    class Filter(IntFlag):
        """Control which entries appear in a directory listing."""

        Dirs = 1
        Files = 2
        Drives = 4
        AllEntries = 7
        NoSymLinks = 8
        Readable = 16
        Writable = 32
        Executable = 64
        Hidden = 256
        System = 512
        AllDirs = 1024
        CaseSensitive = 2048
        NoDot = 8192
        NoDotDot = 16384
        NoDotAndDotDot = NoDot | NoDotDot
        NoFilter = -1

    class SortFlag(IntFlag):
        """Choose a directory listing's order."""

        Name = 0
        Time = 1
        Size = 2
        Unsorted = 3
        DirsFirst = 4
        Reversed = 8
        IgnoreCase = 16
        DirsLast = 32
        Type = 128
        NoSort = -1

    Filters = Filter
    SortFlags = SortFlag
    locals().update(Filter.__members__)
    locals().update(SortFlag.__members__)

    def __init__(self, path=".", nameFilter=None, sort=Name | IgnoreCase, filters=AllEntries):
        if isinstance(path, QDir):
            self._path, self._patterns, self._sort, self._filters = (
                path._path, path._patterns, path._sort, path._filters)
        else:
            self._path = self.cleanPath(os.fspath(path) or ".")
            self._patterns = nameFilter.split() if isinstance(nameFilter, str) else nameFilter
            self._sort, self._filters = sort, filters

    def path(self):
        """Return the directory path, which may be relative."""
        return self._path

    def absolutePath(self):
        """Return the absolute directory path."""
        return self.cleanPath(os.path.abspath(self._path))

    def filePath(self, fileName):
        """Resolve a name relative to this directory, preserving relative paths."""
        return self.cleanPath(os.path.join(self._path, fileName))

    def absoluteFilePath(self, fileName):
        """Resolve a name to an absolute path in this directory."""
        return self.cleanPath(os.path.abspath(self.filePath(fileName)))

    def exists(self, name=None):
        """Test this directory or a named entry inside it."""
        return os.path.isdir(self._path) if name is None else os.path.exists(self.filePath(name))

    def mkdir(self, dirName):
        """Create one directory and report success."""
        try:
            os.mkdir(self.filePath(dirName))
        except OSError:
            return False
        return True

    def mkpath(self, dirPath):
        """Create a directory and any missing parents."""
        try:
            os.makedirs(self.filePath(dirPath), exist_ok=True)
        except OSError:
            return False
        return True

    @staticmethod
    def cleanPath(path):
        """Normalize redundant separators and dot segments without resolving symlinks."""
        path = os.fspath(path)
        return os.path.normpath(path).replace(os.sep, "/") if path else ""

    @staticmethod
    def separator():
        """Return the operating system's directory separator."""
        return os.sep

    @staticmethod
    def homePath():
        """Return the current user's home directory."""
        return QDir.cleanPath(Path.home())

    @classmethod
    def home(cls):
        """Return a directory object for the current user's home."""
        return cls(cls.homePath())

    def entryList(self, nameFilters=None, filters=NoFilter, sort=NoSort):
        """List entries matching glob patterns and filters, in the requested order."""
        if isinstance(nameFilters, int):
            nameFilters, filters, sort = None, nameFilters, filters if filters != self.NoFilter else sort
        patterns = self._patterns if nameFilters is None else nameFilters
        filters = self._filters if filters == self.NoFilter else filters
        sort = self._sort if sort == self.NoSort else sort
        entries = _entries(self._path, filters)
        entries = [(name, info) for name, info in entries
                   if (filters & self.AllDirs and info.isDir())
                   or _matches(name, patterns, filters & self.CaseSensitive)]
        name_key = str.casefold if sort & self.IgnoreCase else str
        order = sort & 3
        if sort & self.Type:
            key = lambda entry: (name_key(entry[1].suffix()), name_key(entry[0]))
        elif order == self.Time:
            key = lambda entry: (-entry[1]._mtime(), name_key(entry[0]))
        elif order == self.Size:
            key = lambda entry: (-entry[1].size(), name_key(entry[0]))
        else:
            key = lambda entry: name_key(entry[0])
        if order != self.Unsorted or sort & self.Type:
            entries.sort(key=key, reverse=bool(sort & self.Reversed))
        if sort & (self.DirsFirst | self.DirsLast):
            entries.sort(key=lambda entry: entry[1].isDir() == bool(sort & self.DirsLast))
        return [name for name, _ in entries]


class QFileInfo:
    """Subset of QFileInfo for names, suffixes and local stat information."""

    def __init__(self, path="", file=None):
        if isinstance(path, QFileInfo):
            self._path = path._path
        elif isinstance(path, QDir):
            self._path = path.filePath(file)
        else:
            self._path = os.fspath(path)

    def fileName(self):
        """Return the final component of the file path."""
        return os.path.basename(self._path)

    def baseName(self):
        """Return the name up to the first dot."""
        return self.fileName().partition(".")[0]

    def suffix(self):
        """Return the portion of the name after the last dot."""
        _, dot, suffix = self.fileName().rpartition(".")
        return suffix if dot else ""

    def completeSuffix(self):
        """Return the portion of the name after the first dot."""
        return self.fileName().partition(".")[2]

    def filePath(self):
        """Return the original file path."""
        return self._path

    def absoluteFilePath(self):
        """Return an absolute file path without following symlinks."""
        return QDir.cleanPath(os.path.abspath(self._path)) if self._path else ""

    def path(self):
        """Return the containing directory path."""
        return QDir.cleanPath(os.path.dirname(self._path) or ".")

    def dir(self):
        """Return a directory object for the containing directory."""
        return QDir(self.path())

    def isDir(self):
        """Test whether the path refers to a directory."""
        return os.path.isdir(self._path)

    def isFile(self):
        """Test whether the path refers to a regular file."""
        return os.path.isfile(self._path)

    def exists(self):
        """Test whether the path exists."""
        return os.path.exists(self._path)

    def _stat(self):
        try:
            return os.stat(self._path)
        except OSError:
            return None

    def size(self):
        """Return the size in bytes, or zero when unavailable."""
        data = self._stat()
        return data.st_size if data else 0

    def _mtime(self):
        data = self._stat()
        return data.st_mtime if data else 0

    def lastModified(self):
        """Return the local modification QDateTime, invalid when unavailable."""
        data = self._stat()
        return QDateTime.fromMSecsSinceEpoch(data.st_mtime_ns // 1_000_000) if data else QDateTime()


def _matches(name, patterns, case_sensitive=False):
    if not patterns:
        return True
    if case_sensitive:
        return any(fnmatchcase(name, pattern) for pattern in patterns)
    return any(fnmatchcase(name.casefold(), pattern.casefold()) for pattern in patterns)


def _entries(path, filters):
    result = []
    dots = [name for name, flag in ((".", QDir.NoDot), ("..", QDir.NoDotDot)) if not filters & flag]
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    data = entry.stat(follow_symlinks=False)
                    if not filters & QDir.Hidden and (entry.name.startswith(".") or
                            getattr(data, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN):
                        continue
                    if filters & QDir.NoSymLinks and entry.is_symlink():
                        continue
                    directory = entry.is_dir()
                    if directory and not filters & (QDir.Dirs | QDir.AllDirs):
                        continue
                    if not directory and not (filters & QDir.Files and entry.is_file()
                                               or filters & QDir.System and not entry.is_file()):
                        continue
                    access = ((os.R_OK if filters & QDir.Readable else 0)
                              | (os.W_OK if filters & QDir.Writable else 0)
                              | (os.X_OK if filters & QDir.Executable else 0))
                    if access and not os.access(entry.path, access):
                        continue
                    result.append((entry.name, QFileInfo(entry.path)))
                except OSError:
                    continue
    except OSError:
        return []
    if filters & (QDir.Dirs | QDir.AllDirs):
        result.extend((name, QFileInfo(os.path.join(path, name))) for name in dots)
    return result


class QStandardPaths:
    """Subset of QStandardPaths for common folders and executables."""

    class StandardLocation(IntEnum):
        """Supported platform folder identifiers."""

        DesktopLocation = 0
        DocumentsLocation = 1
        FontsLocation = 2
        ApplicationsLocation = 3
        MusicLocation = 4
        MoviesLocation = 5
        PicturesLocation = 6
        TempLocation = 7
        HomeLocation = 8
        AppLocalDataLocation = 9
        DataLocation = AppLocalDataLocation
        CacheLocation = 10
        GenericDataLocation = 11
        RuntimeLocation = 12
        ConfigLocation = 13
        DownloadLocation = 14
        GenericCacheLocation = 15
        GenericConfigLocation = 16
        AppDataLocation = 17
        AppConfigLocation = 18

    class LocateOption(IntFlag):
        """Select regular files or directories when locating names."""

        LocateFile = 0
        LocateDirectory = 1

    LocateOptions = LocateOption
    locals().update(StandardLocation.__members__)
    locals().update(LocateOption.__members__)

    @classmethod
    def writableLocation(cls, type):
        """Return the platform's preferred writable path for a location."""
        import tempfile

        location = cls.StandardLocation(type)
        home = Path.home()
        app = Path(QCoreApplication.organizationName()) / QCoreApplication.applicationName()
        config = _config_dir()
        data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
        cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
        if sys.platform == "win32":
            data = config
            local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
            cache = local / "Cache"
        elif sys.platform == "darwin":
            data = home / "Library" / "Application Support"
            local = data
            cache = home / "Library" / "Caches"
        else:
            local = data
        user = {
            cls.DesktopLocation: ("DESKTOP", "Desktop"),
            cls.DocumentsLocation: ("DOCUMENTS", "Documents"),
            cls.MusicLocation: ("MUSIC", "Music"),
            cls.MoviesLocation: ("VIDEOS", "Movies" if sys.platform == "darwin" else "Videos"),
            cls.PicturesLocation: ("PICTURES", "Pictures"),
            cls.DownloadLocation: ("DOWNLOAD", "Downloads"),
        }
        if location in user:
            variable, name = user[location]
            if sys.platform not in ("win32", "darwin"):
                variable = f"XDG_{variable}_DIR"
                try:
                    for line in (config / "user-dirs.dirs").read_text(encoding="utf-8").splitlines():
                        key, _, value = line.partition("=")
                        if key.strip() == variable:
                            value = value.strip().strip('"').replace("${HOME}", str(home)).replace("$HOME", str(home))
                            if os.path.isabs(value):
                                return QDir.cleanPath(value)
                except (OSError, UnicodeError):
                    pass
            return QDir.cleanPath(home / name)
        paths = {
            cls.HomeLocation: home,
            cls.TempLocation: tempfile.gettempdir(),
            cls.ConfigLocation: config,
            cls.GenericConfigLocation: config,
            cls.AppConfigLocation: config / app,
            cls.AppDataLocation: data / app,
            cls.AppLocalDataLocation: local / app,
            cls.GenericDataLocation: data,
            cls.CacheLocation: cache / app,
            cls.GenericCacheLocation: cache,
            cls.RuntimeLocation: os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(),
            cls.FontsLocation: home / "Library" / "Fonts" if sys.platform == "darwin" else data / "fonts",
            cls.ApplicationsLocation: home / "Applications" if sys.platform == "darwin" else data / "applications",
        }
        return QDir.cleanPath(paths[location])

    @classmethod
    def standardLocations(cls, type):
        """Return the writable location followed by known shared locations."""
        paths = [cls.writableLocation(type)]
        if sys.platform not in ("win32", "darwin"):
            app = Path(QCoreApplication.organizationName()) / QCoreApplication.applicationName()
            if type in (cls.ConfigLocation, cls.GenericConfigLocation, cls.AppConfigLocation):
                directories = os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg"
                suffix = app if type == cls.AppConfigLocation else Path()
            elif type in (cls.GenericDataLocation, cls.AppDataLocation, cls.AppLocalDataLocation,
                        cls.ApplicationsLocation, cls.FontsLocation):
                directories = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
                suffix = {cls.ApplicationsLocation: Path("applications"), cls.FontsLocation: Path("fonts"),
                          cls.GenericDataLocation: Path()}.get(type, app)
            else:
                directories, suffix = "", Path()
            paths.extend(QDir.cleanPath(Path(directory) / suffix) for directory in directories.split(os.pathsep)
                         if os.path.isabs(directory))
        return list(dict.fromkeys(paths))

    @classmethod
    def locate(cls, type, fileName, options=LocateFile):
        """Return the first matching file or directory in a standard location."""
        matches = cls.locateAll(type, fileName, options)
        return matches[0] if matches else ""

    @classmethod
    def locateAll(cls, type, fileName, options=LocateFile):
        """Return every matching file or directory in standard locations."""
        test = os.path.isdir if options & cls.LocateDirectory else os.path.isfile
        candidates = (os.path.join(path, fileName) for path in cls.standardLocations(type))
        return [QDir.cleanPath(path) for path in candidates if test(path)]

    @staticmethod
    def findExecutable(executableName, paths=()):
        """Find an executable on the supplied search path or the process PATH."""
        path = shutil.which(executableName, path=os.pathsep.join(map(os.fspath, paths)) if paths else None)
        return QDir.cleanPath(os.path.abspath(path)) if path else ""
