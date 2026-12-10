"""An integer slider with optional tick marks."""

from enum import IntEnum

from kestrelui.core import Qt

from ._ranges_track import _LinearSlider
from .style import QStyle


class QSlider(_LinearSlider):
    """Select an integer using a handle on a horizontal or vertical groove."""

    _qss_background_mode = "auto"

    _kestrel_focus_control = QStyle.CC_Slider

    class TickPosition(IntEnum):
        """Select the sides of the groove that show ticks."""

        NoTicks = 0
        TicksAbove = TicksLeft = 1
        TicksBelow = TicksRight = 2
        TicksBothSides = 3

    NoTicks, TicksAbove, TicksBelow, TicksBothSides = TickPosition
    TicksLeft, TicksRight = TicksAbove, TicksBelow

    def __init__(self, orientation=Qt.Vertical, parent=None):
        if orientation is None or not isinstance(orientation, int):
            if parent is not None:
                raise TypeError("parent supplied twice")
            orientation, parent = Qt.Vertical, orientation
        self._tick_position = self.NoTicks
        self._tick_interval = 0
        super().__init__(orientation, parent)

    def tickPosition(self):
        """Return the sides on which ticks are shown."""
        return self._tick_position

    def setTickPosition(self, position):
        """Show ticks on the indicated sides of the groove."""
        self._tick_position = self.TickPosition(position)
        type(self).updateGeometry(self)
        self._request_update()

    def tickInterval(self):
        """Return the explicit tick interval, or zero for automatic spacing."""
        return self._tick_interval

    def setTickInterval(self, interval):
        """Set the step between adjacent ticks."""
        self._tick_interval = max(0, int(interval))
        self._request_update()

    def initStyleOption(self, option):
        """Include groove, handle and tick information in the slider option."""
        super().initStyleOption(option)
        option.tickPosition = self._tick_position
        option.tickInterval = self._tick_interval
        option.subControls = QStyle.SC_SliderGroove | QStyle.SC_SliderHandle
        if self._tick_position != self.NoTicks:
            option.subControls |= QStyle.SC_SliderTickmarks
        if self._handle_hover or type(self).isSliderDown(self):
            option.activeSubControls = QStyle.SC_SliderHandle

    def sizeHint(self):
        """Return the preferred dimensions, allowing room for ticks."""
        return self._axis_hint(120, self._breadth())

    def minimumSizeHint(self):
        """Return the smallest dimensions that leave room for handle movement."""
        return self._axis_hint(34, self._breadth())

    def _breadth(self):
        return 32 + 6 * (bool(self._tick_position & 1) + bool(self._tick_position & 2))
