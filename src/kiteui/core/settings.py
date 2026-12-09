"""Persistent application settings with native JSON and INI backends."""

import configparser
from copy import deepcopy
from enum import IntEnum
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from threading import RLock
from urllib.parse import quote, unquote

from .application import QCoreApplication
from .variant import _unwrap_variant


def _key(parts):
    return "/".join(piece for part in parts for piece in str(part).split("/") if piece)


def _read_ini(text):
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",), default_section="\0")
    parser.optionxform = str
    parser.read_string(text)
    result = {}
    for section in parser.sections():
        if section == "General":
            prefix = ""
        else:
            prefix = "General" if section == "%General" else unquote(section)
        for key, value in parser.items(section):
            if value.startswith("@Json(") and value.endswith(")"):
                value = json.loads(value[6:-1])
            elif value.startswith('"') and value.endswith('"'):
                value = json.loads(value)
            elif value.startswith("@@"):
                value = value[1:]
            result[_key((prefix, unquote(key)))] = value
    return result


def _write_ini(values):
    sections = {}
    for key, value in sorted(values.items()):
        group, slash, suffix = key.partition("/")
        section = (("%General" if group == "General" else quote(group, safe=""))
                   if slash else "General")
        name = quote(suffix if slash else group, safe="/")
        if isinstance(value, str):
            literal = "@" + value if value.startswith("@") else value
            quoted = (value != value.strip()
                      or any(character in ',;="\\#' or ord(character) < 32 for character in value))
            encoded = json.dumps(value, ensure_ascii=False) if quoted else literal
        else:
            encoded = "@Json(" + json.dumps(value, ensure_ascii=False) + ")"
        sections.setdefault(section, []).append(f"{name}={encoded}\n")
    return "\n".join(f"[{section}]\n{''.join(entries)}" for section, entries in sections.items())


def _config_dir(system=False):
    if sys.platform == "win32":
        variable = "PROGRAMDATA" if system else "APPDATA"
        fallback = Path("C:/ProgramData") if system else Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        variable = "XDG_CONFIG_HOME"
        fallback = (Path("/") if system else Path.home()) / "Library" / "Preferences"
    else:
        variable = "XDG_CONFIG_DIRS" if system else "XDG_CONFIG_HOME"
        fallback = Path("/etc/xdg") if system else Path.home() / ".config"
    override = os.environ.get(variable)
    return Path(override.split(os.pathsep)[0]) if override else fallback


