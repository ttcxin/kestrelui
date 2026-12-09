"""Opt-in imports under PyQt5, PySide2 and qtpy names."""

import importlib
import importlib.abc
import importlib.util
import sys
from threading import RLock

from . import __version__


QT_COMPAT_VERSION = "5.15.2"
_MODULES = {"Qt", "QtCore", "QtGui", "QtWidgets", "QtPrintSupport", "QtSvg", "QtTest", "sip", "uic"}
_SUPPORTED = {"PyQt5", "PySide2"}
_lock = RLock()


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, finder, target):
        self.finder = finder
        self.target = target

    def exec_module(self, module):
        name = module.__name__
        if self.target:
            # Returning the canonical module from create_module would cause
            # importlib to overwrite its __spec__ with the alias spec.
            module = importlib.import_module(self.target)
            sys.modules[name] = module
            if name == "PyQt5.QtWidgets" and self.finder.toolbar_origin is None:
                # Backend dispatchers inspect the first binding class in a
                # toolbar subclass's MRO. Preserve class and module identity.
                toolbar = module.QToolBar
                self.finder.toolbar_origin = toolbar, toolbar.__module__
                toolbar.__module__ = name
        else:
            module.__version__ = __version__
            if name == "qtpy":
                module.API_NAME = module.QT_API = "KiteUI"
                module.QT_VERSION = QT_COMPAT_VERSION
                module.PYQT5 = module.PYSIDE2 = False
                module.PYQT6 = module.PYSIDE6 = False
        self.finder.loaded[name] = module


class _AliasFinder(importlib.abc.MetaPathFinder):
    def __init__(self):
        self.roots = set()
        self.loaded = {}
        self.toolbar_origin = None

    def find_spec(self, fullname, path=None, target=None):
        if fullname == "sip" and "PyQt5" in self.roots:
            return importlib.util.spec_from_loader(fullname, _AliasLoader(self, "kiteui.sip"))
        root, dot, submodule = fullname.partition(".")
        if root not in self.roots:
            return None
        if not dot:
            return importlib.util.spec_from_loader(
                fullname, _AliasLoader(self, None), is_package=True)
        if root == "PyQt5" and submodule.startswith("_QOpenGLFunctions_"):
            from ._glversions import MODULES

            if submodule in MODULES:
                return importlib.util.spec_from_loader(fullname, _AliasLoader(self, "kiteui._glversions"))
        if submodule in _MODULES:
            canonical = f"kiteui.{submodule}"
            if importlib.util.find_spec(canonical) is not None:
                return importlib.util.spec_from_loader(fullname, _AliasLoader(self, canonical))
        return None


_finder = _AliasFinder()


def install(names=("PyQt5",), qtpy=True):
    """Register compatibility imports before importing the original bindings.

    Calls can extend an existing installation. PySide2 support is best effort.
    Pass qtpy=False when only the explicitly named packages should be aliased.
    """
    roots = set(names)
    unknown = roots - _SUPPORTED
    if unknown:
        raise ValueError(f"Unknown compatibility package names: {', '.join(sorted(unknown))}")
    if qtpy:
        roots.add("qtpy")
    if not roots:
        return
    with _lock:
        checked_roots = roots | {"PyQt5"}
        if "PyQt5" in roots:
            checked_roots.add("sip")
        for name, module in tuple(sys.modules.items()):
            if name.partition(".")[0] not in checked_roots:
                continue
            if name not in _finder.loaded or _finder.loaded[name] is not module:
                raise RuntimeError(
                    f"Cannot install KiteUI compatibility imports: {name} is already imported. "
                    "Enable the alias before importing the original package."
                )
        if not _finder.roots:
            from . import QtCore

            QtCore.QLibraryInfo._compat_version = QT_COMPAT_VERSION
            QtCore.QT_VERSION_STR = QT_COMPAT_VERSION
            QtCore.QT_VERSION = (5 << 16) | (15 << 8) | 2
            # Feature checks for SIP's buffer-backed primitive arrays use the
            # numeric binding version independently of the Qt runtime version.
            if sys.version_info >= (3, 12):
                QtCore.PYQT_VERSION = (5 << 16) | (15 << 8) | 7
            sys.meta_path.insert(0, _finder)
        _finder.roots.update(roots)


def uninstall():
    """Remove installed aliases and restore KiteUI's native version reporting."""
    with _lock:
        if not _finder.roots:
            return
        from . import QtCore
        from .core import QT_VERSION

        if _finder in sys.meta_path:
            sys.meta_path.remove(_finder)
        if _finder.toolbar_origin is not None:
            toolbar, module_name = _finder.toolbar_origin
            toolbar.__module__ = module_name
            _finder.toolbar_origin = None
        for name, module in _finder.loaded.items():
            if sys.modules.get(name) is module:
                del sys.modules[name]
            root, dot, child = name.partition(".")
            package = _finder.loaded.get(root)
            if dot and getattr(package, child, None) is module:
                delattr(package, child)
        _finder.loaded.clear()
        _finder.roots.clear()
        QtCore.QLibraryInfo._compat_version = None
        QtCore.QT_VERSION_STR = __version__
        QtCore.QT_VERSION = QtCore.PYQT_VERSION = QT_VERSION
