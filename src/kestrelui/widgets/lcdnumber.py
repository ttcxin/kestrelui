"""A vector seven-segment numeric display."""

from enum import IntEnum
from math import ceil, floor, isfinite

from kestrelui.core._dispatch import _signal
from kestrelui.core import QSize, Signal

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .frame import QFrame
from .style import QStyleOption, QStylePainter
from .style.kestrel._widgets_a import LCD_DISPLAY
from .widget import QWidget


def _round(value):
    if isinstance(value, int):
        return value
    return floor(value + .5) if value >= 0 else ceil(value - .5)


class QLCDNumber(_WidgetProperties, QFrame):
    """Display digits, selected letters, and punctuation in a seven-segment face."""

    _property_readers = dict.fromkeys((
        "digitCount", "mode", "segmentStyle", "smallDecimalPoint", "value",
        "intValue",
    ))

    class Mode(IntEnum):
        """Numeric base used by the display."""
        Hex = 0
        Dec = 1
        Oct = 2
        Bin = 3

    class SegmentStyle(IntEnum):
        """Treatment of the segments' outlines and interiors."""
        Outline = 0
        Filled = 1
        Flat = 2

    Hex, Dec, Oct, Bin = Mode
    Outline, Filled, Flat = SegmentStyle
    overflow = Signal()

    def __init__(self, numDigits=5, parent=None):
        if numDigits is None or isinstance(numDigits, QWidget):
            parent, numDigits = numDigits, 5
        super().__init__(parent)
        self._digits = 5
        self._mode = self.Dec
        self._segment_style = self.Filled
        self._small_point = False
        self._inline_point = False
        self._number = 0
        self._input = 0
        self._display_text = "0"
        type(self).setDigitCount(self, numDigits)

    def digitCount(self):
        """Return the number of digit positions."""
        return self._digits

    def setDigitCount(self, numDigits):
        """Set the number of digit positions, up to 99."""
        self._digits = max(0, min(99, int(numDigits)))
        self._refresh_display()
        type(self).updateGeometry(self)

    def mode(self):
        """Return the displayed number base."""
        return self._mode

    def setMode(self, mode):
        """Set the display's base and reformat its current value."""
        self._mode = self.Mode(mode)
        type(self).display(self, self._number)

    def setHexMode(self):
        """Use hexadecimal mode."""
        type(self).setMode(self, self.Hex)

    def setDecMode(self):
        """Use decimal mode."""
        type(self).setMode(self, self.Dec)

    def setOctMode(self):
        """Use octal mode."""
        type(self).setMode(self, self.Oct)

    def setBinMode(self):
        """Use binary mode."""
        type(self).setMode(self, self.Bin)

    def segmentStyle(self):
        """Return the segment rendering style."""
        return self._segment_style

    def setSegmentStyle(self, style):
        """Choose outlined, filled, or flat segments."""
        self._segment_style = self.SegmentStyle(style)
        self._request_update()

    def smallDecimalPoint(self):
        """Return whether numeric decimal points sit between digits."""
        return self._small_point

    def setSmallDecimalPoint(self, enabled):
        """Set whether numeric decimal points occupy digit positions."""
        self._small_point = bool(enabled)
        self._refresh_display()

    def value(self):
        """Return the displayed number, or zero for nonnumeric text."""
        return float(self._number)

    def intValue(self):
        """Return the nearest integer to the displayed number."""
        return _round(self._number) if isfinite(self._number) else 0

    def _format(self, number):
        if isinstance(number, str):
            return number
        if self._mode != self.Dec:
            if not isfinite(number):
                return str(number)
            return format(_round(number), {self.Hex: "x", self.Oct: "o", self.Bin: "b"}[self._mode])
        if isinstance(number, int):
            return str(int(number))
        for precision in range(15, 0, -1):
            text = format(number, f".{precision}g")
            text = text.replace("e+", "e")
            if self._fits(text, self._small_point):
                return text
        return text

    def _fits(self, text, inline):
        return len(text.replace(".", "") if inline else text) <= self._digits

    def checkOverflow(self, num):
        """Return whether a number would exceed the available digit positions."""
        if isinstance(num, int):
            base = {self.Dec: 10, self.Hex: 16, self.Oct: 8, self.Bin: 2}[self._mode]
            return abs(num) >= base ** max(0, self._digits - (num < 0)) or self._digits == 0
        return not self._fits(self._format(num), self._small_point and not isinstance(num, str))

    def _refresh_display(self):
        text = self._format(self._input)
        self._inline_point = self._small_point and not isinstance(self._input, str)
        if self._fits(text, self._inline_point):
            self._display_text = text
        else:
            self._display_text = text[-self._digits:] if self._digits else ""
        self._request_update()

    def display(self, value):
        """Display a string literally or format an integer or float in the current base."""
        if type(self).checkOverflow(self, value):
            _signal(self, "overflow").emit()
            return
        self._input = value
        try:
            self._number = float(value) if isinstance(value, str) else value
        except ValueError:
            self._number = 0
        if not isfinite(self._number):
            self._number = 0
        self._refresh_display()

    def setProperty(self, name, value):
        """Write numeric display properties through their display overload."""
        if name in ("value", "intValue", b"value", b"intValue"):
            self._check_alive()
            type(self).display(self, int(value) if name in ("intValue", b"intValue") else float(value))
            return True
        return super().setProperty(name, value)

    def sizeHint(self):
        """Return the preferred size for the configured digit count."""
        return QSize(12 + 18 * self._digits, 44)

    def paintEvent(self, event):
        """Draw the frame and the segment display."""
        super().paintEvent(event)
        option = QStyleOption()
        option.initFrom(self)
        with QStylePainter(self) as painter:
            painter.drawPrimitive(LCD_DISPLAY, option)
