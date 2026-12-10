"""State, signals, and input shared by integer range controls."""

from enum import IntEnum
from math import trunc

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QTimer, Qt, Signal
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .style import QStyle
from .widget import QWidget


class QAbstractSlider(_WidgetProperties, QWidget):
    """Model an integer value and a separately trackable drag position."""

    _property_readers = {"value": None}

    class SliderAction(IntEnum):
        """Identify the kind of movement requested of the slider."""

        SliderNoAction, SliderSingleStepAdd, SliderSingleStepSub, SliderPageStepAdd, SliderPageStepSub, SliderToMinimum, SliderToMaximum, SliderMove = range(8)

    class SliderChange(IntEnum):
        """Identify a change to the slider's model."""

        SliderRangeChange, SliderOrientationChange, SliderStepsChange, SliderValueChange = range(4)

    valueChanged = Signal(int)
    sliderPressed = Signal()
    sliderMoved = Signal(int)
    sliderReleased = Signal()
    rangeChanged = Signal(int, int)
    actionTriggered = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._range_minimum, self._range_maximum = 0, 99
        self._slider_value = self._slider_position = 0
        self._single_step, self._page_step = 1, 10
        self._slider_tracking = True
        self._down = self._inverted_appearance = self._inverted_controls = False
        self._orientation = Qt.Horizontal
        self._action_depth = 0
        self._repeat_action = self.SliderNoAction
        self._repeat_interval = 50
        self._repeat_timer = QTimer(self)
        _signal(self._repeat_timer, "timeout").connect(self._repeat)
        self._wheel_remainder = 0.0
        self._wheel_mode = None
        type(self).setFocusPolicy(self, Qt.StrongFocus)

    def minimum(self):
        """Return the lowest legal value."""
        return self._range_minimum

    def setMinimum(self, minimum):
        """Set the lower limit, raising the upper limit if needed."""
        type(self).setRange(self, minimum, self._range_maximum)

    def maximum(self):
        """Return the highest legal value."""
        return self._range_maximum

    def setMaximum(self, maximum):
        """Set the upper limit, lowering the lower limit if needed."""
        type(self).setRange(self, min(self._range_minimum, int(maximum)), maximum)

    def setRange(self, minimum, maximum):
        """Set both limits and clamp the current value to the resulting range."""
        minimum = int(minimum)
        bounds = minimum, max(minimum, int(maximum))
        if bounds == (self._range_minimum, self._range_maximum):
            return
        self._range_minimum, self._range_maximum = bounds
        self._wheel_remainder = 0.0
        _virtual(self, "sliderChange")(self.SliderRangeChange)
        _signal(self, "rangeChanged").emit(*bounds)
        type(self).setValue(self, self._slider_value)

    def _bounded(self, value):
        return min(self._range_maximum, max(self._range_minimum, int(value)))

    def value(self):
        """Return the committed value."""
        return self._slider_value

    def setValue(self, value):
        """Commit a bounded value and synchronize the drag position."""
        value = self._bounded(value)
        changed = value != self._slider_value
        moved = value != self._slider_position
        if not (changed or moved):
            return
        self._slider_value = self._slider_position = value
        if moved and self._down:
            _signal(self, "sliderMoved").emit(value)
        _virtual(self, "sliderChange")(self.SliderValueChange)
        if changed:
            if _Accessible._active:
                _a11y.value(self, value)
            _signal(self, "valueChanged").emit(value)

    def singleStep(self):
        """Return the arrow-key step."""
        return self._single_step

    def setSingleStep(self, step):
        """Set the magnitude of the single step."""
        step = abs(int(step))
        if step != self._single_step:
            self._single_step = step
            self._wheel_remainder = 0.0
            _virtual(self, "sliderChange")(self.SliderStepsChange)

    def pageStep(self):
        """Return the page-key step."""
        return self._page_step

    def setPageStep(self, step):
        """Set the magnitude of the page step."""
        step = abs(int(step))
        if step != self._page_step:
            self._page_step = step
            self._wheel_remainder = 0.0
            _virtual(self, "sliderChange")(self.SliderStepsChange)

    def sliderPosition(self):
        """Return the current drag position."""
        return self._slider_position

    def setSliderPosition(self, position):
        """Move the handle and commit the position if tracking is enabled."""
        position = self._bounded(position)
        if position == self._slider_position:
            return
        self._slider_position = position
        if self._down:
            _signal(self, "sliderMoved").emit(position)
        if self._slider_tracking and not self._action_depth:
            type(self).triggerAction(self, self.SliderMove)
        self._request_update()

    def setTracking(self, enable):
        """Choose whether to commit positions while dragging."""
        self._slider_tracking = bool(enable)

    def hasTracking(self):
        """Return whether position changes commit immediately."""
        return self._slider_tracking

    def invertedAppearance(self):
        """Return whether the visual value direction is reversed."""
        return self._inverted_appearance

    def setInvertedAppearance(self, invert):
        """Reverse the visual value direction."""
        self._inverted_appearance = bool(invert)
        self._request_update()

    def invertedControls(self):
        """Return whether relative keyboard and wheel input is reversed."""
        return self._inverted_controls

    def setInvertedControls(self, invert):
        """Reverse relative keyboard and wheel input."""
        self._inverted_controls = bool(invert)
        self._wheel_remainder = 0.0

    def orientation(self):
        """Return the main axis."""
        return self._orientation

    def setOrientation(self, orientation):
        """Change the main axis and invalidate the size hint."""
        orientation = Qt.Orientation(orientation)
        if orientation != self._orientation:
            self._orientation = orientation
            self._wheel_remainder = 0.0
            type(self).updateGeometry(self)
            _virtual(self, "sliderChange")(self.SliderOrientationChange)

    def isSliderDown(self):
        """Return whether the handle is being held."""
        return self._down

    def setSliderDown(self, down):
        """Begin or end a drag, emitting the corresponding drag signal."""
        down = bool(down)
        if down == self._down:
            return
        self._down = down
        if down:
            _signal(self, "sliderPressed").emit()
        else:
            _signal(self, "sliderReleased").emit()
            if self._slider_position != self._slider_value:
                type(self).triggerAction(self, self.SliderMove)
        self._request_update()

    def sliderChange(self, change):
        """Refresh the presentation after a model change."""
        self._request_update()

    def triggerAction(self, action):
        """Prepare a move, let observers adjust it, and commit the result."""
        action = self.SliderAction(action)
        steps = {
            self.SliderSingleStepAdd: self._single_step,
            self.SliderSingleStepSub: -self._single_step,
            self.SliderPageStepAdd: self._page_step,
            self.SliderPageStepSub: -self._page_step,
        }
        self._action_depth += 1
        try:
            if action in steps:
                type(self).setSliderPosition(self, self._stepped_position(steps[action]))
            elif action == self.SliderToMinimum:
                type(self).setSliderPosition(self, self._range_minimum)
            elif action == self.SliderToMaximum:
                type(self).setSliderPosition(self, self._range_maximum)
            _signal(self, "actionTriggered").emit(int(action))
        finally:
            self._action_depth -= 1
        type(self).setValue(self, self._slider_position)

    def _stepped_position(self, delta):
        return self._slider_value + delta

    def repeatAction(self):
        """Return the action scheduled for auto-repeat."""
        return self._repeat_action

    def setRepeatAction(self, action, thresholdTime=500, repeatTime=50):
        """Schedule an action after the threshold, then repeat at the given interval."""
        self._repeat_action = self.SliderAction(action)
        type(self._repeat_timer).stop(self._repeat_timer)
        if self._repeat_action != self.SliderNoAction:
            self._repeat_interval = max(1, int(repeatTime))
            type(self._repeat_timer).start(self._repeat_timer, max(0, int(thresholdTime)))

    def _repeat(self):
        action = self._repeat_action
        if action != self.SliderNoAction:
            if self._repeat_timer.interval() != self._repeat_interval:
                self._repeat_timer.start(self._repeat_interval)
            self._repeat_step(action)

    def _repeat_step(self, action):
        type(self).triggerAction(self, action)

    def event(self, event):
        """Cancel active pointer interactions when the widget loses its grab."""
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.UngrabMouse) or (
                kind == QEvent.EnabledChange and not type(self).isEnabled(self)):
            type(self).setRepeatAction(self, self.SliderNoAction)
            type(self).setSliderDown(self, False)
        return super().event(event)

    def _arrow_adds(self, key):
        if key in (Qt.Key_Left, Qt.Key_Right):
            return (key == Qt.Key_Right) ^ (type(self).layoutDirection(self) == Qt.RightToLeft)
        return key == Qt.Key_Up

    def keyPressEvent(self, event):
        """Apply arrow, paging, and endpoint actions."""
        key = event.key()
        if key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            add = self._arrow_adds(key) ^ self._inverted_controls
            action = self.SliderSingleStepAdd if add else self.SliderSingleStepSub
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            add = (key == Qt.Key_PageUp) ^ self._inverted_controls
            action = self.SliderPageStepAdd if add else self.SliderPageStepSub
        elif key in (Qt.Key_Home, Qt.Key_End):
            action = self.SliderToMinimum if key == Qt.Key_Home else self.SliderToMaximum
        else:
            return super().keyPressEvent(event)
        type(self).triggerAction(self, action)
        event.accept()

    def wheelEvent(self, event):
        """Accumulate fractional notches and commit the resulting movement."""
        delta = event.angleDelta()
        horizontal = bool(delta.x()) and (self._orientation == Qt.Horizontal or not delta.y())
        units = delta.x() if horizontal else delta.y()
        if horizontal and type(self).layoutDirection(self) == Qt.RightToLeft:
            units = -units
        self._scroll_wheel(units, event)

    def _scroll_wheel(self, units, event, *, page=None):
        if page is None:
            page = bool(event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
        step = self._page_step if page else self._single_step * type(self._kestrel_app).wheelScrollLines()
        signed = -units if self._inverted_controls else units
        if not signed or not step or self._bounded(self._stepped_position(1 if signed > 0 else -1)) == self._slider_value:
            self._wheel_remainder = 0.0
            event.ignore()
            return
        mode = page, signed > 0
        if mode != self._wheel_mode:
            self._wheel_remainder = 0.0
            self._wheel_mode = mode
        # Accumulate in angle units multiplied by step to preserve fractions exactly.
        amount = self._wheel_remainder + signed * step
        change = trunc(amount / 120)
        self._wheel_remainder = amount - change * 120
        if change:
            self._action_depth += 1
            try:
                type(self).setSliderPosition(self, self._stepped_position(change))
            finally:
                self._action_depth -= 1
            type(self).triggerAction(self, self.SliderMove)
        event.accept()

    def initStyleOption(self, option):
        """Describe the current slider state for the style."""
        option.initFrom(self)
        option.orientation = self._orientation
        option.minimum = self._range_minimum
        option.maximum = self._range_maximum
        option.singleStep = self._single_step
        option.pageStep = self._page_step
        option.sliderPosition = self._slider_position
        option.sliderValue = self._slider_value
        option.upsideDown = self._upside_down()
        if self._orientation == Qt.Horizontal:
            option.state |= QStyle.State_Horizontal
        if self._down:
            option.state |= QStyle.State_Sunken

    def _upside_down(self):
        return self._inverted_appearance ^ (
            self._orientation == Qt.Vertical or type(self).layoutDirection(self) == Qt.RightToLeft)


for _enum in (QAbstractSlider.SliderAction, QAbstractSlider.SliderChange):
    for _name, _member in _enum.__members__.items():
        setattr(QAbstractSlider, _name, _member)
