"""Shared linear range geometry and pointer interaction."""

from kiteui.core import QEvent, QRect, QSize, Qt

from .abstractslider import QAbstractSlider
from .sizepolicy import QSizePolicy
from .style import QStyle, QStyleOptionSlider, QStylePainter


def axis_rect(horizontal, start, cross, length, breadth):
    """Construct a rectangle from main and cross axis dimensions."""
    return QRect(start, cross, length, breadth) if horizontal else QRect(cross, start, breadth, length)


def track_handle(option, scrollbar):
    """Return the handle hit area in the option's coordinate system."""
    horizontal = option.orientation == Qt.Horizontal
    rect = option.rect
    length, breadth = (rect.width(), rect.height()) if horizontal else (rect.height(), rect.width())
    if scrollbar:
        span = option.maximum - option.minimum
        page = option.pageStep
        size = length if span == 0 else min(length, max(24, round(length * page / (span + page))))
        cross, cross_size = 0, breadth
    else:
        size = min(18, length)
        above, below = bool(option.tickPosition & 1), bool(option.tickPosition & 2)
        cross, cross_size = (breadth - 18) // 2 + 3 * (above - below), min(breadth, 18)
    offset = QStyle.sliderPositionFromValue(option.minimum, option.maximum, option.sliderPosition,
                                           length - size, option.upsideDown)
    return axis_rect(horizontal, offset, cross, size, cross_size).translated(rect.topLeft())


class _LinearSlider(QAbstractSlider):
    _scrollbar = False
    _control = QStyle.CC_Slider
    _handle = QStyle.SC_SliderHandle

    def __init__(self, orientation, parent):
        super().__init__(parent)
        self._pointer = None
        self._drag_offset = 0
        self._drag_anchor = 0
        self._drag_value = 0
        self._handle_hover = False
        self.setOrientation(orientation)
        self._set_axis_policy()
        self.setMouseTracking(True)

    def _set_axis_policy(self):
        along = QSizePolicy.Minimum if self._scrollbar else QSizePolicy.Expanding
        across = QSizePolicy.Fixed
        if self.orientation() == Qt.Vertical:
            along, across = across, along
        self.setSizePolicy(along, across)

    def setOrientation(self, orientation):
        """Change the track axis and update its layout policy."""
        super().setOrientation(orientation)
        self._set_axis_policy()

    def event(self, event):
        """Discard track presses when pointer interaction is interrupted."""
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.UngrabMouse) or (
                kind == QEvent.EnabledChange and not self.isEnabled()):
            self._pointer = None
        return super().event(event)

    def _axis(self, pos):
        return pos.x() if self.orientation() == Qt.Horizontal else pos.y()

    def _axis_size(self, size):
        return size.width() if self.orientation() == Qt.Horizontal else size.height()

    def _option(self):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        return option

    def _handle_rect(self, option=None):
        option = self._option() if option is None else option
        rect = self.style().subControlRect(self._control, option, self._handle, self)
        return rect if not rect.isEmpty() else track_handle(option, self._scrollbar)

    def _absolute_position(self, pointer, offset, handle):
        span = self._axis_size(self.size()) - self._axis_size(handle.size())
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), pointer - offset,
                                              span, self._upside_down())

    def _begin_drag(self, pointer, offset):
        self._drag_offset = offset
        self._drag_anchor = pointer
        self._drag_value = self.sliderPosition()
        self.setSliderDown(True)

    def _page_direction(self, pointer, handle):
        start = self._axis(handle.topLeft())
        end = start + self._axis_size(handle.size())
        if start <= pointer < end:
            return self.SliderNoAction
        adds = (pointer >= end) ^ self._upside_down()
        return self.SliderPageStepAdd if adds else self.SliderPageStepSub

    def _repeat_step(self, action):
        if self._pointer is not None and self._page_direction(self._pointer, self._handle_rect()) != action:
            self.setRepeatAction(self.SliderNoAction)
        else:
            super()._repeat_step(action)

    def mousePressEvent(self, event):
        """Drag the handle or page toward a track press."""
        if event.button() != Qt.LeftButton or self.minimum() == self.maximum():
            return super().mousePressEvent(event)
        handle = self._handle_rect()
        pointer = self._axis(event.pos())
        if handle.contains(event.pos()):
            self._begin_drag(pointer, pointer - self._axis(handle.topLeft()))
        elif self._scrollbar and event.modifiers() & Qt.ShiftModifier:
            offset = self._axis_size(handle.size()) // 2
            self._begin_drag(pointer, offset)
            self.setSliderPosition(self._absolute_position(pointer, offset, handle))
            self._drag_value = self.sliderPosition()
        else:
            action = self._page_direction(pointer, handle)
            if action != self.SliderNoAction:
                self._pointer = pointer
                self.triggerAction(action)
                self.setRepeatAction(action, 300, 100)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Treat another track or handle press as normal interaction."""
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Map drag movement to a bounded position."""
        handle = self._handle_rect()
        pointer = self._axis(event.pos())
        hover = handle.contains(event.pos())
        if hover != self._handle_hover:
            self._handle_hover = hover
            self._request_update()
        if self.isSliderDown():
            if self._scrollbar:
                span = self._axis_size(self.size()) - self._axis_size(handle.size())
                delta = (pointer - self._drag_anchor) * (-1 if self._upside_down() else 1)
                position = self._drag_value + round(delta * (self.maximum() - self.minimum()) / max(1, span))
            else:
                position = self._absolute_position(pointer, self._drag_offset, handle)
            self.setSliderPosition(position)
        elif self._pointer is not None:
            self._pointer = pointer
        else:
            return super().mouseMoveEvent(event)
        event.accept()

    def mouseReleaseEvent(self, event):
        """Stop repeating and commit any untracked drag."""
        if event.button() != Qt.LeftButton or not (self.isSliderDown() or self._pointer is not None):
            return super().mouseReleaseEvent(event)
        self._pointer = None
        self.setRepeatAction(self.SliderNoAction)
        self.setSliderDown(False)
        event.accept()

    def leaveEvent(self, event):
        """Clear handle hover when the pointer leaves the widget."""
        self._handle_hover = False
        self._request_update()
        super().leaveEvent(event)

    def _axis_hint(self, length, breadth):
        return QSize(length, breadth) if self.orientation() == Qt.Horizontal else QSize(breadth, length)

    def paintEvent(self, event):
        """Draw the track and handle through the style."""
        with QStylePainter(self) as painter:
            painter.drawComplexControl(self._control, self._option())
