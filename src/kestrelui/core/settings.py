"""Persistent application settings with registry, plist and INI backends."""

import configparser
from copy import deepcopy
from enum import IntEnum
import json
import os
from pathlib import Path
import plistlib
import re
import sys
from tempfile import NamedTemporaryFile
from threading import RLock
from urllib.parse import quote, unquote
from xml.parsers.expat import ExpatError

from ._settings_storage import RegistrySettings, decode, encode
from .application import QCoreApplication
from .events import QEvent as _QEvent
from .object import QObject as _QObject
from .paths import QDir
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
                value = decode(json.loads(value[6:-1]))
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
            encoded = "@Json(" + json.dumps(encode(value), ensure_ascii=False) + ")"
        sections.setdefault(section, []).append(f"{name}={encoded}\n")
    return "\n".join(f"[{section}]\n{''.join(entries)}" for section, entries in sections.items())


def _config_dir(system=False):
    if sys.platform == "win32":
        variable = "PROGRAMDATA" if system else "APPDATA"
        fallback = Path("C:/ProgramData") if system else Path.home() / "AppData" / "Roaming"
    elif sys.platform == "darwin":
        return (Path("/") if system else Path.home()) / "Library" / "Preferences"
    else:
        variable = "XDG_CONFIG_DIRS" if system else "XDG_CONFIG_HOME"
        fallback = Path("/etc/xdg") if system else Path.home() / ".config"
    override = os.environ.get(variable)
    if system and sys.platform not in ("win32", "darwin") and override:
        override = override.split(os.pathsep)[0]
    return Path(override) if override and Path(override).is_absolute() else fallback


def _plist_name(organization, application):
    domain = organization.lower()
    if "." not in domain:
        domain += ".com"
    bundle = ".".join(reversed(domain.split(".")))
    return re.sub(r"[^a-zA-Z0-9_.-]", "-", bundle + ("." + application if application else ""))


def _registry_name(name):
    hive, _, path = name.replace("/", "\\").partition("\\")
    if hive.upper() in {"HKEY_CURRENT_USER", "HKEY_LOCAL_MACHINE", "HKEY_CLASSES_ROOT",
                         "HKEY_USERS", "HKEY_CURRENT_CONFIG"} and path:
        return hive.upper(), path
    return None


