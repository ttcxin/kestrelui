"""Integer and floating-point editors with bounded stepping."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP, localcontext

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QSize, Signal
from kestrelui.gui import QValidator
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .abstractspinbox import QAbstractSpinBox


class _NumericSpinBox(_WidgetProperties, QAbstractSpinBox):
    _property_readers = {"value": None}

    _minimum_default = 0
    _maximum_default = 99

    def __init__(self, parent=None):
        self._min = self._minimum_default
        self._max = self._maximum_default
        self._value = self._min
        self._single_step = self._cast(1)
        self._prefix = self._suffix = ""
        self._step_type = self.DefaultStepType
        super().__init__(parent)

    def setLineEdit(self, edit):
        """Install an editor with cursor bounds that protect the numeric affixes."""
        super().setLineEdit(edit)
        edit._edit_limits = self._editing_bounds

    def changeEvent(self, event):
        """Refresh the formatted entry when its effective locale changes."""
        super().changeEvent(event)
        if event.type() == QEvent.LocaleChange and self._editor is not None:
            self._sync_editor()

    def _display_locale(self):
        locale = type(self).locale(self)
        options = locale.numberOptions()
        if not type(self).isGroupSeparatorShown(self):
            options |= locale.OmitGroupSeparator
        else:
            options &= ~locale.OmitGroupSeparator
        locale.setNumberOptions(options)
        return locale

    def _number_syntax(self, number):
        try:
            return type(self).locale(self)._ascii_number(number, partial=True)
        except ValueError:
            return None

    def _editing_bounds(self, text):
        if self._special_text and text == self._special_text:
            return 0, len(text)
        return self._parts(text)

    def value(self):
        """Return the current numeric value."""
        return self._value

    def setValue(self, value):
        """Round and bound the requested value, then update the editor."""
        self._set_value(value, sync=True)

    def _set_value(self, value, *, sync):
        value = self._normalize(value)
        if isinstance(value, float) and math.isnan(value):
            return
        value = min(self._max, max(self._min, value))
        changed = value != self._value
        self._value = value
        if sync:
            self._sync_editor()
        if changed:
            text = type(self).text(self)
            _signal(self, "textChanged").emit(text)
            if _Accessible._active:
                _a11y.value(self, value)
            _signal(self, 'valueChanged')[self._cast].emit(value)
            _signal(self, 'valueChanged')[str].emit(text)
        self._request_update()

    def minimum(self):
        """Return the lower bound."""
        return self._min

    def maximum(self):
        """Return the upper bound."""
        return self._max

    def setMinimum(self, minimum):
        """Set the lower bound and raise the upper bound when needed."""
        type(self).setRange(self, minimum, max(minimum, self._max))

    def setMaximum(self, maximum):
        """Set the upper bound and lower the minimum when needed."""
        type(self).setRange(self, min(maximum, self._min), maximum)

    def setRange(self, minimum, maximum):
        """Install both bounds and clamp the current value."""
        low, high = self._normalize(minimum), self._normalize(maximum)
        self._min, self._max = low, max(low, high)
        type(self).setValue(self, self._value)
        type(self).updateGeometry(self)

    def singleStep(self):
        """Return the step used in default step mode."""
        return self._single_step

    def setSingleStep(self, step):
        """Set the default step if it is nonnegative."""
        if step >= 0:
            self._single_step = self._cast(step)

    def stepType(self):
        """Return the active step mode."""
        return self._step_type

    def setStepType(self, stepType):
        """Select fixed or adaptive decimal steps."""
        self._step_type = self.StepType(stepType)

    def prefix(self):
        """Return the text before the numerical field."""
        return self._prefix

    def setPrefix(self, prefix):
        """Set the text before ordinary values."""
        self._prefix = str(prefix)
        self._sync_editor()
        type(self).updateGeometry(self)

    def suffix(self):
        """Return the text after the numerical field."""
        return self._suffix

    def setSuffix(self, suffix):
        """Set the text after ordinary values."""
        self._suffix = str(suffix)
        self._sync_editor()
        type(self).updateGeometry(self)

    def _parts(self, text):
        start = len(self._prefix) if text.startswith(self._prefix) else 0
        end = len(text) - len(self._suffix) if self._suffix and text.endswith(self._suffix) else len(text)
        return start, max(start, end)

    def _number(self, text):
        start, end = self._parts(text)
        return text[start:end].strip()

    def cleanText(self):
        """Return the current entry without the prefix, suffix or surrounding whitespace."""
        if self._special_text and type(self).text(self) == self._special_text:
            return self._special_text
        return self._number(type(self).text(self))

    def selectAll(self):
        """Select the numeric portion while leaving the affixes intact."""
        start, end = self._parts(type(self).text(self)) if type(self).text(self) != self._special_text else (0, len(type(self).text(self)))
        type(self._editor).setSelection(self._editor, start, end - start)

    def clear(self):
        """Clear the numeric portion while retaining affixes."""
        self._editor.setText(self._prefix + self._suffix)
        self._editor.setCursorPosition(len(self._prefix))

    def _value_text(self):
        if self._special_text and self._value == self._min:
            return self._special_text
        return self._prefix + _virtual(self, "textFromValue")(self._value) + self._suffix

    def _sync_editor(self):
        formatted = self._value_text()
        if type(self).text(self) != formatted:
            type(self._editor).setText(self._editor, formatted)
            if formatted != self._special_text:
                type(self._editor).setCursorPosition(self._editor, len(formatted) - len(self._suffix))

    def validate(self, input, pos):
        """Classify the text, including range and affix handling."""
        if self._special_text and input == self._special_text:
            return QValidator.Acceptable, input, pos
        number = self._number(input)
        if self._special_text and input and self._special_text.startswith(input):
            return QValidator.Intermediate, input, pos
        if not self._syntax(number):
            return QValidator.Invalid, input, pos
        start, end = self._parts(input)
        missing_prefix = self._prefix if not start else ""
        missing_suffix = self._suffix if end == len(input) else ""
        formatted = missing_prefix + input + missing_suffix
        adjusted_pos = len(missing_prefix) + min(pos, end)
        try:
            value = _virtual(self, "valueFromText")(formatted)
        except (ValueError, OverflowError):
            return QValidator.Intermediate, formatted, adjusted_pos
        if self._min <= value <= self._max:
            state = QValidator.Acceptable
        elif (value < 0 <= self._min or value > 0 >= self._max
              or value < 0 and value < self._min or value >= 0 and value > self._max):
            state = QValidator.Invalid
        else:
            state = QValidator.Intermediate
        return state, formatted, adjusted_pos

    def _parse_entry(self, text):
        if self._special_text and text == self._special_text:
            return self._min
        return _virtual(self, "valueFromText")(text)

    def _editor_edited(self, text):
        if self._keyboard_tracking and _virtual(self, "validate")(text, len(text))[0] == QValidator.Acceptable:
            try:
                self._set_value(self._parse_entry(text), sync=False)
            except (ValueError, OverflowError):
                pass
        super()._editor_edited(text)

    def _interpret_spinbox_text(self):
        text = type(self).text(self)
        if not type(self._editor).hasAcceptableInput(self._editor):
            fixed = _virtual(self, "fixup")(text)
            if isinstance(fixed, str) and _virtual(self, "validate")(fixed, len(fixed))[0] == QValidator.Acceptable:
                text = fixed
            elif self._correction_mode != self.CorrectToNearestValue:
                self._sync_editor()
                return
        try:
            value = self._parse_entry(text)
        except (ValueError, OverflowError):
            value = self._value
        self._set_value(value, sync=True)

    def stepEnabled(self):
        """Return available directions after applying range and read-only rules."""
        if self._read_only or self._min == self._max:
            return self.StepNone
        flags = self.StepNone
        if self._wrapping or self._value < self._max:
            flags |= self.StepUpEnabled
        if self._wrapping or self._value > self._min:
            flags |= self.StepDownEnabled
        return flags

    def stepBy(self, steps):
        """Apply signed steps and wrap when starting at an endpoint."""
        if not steps or self._read_only:
            return
        self._interpret_spinbox_text()
        value = self._value
        step = self._single_step if self._step_type == self.DefaultStepType else self._adaptive(steps)
        if self._wrapping and ((steps > 0 and value == self._max) or (steps < 0 and value == self._min)):
            target = self._min if steps > 0 else self._max
        else:
            target = value + steps * step
        type(self).setValue(self, target)
        type(self).selectAll(self)

    def _adaptive(self, steps):
        magnitude = Decimal(str(abs(self._value)))
        if not magnitude or not magnitude.is_finite():
            return self._unit()
        exponent = magnitude.adjusted()
        if (self._value > 0) != (steps > 0) and magnitude == Decimal(1).scaleb(exponent):
            exponent -= 1
        return max(self._unit(), 10.0 ** (exponent - 1))

    def sizeHint(self):
        """Fit both formatted bounds and the optional special text."""
        hint = super().sizeHint()
        metrics = type(self).fontMetrics(self)
        labels = [self._prefix + _virtual(self, "textFromValue")(value) + self._suffix for value in (self._min, self._max)]
        labels.append(self._special_text)
        width = max(metrics.horizontalAdvance(text) for text in labels) + 20 + self._button_width()
        return QSize(max(hint.width(), width), hint.height())


class QSpinBox(_NumericSpinBox):
    """Edit a bounded integer in a configurable numeral base."""

    valueChanged = Signal([int], [str])
    textChanged = Signal(str)
    _cast = int

    def __init__(self, parent=None):
        self._base = 10
        super().__init__(parent)

    def displayIntegerBase(self):
        """Return the radix used to enter and display values."""
        return self._base

    def setDisplayIntegerBase(self, base):
        """Set the radix from 2 through 36."""
        self._base = base if 2 <= base <= 36 else 10
        self._sync_editor()
        type(self).updateGeometry(self)

    def textFromValue(self, value):
        """Format an integer without affixes."""
        if self._base == 10:
            return self._display_locale().toString(value)
        n = abs(value)
        alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
        out = []
        while n:
            n, digit = divmod(n, self._base)
            out.append(alphabet[digit])
        return ("-" if value < 0 else "") + ("".join(reversed(out)) or "0")

    def valueFromText(self, text):
        """Parse an integer in the current radix."""
        number = self._number(text)
        if self._base == 10:
            number = type(self).locale(self)._ascii_number(number)
        return int(number, self._base)

    def _syntax(self, number):
        if self._base == 10:
            number = self._number_syntax(number)
        if number is None or number.startswith("-") and self._min >= 0:
            return False
        digits = number[1:] if number.startswith(("+", "-")) else number
        return all(char in "0123456789abcdefghijklmnopqrstuvwxyz"[:self._base] for char in digits.lower())

    def _normalize(self, value):
        return int(value)

    def _unit(self):
        return 1

    def _adaptive(self, steps):
        return int(super()._adaptive(steps))


class QDoubleSpinBox(_NumericSpinBox):
    """Edit a bounded floating-point number at fixed decimal precision."""

    valueChanged = Signal([float], [str])
    textChanged = Signal(str)
    _cast = float
    _minimum_default = 0.0
    _maximum_default = 99.99

    def __init__(self, parent=None):
        self._decimals = 2
        self._requested_range = (self._minimum_default, self._maximum_default)
        super().__init__(parent)

    def decimals(self):
        """Return the number of fractional digits displayed and accepted."""
        return self._decimals

    def setDecimals(self, precision):
        """Set the decimal precision and re-round range and value."""
        self._decimals = max(0, min(323, int(precision)))
        type(self).setRange(self, *self._requested_range)

    def setMinimum(self, minimum):
        """Set the unrounded lower bound."""
        type(self).setRange(self, minimum, max(minimum, self._requested_range[1]))

    def setMaximum(self, maximum):
        """Set the unrounded upper bound."""
        type(self).setRange(self, min(maximum, self._requested_range[0]), maximum)

    def setRange(self, minimum, maximum):
        """Store bounds at full precision and expose their rounded values."""
        self._requested_range = (float(minimum), max(float(minimum), float(maximum)))
        super().setRange(*self._requested_range)

    def textFromValue(self, value):
        """Format a number with the configured count of fractional digits."""
        return self._display_locale().toString(float(value), "f", self._decimals)

    def valueFromText(self, text):
        """Parse a decimal number without regard to affixes."""
        return float(type(self).locale(self)._ascii_number(self._number(text)))

    def _syntax(self, number):
        number = self._number_syntax(number)
        if number is None or number.startswith("-") and self._min >= 0:
            return False
        if not re.fullmatch(r"[+-]?[0-9]*(?:\.[0-9]*)?", number):
            return False
        return "." not in number or self._decimals > 0 and len(number.partition(".")[2]) <= self._decimals

    def _normalize(self, value):
        value = float(value)
        if not math.isfinite(value):
            return value
        with localcontext() as ctx:
            ctx.prec = 330 + self._decimals
            rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-self._decimals), rounding=ROUND_HALF_UP)
        return float(rounded) or 0.0

    def _unit(self):
        return 10.0 ** -self._decimals
