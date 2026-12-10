"""Object lifetime helpers for PySide6-style code."""

from .core import delete, isDeleted as _is_deleted

__all__ = ["delete", "getCppPointer", "isValid", "wrapInstance"]


def isValid(obj):
    """Return whether a KestrelUI QObject is still alive."""
    from .core import QObject

    return isinstance(obj, QObject) and not _is_deleted(obj)


def wrapInstance(address, python_type):
    """Reject wrapping an address from the native Qt runtime."""
    raise NotImplementedError("KestrelUI cannot wrap a native Qt pointer")


def getCppPointer(obj):
    """Reject extracting an address from a Python QObject."""
    raise NotImplementedError("KestrelUI objects have no native Qt pointer")


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise NotImplementedError(f"KestrelUI does not implement shiboken6.{name}")
