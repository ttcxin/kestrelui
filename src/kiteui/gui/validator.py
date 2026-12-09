"""Headless numeric and regular-expression input validators."""

import math
import re
from enum import IntEnum, IntFlag
from re import _compiler, _constants, _parser

from kiteui.core import QObject, Signal
from kiteui.core.regexp import QRegExp


class QValidator(QObject):
    """Base class for validating and optionally correcting editor input."""

    class State(IntEnum):
        """Validity of text at its current stage of editing."""

        Invalid = 0
        Intermediate = 1
        Acceptable = 2

    Invalid = State.Invalid
    Intermediate = State.Intermediate
    Acceptable = State.Acceptable

    changed = Signal()

    def validate(self, input, pos):
        """Return a validation state, the text, and the cursor position."""
        return self.Acceptable, input, pos

    def fixup(self, input):
        """Return the supplied text without making corrections."""
        return input


def _sign_allowed(text, bottom, top):
    return not ((text.startswith("-") and bottom >= 0) or (text.startswith("+") and top < 0))


_INTEGER = re.compile(r"[+-]?[0-9]*")


class QIntValidator(QValidator):
    """Validate signed ASCII integers within inclusive bounds."""

    __slots__ = ("_bottom", "_top")

    def __init__(self, bottom=-(2**31), top=2**31 - 1, parent=None):
        if bottom is None or isinstance(bottom, QObject):
            parent, bottom = bottom, -(2**31)
        super().__init__(parent)
        self._bottom = int(bottom)
        self._top = int(top)

    def bottom(self):
        """Return the minimum acceptable integer."""
        return self._bottom

    def top(self):
        """Return the maximum acceptable integer."""
        return self._top

    def setBottom(self, bottom):
        """Change the minimum acceptable integer."""
        self.setRange(bottom, self._top)

    def setTop(self, top):
        """Change the maximum acceptable integer."""
        self.setRange(self._bottom, top)

    def setRange(self, bottom, top):
        """Replace both bounds and emit changed if either bound differs."""
        bounds = int(bottom), int(top)
        if bounds != (self._bottom, self._top):
            self._bottom, self._top = bounds
            self.changed.emit()

    def validate(self, input, pos):
        """Classify ASCII integer input while preserving the text and cursor."""
        if not _sign_allowed(input, self._bottom, self._top) or not _INTEGER.fullmatch(input):
            return self.Invalid, input, pos
        digits = input.lstrip("+-")
        if not digits:
            return self.Intermediate, input, pos

        max_digits = len(str(abs(self._bottom if input.startswith("-") else self._top)))
        significant = digits.lstrip("0")
        if len(significant) > max_digits:
            return self.Invalid, input, pos
        value = int(significant or "0") * (-1 if input.startswith("-") else 1)
        if self._bottom <= value <= self._top:
            return self.Acceptable, input, pos
        return (self.Intermediate if len(digits) <= max_digits else self.Invalid), input, pos


_MANTISSA = r"[+-]?(?P<whole>[0-9]*)(?:\.(?P<fraction>[0-9]*))?"
_STANDARD_NUMBER = re.compile(_MANTISSA)
_SCIENTIFIC_NUMBER = re.compile(_MANTISSA + r"(?:[eE](?P<exponent>[+-]?[0-9]*))?")