class QSettings(_QObject):
    """Store typed settings under slash-delimited keys.

    NativeFormat selects the Windows registry, macOS property lists, or Unix
    INI files. IniFormat selects INI files on every system.
    """

    class Format(IntEnum):
        """Storage formats supported by Kestrel."""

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

    def __init__(self, *args, parent=None, **kwargs):
        if args and (args[-1] is None or isinstance(args[-1], _QObject)):
            args, parent = args[:-1], args[-1]
        super().__init__()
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
        self._registry = None
        self._legacy = None
        self._backend = "ini"
        self._scope = self.UserScope
        self._fallbacks_enabled = self._atomic_sync = True
        self._ini_codec = None
        self._fallback_locations = ()
        if len(args) == 2 and isinstance(args[1], int):
            filename, fmt = args
            self._format = self.Format(fmt)
            native = self._format == self.NativeFormat
            registry = _registry_name(os.fspath(filename)) if native and sys.platform == "win32" else None
            if registry:
                self._use_registry(*registry)
            else:
                self._path = Path(filename).expanduser().absolute()
                if native and sys.platform == "darwin":
                    self._backend = "plist"
                if native and self._path.suffix.lower() == ".json":
                    self._backend = "json"
        else:
            if len(args) == 4:
                fmt, scope, self._organization, self._application = args
            elif args and isinstance(args[0], self.Scope):
                if len(args) > 3:
                    raise TypeError("invalid QSettings arguments")
                scope, *names = args
                fmt = self._default_format
                self._organization = names[0] if names else QCoreApplication.organizationName()
                self._application = names[1] if len(names) == 2 else (
                    "" if names else QCoreApplication.applicationName())
            elif len(args) <= 2:
                fmt, scope = self._default_format, self.UserScope
                self._organization = args[0] if args else QCoreApplication.organizationName()
                self._application = args[1] if len(args) == 2 else (
                    "" if args else QCoreApplication.applicationName())
            else:
                raise TypeError("invalid QSettings arguments")
            self._format, scope = self.Format(fmt), self.Scope(scope)
            self._scope = scope
            override = self._paths.get((self._format, scope))
            system = scope == self.SystemScope
            folder = override if override is not None else _config_dir(system)
            org, app = self._organization, self._application
            name = folder / org / app if app else folder / org
            extension = ".ini" if self._format == self.IniFormat else ".conf"
            self._path = Path(str(name) + extension).absolute()
            uses_app_metadata = not args or (len(args) == 1 and isinstance(args[0], self.Scope))
            domain = QCoreApplication.organizationDomain() if uses_app_metadata else ""
            if not org and not (domain and sys.platform == "darwin" and self._format == self.NativeFormat):
                self._status = self.AccessError
                self._has_location = False
            elif self._format == self.NativeFormat:
                self._legacy = Path(str(name) + ".json").absolute()
                if sys.platform == "darwin":
                    if override is None and (old_config := os.environ.get("XDG_CONFIG_HOME")):
                        self._legacy = Path(old_config) / self._legacy.relative_to(folder.absolute())
                    self._backend = "plist"
                    self._path = (folder / (_plist_name(domain or org, app) + ".plist")).absolute()
                elif sys.platform == "win32" and override is None:
                    hive = "HKEY_LOCAL_MACHINE" if system else "HKEY_CURRENT_USER"
                    key = "\\".join(part.replace("\\", "%5C").replace("/", "%2F") for part in (org, app) if part)
                    self._use_registry(hive, "Software\\" + key)
            if self._has_location:
                locations = []
                for fallback_scope in (self.UserScope, self.SystemScope):
                    if scope == self.SystemScope and fallback_scope == self.UserScope:
                        continue
                    names = (app, "") if app else ("",)
                    locations.extend((fallback_scope, name) for name in names if (fallback_scope, name) != (scope, app))
                self._fallback_locations = tuple(locations)
        self._values = (self._read() or {}) if self._has_location else {}
        if parent is not None:
            type(self).setParent(self, parent)

    def event(self, event):
        """Flush pending settings for an update request."""
        if event.type() == _QEvent.UpdateRequest:
            type(self).sync(self)
            return True
        return super().event(event)

    def _destroy(self):
        if not self._deleted:
            if self._pending:
                type(self).sync(self)
            super()._destroy()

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

    def _use_registry(self, hive, path):
        import winreg

        self._registry = RegistrySettings(winreg, hive, path)
        self._backend = "registry"

    def _read(self):
        if self._format == self.InvalidFormat:
            self._error(self.FormatError)
            return None
        try:
            if self._registry:
                values = self._registry.read()
                self._registry_snapshot = values or {}
                if values is not None:
                    return values.copy()
            else:
                try:
                    raw = self._path.read_bytes()
                except FileNotFoundError:
                    pass
                else:
                    if self._backend == "plist" and not raw.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"{"):
                        return {key: decode(value) for key, value in plistlib.loads(raw).items()}
                    data = (self._ini_codec.toUnicode(raw) if self._backend == "ini" and self._ini_codec
                            else raw.decode("utf-8-sig"))
                    if self._backend == "json" or (self._format == self.NativeFormat
                                                   and data.lstrip().startswith("{")):
                        return self._read_json(data)
                    return _read_ini(data)
            if self._legacy and self._legacy.is_file():
                values = self._read_json(self._legacy.read_text(encoding="utf-8-sig"))
                return {self._full_key(key, grouped=False): value for key, value in values.items()}
            return {}
        except (ValueError, TypeError, AttributeError, configparser.Error, plistlib.InvalidFileException, ExpatError):
            self._error(self.FormatError)
        except OSError:
            self._error(self.AccessError)
        return None

    @staticmethod
    def _read_json(data):
        values = json.loads(data)
        if not isinstance(values, dict):
            raise ValueError("settings JSON must be an object")
        return {key: decode(value) for key, value in values.items()}

    def status(self):
        """Return the first access or format error, if any."""
        return self._status

    def format(self):
        """Return the format selected at construction."""
        return self._format

    def scope(self):
        """Return the scope selected at construction."""
        return self._scope

    def fallbacksEnabled(self):
        """Return whether lookup consults broader configuration locations."""
        return self._fallbacks_enabled

    def setFallbacksEnabled(self, enabled):
        """Enable or disable lookup outside the primary settings location."""
        self._fallbacks_enabled = bool(enabled)

    def _lookup_stores(self):
        yield self._values
        if self._fallbacks_enabled:
            for scope, application in self._fallback_locations:
                fallback = QSettings(self._format, scope, self._organization, application)
                if self._ini_codec is not None:
                    fallback._ini_codec = self._ini_codec
                    values = fallback._read() or {}
                else:
                    values = fallback._values
                if fallback._registry and self._application and not application:
                    # An app-specific registry store is nested inside the
                    # organization store. Keep its keys in the app scope.
                    app_key = self._application.replace("\\", "%5C").replace("/", "%2F").casefold()
                    prefix = app_key + "/"
                    values = {key: value for key, value in values.items() if not key.startswith(prefix)}
                yield values

    def isAtomicSyncRequired(self):
        """Return whether sync requires an atomic file replacement."""
        return self._atomic_sync

    def setAtomicSyncRequired(self, enabled):
        """Allow direct writes if atomic replacement fails and enabled is false."""
        self._atomic_sync = bool(enabled)

    def iniCodec(self):
        """Return the explicitly selected INI text codec, if any."""
        return self._ini_codec

    def setIniCodec(self, codec):
        """Select a text codec by name or QTextCodec instance for INI storage."""
        from .textcodec import QTextCodec

        if codec is not None and not isinstance(codec, QTextCodec):
            codec = QTextCodec.codecForName(codec)
            if codec is None:
                return
        self._ini_codec = codec
        if self._backend == "ini" and self._has_location and not self._pending:
            self._values = self._read() or {}

    def fileName(self):
        """Return the absolute settings file path or the registry key path."""
        return self._registry.name if self._registry else QDir.cleanPath(self._path)

    def isWritable(self):
        """Check whether the settings file or its nearest existing parent is writable."""
        if self._status == self.AccessError or self._format == self.InvalidFormat:
            return False
        if self._registry:
            return self._registry.is_writable()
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

    def _full_key(self, key, *, grouped=True):
        parts = (type(self).group(self) if grouped else "", key)
        if not self._registry:
            return _key(parts)
        full = _key(str(part).replace("\\", "/").casefold() for part in parts)
        return full[:-1] + "default" if full == "." or full.endswith("/.") else full

    def value(self, key, defaultValue=None, type=None):
        """Look up a value and optionally convert it to the requested type."""
        full = self._full_key(key)
        value = _unwrap_variant(next((values[full] for values in self._lookup_stores() if full in values), defaultValue))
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
        full = self._full_key(key)
        return any(full in values for values in self._lookup_stores())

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
        group = type(self).group(self)
        if self._registry:
            group = _key((group.replace("\\", "/").casefold(),))
        prefix = group + "/" if group else ""
        return sorted({key[len(prefix):] for values in self._lookup_stores()
                       for key in values if key.startswith(prefix)})

    def childKeys(self):
        """Return immediate setting keys in the current group."""
        return [key for key in type(self).allKeys(self) if "/" not in key]

    def childGroups(self):
        """Return immediate subgroup names in the current group."""
        return sorted({key.split("/", 1)[0] for key in type(self).allKeys(self) if "/" in key})

    def beginGroup(self, prefix):
        """Make subsequent keys relative to the named subgroup."""
        self._frames.append(["group", _key((prefix,))])

    def endGroup(self):
        """Restore the group active before the last beginGroup."""
        if self._frames and self._frames[-1][0] == "group":
            self._frames.pop()

    def beginReadArray(self, prefix):
        """Enter an array and return its recorded length."""
        count = type(self).value(self, _key((prefix, "size")), 0, type=int)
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
                type(self).setValue(self, _key((prefix, "size")), count if size < 0 else size)

    def sync(self):
        """Reload external changes and write pending modifications."""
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
        previous = self._registry_snapshot if self._registry else None
        for operation, key, value in self._pending:
            if operation == "remove":
                self._remove(values, key)
            else:
                values[key] = value
        temporary = None
        try:
            if self._registry:
                self._registry.write(values, previous)
            else:
                if self._backend == "plist":
                    data = plistlib.dumps({key: encode(value) for key, value in values.items()},
                                          fmt=plistlib.FMT_BINARY)
                elif self._backend == "json":
                    data = (json.dumps({key: encode(value) for key, value in values.items()},
                                       ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                else:
                    text = _write_ini(values)
                    data = self._ini_codec.fromUnicode(text) if self._ini_codec else text.encode("utf-8")
                self._path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with NamedTemporaryFile(dir=self._path.parent, prefix=f".{self._path.name}.",
                                            delete=False) as stream:
                        temporary = Path(stream.name)
                        stream.write(bytes(data))
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, self._path)
                except OSError:
                    if self._atomic_sync:
                        raise
                    self._path.write_bytes(bytes(data))
        except (ValueError, TypeError, OverflowError):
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
            type(self).sync(self)
