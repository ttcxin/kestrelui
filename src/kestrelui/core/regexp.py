"""Legacy Qt pattern values backed by Python's regular expression engine."""

import re
import unicodedata
from enum import IntEnum
from functools import lru_cache

from .qt import Qt


def _wildcard(pattern, unix):
    parts = []
    cursor = 0
    while cursor < len(pattern):
        char = pattern[cursor]
        cursor += 1
        if char == "\\" and unix and cursor < len(pattern):
            parts.append(re.escape(pattern[cursor]))
            cursor += 1
        elif char == "*":
            parts.append(".*")
        elif char == "?":
            parts.append(".")
        elif char == "[":
            start = cursor + (pattern[cursor:cursor + 1] == "^")
            end = pattern.find("]", start + (pattern[start:start + 1] == "]"))
            if end < 0:
                raise ValueError("Unterminated wildcard character class")
            parts.append("[" + pattern[cursor:end].replace("\\", r"\\") + "]")
            cursor = end + 1
        else:
            parts.append(re.escape(char))
    return "".join(parts)


_TOKEN = re.compile(
    r"\\[pP]\{[^{}]*\}|\\x[0-9a-fA-F]{1,4}|\\[\s\S]"
    r"|\[(?:\^?\])?(?:\\[\s\S]|[^\]\\])*\]|\{\d*,\d*\}|\{\d+\}|\(\?[:=!]|.",
    re.S,
)
_CLASS_ESCAPE = re.compile(r"\\[pP]\{[^{}]*\}|\\x[0-9a-fA-F]{1,4}|\\[\s\S]")
_XML_ESCAPE = re.compile(r"\\[pP]\{([^{}]*)\}|\\[iIcCsSwW]")
_XML_NAME_START = (
    ":A-Z_a-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02ff"
    "\u0370-\u037d\u037f-\u1fff\u200c-\u200d\u2070-\u218f"
    "\u2c00-\u2fef\u3001-\ud7ff\uf900-\ufdcf\ufdf0-\ufffd\U00010000-\U000effff"
)
_XML_NAME_CHAR = _XML_NAME_START + r"\-\.0-9\u00b7\u0300-\u036f\u203f-\u2040"
_CATEGORIES = frozenset(
    "L Lu Ll Lt Lm Lo M Mn Mc Me N Nd Nl No P Pc Pd Ps Pe Pi Pf Po "
    "S Sm Sc Sk So Z Zs Zl Zp C Cc Cf Cs Co Cn".split()
)


def _ranges(predicate):
    parts = []
    start = None
    for point in range(0x110001):
        matches = point < 0x110000 and predicate(chr(point))
        if matches and start is None:
            start = point
        elif not matches and start is not None:
            last = "" if point - 1 == start else rf"-\U{point - 1:08x}"
            parts.append(rf"\U{start:08x}" + last)
            start = None
    return "".join(parts)


@lru_cache(maxsize=64)
def _category_ranges(categories, complement):
    """Translate Unicode general categories to a Python character class body."""
    return _ranges(lambda char: unicodedata.category(char).startswith(categories) != complement)


def _schema_escape(match, in_class=False):
    token, category = match[0], match[1]
    if category is not None:
        if category not in _CATEGORIES:
            raise ValueError("Unsupported XML Schema Unicode category or block")
        ranges = _category_ranges((category,), token[1] == "P")
        return ranges if in_class else "[" + ranges + "]"
    code = token[1]
    if code.lower() == "w":
        ranges = _category_ranges(("P", "Z", "C"), code == "w")
        return ranges if in_class else "[" + ranges + "]"
    ranges = {"i": _XML_NAME_START, "c": _XML_NAME_CHAR, "s": r" \t\r\n"}[code.lower()]
    if code.isupper() and in_class:
        # Complement the range set before merging it with the rest of the class.
        return _complement(ranges)
    return ranges if in_class else "[" + ("^" if code.isupper() else "") + ranges + "]"