class QDoubleValidator(QValidator):
    """Validate ASCII decimal and scientific input within inclusive bounds."""

    __slots__ = ("_bottom", "_top", "_decimals", "_notation")

    class Notation(IntEnum):
        """Whether the input may contain an exponent."""

        StandardNotation = 0
        ScientificNotation = 1

    StandardNotation = Notation.StandardNotation
    ScientificNotation = Notation.ScientificNotation

    bottomChanged = Signal(float)
    topChanged = Signal(float)
    decimalsChanged = Signal(int)
    notationChanged = Signal(Notation)

    def __init__(self, bottom=-math.inf, top=math.inf, decimals=1000, parent=None):
        if bottom is None or isinstance(bottom, QObject):
            parent, bottom = bottom, -math.inf
        super().__init__(parent)
        self._bottom = float(bottom)
        self._top = float(top)
        self._decimals = int(decimals)
        self._notation = self.ScientificNotation

    def bottom(self):
        """Return the lower bound."""
        return self._bottom

    def top(self):
        """Return the upper bound."""
        return self._top

    def decimals(self):
        """Return the allowed number of digits after the decimal point."""
        return self._decimals

    def notation(self):
        """Return the supported notation."""
        return self._notation

    def setBottom(self, bottom):
        """Set the lower bound."""
        self.setRange(bottom, self._top, self._decimals)

    def setTop(self, top):
        """Set the upper bound."""
        self.setRange(self._bottom, top, self._decimals)

    def setDecimals(self, decimals):
        """Set the maximum number of fractional digits."""
        self.setRange(self._bottom, self._top, decimals)

    def setNotation(self, notation):
        """Set whether the input may contain an exponent."""
        notation = self.Notation(notation)
        if notation != self._notation:
            self._notation = notation
            self.notationChanged.emit(notation)
            self.changed.emit()

    def setRange(self, bottom, top, decimals=0):
        """Replace the bounds and fractional precision."""
        old = self._bottom, self._top, self._decimals
        new = float(bottom), float(top), int(decimals)
        if old == new:
            return
        self._bottom, self._top, self._decimals = new
        signals = self.bottomChanged, self.topChanged, self.decimalsChanged
        for before, after, signal in zip(old, new, signals):
            if before != after:
                signal.emit(after)
        self.changed.emit()

    def validate(self, input, pos):
        """Classify numeric text and partial input such as an incomplete exponent."""
        scientific = self._notation == self.ScientificNotation
        pattern = _SCIENTIFIC_NUMBER if scientific else _STANDARD_NUMBER
        match = pattern.fullmatch(input)
        if match is None or not _sign_allowed(input, self._bottom, self._top):
            return self.Invalid, input, pos
        whole = match["whole"]
        fraction = match["fraction"] or ""
        exponent = match["exponent"] if scientific else None
        if self._decimals >= 0 and len(fraction) > self._decimals:
            return self.Invalid, input, pos
        if not (whole or fraction):
            return (self.Intermediate if exponent is None else self.Invalid), input, pos
        if exponent in ("", "+", "-"):
            return self.Intermediate, input, pos

        value = float(input)
        if math.isfinite(value) and self._bottom <= value <= self._top:
            return self.Acceptable, input, pos
        if not scientific:
            limit = -self._bottom if input.startswith("-") else self._top
            if math.isfinite(limit) and len(whole) > len(str(int(max(0, limit)))):
                return self.Invalid, input, pos
        return self.Intermediate, input, pos


class QRegularExpressionMatch:
    """The result of searching for a regular expression in text."""

    __slots__ = ("_match",)

    def __init__(self, match=None):
        self._match = match

    def hasMatch(self):
        """Return whether the search matched the pattern."""
        return self._match is not None

    def captured(self, group=0):
        """Return the capture by index or name, or an empty string if absent."""
        if self._match is None:
            return ""
        try:
            return self._match.group(group) or ""
        except IndexError:
            return ""


class QRegularExpression:
    """A Python regular expression with flags matching the supported Qt options."""

    __slots__ = ("_pattern", "_options", "_compiled")

    class PatternOption(IntFlag):
        """Options controlling matching throughout the pattern."""

        NoPatternOption = 0
        CaseInsensitiveOption = 1
        DotMatchesEverythingOption = 2
        MultilineOption = 4

    PatternOptions = PatternOption
    NoPatternOption = PatternOption.NoPatternOption
    CaseInsensitiveOption = PatternOption.CaseInsensitiveOption
    DotMatchesEverythingOption = PatternOption.DotMatchesEverythingOption
    MultilineOption = PatternOption.MultilineOption
    # Short names also describe the supported options.
    CaseInsensitive = CaseInsensitiveOption
    MultiLine = MultilineOption
    DotMatchesEverything = DotMatchesEverythingOption

    def __init__(self, pattern="", options=PatternOption.NoPatternOption):
        if isinstance(pattern, QRegularExpression):
            options = pattern.patternOptions()
            pattern = pattern.pattern()
        self._pattern = pattern
        self._options = self.PatternOption(options)
        self._compile()

    def _compile(self):
        flags = re.NOFLAG
        for option, flag in ((self.CaseInsensitiveOption, re.IGNORECASE),
                             (self.MultilineOption, re.MULTILINE),
                             (self.DotMatchesEverythingOption, re.DOTALL)):
            if self._options & option:
                flags |= flag
        try:
            self._compiled = re.compile(self._pattern, flags)
        except (re.error, OverflowError, RecursionError):
            self._compiled = None

    def pattern(self):
        """Return the expression text."""
        return self._pattern

    def setPattern(self, pattern):
        """Replace and compile the expression text."""
        self._pattern = pattern
        self._compile()

    def patternOptions(self):
        """Return the active pattern options."""
        return self._options

    def setPatternOptions(self, options):
        """Replace the matching options and compile the expression."""
        self._options = self.PatternOption(options)
        self._compile()

    def isValid(self):
        """Return whether the pattern compiled successfully."""
        return self._compiled is not None

    def match(self, subject, offset=0):
        """Search for the first match at or after the given offset."""
        matched = None if self._compiled is None else self._compiled.search(subject, offset)
        return QRegularExpressionMatch(matched)

    def __eq__(self, other):
        if not isinstance(other, QRegularExpression):
            return NotImplemented
        return (self._pattern, self._options) == (other._pattern, other._options)


