"""Viewport and scroll-bar layout for scrollable widgets."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QMargins, QPointF, QRect, QRectF, QSize, Qt

from .frame import QFrame
from .scrollbar import QScrollBar
from .style import QStyle, QStyleOption, QStylePainter
from .widget import QWidget


class QAbstractScrollArea(QFrame):
    """Host a clipped viewport with independently configurable scroll bars."""

    class SizeAdjustPolicy(IntEnum):
        """Choose when the viewport contributes to the preferred size."""

        AdjustIgnored, AdjustToContentsOnFirstShow, AdjustToContents = range(3)

    AdjustIgnored, AdjustToContentsOnFirstShow, AdjustToContents = SizeAdjustPolicy

    def __init__(self, parent=None):
        super().__init__(parent)
        self._viewport = QWidget(self)
        self._viewport._clips_focus_ring = True
        self._viewport._qss_background_mode = "auto"
        type(self._viewport).installEventFilter(self._viewport, self)
        type(self._viewport).setFocusProxy(self._viewport, self)
        self._horizontal = QScrollBar(Qt.Horizontal, self)
        self._vertical = QScrollBar(Qt.Vertical, self)
        self._policies = [Qt.ScrollBarAsNeeded, Qt.ScrollBarAsNeeded]
        self._viewport_margins = QMargins()
        self._corner = None
        self._bar_widgets = []
        self._adjust_policy = self.AdjustIgnored
        self._first_hint = None
        self._arranging_scroll_area = False
        self._last_scroll = (0, 0)
        self._bars_shown = (False, False)
        self._scroll_corner_rect = QRect()
        _signal(self._horizontal, "valueChanged").connect(self._scroll_changed)
        _signal(self._vertical, "valueChanged").connect(self._scroll_changed)
        _signal(self._horizontal, "rangeChanged").connect(self._range_changed)
        _signal(self._vertical, "rangeChanged").connect(self._range_changed)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setFrameStyle(self, self.StyledPanel | self.Sunken)
        self._layout_viewport()

    def viewport(self):
        """Return the widget that clips the scrollable content."""
        return self._viewport

    def setViewport(self, widget):
        """Install a viewport, creating a plain one when passed None."""
        old = self._viewport
        if widget is old:
            return
        widget = QWidget(self) if widget is None else widget
        widget.setParent(self)
        old.removeEventFilter(self)
        old.hide()
        self._viewport = widget
        widget._clips_focus_ring = True
        widget._qss_background_mode = "auto"
        widget.installEventFilter(self)
        policy = type(self).focusPolicy(self)
        widget.setFocusProxy(self)
        type(self).setFocusPolicy(self, policy)
        _virtual(self, "setupViewport")(widget)
        self._layout_viewport()
        type(widget).show(widget)
        from .scroller import QScroller
        scroller = QScroller._scrollers.get(self)
        if scroller is not None and scroller._input_widget is old:
            gesture = scroller._gesture
            scroller._ungrab()
            scroller._gesture = gesture
            scroller._attach(widget)
        old.deleteLater()

    def setupViewport(self, viewport):
        """Allow subclasses to initialize a replacement viewport."""

    def horizontalScrollBar(self):
        """Return the horizontal scroll bar."""
        return self._horizontal

    def verticalScrollBar(self):
        """Return the vertical scroll bar."""
        return self._vertical

    def horizontalScrollBarPolicy(self):
        """Return the policy governing horizontal bar visibility."""
        return self._policies[0]

    def verticalScrollBarPolicy(self):
        """Return the policy governing vertical bar visibility."""
        return self._policies[1]

    def setHorizontalScrollBarPolicy(self, policy):
        """Change the horizontal bar's visibility policy."""
        self._set_scroll_policy(0, policy)

    def setVerticalScrollBarPolicy(self, policy):
        """Change the vertical bar's visibility policy."""
        self._set_scroll_policy(1, policy)

    def _set_scroll_policy(self, axis, policy):
        policy = Qt.ScrollBarPolicy(policy)
        if policy != self._policies[axis]:
            self._policies[axis] = policy
            self._layout_viewport()
            type(self).updateGeometry(self)

    def viewportMargins(self):
        """Return the reserved space around the viewport."""
        return QMargins(self._viewport_margins)

    def setViewportMargins(self, *args):
        """Reserve space outside the viewport for headers or other chrome."""
        self._viewport_margins = QMargins(*args)
        self._layout_viewport()
        type(self).updateGeometry(self)

    def maximumViewportSize(self):
        """Return the viewport size with only permanently visible bars."""
        rect = self._available_rect()
        h_extent, v_extent = self._bar_extents()
        width = rect.width() - v_extent * (type(self).verticalScrollBarPolicy(self) == Qt.ScrollBarAlwaysOn)
        height = rect.height() - h_extent * (type(self).horizontalScrollBarPolicy(self) == Qt.ScrollBarAlwaysOn)
        return QSize(max(0, width), max(0, height))

    def sizeAdjustPolicy(self):
        """Return the preferred-size adjustment policy."""
        return self._adjust_policy

    def setSizeAdjustPolicy(self, policy):
        """Choose when the content determines the preferred size."""
        policy = self.SizeAdjustPolicy(policy)
        if policy != self._adjust_policy:
            self._adjust_policy = policy
            self._first_hint = None
            type(self).updateGeometry(self)

    def viewportSizeHint(self):
        """Return the preferred viewport size for content-based sizing."""
        return QSize(256, 192)

    def sizeHint(self):
        """Return the preferred size according to the adjustment policy."""
        if self._adjust_policy == self.AdjustIgnored:
            return self._qss_size(QSize(256, 192), add=True)
        if self._first_hint is not None:
            return self._qss_size(QSize(self._first_hint))
        margins = type(self).contentsMargins(self) + self._viewport_margins
        h_extent, v_extent = self._bar_extents()
        return self._qss_size(_virtual(self, "viewportSizeHint")() + QSize(
            margins.left() + margins.right() + v_extent * (type(self).verticalScrollBarPolicy(self) == Qt.ScrollBarAlwaysOn),
            margins.top() + margins.bottom() + h_extent * (type(self).horizontalScrollBarPolicy(self) == Qt.ScrollBarAlwaysOn)))

    def minimumSizeHint(self):
        """Allow space for a small viewport and either scroll bar."""
        h_extent, v_extent = self._bar_extents()
        margins = type(self).contentsMargins(self) + self._viewport_margins
        return self._qss_size(QSize(2 * v_extent + margins.left() + margins.right(),
                                    2 * h_extent + margins.top() + margins.bottom()))

    def cornerWidget(self):
        """Return the widget occupying the bar intersection, if installed."""
        return self._corner

    def setCornerWidget(self, widget):
        """Replace the widget at the bar intersection."""
        if widget is self._corner:
            return
        if self._corner is not None:
            self._corner.hide()
            self._corner.setParent(None)
        self._corner = widget
        if widget is not None:
            widget.setParent(self)
        self._layout_viewport()

    def addScrollBarWidget(self, widget, alignment):
        """Place a widget at the indicated end of a scroll bar."""
        alignment = Qt.AlignmentFlag(alignment) & (Qt.AlignLeft | Qt.AlignRight | Qt.AlignTop | Qt.AlignBottom)
        if alignment not in (Qt.AlignLeft, Qt.AlignRight, Qt.AlignTop, Qt.AlignBottom):
            return
        self._bar_widgets = [(child, side) for child, side in self._bar_widgets if child is not widget]
        widget.setParent(self)
        self._bar_widgets.append((widget, alignment))
        self._layout_viewport()

    def scrollBarWidgets(self, alignment):
        """Return the widgets at the specified end of a bar."""
        return [child for child, side in self._bar_widgets if side & alignment]

    def _available_rect(self):
        m = self._viewport_margins
        return type(self).contentsRect(self).adjusted(m.left(), m.top(), -m.right(), -m.bottom())

    def _bar_extents(self):
        native = _virtual(type(self).style(self), "pixelMetric")(QStyle.PM_ScrollBarExtent, None, self) or 12
        return tuple(_virtual(type(bar).style(bar), "pixelMetric")(QStyle.PM_ScrollBarExtent, None, bar) or native
                     if bar._qss_context is not None else native for bar in (self._horizontal, self._vertical))

    def _range_changed(self, minimum, maximum):
        self._layout_viewport()

    def _content_ranges(self, size):
        return (type(self._horizontal).minimum(self._horizontal), type(self._horizontal).maximum(self._horizontal)), (
            type(self._vertical).minimum(self._vertical), type(self._vertical).maximum(self._vertical))

    def _apply_viewport_size(self, size):
        pass

    def _layout_viewport(self):
        if self._arranging_scroll_area or self._destroying:
            return
        self._arranging_scroll_area = True
        try:
            self._arrange_viewport()
        finally:
            self._arranging_scroll_area = False

    def _arrange_viewport(self):
        rect = self._available_rect()
        h_extent, v_extent = self._bar_extents()
        horizontal, vertical = (policy == Qt.ScrollBarAlwaysOn for policy in self._policies)
        # Adding one bar can make the other necessary by narrowing the viewport.
        while True:
            size = QSize(max(0, rect.width() - vertical * v_extent),
                         max(0, rect.height() - horizontal * h_extent))
            ranges = self._content_ranges(size)
            need_h, need_v = (policy == Qt.ScrollBarAsNeeded and high > low
                              for policy, (low, high) in zip(self._policies, ranges))
            if (horizontal or need_h, vertical or need_v) == (horizontal, vertical):
                break
            horizontal, vertical = horizontal or need_h, vertical or need_v

        rtl = type(self).layoutDirection(self) == Qt.RightToLeft
        view_x = rect.x() + (v_extent if rtl and vertical else 0)
        bar_x = rect.x() if rtl else view_x + size.width()
        bar_y = rect.y() + size.height()
        self._bars_shown = horizontal, vertical
        type(self._viewport).setGeometry(self._viewport, QRect(view_x, rect.y(), size.width(), size.height()))
        self._place_bar(self._horizontal, QRect(view_x, bar_y, size.width(), h_extent), horizontal)
        self._place_bar(self._vertical, QRect(bar_x, rect.y(), v_extent, size.height()), vertical)
        corner = QRect(bar_x, bar_y, v_extent, h_extent) if horizontal and vertical else QRect()
        if corner != self._scroll_corner_rect:
            type(self).update(self, self._scroll_corner_rect.united(corner))
            self._scroll_corner_rect = corner
        self._set_child_geometry(self._corner, corner, horizontal and vertical)
        # Layout children before calculating their final scroll offsets.
        self._apply_viewport_size(size)
        type(self._horizontal).setRange(self._horizontal, *ranges[0])
        type(self._vertical).setRange(self._vertical, *ranges[1])
        self._position_content()

    @staticmethod
    def _set_child_geometry(widget, rect, visible):
        if widget is not None:
            type(widget).setGeometry(widget, rect)
            if type(widget).isHidden(widget) == visible:
                _virtual(widget, "setVisible")(visible)

    def _place_bar(self, bar, rect, visible):
        horizontal = type(bar).orientation(bar) == Qt.Horizontal
        start_sides = (Qt.AlignLeft, Qt.AlignRight) if horizontal else (Qt.AlignTop, Qt.AlignBottom)
        for widget, side in self._bar_widgets:
            if side not in start_sides:
                continue
            hint = widget.sizeHint().expandedTo(widget.minimumSize())
            if horizontal:
                width = min(rect.width(), max(0, hint.width()))
                x = rect.x() if side == Qt.AlignLeft else rect.right() + 1 - width
                area = QRect(x, rect.y(), width, rect.height())
                rect = rect.adjusted(width if side == Qt.AlignLeft else 0, 0,
                                     -width if side == Qt.AlignRight else 0, 0)
            else:
                height = min(rect.height(), max(0, hint.height()))
                y = rect.y() if side == Qt.AlignTop else rect.bottom() + 1 - height
                area = QRect(rect.x(), y, rect.width(), height)
                rect = rect.adjusted(0, height if side == Qt.AlignTop else 0, 0,
                                     -height if side == Qt.AlignBottom else 0)
            self._set_child_geometry(widget, area, visible)
        self._set_child_geometry(bar, rect, visible)

    def _scroll_changed(self, value):
        x, y = type(self._horizontal).value(self._horizontal), type(self._vertical).value(self._vertical)
        old_x, old_y = self._last_scroll
        self._last_scroll = x, y
        _virtual(self, "scrollContentsBy")(old_x - x, old_y - y)
        if self._qss_context is not None and (rule := self._qss_rule()).get("background-image") and (
                rule.get("background-attachment", "scroll") == "scroll"):
            self._request_update()

    def _position_content(self):
        pass

    def scrollContentsBy(self, dx, dy):
        """Respond to bar movement by invalidating the viewport."""
        type(self._viewport).update(self._viewport)

    def viewportEvent(self, event):
        """Handle a viewport event before its default widget processing."""
        if event.type() in (QEvent.ScrollPrepare, QEvent.Scroll):
            return self._scroll_event(event)
        if event.type() in _VIEWPORT_DROP_HANDLERS:
            _virtual(self, _VIEWPORT_DROP_HANDLERS[event.type()])(event)
            return True
        if event.type() == QEvent.Wheel:
            _virtual(self, "wheelEvent")(event)
            return event.isAccepted()
        return False

    def _scroll_event(self, event):
        h, v = self._horizontal, self._vertical
        if event.type() == QEvent.ScrollPrepare:
            event.setViewportSize(self._viewport.size())
            event.setContentPosRange(QRectF(h.minimum(), v.minimum(),
                                            h.maximum() - h.minimum(), v.maximum() - v.minimum()))
            event.setContentPos(QPointF(h.value(), v.value()))
        else:
            pos = event.contentPos()
            h.setValue(pos.toPoint().x())
            v.setValue(pos.toPoint().y())
        event.accept()
        return True

    def eventFilter(self, watched, event):
        """Route viewport input to the viewport event hook."""
        if watched is self._viewport:
            return bool(_virtual(self, "viewportEvent")(event))
        return super().eventFilter(watched, event)

    def wheelEvent(self, event):
        """Scroll along the wheel's dominant available axis."""
        delta = event.angleDelta()
        horizontal = abs(delta.x()) > abs(delta.y()) or (
            event.modifiers() & Qt.ShiftModifier and delta.y() != 0)
        bar = self._horizontal if horizontal else self._vertical
        if type(bar).minimum(bar) == type(bar).maximum(bar):
            bar = self._vertical if horizontal else self._horizontal
        units = (delta.x() or delta.y()) if bar is self._horizontal else (delta.y() or delta.x())
        # Shift selects the axis here, so it should not also switch to page scrolling.
        bar._scroll_wheel(units, event, page=bool(event.modifiers() & Qt.ControlModifier))

    def keyPressEvent(self, event):
        """Route navigation keys to the matching scroll bar."""
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self._horizontal.keyPressEvent(event)
        elif event.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End):
            _virtual(self._vertical, "keyPressEvent")(event)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        """Draw the frame and the intersection of the two scrollbars."""
        super().paintEvent(event)
        if self._qss_context is not None and not self._scroll_corner_rect.isEmpty():
            option = QStyleOption()
            option.initFrom(self)
            option.rect = self._scroll_corner_rect
            with QStylePainter(self) as painter:
                painter.drawPrimitive(QStyle.PE_PanelScrollAreaCorner, option)

    def resizeEvent(self, event):
        """Reposition the viewport and the scroll bars."""
        self._layout_viewport()
        super().resizeEvent(event)

    def showEvent(self, event):
        """Lay out the viewport and optionally cache its initial size hint."""
        self._layout_viewport()
        if self._adjust_policy == self.AdjustToContentsOnFirstShow:
            self._first_hint = _virtual(self, "sizeHint")()
        super().showEvent(event)

    def event(self, event):
        """Reflow the viewport when control geometry or direction changes."""
        if event.type() in (QEvent.ScrollPrepare, QEvent.Scroll) and "_horizontal" in self.__dict__:
            return self._scroll_event(event)
        result = super().event(event)
        if "_viewport_margins" in self.__dict__ and event.type() in (
                QEvent.ContentsRectChange, QEvent.LayoutDirectionChange, QEvent.StyleChange, QEvent.LayoutRequest):
            self._layout_viewport()
        return result

    def childEvent(self, event):
        """Forget scroll-bar adornments removed by their owner."""
        if event.removed() and "_bar_widgets" in self.__dict__:
            child = event.child()
            if child is self._corner:
                self._corner = None
            self._bar_widgets = [(widget, side) for widget, side in self._bar_widgets if widget is not child]
        super().childEvent(event)


_VIEWPORT_DROP_HANDLERS = {
    QEvent.DragEnter: "dragEnterEvent", QEvent.DragMove: "dragMoveEvent",
    QEvent.DragLeave: "dragLeaveEvent", QEvent.Drop: "dropEvent",
}
