"""Host dynamic libraries and Python-module plugins."""

import _ctypes
import ctypes
from ctypes.util import find_library
from enum import IntFlag
import glob
import importlib.util
import os
from pathlib import Path
import re
import sys
from threading import RLock

from .object import QObject


class _LoadHint(IntFlag):
    """Options that control native library symbol resolution and lifetime."""

    ResolveAllSymbolsHint = 1
    ExportExternalSymbolsHint = 2
    LoadArchiveMemberHint = 4
    PreventUnloadHint = 8
    DeepBindHint = 16


_library_pattern = re.compile(r"(?:\.dll|\.dylib|\.bundle|\.so(?:\.[0-9]+)*|\.sl(?:\.[0-9]+)*)$", re.I)
_resident_libraries = []


def _candidates(filename, version):
    directory, basename = os.path.split(filename)
    if os.path.isabs(filename) or _library_pattern.search(basename):
        yield filename
    if version and not directory:
        found = find_library(basename.removeprefix("lib"))
        if found and f".{version}" in found:
            yield found
    if sys.platform == "win32":
        yield os.path.join(directory, basename + ".dll")
    else:
        prefixed = basename if basename.startswith("lib") else "lib" + basename
        if sys.platform == "darwin":
            if version:
                yield os.path.join(directory, f"{prefixed}.{version}.dylib")
            yield os.path.join(directory, prefixed + ".dylib")
        else:
            if version:
                yield os.path.join(directory, f"{prefixed}.so.{version}")
            unversioned = os.path.join(directory, prefixed + ".so")
            yield unversioned
            if directory:
                yield from sorted(glob.glob(glob.escape(unversioned) + ".[0-9]*"), reverse=True)
    if not directory:
        found = find_library(basename.removeprefix("lib"))
        if found and (not version or f".{version}" in found):
            yield found
    yield filename


class _Resolver:
    def __get__(self, instance, owner):
        return owner._resolve_file if instance is None else instance._resolve_symbol


class QLibrary(QObject):
    """Load a host library and resolve exported symbols with ctypes."""

    LoadHint = LoadHints = _LoadHint
    locals().update(LoadHint.__members__)

    resolve = _Resolver()

    def __init__(self, fileName=None, version=None, parent=None):
        if isinstance(fileName, QObject):
            parent, fileName = fileName, None
        if isinstance(version, QObject):
            parent, version = version, None
        super().__init__(parent)
        self._name = "" if fileName is None else os.fsdecode(fileName)
        self._version = None if version is None else str(version)
        self._hints = self.LoadHints(0)
        self._library = None
        self._error = ""

    def fileName(self):
        """Return the requested name or the filename successfully loaded."""
        return self._name

    def setFileName(self, fileName):
        """Set the library to load, releasing this object's previous handle."""
        type(self).setFileNameAndVersion(self, fileName, None)

    def setFileNameAndVersion(self, fileName, version):
        """Set the library name and a version to try before unversioned names."""
        name = os.fsdecode(fileName)
        version = None if version is None else str(version)
        if (name, version) != (self._name, self._version):
            if type(self).isLoaded(self) and not type(self).unload(self):
                return
            self._name, self._version, self._error = name, version, ""

    @staticmethod
    def isLibrary(fileName):
        """Check whether the filename has a recognized native library suffix."""
        name = os.fsdecode(fileName)
        if sys.platform == "win32":
            return name.lower().endswith(".dll")
        if sys.platform == "darwin":
            return bool(re.search(r"\.(?:dylib|bundle|so(?:\.[0-9]+)*)$", name))
        return bool(re.search(r"\.(?:so|sl)(?:\.[0-9]+)*$", name))

    def loadHints(self):
        """Return the requested dynamic loader hints."""
        return self._hints

    def setLoadHints(self, hints):
        """Set hints to apply on the next load."""
        if not type(self).isLoaded(self):
            self._hints = self.LoadHints(hints)

    def isLoaded(self):
        """Return whether this loader holds a library handle."""
        return self._library is not None

    def load(self):
        """Load the named library, probing platform filenames as needed."""
        if type(self).isLoaded(self):
            return True
        if not self._name:
            self._error = "No library filename specified"
            return False
        mode = ctypes.RTLD_GLOBAL if self._hints & self.ExportExternalSymbolsHint else ctypes.RTLD_LOCAL
        if self._hints & self.DeepBindHint:
            mode |= getattr(os, "RTLD_DEEPBIND", 0)
        for candidate in dict.fromkeys(_candidates(self._name, self._version)):
            try:
                self._library = ctypes.CDLL(candidate, mode=mode)
            except (OSError, ValueError) as error:
                self._error = str(error)
            else:
                self._name, self._error = candidate, ""
                return True
        return False

    def unload(self):
        """Release this handle. Previously resolved symbols may become invalid."""
        library = self._library
        if library is None:
            return False
        if self._hints & self.PreventUnloadHint:
            _resident_libraries.append(library)
        else:
            close = _ctypes.FreeLibrary if sys.platform == "win32" else _ctypes.dlclose
            try:
                close(library._handle)
            except OSError as error:
                self._error = str(error)
                return False
        self._library, self._error = None, ""
        return True

    def errorString(self):
        """Return the latest load, unload or symbol lookup error."""
        return self._error or "Unknown error"

    def _resolve_symbol(self, symbol, restype=ctypes.c_int, argtypes=None):
        """Resolve a symbol to a ctypes pointer with an optional call signature."""
        if not type(self).load(self):
            return None
        symbol = symbol.decode() if isinstance(symbol, bytes) else symbol
        try:
            pointer = self._library[symbol]
        except (AttributeError, ValueError, TypeError) as error:
            self._error = str(error)
            return None
        pointer.restype = restype
        if argtypes is not None:
            pointer.argtypes = argtypes
        self._error = ""
        return pointer

    @staticmethod
    def _resolve_file(fileName, *args, restype=ctypes.c_int, argtypes=None):
        """Resolve a symbol from a filename and optional version, keeping it loaded."""
        if len(args) == 1:
            version, symbol = None, args[0]
        elif len(args) == 2:
            version, symbol = args
        else:
            raise TypeError("expected filename, optional version, and symbol")
        loader = QLibrary(fileName, version)
        pointer = loader.resolve(symbol, restype, argtypes)
        if pointer is not None:
            _resident_libraries.append(loader._library)
        elif loader.isLoaded():
            loader.unload()
        return pointer


