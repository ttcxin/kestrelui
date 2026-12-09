"""Deterministic Unicode collation with a small set of locale tailorings."""

import re
import unicodedata as ucd

from .locale import QLocale
from .qt import Qt

_TAILORINGS = {
    "sv": {"a\u030a": ord("z") * 4 + 1, "a\u0308": ord("z") * 4 + 2,
           "o\u0308": ord("z") * 4 + 3, "w": ord("v") * 4 + 1},
    "es": {"n\u0303": ord("n") * 4 + 1},
}
_DECIMALS = re.compile(r"\d+|\D+")


def _compare(left, right):
    return (left > right) - (left < right)


class QCollatorSortKey:
    """A snapshot of collation weights for repeated comparisons."""

    def __init__(self, other):
        self._weights = other._weights if isinstance(other, QCollatorSortKey) else other

    def compare(self, other):
        """Compare two keys produced by equivalent collator settings."""
        return _compare(self._weights, other._weights)

    def __lt__(self, other):
        if not isinstance(other, QCollatorSortKey):
            return NotImplemented
        return self.compare(other) < 0

    def swap(self, other):
        """Exchange two keys."""
        self._weights, other._weights = other._weights, self._weights


class QCollator:
    """Compare strings by base letters, accents and case with locale tailoring."""

    def __init__(self, locale=None):
        if isinstance(locale, QCollator):
            self._locale = locale.locale()
            self._numeric = locale.numericMode()
            self._case = locale.caseSensitivity()
            self._ignore_punctuation = locale.ignorePunctuation()
        else:
            self._locale = QLocale(locale)
            self._numeric = False
            self._case = Qt.CaseSensitive
            self._ignore_punctuation = False

    def locale(self):
        """Return a copy of the collation locale."""
        return QLocale(self._locale)

    def setLocale(self, locale):
        """Choose the locale used to tailor ordering."""
        self._locale = QLocale(locale)

    def numericMode(self):
        """Return whether decimal runs are compared as numbers."""
        return self._numeric

    def setNumericMode(self, enabled):
        """Enable or disable natural ordering of decimal runs."""
        self._numeric = bool(enabled)

    def caseSensitivity(self):
        """Return the case comparison mode."""
        return self._case

    def setCaseSensitivity(self, sensitivity):
        """Set whether case is used as a tiebreaker."""
        self._case = sensitivity

    def ignorePunctuation(self):
        """Return whether punctuation is ignored."""
        return self._ignore_punctuation

    def setIgnorePunctuation(self, enabled):
        """Set whether punctuation is removed before comparison."""
        self._ignore_punctuation = bool(enabled)

    def _weights(self, text):
        if self._ignore_punctuation:
            text = "".join(ch for ch in text if not ucd.category(ch).startswith("P"))
        tailoring = _TAILORINGS.get(self._locale.name().split("_")[0], {})
        primary, secondary, tertiary = [], [], []
        pieces = _DECIMALS.findall(text) if self._numeric else [text]
        for piece in pieces:
            if self._numeric and piece and piece[0].isdecimal():
                digits = "".join(str(ucd.decimal(ch)) for ch in piece).lstrip("0")
                primary.append((ord("0") * 4, len(digits), digits))
                secondary.append(())
                tertiary.append(0)
                continue
            clusters = []
            for char in ucd.normalize("NFD", piece):
                if ucd.category(char).startswith("M") and clusters:
                    clusters[-1] += char
                else:
                    clusters.append(char)
            for cluster in clusters:
                base, marks = cluster[0], cluster[1:]
                folded = base.casefold()
                tailored = tailoring.get(folded + marks)
                weights = [tailored] if tailored is not None else [ord(char) * 4 for char in folded]
                for index, weight in enumerate(weights):
                    primary.append((weight,))
                    secondary.append(tuple(map(ord, marks)) if index == 0 and tailored is None else ())
                    tertiary.append(int(base.isupper()) if self._case == Qt.CaseSensitive else 0)
        return tuple(primary), tuple(secondary), tuple(tertiary)

    def compare(self, left, right):
        """Return a negative, zero, or positive value for the ordering of two strings."""
        return _compare(self._weights(left), self._weights(right))

    def sortKey(self, text):
        """Build a reusable comparison key with the current settings."""
        return QCollatorSortKey(self._weights(text))

    def swap(self, other):
        """Exchange the locale and options of two collators."""
        previous = self.__dict__.copy()
        self.__dict__.update(other.__dict__)
        other.__dict__.update(previous)