@lru_cache(maxsize=3)
def _complement(ranges):
    return _ranges(re.compile("[^" + ranges + "]").fullmatch)


def _escape_token(token, schema, in_class=False):
    special = _XML_ESCAPE.fullmatch(token) if schema else None
    if special:
        return _schema_escape(special, in_class)
    if token.startswith(r"\x") and len(token) > 2:
        return re.escape(chr(int(token[2:], 16)))
    return token


def _translate(pattern, minimal, caret, schema):
    parts = []
    for match in _TOKEN.finditer(pattern):
        token = match[0]
        if token.startswith("\\"):
            parts.append(_escape_token(token, schema))
        elif token.startswith("["):
            if schema and "-[" in token:
                raise ValueError("XML Schema character class subtraction is unsupported")
            parts.append(_CLASS_ESCAPE.sub(lambda m: _escape_token(m[0], schema, True), token))
        elif schema and token == ".":
            parts.append(r"[^\r\n]")
        elif token == "^" and not schema:
            parts.append(caret)
        elif token == "$" and not schema:
            parts.append(r"\Z")
        elif schema and token in ("^", "$"):
            parts.append(re.escape(token))
        elif token in ("*", "+", "?") or token.startswith("{") and len(token) > 1:
            if token.startswith("{,"):
                token = "{0" + token[1:]
            parts.append(token + ("?" if minimal else ""))
        else:
            parts.append(token)
    return "".join(parts)


