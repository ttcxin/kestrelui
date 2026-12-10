"""A circular integer slider."""

from math import atan2, degrees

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
        arc_length = max(1, min(self.width(), self.height()) - 28) * 3.14159 * (1 if self._wrapping else 5 / 6)
        step = max(1, self.singleStep())
        count = self.maximum() - self.minimum()
        return max(step, round(count * self._notch_target / (arc_length * step)) * step)

    def _stepped_position(self, delta):
        value = super()._stepped_position(delta)
        if self._wrapping:
            value = self.minimum() + (value - self.minimum()) % (self.maximum() - self.minimum() + 1)
        return value

    def _point_to_value(self, event):
        x = event.pos().x() - self.width() / 2
        y = event.pos().y() - self.height() / 2
        if x == y == 0:
            return self.sliderPosition()
        angle = degrees(atan2(-x, y)) % 360
        if self._wrapping:
            count = self.maximum() - self.minimum() + 1
            offset = round(angle * count / 360) % count
            if self.invertedAppearance():
                offset = (-offset) % count
        else:
            fraction = min(1.0, max(0.0, (angle - 30) / 300))
            if self.invertedAppearance():
                fraction = 1 - fraction
            offset = round(fraction * (self.maximum() - self.minimum()))
        return self.minimum() + offset

    def mousePressEvent(self, event):
        """Start a drag and move the pointer to the pressed angle."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        self.setSliderDown(True)
        self.setSliderPosition(self._point_to_value(event))
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Treat a second press as another angular selection."""
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Update the position from the pointer angle during a drag."""
        if not self.isSliderDown():
            return super().mouseMoveEvent(event)
        self.setSliderPosition(self._point_to_value(event))
        event.accept()

    def mouseReleaseEvent(self, event):
        """Finish the angular drag and commit the position."""
        if not self.isSliderDown() or event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        self.setSliderDown(False)
        event.accept()

    def initStyleOption(self, option):
        """Include wrapping and notch settings in the dial option."""
        super().initStyleOption(option)
        option.dialWrapping = self._wrapping
        option.notchTarget = self._notch_target
        option.tickPosition = int(self._notches_visible)
        option.tickInterval = self.notchSize()
        option.upsideDown = self.invertedAppearance()

    def sizeHint(self):
        """Return the preferred dial dimensions."""
        return QSize(100, 100)

    def minimumSizeHint(self):
        """Return the smallest useful dial dimensions."""
        return QSize(50, 50)

    def paintEvent(self, event):
        """Draw the dial ring, active arc and pointer through the style."""
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        with QStylePainter(self) as painter:
            painter.drawComplexControl(QStyle.CC_Dial, option)
