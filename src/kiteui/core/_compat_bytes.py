"""Byte-array return compatibility for the core I/O classes."""

import sys


def _bytearray(value):
    core = sys.modules[__package__]
    return getattr(core, "QByteArray", bytes)(value)
