"""Portable filesystem and standard-location helpers."""

from enum import IntEnum, IntFlag
from fnmatch import fnmatchcase
import os
import re
from os import path as _path
from pathlib import Path
import shutil
import stat
import sys
import tempfile

from .application import QCoreApplication
from .datetime import QDateTime


def _clean_path(path, path_module):
    if not path:
        return ""
    normalized = path_module.normpath(path).replace(path_module.sep, "/")
    # POSIX permits // to name a separate namespace. Qt's local POSIX paths
    # use a single root. On Windows // is the network-share prefix.
    return "/" + normalized.lstrip("/") if path_module.sep == "/" and normalized.startswith("//") else normalized


def _same_path(left, right, path_module, platform):
    if path_module.normcase(left) == path_module.normcase(right):
        return True
    if platform == "darwin" and left.casefold() == right.casefold():
        try:
            return path_module.samefile(left, right)
        except OSError:
            pass
    return False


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
        AccessMask = 1008
        Modified = 128
        PermissionMask = 112
        TypeMask = 15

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
        LocaleAware = 64
        SortByMask = 3

    Filters = Filter
    SortFlags = SortFlag
    locals().update(Filter.__members__)
    locals().update(SortFlag.__members__)
    _search_paths = {}

    def __init__(self, path=".", nameFilter=None, sort=Name | IgnoreCase, filters=AllEntries):
        if isinstance(path, QDir):
            self._path, self._patterns, self._sort, self._filters = (
                path._path, path._patterns, path._sort, path._filters)
        else:
            self._path = QDir.cleanPath(os.fspath(path) or ".")
            self._patterns = _name_filters(nameFilter)
            self._sort, self._filters = self.SortFlags(sort), self.Filters(filters)

    def path(self):
        """Return the directory path, which may be relative."""
        return self._path

    def setPath(self, path):
        """Use a different directory path while retaining the listing filters."""
        self._path = QDir.cleanPath(os.fspath(path) or ".")

    def nameFilters(self):
        """Return a copy of the listing's filename patterns."""
        return list(self._patterns or ("*",))

    def setNameFilters(self, filters):
        """Set the filename patterns applied to directory listings."""
        self._patterns = _name_filters(filters)

    def filter(self):
        """Return the active directory entry filter."""
        return self._filters

    def setFilter(self, filters):
        """Set the entry types and attributes included in listings."""
        self._filters = self.Filters(filters)

    def sorting(self):
        """Return the sort flags used by listings."""
        return self._sort

    def setSorting(self, sort):
        """Select the default ordering used by listings."""
        self._sort = self.SortFlags(sort)

    def count(self):
        """Count the entries matching this directory's filters."""
        return len(QDir.entryList(self))

    @staticmethod
    def match(filters, fileName):
        """Test a filename against case-insensitive wildcard patterns."""
        filters = _name_filters(filters)
        return bool(filters) and _matches(fileName, filters)

    def remove(self, fileName):
        """Remove a file or link in this directory and report success."""
        try:
            os.unlink(QDir.filePath(self, fileName))
        except OSError:
            return False
        return True

    def absolutePath(self):
        """Return the absolute directory path."""
        return self.cleanPath(_path.abspath(self._path))

    def canonicalPath(self):
        """Return the resolved absolute directory path, or empty if it is missing."""
        return self.cleanPath(_path.realpath(self._path)) if self.exists() else ""

    def dirName(self):
        """Return the final component of the directory path."""
        return _path.basename(self.absolutePath())

    def isAbsolute(self):
        """Return whether this directory path begins at a root."""
        return self.isAbsolutePath(self._path)

    def isRelative(self):
        """Return whether this directory path is relative."""
        return not self.isAbsolute()

    @staticmethod
    def isAbsolutePath(path):
        """Return whether a filesystem or resource path is absolute."""
        path = os.fspath(path)
        return path.startswith(":") or _path.isabs(path)

    @staticmethod
    def isRelativePath(path):
        """Return whether a path is relative to its containing directory."""
        return not QDir.isAbsolutePath(path)

    def isRoot(self):
        """Return whether the absolute directory is a filesystem root."""
        absolute = self.absolutePath()
        return absolute == _path.dirname(absolute)

    def isReadable(self):
        """Test the directory's read access for the current process."""
        return self.exists() and os.access(self._path, os.R_OK)

    def isEmpty(self, filters=AllEntries | NoDotAndDotDot):
        """Return whether any entry matches the requested filter."""
        return not self.entryList(filters)

    def makeAbsolute(self):
        """Convert the directory path to absolute form."""
        self._path = self.absolutePath()
        return self.isAbsolute()

    def cd(self, dirName):
        """Change this object to an existing subdirectory or absolute directory."""
        path = self.filePath(dirName)
        if not os.path.isdir(path):
            return False
        self._path = path
        return True

    def cdUp(self):
        """Change this object to its parent directory."""
        return self.cd("..") if not self.isRoot() else False

    def relativeFilePath(self, fileName):
        """Return the path to a file relative to this directory."""
        if not self.isAbsolutePath(fileName):
            return self.cleanPath(fileName)
        try:
            return self.cleanPath(_path.relpath(fileName, self.absolutePath()))
        except ValueError:
            return self.cleanPath(fileName)

    def rename(self, oldName, newName):
        """Rename an entry without overwriting an existing destination."""
        old, new = self.filePath(oldName), self.filePath(newName)
        if _path.lexists(new):
            return False
        try:
            os.rename(old, new)
        except OSError:
            return False
        return True

    def rmdir(self, dirName):
        """Remove an empty directory."""
        try:
            os.rmdir(self.filePath(dirName))
        except OSError:
            return False
        return True

    def rmpath(self, dirPath):
        """Remove an empty directory and now-empty parent directories."""
        try:
            os.removedirs(self.filePath(dirPath))
        except OSError:
            return False
        return True

    def removeRecursively(self):
        """Remove the directory tree while leaving symlink targets untouched."""
        if not _path.lexists(self._path):
            return True
        try:
            if _path.islink(self._path):
                os.unlink(self._path)
            else:
                shutil.rmtree(self._path)
        except OSError:
            return False
        return True

    def swap(self, other):
        """Exchange paths, filters and sorting settings."""
        for name in ("_path", "_patterns", "_filters", "_sort"):
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    @staticmethod
    def currentPath():
        """Return the process's current working directory."""
        return QDir.cleanPath(os.getcwd())

    @staticmethod
    def setCurrent(path):
        """Set the process working directory if the target can be entered."""
        try:
            os.chdir(path)
        except OSError:
            return False
        return True

    @classmethod
    def current(cls):
        """Return the process's current working directory as a QDir."""
        return cls(cls.currentPath())

    @staticmethod
    def rootPath():
        """Return the active filesystem root path."""
        return QDir.cleanPath(_path.abspath(_path.sep))

    @classmethod
    def root(cls):
        """Return the active filesystem's root directory."""
        return cls(cls.rootPath())

    @staticmethod
    def tempPath():
        """Return the default directory for temporary files."""
        return QDir.cleanPath(tempfile.gettempdir())

    @classmethod
    def temp(cls):
        """Return the default directory for temporary files as a QDir."""
        return cls(cls.tempPath())

    @staticmethod
    def listSeparator():
        """Return the platform's path-list separator."""
        return os.pathsep

    @staticmethod
    def fromNativeSeparators(path):
        """Replace native directory separators with forward slashes."""
        return path.replace(_path.sep, "/")

    @staticmethod
    def toNativeSeparators(path):
        """Replace forward slashes with the operating system's separator."""
        return path.replace("/", _path.sep)

    @staticmethod
    def nameFiltersFromString(filters):
        """Split a set of whitespace- or semicolon-separated glob filters."""
        return list(_name_filters(filters))

    @classmethod
    def setSearchPaths(cls, prefix, paths):
        """Set ordered lookup directories for a named path prefix."""
        if not isinstance(prefix, str) or len(prefix) < 2 or not prefix.isalnum():
            return
        cls._search_paths[prefix] = list(map(os.fspath, paths))

    @classmethod
    def addSearchPath(cls, prefix, path):
        """Append one search directory to the lookup prefix."""
        if isinstance(prefix, str) and len(prefix) >= 2 and not any(c in prefix for c in ":/\\"):
            cls._search_paths.setdefault(prefix, []).append(os.fspath(path))

    @classmethod
    def searchPaths(cls, prefix):
        """Return the registered directories for a lookup prefix."""
        return cls._search_paths.get(prefix, []).copy()

    @classmethod
    def _resolve_search_path(cls, name):
        prefix, separator, tail = name.partition(":")
        if separator and prefix in cls._search_paths:
            for directory in cls._search_paths[prefix]:
                candidate = cls.cleanPath(_path.join(directory, tail.lstrip("/")))
                if _path.exists(candidate):
                    return candidate
        return name

    def filePath(self, fileName):
        """Resolve a name relative to this directory, preserving relative paths."""
        return self.cleanPath(_path.join(self._path, fileName))

    def absoluteFilePath(self, fileName):
        """Resolve a name to an absolute path in this directory."""
        return self.cleanPath(_path.abspath(self.filePath(fileName)))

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
        return _clean_path(path, _path)

    @staticmethod
    def separator():
        """Return the operating system's directory separator."""
        return _path.sep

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
        return [name for name, _ in self._listed_entries(nameFilters, filters, sort)]

    def entryInfoList(self, nameFilters=None, filters=NoFilter, sort=NoSort):
        """Return file information for the sorted matching directory entries."""
        return [info for _, info in self._listed_entries(nameFilters, filters, sort)]

    def _listed_entries(self, nameFilters, filters, sort):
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
        return entries


