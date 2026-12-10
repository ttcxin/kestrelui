"""Headless numeric and regular-expression input validators."""

import math
import re
from enum import IntEnum, IntFlag
from re import _compiler, _constants, _parser

from kestrelui.core._dispatch import _signal
from kestrelui._lazy import exports as _exports
from kestrelui.core.regularexpression import QRegularExpression, QRegularExpressionMatch
from kestrelui.core import QObject, Signal
from kestrelui.core.regexp import QRegExp

__getattr__, __dir__ = _exports(
    globals(), {"kestrelui.core.locale": ("QLocale",)}, wildcard=True,
)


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

    def locale(self):
        """Return a copy of the locale used to validate numbers."""
        from kestrelui.core import QLocale

        return QLocale(self.__dict__.get("_validator_locale", "C"))

    def setLocale(self, locale):
        """Set the locale used to validate numbers and notify attached editors."""
        from kestrelui.core import QLocale

        locale = QLocale(locale)
        if locale != type(self).locale(self):
            self._validator_locale = locale
            _signal(self, "changed").emit()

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
        type(self).setRange(self, bottom, self._top)

    def setTop(self, top):
        """Change the maximum acceptable integer."""
        type(self).setRange(self, self._bottom, top)

    def setRange(self, bottom, top):
        """Replace both bounds and emit changed if either bound differs."""
        bounds = int(bottom), int(top)
        if bounds != (self._bottom, self._top):
            self._bottom, self._top = bounds
            _signal(self, "changed").emit()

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
        type(self).setRange(self, bottom, self._top, self._decimals)

    def setTop(self, top):
        """Set the upper bound."""
        type(self).setRange(self, self._bottom, top, self._decimals)

    def setDecimals(self, decimals):
        """Set the maximum number of fractional digits."""
        type(self).setRange(self, self._bottom, self._top, decimals)

    def setNotation(self, notation):
        """Set whether the input may contain an exponent."""
        notation = self.Notation(notation)
        if notation != self._notation:
            self._notation = notation
            _signal(self, "notationChanged").emit(notation)
            _signal(self, "changed").emit()

    def setRange(self, bottom, top, decimals=0):
        """Replace the bounds and fractional precision."""
        old = self._bottom, self._top, self._decimals
        new = float(bottom), float(top), int(decimals)
        if old == new:
            return
        self._bottom, self._top, self._decimals = new
        signals = _signal(self, "bottomChanged"), _signal(self, "topChanged"), _signal(self, 'decimalsChanged')
        for before, after, signal in zip(old, new, signals):
            if before != after:
                signal.emit(after)
        _signal(self, "changed").emit()

    def validate(self, input, pos):
        """Classify numeric text and partial input such as an incomplete exponent."""
        scientific = self._notation == self.ScientificNotation
        pattern = _SCIENTIFIC_NUMBER if scientific else _STANDARD_NUMBER
        text = input
        locale = self.__dict__.get("_validator_locale")
        if locale is not None and (decimal := locale.decimalPoint()) != ".":
            if "." in text:
                return self.Invalid, input, pos
            text = text.replace(decimal, ".")
        match = pattern.fullmatch(text)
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

        value = float(text)
        if math.isfinite(value) and self._bottom <= value <= self._top:
            return self.Acceptable, input, pos
        if not scientific:
            limit = -self._bottom if input.startswith("-") else self._top
            if math.isfinite(limit) and len(whole) > len(str(int(max(0, limit)))):
                return self.Invalid, input, pos
        return self.Intermediate, input, pos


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
            _signal(self, "regularExpressionChanged").emit(QRegularExpression(expression))
            _signal(self, "changed").emit()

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
            _signal(self, "regExpChanged").emit(type(self).regExp(self))
            _signal(self, "changed").emit()

    def validate(self, input, pos):
        """Classify input as a full match, a viable prefix, or invalid."""
        compiled = self._regexp._compiled
        if compiled is not None:
            if self._regexp.isEmpty() or compiled.fullmatch(input):
                return self.Acceptable, input, pos
            if not input or (self._prefix is not None and self._prefix.fullmatch(input)):
                return self.Intermediate, input, pos
        return self.Invalid, input, len(input)
