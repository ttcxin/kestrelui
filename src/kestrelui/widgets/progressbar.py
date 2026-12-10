"""Determinate and busy progress display."""

from enum import IntEnum
import re

from kestrelui.core import QEasingCurve, QSize, Qt, QVariantAnimation, Signal
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from .sizepolicy import QSizePolicy
from .style import QStyle, QStyleOptionProgressBar, QStylePainter
from .widget import QWidget


_FORMAT_FIELD = re.compile(r"%[pvm]")


class QProgressBar(QWidget):
    """Show completion as a filled track with an optional progress label."""

    _qss_background_mode = "auto"

    class Direction(IntEnum):
        """Set the rotation of a vertical progress label."""

        TopToBottom = 0
        BottomToTop = 1

    TopToBottom, BottomToTop = Direction
    valueChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._range_minimum, self._range_maximum, self._value = 0, 100, -1
        self._reset = True
        self._format = "%p%"
        self._text_visible = True
        self._alignment = Qt.AlignCenter
        self._orientation = Qt.Horizontal
        self._inverted = False
        self._direction = self.TopToBottom
        self._animation = QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(1400)
        self._animation.setLoopCount(-1)
        self._animation.setEasingCurve(QEasingCurve.InOutCubic)
        self._animation.valueChanged.connect(lambda phase: self._request_update())
        self._set_axis_policy()

    def minimum(self):
        """Return the lower bound."""
        return self._range_minimum

    def setMinimum(self, minimum):
        """Set the lower bound, raising the maximum if needed."""
        self.setRange(minimum, self._range_maximum)

    def maximum(self):
        """Return the upper bound."""
        return self._range_maximum

    def setMaximum(self, maximum):
        """Set the upper bound, lowering the minimum if needed."""
        self.setRange(min(self._range_minimum, int(maximum)), maximum)

    def setRange(self, minimum, maximum):
        """Set the bounds, resetting a value outside the new range."""
        self._range_minimum = int(minimum)
        self._range_maximum = max(self._range_minimum, int(maximum))
        if self._reset or (not self._busy() and not self._range_minimum <= self._value <= self._range_maximum):
            self.reset()
        self.updateGeometry()
        self._sync_animation()
        self._request_update()

    def value(self):
        """Return the current progress value."""
        return self._value

    def setValue(self, value):
        """Set progress if the value is allowed by the current range."""
        value = int(value)
        if not self._busy() and not self._range_minimum <= value <= self._range_maximum:
            return
        if self._reset or value != self._value:
            self._reset = False
            self._value = value
            if _Accessible._active:
                _a11y.value(self, value)
            self.valueChanged.emit(value)
            self._request_update()

    def reset(self):
        """Return the bar to its initial empty state."""
        self._value = max(-(1 << 31), self._range_minimum - 1)
        self._reset = True
        self._request_update()

    def format(self):
        """Return the progress text template."""
        return self._format

    def setFormat(self, format):
        """Change the template used for the progress label."""
        self._format = str(format)
        self.updateGeometry()
        self._request_update()

    def resetFormat(self):
        """Restore the default percentage template."""
        self.setFormat("%p%")

    def text(self):
        """Expand percentage, value and total-step fields in the template."""
        if self._reset or self._busy():
            return ""
        span = self._range_maximum - self._range_minimum
        fields = {
            "%p": str(100 * (self._value - self._range_minimum) // span if span else 100),
            "%v": str(self._value),
            "%m": str(span),
        }
        return _FORMAT_FIELD.sub(lambda match: fields[match[0]], self._format)

    def isTextVisible(self):
        """Return whether the progress label is painted."""
        return self._text_visible

    def setTextVisible(self, visible):
        """Show or hide the progress label."""
        self._text_visible = bool(visible)
        self.updateGeometry()
        self._request_update()

    def alignment(self):
        """Return the label alignment."""
        return self._alignment

    def setAlignment(self, alignment):
        """Change alignment within the label area."""
        self._alignment = Qt.AlignmentFlag(alignment)
        self._request_update()

    def orientation(self):
        """Return the direction of the track axis."""
        return self._orientation

    def setOrientation(self, orientation):
        """Set the track axis."""
        self._orientation = Qt.Orientation(orientation)
        self._set_axis_policy()
        self.updateGeometry()
        self._request_update()

    def _set_axis_policy(self):
        along, across = QSizePolicy.Expanding, QSizePolicy.Fixed
        if self._orientation == Qt.Vertical:
            along, across = across, along
        self.setSizePolicy(along, across)

    def invertedAppearance(self):
        """Return whether the progress fill direction is reversed."""
        return self._inverted

    def setInvertedAppearance(self, invert):
        """Reverse the progress fill direction."""
        self._inverted = bool(invert)
        self._request_update()

    def textDirection(self):
        """Return the vertical label's reading direction."""
        return self._direction

    def setTextDirection(self, direction):
        """Set the vertical label's reading direction."""
        self._direction = self.Direction(direction)
        self._request_update()

    def _busy(self):
        return self._range_minimum == self._range_maximum == 0

    def _sync_animation(self):
        if self._busy() and self.isVisible() and self._kestrel_app.isEffectEnabled(Qt.UI_General):
            self._animation.start()
        else:
            self._animation.stop()

    def showEvent(self, event):
        """Start a visible busy animation."""
        super().showEvent(event)
        self._sync_animation()

    def hideEvent(self, event):
        """Stop ticking while hidden."""
        self._animation.stop()
        super().hideEvent(event)

    def initStyleOption(self, option):
        """Populate the progress style option."""
        option.initFrom(self)
        option.minimum, option.maximum, option.progress = self._range_minimum, self._range_maximum, self._value
        option.text = self.text()
        option.textVisible = self._text_visible
        option.textAlignment = self._alignment
        option.orientation = self._orientation
        option.invertedAppearance = self._inverted
        option.bottomToTop = self._direction == self.BottomToTop
        option.reset = self._reset
        option.busyPhase = self._animation.currentValue() if (
            self._animation.state() == self._animation.Running and self._kestrel_app.isEffectEnabled(Qt.UI_General)) else 0.0

    def _hint(self, track):
        metrics = self.fontMetrics()
        label = metrics.horizontalAdvance("100%") + 8 if self._text_visible else 0
        size = QSize(track + label, max(32, metrics.height() + 8))
        return size if self._orientation == Qt.Horizontal else size.transposed()

    def sizeHint(self):
        """Return preferred track and label dimensions."""
        return self._hint(100)

    def minimumSizeHint(self):
        """Return the minimum useful track and label dimensions."""
        return self._hint(24)

    def paintEvent(self, event):
        """Draw the progress indicator through the active style."""
        option = QStyleOptionProgressBar()
        self.initStyleOption(option)
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_ProgressBar, option)