class QRegExp:
    """Copyable legacy regular expression with state from its most recent match."""

    class PatternSyntax(IntEnum):
        """Syntax used to interpret metacharacters."""

        RegExp = 0
        Wildcard = 1
        FixedString = 2
        RegExp2 = 3
        WildcardUnix = 4
        W3CXmlSchema11 = 5

    class CaretMode(IntEnum):
        """Interpretation of the start anchor in an offset search."""

        CaretAtZero = 0
        CaretAtOffset = 1
        CaretWontMatch = 2

    RegExp, Wildcard, FixedString, RegExp2, WildcardUnix, W3CXmlSchema11 = PatternSyntax
    CaretAtZero, CaretAtOffset, CaretWontMatch = CaretMode

    def __init__(self, pattern="", cs=Qt.CaseSensitive, syntax=RegExp):
        self._minimal = False
        original = pattern if isinstance(pattern, QRegExp) else None
        if original is not None:
            pattern, cs, syntax = original._pattern, original._case, original._syntax
            self._minimal = original._minimal
        self._pattern, self._case, self._syntax = pattern, cs, self.PatternSyntax(syntax)
        self._compile()
        if original is not None:
            self._match, self._length = original._match, original._length

    def _compile(self):
        self._match, self._length = None, -1
        self._error = ""
        try:
            self._compiled = self._compile_at(r"\A")
        except (re.error, ValueError, OverflowError, RecursionError) as error:
            self._compiled = None
            self._error = str(error)

    def _compile_at(self, caret):
        schema = self._syntax == self.W3CXmlSchema11
        if self._syntax == self.FixedString:
            expression = re.escape(self._pattern)
        elif self._syntax in (self.Wildcard, self.WildcardUnix):
            expression = _wildcard(self._pattern, self._syntax == self.WildcardUnix)
            if self._minimal:
                expression = _translate(expression, True, caret, False)
        else:
            expression = _translate(self._pattern, self._minimal, caret, schema)
        flags = re.NOFLAG if schema else re.DOTALL
        if self._case == Qt.CaseInsensitive:
            flags |= re.IGNORECASE
        return re.compile(expression, flags)

    def pattern(self):
        """Return the original pattern."""
        return self._pattern

    def setPattern(self, pattern):
        """Replace the pattern."""
        self._pattern = pattern
        self._compile()

    def patternSyntax(self):
        """Return the current syntax."""
        return self._syntax

    def setPatternSyntax(self, syntax):
        """Interpret the pattern in the chosen syntax."""
        self._syntax = self.PatternSyntax(syntax)
        self._compile()

    def caseSensitivity(self):
        """Return the case matching mode."""
        return self._case

    def setCaseSensitivity(self, cs):
        """Set the case matching mode."""
        self._case = cs
        self._compile()

    def isMinimal(self):
        """Return whether quantifiers prefer short matches."""
        return self._minimal

    def setMinimal(self, minimal):
        """Set the greediness of all quantifiers."""
        self._minimal = bool(minimal)
        self._compile()

    def isEmpty(self):
        """Return whether the pattern text is empty."""
        return not self._pattern

    def isValid(self):
        """Return whether the pattern compiled."""
        return self._compiled is not None

    def errorString(self):
        """Describe the compilation error, if any."""
        return self._error if self._error else "no error occurred"

    def _search_pattern(self, offset, caret_mode):
        if self._compiled is None or caret_mode == self.CaretAtZero:
            return self._compiled
        if caret_mode == self.CaretWontMatch:
            return self._compile_at("(?!)")
        return self._compile_at(rf"(?<=\A[\s\S]{{{offset}}})")

    def _remember(self, match):
        self._match = match
        self._length = -1 if match is None else match.end() - match.start()
        return -1 if match is None else match.start()

    def indexIn(self, subject, offset=0, caretMode=CaretAtZero):
        """Search forward for a match, starting at the given offset."""
        if offset < 0:
            offset += len(subject)
        if not 0 <= offset <= len(subject):
            return self._remember(None)
        compiled = self._search_pattern(offset, caretMode)
        return self._remember(None if compiled is None else compiled.search(subject, offset))

    def lastIndexIn(self, subject, offset=-1, caretMode=CaretAtZero):
        """Find the latest matching start, including overlapping matches."""
        if offset < 0:
            offset += len(subject)
        offset = min(offset, len(subject))
        if offset >= 0:
            compiled = self._search_pattern(offset, caretMode)
            if compiled is not None:
                for start in range(offset, -1, -1):
                    match = compiled.match(subject, start)
                    if match is not None:
                        return self._remember(match)
        return self._remember(None)

    def exactMatch(self, subject):
        """Return whether the whole subject matches the expression."""
        compiled = self._compiled
        match = None if compiled is None else compiled.fullmatch(subject)
        self._remember(match)
        if match is None and compiled is not None:
            from kestrelui.gui.validator import _prefix_pattern

            prefix = _prefix_pattern(compiled)
            self._remember(None if prefix is None else prefix.match(subject))
        return match is not None

    def matchedLength(self):
        """Return the length retained by the last matching operation."""
        return self._length

    def captureCount(self):
        """Return the number of explicit capture groups."""
        return 0 if self._compiled is None else self._compiled.groups

    def cap(self, nth=0):
        """Return the last captured text for the given group."""
        return self._match[nth] or "" if self._match is not None and 0 <= nth <= self.captureCount() else ""

    def capturedTexts(self):
        """Return the entire match followed by each captured group."""
        return [self.cap(nth) for nth in range(self.captureCount() + 1)]

    def pos(self, nth=0):
        """Return the start of a captured group, or -1 if absent."""
        if self._match is not None and 0 <= nth <= self.captureCount():
            return self._match.start(nth)
        return -1

    @staticmethod
    def escape(text):
        """Escape the metacharacters in a literal pattern."""
        return "".join("\\" + ch if ch in "$()*+.?[\\]^{|}" else ch for ch in text)

    def replace(self, subject, replacement):
        r"""Replace all matches, substituting \1 through \9 capture references."""
        if self._compiled is None:
            return subject
        references = re.compile(r"\\([1-9])")

        def expand(match):
            return references.sub(
                lambda ref: (match[int(ref[1])] or "") if int(ref[1]) <= match.re.groups else ref[0],
                replacement,
            )

        return self._compiled.sub(expand, subject)

    def __eq__(self, other):
        if not isinstance(other, QRegExp):
            return NotImplemented
        return (self._pattern, self._syntax, self._case, self._minimal) == (
            other._pattern, other._syntax, other._case, other._minimal
        )