_plugin_lock = RLock()
_plugins = {}
_missing = object()


class _Plugin:
    def __init__(self, module):
        self.module = module
        self.instance = _missing
        self.loaders = 0


class QPluginLoader(QObject):
    """Load a Python module exporting a callable kestrel_plugin_instance()."""

    def __init__(self, fileName=None, parent=None):
        if isinstance(fileName, QObject):
            parent, fileName = fileName, None
        super().__init__(parent)
        self._name = "" if fileName is None else os.fsdecode(fileName)
        self._loaded_path = None
        self._hints = _LoadHint.PreventUnloadHint
        self._error = ""

    def fileName(self):
        """Return the plugin's requested or resolved module path."""
        return self._name

    def setFileName(self, fileName):
        """Set the Python module path for this loader."""
        filename = os.fsdecode(fileName)
        if filename != self._name:
            if type(self).isLoaded(self):
                type(self).unload(self)
            self._name, self._error = filename, ""

    def loadHints(self):
        """Return this loader's requested load hints."""
        return self._hints

    def setLoadHints(self, hints):
        """Store QLibrary hints for API compatibility."""
        if not type(self).isLoaded(self):
            self._hints = _LoadHint(hints)

    def isLoaded(self):
        """Return whether this loader has imported a plugin."""
        return self._loaded_path is not None

    def load(self):
        """Import the selected Python file and check for the plugin factory."""
        with _plugin_lock:
            if type(self).isLoaded(self):
                return True
            if not self._name:
                self._error = "No plugin filename specified"
                return False
            path = Path(self._name).resolve()
            plugin = _plugins.get(path)
            if plugin is None:
                try:
                    name = f"_kestrel_plugin_{id(path):x}"
                    spec = importlib.util.spec_from_file_location(name, path)
                    if spec is None or spec.loader is None or path.suffix != ".py":
                        raise ImportError("expected a Python module file")
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[name] = module
                    try:
                        spec.loader.exec_module(module)
                        if not callable(getattr(module, "kestrel_plugin_instance", None)):
                            raise ImportError("missing kestrel_plugin_instance() factory")
                    except BaseException:
                        sys.modules.pop(name, None)
                        raise
                except Exception as error:
                    self._error = str(error)
                    return False
                plugin = _plugins[path] = _Plugin(module)
            plugin.loaders += 1
            self._loaded_path, self._name, self._error = path, str(path), ""
            return True

    def unload(self):
        """Release this loader and unregister the module when its last loader leaves."""
        with _plugin_lock:
            path = self._loaded_path
            if path is None:
                return False
            self._loaded_path = None
            plugin = _plugins[path]
            plugin.loaders -= 1
            if not plugin.loaders:
                del _plugins[path]
                sys.modules.pop(plugin.module.__name__, None)
            self._error = ""
            return not plugin.loaders

    def instance(self):
        """Return the cached factory result, importing the module if necessary."""
        with _plugin_lock:
            if not type(self).load(self):
                return None
            plugin = _plugins[self._loaded_path]
            if plugin.instance is _missing:
                try:
                    plugin.instance = plugin.module.kestrel_plugin_instance()
                except Exception as error:
                    self._error = str(error)
                    return None
            self._error = ""
            return plugin.instance

    def errorString(self):
        """Return the latest import or factory error."""
        return self._error or "Unknown error"

    @staticmethod
    def staticInstances():
        """Return an empty list because static native plugins are unavailable."""
        return []

    def _destroy(self):
        if type(self).isLoaded(self):
            type(self).unload(self)
        super()._destroy()