class QFileInfo:
    """Subset of QFileInfo for names, suffixes and local stat information."""

    def __init__(self, path="", file=None):
        self._cache = None
        self._caching = True
        self.setFile(path, file)

    def setFile(self, path, file=None):
        """Replace the path, using a file object or a directory and relative name."""
        if isinstance(path, QFileInfo):
            self._path = path._path
        elif isinstance(path, QDir):
            self._path = path.filePath(file)
        else:
            if hasattr(path, "fileName"):
                path = path.fileName()
            name = os.fspath(path).replace(_path.sep, "/")
            self._path = QDir._resolve_search_path(name)
        self.refresh()

    def refresh(self):
        """Discard cached stat information for this file."""
        self._cache = None

    def caching(self):
        """Return whether metadata queries reuse a cached filesystem snapshot."""
        return self._caching

    def setCaching(self, enabled):
        """Select whether metadata queries use a cached filesystem snapshot."""
        self._caching = bool(enabled)
        self.refresh()

    def swap(self, other):
        """Exchange the paths and cached information of two file objects."""
        for name in ("_path", "_cache", "_caching"):
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def fileName(self):
        """Return the final component of the file path."""
        return _path.basename(self._path)

    def baseName(self):
        """Return the name up to the first dot."""
        return self.fileName().partition(".")[0]

    def completeBaseName(self):
        """Return the file name with its final suffix removed."""
        name = self.fileName()
        before, dot, _ = name.rpartition(".")
        return before if dot else name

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
        return QDir.cleanPath(_path.abspath(self._path)) if self._path else ""

    def absolutePath(self):
        """Return the absolute path to the parent directory."""
        return QDir.cleanPath(_path.dirname(self.absoluteFilePath()))

    def absoluteDir(self):
        """Return the absolute directory containing the file."""
        return QDir(self.absolutePath())

    def canonicalFilePath(self):
        """Return the absolute path with symlinks resolved, or an empty path."""
        return QDir.cleanPath(_path.realpath(self._path)) if self.exists() else ""

    def canonicalPath(self):
        """Return the directory containing the canonical file path."""
        return QDir.cleanPath(_path.dirname(self.canonicalFilePath()))

    def isAbsolute(self):
        """Return whether the original path is absolute."""
        return QDir.isAbsolutePath(self._path)

    def isRelative(self):
        """Return whether the original path is relative."""
        return not self.isAbsolute()

    def makeAbsolute(self):
        """Change a relative file path to absolute form."""
        if not self._path:
            return False
        self.setFile(self.absoluteFilePath())
        return True

    def isRoot(self):
        """Return whether the file path refers to a root directory."""
        absolute = self.absoluteFilePath()
        return bool(absolute) and absolute == _path.dirname(absolute)

    def isNativePath(self):
        """Return whether the path names a host file rather than a Qt resource."""
        return not self._path.startswith(":")

    def isReadable(self):
        """Return whether the process can read the file."""
        return os.access(self._path, os.R_OK)

    def isWritable(self):
        """Return whether the process can write the file."""
        return os.access(self._path, os.W_OK)

    def isExecutable(self):
        """Return whether the process can execute or traverse the path."""
        return os.access(self._path, os.X_OK)

    def isHidden(self):
        """Return whether the file has a hidden name or a Windows hidden bit."""
        if sys.platform == "win32":
            data = self._stat()
            return bool(data and getattr(data, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN)
        name = self.fileName()
        return name.startswith(".") and name not in (".", "..")

    def isSymLink(self):
        """Return whether the path is itself a symbolic link."""
        return _path.islink(self._path)

    isSymbolicLink = isSymLink

    def symLinkTarget(self):
        """Return the absolute immediate target of a symbolic link."""
        try:
            target = os.readlink(self._path)
        except OSError:
            return ""
        return QDir.cleanPath(_path.abspath(_path.join(_path.dirname(self._path), target)))

    def permissions(self):
        """Return owner, user, group and other permission flags for the file."""
        from .file import QFileDevice

        return QFileDevice.permissions(self._path)

    def permission(self, permissions):
        """Test whether the file grants all of the requested permissions."""
        return self.permissions() & permissions == permissions

    def ownerId(self):
        """Return the numeric file owner id, or the unavailable id."""
        data = self._stat()
        return data.st_uid if data is not None and sys.platform != "win32" else 0xfffffffe

    def groupId(self):
        """Return the numeric file group id, or the unavailable id."""
        data = self._stat()
        return data.st_gid if data is not None and sys.platform != "win32" else 0xfffffffe

    def owner(self):
        """Resolve the file owner id to an account name when available."""
        try:
            import pwd

            return pwd.getpwuid(self.ownerId()).pw_name if self._stat() is not None else ""
        except (ImportError, KeyError):
            return ""

    def group(self):
        """Resolve the file group id to a group name when available."""
        try:
            import grp

            return grp.getgrgid(self.groupId()).gr_name if self._stat() is not None else ""
        except (ImportError, KeyError):
            return ""

    def path(self):
        """Return the containing directory path."""
        return QDir.cleanPath(_path.dirname(self._path) or ".")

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
        if self._caching and self._cache is not None:
            return self._cache
        try:
            data = os.stat(self._path)
        except OSError:
            return None
        if self._caching:
            self._cache = data
        return data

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

    def lastRead(self):
        """Return the last-access timestamp of the file."""
        return self.fileTime(0)

    def birthTime(self):
        """Return the file creation timestamp where the platform provides one."""
        return self.fileTime(1)

    created = birthTime

    def metadataChangeTime(self):
        """Return the file metadata change timestamp."""
        return self.fileTime(2)

    def fileTime(self, time):
        """Return the selected access, birth, metadata or modification time."""
        data = self._stat()
        if data is None:
            return QDateTime()
        if time == 1:
            value = getattr(data, "st_birthtime", data.st_ctime if sys.platform == "win32" else None)
            return QDateTime() if value is None else QDateTime.fromMSecsSinceEpoch(round(value * 1000))
        methods = {0: data.st_atime_ns, 2: data.st_ctime_ns, 3: data.st_mtime_ns}
        return QDateTime.fromMSecsSinceEpoch(methods[time] // 1_000_000) if time in methods else QDateTime()


def _name_filters(filters):
    if isinstance(filters, str):
        return tuple(pattern for pattern in re.split(r"[;\s]+", filters) if pattern)
    return tuple(filters or ())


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
        result.extend((name, QFileInfo(_path.join(path, name))) for name in dots)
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
        paths = cls._locations(type)
        return paths[0] if paths else ""

    @classmethod
    def standardLocations(cls, type):
        """Return the writable location followed by known shared locations."""
        return cls._locations(type, include_shared=True)

    @classmethod
    def _locations(cls, type, include_shared=False):
        name = sys.platform
        env = os.environ
        location = cls.StandardLocation(type)
        join = _path.join
        home = env.get("USERPROFILE") if name == "win32" else env.get("HOME")
        home = home or str(Path.home())
        app = join(QCoreApplication.organizationName(), QCoreApplication.applicationName())
        temp = tempfile.gettempdir()
        user = {
            cls.DesktopLocation: ("DESKTOP", "Desktop"),
            cls.DocumentsLocation: ("DOCUMENTS", "Documents"),
            cls.MusicLocation: ("MUSIC", "Music"),
            cls.MoviesLocation: ("VIDEOS", "Movies" if name == "darwin" else "Videos"),
            cls.PicturesLocation: ("PICTURES", "Pictures"),
            cls.DownloadLocation: ("DOWNLOAD", "Downloads"),
        }

        def absolute_env(variable, fallback):
            value = env.get(variable, "")
            return value if _path.isabs(value) else fallback

        if name == "win32":
            roaming = absolute_env("APPDATA", join(home, "AppData", "Roaming"))
            local = absolute_env("LOCALAPPDATA", join(home, "AppData", "Local"))
            system = absolute_env("PROGRAMDATA", join(_path.splitdrive(home)[0] + "/", "ProgramData"))
            root = absolute_env("SystemRoot", join(_path.splitdrive(home)[0] + "/", "Windows"))
            temp = absolute_env("TEMP", absolute_env("TMP", join(local, "Temp")))
            config, data, runtime = local, local, home
            cache = join(local, "cache")
            app_cache = join(local, app, "cache")
            fonts = join(root, "Fonts") if include_shared else ""
            applications = join(roaming, "Microsoft", "Windows", "Start Menu", "Programs")
            appdir = _path.dirname(sys.executable)
            data_paths = [system, appdir, join(appdir, "data")]
            shared = {
                cls.GenericDataLocation: data_paths,
                cls.AppDataLocation: [join(system, app), *data_paths[1:], join(appdir, "data", app)],
                cls.AppLocalDataLocation: [join(system, app), *data_paths[1:], join(appdir, "data", app)],
                cls.ConfigLocation: [join(system, app)],
                cls.AppConfigLocation: [join(system, app)],
                cls.GenericConfigLocation: [system],
            }
        elif name == "darwin":
            library = join(home, "Library")
            config = join(library, "Preferences")
            data = roaming = local = runtime = join(library, "Application Support")
            cache = join(library, "Caches")
            app_cache = join(cache, app)
            fonts, applications = join(library, "Fonts"), join(home, "Applications")
            appdir = _path.dirname(sys.executable)
            parts = appdir.split("/")
            resources = []
            if parts[-2:] == ["Contents", "MacOS"] and len(parts) >= 3 and parts[-3].lower().endswith(".app"):
                resources.append(join(_path.dirname(appdir), "Resources"))
            shared_app_data = [join("/Library/Application Support", app), *resources]
            shared = {
                cls.FontsLocation: ["/Library/Fonts", "/System/Library/Fonts"],
                cls.ApplicationsLocation: ["/Applications"],
                cls.ConfigLocation: ["/Library/Preferences"],
                cls.GenericConfigLocation: ["/Library/Preferences"],
                cls.AppConfigLocation: [join("/Library/Preferences", app)],
                cls.GenericDataLocation: ["/Library/Application Support"],
                cls.AppDataLocation: shared_app_data,
                cls.AppLocalDataLocation: shared_app_data,
                cls.CacheLocation: [join("/Library/Caches", app)],
                cls.GenericCacheLocation: ["/Library/Caches", "/System/Library/Caches"],
            }
        else:
            config = absolute_env("XDG_CONFIG_HOME", join(home, ".config"))
            data = roaming = local = absolute_env("XDG_DATA_HOME", join(home, ".local", "share"))
            cache = absolute_env("XDG_CACHE_HOME", join(home, ".cache"))
            runtime = absolute_env("XDG_RUNTIME_DIR", temp)
            app_cache = join(cache, app)
            fonts, applications = join(data, "fonts"), join(data, "applications")
            config_dirs = (env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(_path.pathsep)
            data_dirs = (env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(_path.pathsep)
            shared = {}
            for kind, dirs, suffix in (
                (cls.ConfigLocation, config_dirs, ""),
                (cls.GenericConfigLocation, config_dirs, ""),
                (cls.AppConfigLocation, config_dirs, app),
                (cls.GenericDataLocation, data_dirs, ""),
                (cls.AppDataLocation, data_dirs, app),
                (cls.AppLocalDataLocation, data_dirs, app),
                (cls.ApplicationsLocation, data_dirs, "applications"),
                (cls.FontsLocation, data_dirs, "fonts"),
            ):
                shared[kind] = [join(path, suffix) for path in dirs if _path.isabs(path)]

        if location in user:
            variable, folder = user[location]
            result = join(home, folder)
            if name not in ("win32", "darwin"):
                try:
                    lines = Path(config, "user-dirs.dirs").read_text(encoding="utf-8").splitlines()
                    for line in lines:
                        key, _, value = line.partition("=")
                        if key.strip() == f"XDG_{variable}_DIR":
                            value = value.strip().strip('"').replace("${HOME}", home).replace("$HOME", home)
                            if _path.isabs(value):
                                result = value
                                break
                except (OSError, UnicodeError):
                    pass
        else:
            result = {
                cls.HomeLocation: home,
                cls.TempLocation: temp,
                cls.ConfigLocation: join(config, app) if name == "win32" else config,
                cls.GenericConfigLocation: config,
                cls.AppConfigLocation: join(config, app),
                cls.AppDataLocation: join(roaming, app),
                cls.AppLocalDataLocation: join(local, app),
                cls.GenericDataLocation: data,
                cls.CacheLocation: app_cache,
                cls.GenericCacheLocation: cache,
                cls.RuntimeLocation: runtime,
                cls.FontsLocation: fonts,
                cls.ApplicationsLocation: applications,
            }[location]
        paths = [result, *shared.get(location, ())] if include_shared else [result]
        unique = {}
        for path in paths:
            if path:
                path = _clean_path(path, _path)
                unique.setdefault(_path.normcase(path), path)
        return list(unique.values())

    @classmethod
    def locate(cls, type, fileName, options=LocateFile):
        """Return the first matching file or directory in a standard location."""
        matches = cls.locateAll(type, fileName, options)
        return matches[0] if matches else ""

    @classmethod
    def locateAll(cls, type, fileName, options=LocateFile):
        """Return every matching file or directory in standard locations."""
        test = os.path.isdir if options & cls.LocateDirectory else os.path.isfile
        candidates = (_path.join(path, fileName) for path in cls.standardLocations(type))
        return [QDir.cleanPath(path) for path in candidates if test(path)]

    @staticmethod
    def findExecutable(executableName, paths=()):
        """Find an executable on the supplied search path or the process PATH."""
        path = shutil.which(executableName, path=os.pathsep.join(map(os.fspath, paths)) if paths else None)
        return QDir.cleanPath(_path.abspath(path)) if path else ""
