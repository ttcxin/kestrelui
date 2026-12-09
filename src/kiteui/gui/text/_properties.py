"""Lookup helpers for the generated Unicode range tables."""

from bisect import bisect_right
from functools import lru_cache


def _lookup(starts, values):
    """Build a cached code-point lookup with a direct ASCII table."""
    ascii_values = tuple(values[bisect_right(starts, cp) - 1] for cp in range(128))

    @lru_cache(maxsize=4096)
    def non_ascii(cp):
        return values[bisect_right(starts, cp) - 1]

    def lookup(cp):
        return ascii_values[cp] if cp < 128 else non_ascii(cp)

    return lookup