class QSettings:
    """Store JSON-compatible settings under slash-delimited keys.

    NativeFormat uses JSON on every platform. IniFormat uses INI sections and
    preserves typed values with a Kite-specific encoding.
    """

    class Format(IntEnum):
        """Storage formats supported by Kite."""

        NativeFormat = 0
        IniFormat = 1
        InvalidFormat = 16

    class Scope(IntEnum):
        """Choose user or system configuration paths."""

        UserScope = 0
        SystemScope = 1

    class Status(IntEnum):
        """The first storage error encountered by an instance."""

        NoError = 0
        AccessError = 1
        FormatError = 2

    NativeFormat, IniFormat, InvalidFormat = Format
    UserScope, SystemScope = Scope
    NoError, AccessError, FormatError = Status

    _default_format = NativeFormat
    _paths = {}
    _lock = RLock()

    def __init__(self, *args, **kwargs):
        if kwargs:
            if set(kwargs) <= {"organization", "application"} and len(args) <= 1:
                if args and "organization" in kwargs:
                    raise TypeError("organization specified twice")
                org = args[0] if args else kwargs.get("organization", QCoreApplication.organizationName())
                args = (org, kwargs.get("application", ""))
            elif not args and set(kwargs) == {"fileName", "format"}:
                args = (kwargs["fileName"], kwargs["format"])
            elif not args and set(kwargs) == {"format", "scope", "organization", "application"}:
                args = tuple(kwargs[name] for name in ("format", "scope", "organization", "application"))
            else:
                raise TypeError("invalid QSettings arguments")
        self._status = self.NoError
        self._has_location = True
        self._frames = []
        self._pending = []
        self._organization = self._application = ""
        if len(args) == 2 and isinstance(args[1], int):
            self._path = Path(args[0]).expanduser().absolute()
            self._format = self.Format(args[1])
        else:
            if len(args) == 4:
                fmt, scope, self._organization, self._application = args
            elif len(args) <= 2:
                fmt, scope = self._default_format, self.UserScope
                self._organization = args[0] if args else QCoreApplication.organizationName()
                self._application = args[1] if len(args) == 2 else (
                    "" if args else QCoreApplication.applicationName())
            else:
                raise TypeError("invalid QSettings arguments")
            self._format, scope = self.Format(fmt), self.Scope(scope)
            folder = self._paths.get((self._format, scope), _config_dir(scope == self.SystemScope))
            name = folder / self._organization / self._application if self._application else folder / self._organization
            extension = ".ini" if self._format == self.IniFormat else ".json"
            self._path = Path(str(name) + extension).absolute()
            if not self._organization:
                self._status = self.AccessError
                self._has_location = False
        self._values = (self._read() or {}) if self._has_location else {}

    @classmethod
    def setPath(cls, format, scope, path):
        """Override the config directory for future instances of a format and scope."""
        cls._paths[cls.Format(format), cls.Scope(scope)] = Path(path)

    @classmethod
    def setDefaultFormat(cls, format):
        """Set the storage format used by organization-based constructors."""
        cls._default_format = cls.Format(format)

    @classmethod
    def defaultFormat(cls):
        """Return the default storage format."""
        return cls._default_format

    def _error(self, status):
        if self._status == self.NoError:
            self._status = status

    def _read(self):
        if self._format == self.InvalidFormat:
            self._error(self.FormatError)
            return None
        try:
            data = self._path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return {}
        except OSError:
            self._error(self.AccessError)
            return None
        except UnicodeError:
            self._error(self.FormatError)
            return None
        try:
            if self._format == self.IniFormat:
                return _read_ini(data)
            values = json.loads(data)
            if not isinstance(values, dict):
                raise ValueError("settings JSON must be an object")
            return values
        except (ValueError, configparser.Error):
            self._error(self.FormatError)
            return None

    def status(self):
        """Return the first access or format error, if any."""
        return self._status

    def fileName(self):
        """Return the absolute settings file path."""
        return str(self._path)

    def isWritable(self):
        """Check whether the settings file or its nearest existing parent is writable."""
        if self._status == self.AccessError or self._format == self.InvalidFormat:
            return False
        path = self._path
        if path.exists():
            return path.is_file() and os.access(path, os.W_OK) and os.access(path.parent, os.W_OK | os.X_OK)
        while not path.exists() and path != path.parent:
            path = path.parent
        return path.is_dir() and os.access(path, os.W_OK | os.X_OK)

    def organizationName(self):
        """Return the organization supplied when constructing the settings."""
        return self._organization

    def applicationName(self):
        """Return the application supplied when constructing the settings."""
        return self._application

    def group(self):
        """Return the full current group, including any active array index."""
        return _key(frame[1] for frame in self._frames)

    def _full_key(self, key):
        return _key((self.group(), key))

    def value(self, key, defaultValue=None, type=None):
        """Look up a value and optionally convert it to the requested type."""
        value = _unwrap_variant(self._values.get(self._full_key(key), defaultValue))
        if value is None or type is None:
            return deepcopy(value)
        if type is bool and isinstance(value, str):
            return value.casefold() not in ("", "0", "false")
        if type is str and isinstance(value, bool):
            return "true" if value else "false"
        if type is list and not isinstance(value, (list, tuple)):
            return [value]
        return type(deepcopy(value))

    def setValue(self, key, value):
        """Set a value under the current group."""
        full = self._full_key(key)
        if full:
            value = deepcopy(_unwrap_variant(value))
            self._values[full] = value
            self._pending.append(("set", full, value))

    def contains(self, key):
        """Return whether the key exists in the current group."""
        return self._full_key(key) in self._values

    @staticmethod
    def _remove(values, key):
        for name in list(values):
            if not key or name == key or name.startswith(key + "/"):
                del values[name]

    def remove(self, key):
        """Remove a key and all its descendants relative to the current group."""
        full = self._full_key(key)
        self._remove(self._values, full)
        self._pending.append(("remove", full, None))

    def clear(self):
        """Remove every setting, regardless of the current group."""
        self._values.clear()
        self._pending.append(("remove", "", None))

    def allKeys(self):
        """Return all keys relative to the current group."""
        group = self.group()
        prefix = group + "/" if group else ""
        return sorted(key[len(prefix):] for key in self._values if key.startswith(prefix))

    def childKeys(self):
        """Return immediate setting keys in the current group."""
        return [key for key in self.allKeys() if "/" not in key]

    def childGroups(self):
        """Return immediate subgroup names in the current group."""
        return sorted({key.split("/", 1)[0] for key in self.allKeys() if "/" in key})

    def beginGroup(self, prefix):
        """Make subsequent keys relative to the named subgroup."""
        self._frames.append(["group", _key((prefix,))])

    def endGroup(self):
        """Restore the group active before the last beginGroup."""
        if self._frames and self._frames[-1][0] == "group":
            self._frames.pop()

    def beginReadArray(self, prefix):
        """Enter an array and return its recorded length."""
        count = self.value(_key((prefix, "size")), 0, type=int)
        prefix = _key((prefix,))
        self._frames.append(["array", prefix, prefix, None, 0])
        return count

    def beginWriteArray(self, prefix, size=-1):
        """Enter an array and use the explicit size or infer it from indices."""
        prefix = _key((prefix,))
        self._frames.append(["array", prefix, prefix, int(size), 0])

    def setArrayIndex(self, index):
        """Select a zero-based array index, stored using a one-based key."""
        if not self._frames or self._frames[-1][0] != "array":
            return
        frame = self._frames[-1]
        position = max(0, int(index)) + 1
        frame[1] = _key((frame[2], position))
        frame[4] = max(frame[4], position)

    def endArray(self):
        """Leave the array and write its size if it was opened for writing."""
        if self._frames and self._frames[-1][0] == "array":
            _, _, prefix, size, count = self._frames.pop()
            if size is not None:
                self.setValue(_key((prefix, "size")), count if size < 0 else size)

    def sync(self):
        """Reload external changes and atomically write pending modifications."""
        with self._lock:
            self._sync()

    def _sync(self):
        if not self._has_location:
            return
        values = self._read()
        if values is None:
            return
        if not self._pending:
            self._values = values
            return
        for operation, key, value in self._pending:
            if operation == "remove":
                self._remove(values, key)
            else:
                values[key] = value
        temporary = None
        try:
            data = (_write_ini(values) if self._format == self.IniFormat
                    else json.dumps(values, ensure_ascii=False, indent=2) + "\n")
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self._path.parent,
                                    prefix=f".{self._path.name}.", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self._path)
        except (ValueError, TypeError):
            self._error(self.FormatError)
        except OSError:
            self._error(self.AccessError)
        else:
            self._pending.clear()
            self._values = values
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    self._error(self.AccessError)

    def __del__(self):
        if getattr(self, "_pending", None):
            self.sync()
