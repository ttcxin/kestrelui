"""Object lifetime helpers for PyQt5 migrations."""

from .core import delete, isDeleted as isdeleted

__all__ = ["SIP_VERSION", "array", "delete", "isdeleted", "unwrapinstance", "voidptr", "wrapinstance"]


def __getattr__(name):
    if name == "voidptr":
        from ._pointer import voidptr

        globals()[name] = voidptr
        return voidptr
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(set(globals()) | {"voidptr"})


def wrapinstance(address, type):
    """Reject wrapping a native address because KestrelUI objects are Python objects."""
    raise NotImplementedError("KestrelUI cannot wrap a native Qt pointer")


def unwrapinstance(obj):
    """Reject extracting a native address from a KestrelUI object."""
    raise NotImplementedError("KestrelUI objects have no native Qt pointer")


SIP_VERSION = 0x060708


class array:
    """Own packed doubles for supported Qt geometry and painter primitives.

    The buffer is mutable. Indexing and iteration read Python value objects
    from it. This subset never exposes or wraps Qt object addresses.
    """

    def __init__(self, type, count):
        from array import array as storage
        from operator import index

        from .core import QLineF, QPointF, QRectF
        from .gui import QPainter

        fields = {QPointF: 2, QLineF: 4, QRectF: 4, QPainter.PixmapFragment: 10}
        if type not in fields:
            raise TypeError("unsupported SIP array element type")
        count = index(count)
        if count < 0:
            raise ValueError("negative SIP array size")
        self._type = type
        self._width = fields[type]
        self._buffer = storage("d", [0.]) * (count * self._width)

    def __buffer__(self, flags):
        return memoryview(self._buffer)

    def __len__(self):
        return len(self._buffer) // self._width

    def __getitem__(self, key):
        from operator import index

        if isinstance(key, slice):
            return tuple(self[i] for i in range(*key.indices(len(self))))
        key = index(key)
        if key < 0:
            key += len(self)
        if not 0 <= key < len(self):
            raise IndexError("SIP array index out of range")
        start = key * self._width
        return self._type(*self._buffer[start:start + self._width])
