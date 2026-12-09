"""Object lifetime helpers for PyQt5 migrations."""

from ._pointer import voidptr
from .core import delete, isDeleted as isdeleted

__all__ = ["delete", "isdeleted", "unwrapinstance", "voidptr", "wrapinstance"]


def wrapinstance(address, type):
    """Reject wrapping a native address because KiteUI objects are Python objects."""
    raise NotImplementedError("KiteUI cannot wrap a native Qt pointer")


def unwrapinstance(obj):
    """Reject extracting a native address from a KiteUI object."""
    raise NotImplementedError("KiteUI objects have no native Qt pointer")
