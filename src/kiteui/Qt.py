"""Combined Qt namespace for applications using the legacy PyQt5.Qt module."""

from . import QtCore, QtGui, QtNetwork, QtPrintSupport, QtSql, QtSvg, QtWidgets

_modules = (QtCore, QtGui, QtWidgets, QtPrintSupport, QtSvg, QtNetwork, QtSql)
_exports = {name: module for module in _modules for name in module.__all__}
__all__ = list(_exports)


def __getattr__(name):
    """Resolve a combined export through its original compatibility module."""
    if name in _exports:
        return getattr(_exports[name], name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    """List the combined namespace for introspection."""
    return sorted(set(globals()) | _exports.keys())
