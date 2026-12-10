"""A circular integer slider."""

from math import atan2, degrees

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QSize, Qt

from .abstractslider import QAbstractSlider
from .style import QStyle, QStyleOptionSlider, QStylePainter


class QDial(QAbstractSlider):
    """Select an integer by rotating a pointer around a dial."""

    _qss_background_mode = "auto"

    _kestrel_focus_control = QStyle.CC_Dial

    def __init__(self, parent=None):
        super().__init__(parent)
        self._wrapping = False
        self._notches_visible = False
        self._notch_target = 3.7

    def wrapping(self):
        """Return whether the values meet at the bottom of the dial."""
        return self._wrapping

    def setWrapping(self, on):
        """Choose full-circle movement or a gap between the endpoints."""
        self._wrapping = bool(on)
        self._request_update()

    def notchesVisible(self):
        """Return whether notch marks are shown."""
        return self._notches_visible

    def setNotchesVisible(self, visible):
        """Show or hide notch marks."""
        self._notches_visible = bool(visible)
        self._request_update()

    def notchTarget(self):
        """Return the requested spacing between notch marks."""
        return self._notch_target

    def setNotchTarget(self, target):
        """Set the target spacing in logical pixels."""
        self._notch_target = max(0.0, float(target))
        self._request_update()

    def notchSize(self):
        """Return the value interval used for the dial's notch marks."""
        arc_length = max(1, min(type(self).width(self), type(self).height(self)) - 28) * 3.14159 * (1 if self._wrapping else 5 / 6)
        step = max(1, type(self).singleStep(self))
        count = type(self).maximum(self) - type(self).minimum(self)
        return max(step, round(count * self._notch_target / (arc_length * step)) * step)

    def _stepped_position(self, delta):
        value = super()._stepped_position(delta)
        if self._wrapping:
            value = type(self).minimum(self) + (value - type(self).minimum(self)) % (type(self).maximum(self) - type(self).minimum(self) + 1)
        return value

    def _point_to_value(self, event):
        x = event.pos().x() - type(self).width(self) / 2
        y = event.pos().y() - type(self).height(self) / 2
        if x == y == 0:
            return type(self).sliderPosition(self)
        angle = degrees(atan2(-x, y)) % 360
        if self._wrapping:
            count = type(self).maximum(self) - type(self).minimum(self) + 1
            offset = round(angle * count / 360) % count
            if type(self).invertedAppearance(self):
                offset = (-offset) % count
        else:
            fraction = min(1.0, max(0.0, (angle - 30) / 300))
            if type(self).invertedAppearance(self):
                fraction = 1 - fraction
            offset = round(fraction * (type(self).maximum(self) - type(self).minimum(self)))
        return type(self).minimum(self) + offset

    def mousePressEvent(self, event):
        """Start a drag and move the pointer to the pressed angle."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        type(self).setSliderDown(self, True)
        type(self).setSliderPosition(self, self._point_to_value(event))
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Treat a second press as another angular selection."""
        _virtual(self, "mousePressEvent")(event)

    def mouseMoveEvent(self, event):
        """Update the position from the pointer angle during a drag."""
        if not type(self).isSliderDown(self):
            return super().mouseMoveEvent(event)
        type(self).setSliderPosition(self, self._point_to_value(event))
        event.accept()

    def mouseReleaseEvent(self, event):
        """Finish the angular drag and commit the position."""
        if not type(self).isSliderDown(self) or event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        type(self).setSliderDown(self, False)
        event.accept()

    def initStyleOption(self, option):
        """Include wrapping and notch settings in the dial option."""
        super().initStyleOption(option)
        option.dialWrapping = self._wrapping
        option.notchTarget = self._notch_target
        option.tickPosition = int(self._notches_visible)
        option.tickInterval = type(self).notchSize(self)
        option.upsideDown = type(self).invertedAppearance(self)

    def sizeHint(self):
        """Return the preferred dial dimensions."""
        return QSize(100, 100)

    def minimumSizeHint(self):
        """Return the smallest useful dial dimensions."""
        return QSize(50, 50)

    def paintEvent(self, event):
        """Draw the dial ring, active arc and pointer through the style."""
        option = QStyleOptionSlider()
        type(self).initStyleOption(self, option)
        with QStylePainter(self) as painter:
            painter.drawComplexControl(QStyle.CC_Dial, option)
