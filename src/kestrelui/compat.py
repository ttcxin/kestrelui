"""Opt-in imports under PyQt5, PySide2 and qtpy names."""

import importlib
import importlib.util
import sys
from threading import RLock

from . import __version__


QT_COMPAT_VERSION = "5.15.2"
_MODULES = {"Qt", "QtCore", "QtGui", "QtWidgets", "QtOpenGL", "QtNetwork", "QtPrintSupport", "QtSql", "QtSvg", "QtTest", "sip", "uic"}
_SUPPORTED = {"PyQt5", "PySide2"}
_lock = RLock()


class _AliasLoader:
    def __init__(self, finder, target):
        self.finder = finder
        self.target = target

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__name__
        if self.target:
            # Returning the canonical module from create_module would cause
            # importlib to overwrite its __spec__ with the alias spec.
            module = importlib.import_module(self.target)
            sys.modules[name] = module
            if name == "PyQt5.QtWidgets":
                toolbar_module = sys.modules.get("kestrelui.widgets.toolbar")
                if toolbar_module is not None:
                    toolbar = vars(toolbar_module).get("QToolBar")
                    if toolbar is not None:
                        _mark_toolbar(toolbar)
        else:
            module.__version__ = __version__
            if name == "qtpy":
                module.API_NAME = module.QT_API = "KestrelUI"
                module.QT_VERSION = QT_COMPAT_VERSION
                module.PYQT5 = module.PYSIDE2 = False
                module.PYQT6 = module.PYSIDE6 = False
        self.finder.loaded[name] = module


class _AliasFinder:
    def __init__(self):
        self.roots = set()
        self.loaded = {}
        self.toolbar_origin = None

    def find_spec(self, fullname, path=None, target=None):
        if fullname == "sip" and "PyQt5" in self.roots:
            return importlib.util.spec_from_loader(fullname, _AliasLoader(self, "kestrelui.sip"))
        root, dot, submodule = fullname.partition(".")
        if root not in self.roots:
            return None
        if not dot:
            return importlib.util.spec_from_loader(
                fullname, _AliasLoader(self, None), is_package=True)
        if root == "PyQt5" and submodule.startswith("_QOpenGLFunctions_"):
            from ._glversions import MODULES

            if submodule in MODULES:
                return importlib.util.spec_from_loader(fullname, _AliasLoader(self, "kestrelui._glversions"))
        if submodule in _MODULES:
            canonical = f"kestrelui.{submodule}"
            if importlib.util.find_spec(canonical) is not None:
                return importlib.util.spec_from_loader(fullname, _AliasLoader(self, canonical))
        return None


_finder = _AliasFinder()


def _mark_toolbar(toolbar):
    # Backend dispatchers inspect the first binding class in the MRO.
    aliased = sys.modules.get("PyQt5.QtWidgets")
    if (aliased is not None and aliased is sys.modules.get("kestrelui.QtWidgets")
            and "PyQt5" in _finder.roots and _finder.toolbar_origin is None):
        _finder.toolbar_origin = toolbar, toolbar.__module__
        toolbar.__module__ = "PyQt5.QtWidgets"


def _update_versions(enabled):
    # An alias install alone must not initialize QtCore or the core package.
    module = sys.modules.get("kestrelui.QtCore")
    setter = getattr(module, "_set_compat_versions", None)
    if setter is not None:
        setter(QT_COMPAT_VERSION if enabled else None)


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
                    f"Cannot install KestrelUI compatibility imports: {name} is already imported. "
                    "Enable the alias before importing the original package."
                )
        first_install = not _finder.roots
        _finder.roots.update(roots)
        if first_install:
            sys.meta_path.insert(0, _finder)
            _update_versions(True)


def uninstall():
    """Remove installed aliases and restore KestrelUI's native version reporting."""
    with _lock:
        if not _finder.roots:
            return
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
        _update_versions(False)
