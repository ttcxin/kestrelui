"""Byte-array return helper for the core I/O classes (PyQt5 returns QByteArray)."""


def _bytearray(value):
    from .bytearray import QByteArray

    return QByteArray(value)