def _prefix_pattern(compiled):
    """Compile the prefixes of a regular pattern using the stdlib regex tree.

    Python re supplies full matching. For partial matching, each consuming atom
    can stop at its start, stop inside a nested atom, or consume and continue.
    Assertions and references that depend on unseen text are left to fullmatch.
    """
    if compiled is None:
        return None
    op = _constants
    tree = _parser.parse(compiled.pattern, compiled.flags)

    def branch(state, *choices):
        return _parser.SubPattern(state, [(op.BRANCH, (None, list(choices)))])

    def prefixes(sequence):
        state = sequence.state
        empty = _parser.SubPattern(state)
        tail = empty
        for atom in reversed(sequence):
            kind, value = atom
            through = _parser.SubPattern(state, [atom] + tail.data)
            if kind in (op.IN, op.LITERAL, op.NOT_LITERAL, op.ANY, op.CATEGORY):
                partial = empty
            elif kind == op.SUBPATTERN:
                group, add, remove, body = value
                partial = _parser.SubPattern(
                    state, [(kind, (group, add, remove, prefixes(body)))]
                )
            elif kind == op.BRANCH:
                partial = branch(state, *(prefixes(choice) for choice in value[1]))
            elif kind in (op.MAX_REPEAT, op.MIN_REPEAT):
                _, maximum, body = value
                if maximum == 0:
                    continue
                repeat = (kind, (0, maximum - 1 if maximum != op.MAXREPEAT else maximum, body))
                partial = _parser.SubPattern(state, [repeat] + prefixes(body).data)
            elif kind == op.AT:
                tail = through
                continue
            else:
                raise ValueError("prefix handling is unavailable for this regex operation")
            tail = branch(state, through, partial)
        return tail

    try:
        return _compiler.compile(prefixes(tree), compiled.flags)
    except (ValueError, RecursionError, OverflowError):
        return None


class QRegularExpressionValidator(QValidator):
    """Validate editor input against the entire regular expression."""

    __slots__ = ("_expression", "_prefix")

    regularExpressionChanged = Signal(QRegularExpression)

    def __init__(self, re=None, parent=None):
        if isinstance(re, QObject):
            parent, re = re, None
        super().__init__(parent)
        self._expression = QRegularExpression("" if re is None else re)
        self._prefix = _prefix_pattern(self._expression._compiled)

    def regularExpression(self):
        """Return a copy of the expression used for validation."""
        return QRegularExpression(self._expression)

    def setRegularExpression(self, re):
        """Replace the validation pattern and emit change signals."""
        expression = QRegularExpression(re)
        if expression != self._expression:
            self._expression = expression
            self._prefix = _prefix_pattern(expression._compiled)
            self.regularExpressionChanged.emit(QRegularExpression(expression))
            self.changed.emit()

    def validate(self, input, pos):
        """Require a full match, with an intermediate state for an unfinished match."""
        compiled = self._expression._compiled
        if compiled is not None:
            if not self._expression.pattern() or compiled.fullmatch(input):
                return self.Acceptable, input, pos
            if not input or (self._prefix is not None and self._prefix.fullmatch(input)):
                return self.Intermediate, input, pos
        return self.Invalid, input, len(input)


class QRegExpValidator(QValidator):
    """Validate text using a legacy QRegExp and accept viable prefixes."""

    regExpChanged = Signal(QRegExp)

    def __init__(self, rx=None, parent=None):
        if isinstance(rx, QObject):
            rx, parent = None, rx
        super().__init__(parent)
        self._regexp = QRegExp() if rx is None else QRegExp(rx)
        self._prefix = _prefix_pattern(self._regexp._compiled)

    def regExp(self):
        """Return a copy of the validation expression."""
        return QRegExp(self._regexp)

    def setRegExp(self, rx):
        """Replace the validation expression and notify observers."""
        if rx != self._regexp:
            self._regexp = QRegExp(rx)
            self._prefix = _prefix_pattern(self._regexp._compiled)
            self.regExpChanged.emit(self.regExp())
            self.changed.emit()

    def validate(self, input, pos):
        """Classify input as a full match, a viable prefix, or invalid."""
        compiled = self._regexp._compiled
        if compiled is not None:
            if self._regexp.isEmpty() or compiled.fullmatch(input):
                return self.Acceptable, input, pos
            if not input or (self._prefix is not None and self._prefix.fullmatch(input)):
                return self.Intermediate, input, pos
        return self.Invalid, input, len(input)
