"""Lookup helpers for the generated Unicode range tables."""

from bisect import bisect_right
from functools import lru_cache
from importlib import import_module as _import_module


def _lookup(starts, values):
    """Build a cached code-point lookup with a direct ASCII table."""
    ascii_values = tuple(values[bisect_right(starts, cp) - 1] for cp in range(128))

    @lru_cache(maxsize=4096)
    def non_ascii(cp):
        return values[bisect_right(starts, cp) - 1]

    def lookup(cp):
        return ascii_values[cp] if cp < 128 else non_ascii(cp)

    return lookup


def _deferred_lookup(table, property_name):
    """Load the generated table on the first Unicode lookup."""
    lookup = None

    def resolve(cp):
        nonlocal lookup
        if lookup is None:
            data = _import_module("._data." + table, __package__)
            lookup = _lookup(getattr(data, property_name + "_STARTS"),
                             getattr(data, property_name + "_VALUES"))
        return lookup(cp)

    return resolve
