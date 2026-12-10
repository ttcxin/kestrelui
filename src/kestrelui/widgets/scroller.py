"""Clock-driven kinetic scrolling using the Qt scroll event protocol."""

from enum import IntEnum
from math import copysign, hypot
from typing import NamedTuple
from weakref import WeakKeyDictionary

from kestrelui.core._dispatch import _signal
from kestrelui.core import QCoreApplication, QEasingCurve, QEvent, QObject, QPointF, QRectF, QSizeF, Qt, Signal
from kestrelui.core.animation import _AnimationDriver
from kestrelui.gui.windowevents import QScrollEvent, QScrollPrepareEvent


class QScrollerProperties:
    """A copyable collection of kinetic scroll metrics and policies."""

    class OvershootPolicy(IntEnum):
        """Overshoot availability at a content boundary."""

        OvershootWhenScrollable = 0
        OvershootAlwaysOff = 1
        OvershootAlwaysOn = 2

    class FrameRates(IntEnum):
        """The preferred sample rate of scroll animation."""

        Standard = 0
        Fps60 = 1
        Fps30 = 2
        Fps20 = 3

    class ScrollMetric(IntEnum):
        """Index a kinetic scrolling metric."""

        MousePressEventDelay = 0
        DragStartDistance = 1
        DragVelocitySmoothingFactor = 2
        AxisLockThreshold = 3
        ScrollingCurve = 4
        DecelerationFactor = 5
        MinimumVelocity = 6
        MaximumVelocity = 7
        MaximumClickThroughVelocity = 8
        AcceleratingFlickMaximumTime = 9
        AcceleratingFlickSpeedupFactor = 10
        SnapPositionRatio = 11
        SnapTime = 12
        OvershootDragResistanceFactor = 13
        OvershootDragDistanceFactor = 14
        OvershootScrollDistanceFactor = 15
        OvershootScrollTime = 16
        HorizontalOvershootPolicy = 17
        VerticalOvershootPolicy = 18
        FrameRate = 19
        ScrollMetricCount = 20

    locals().update(OvershootPolicy.__members__)
    locals().update(FrameRates.__members__)
    locals().update(ScrollMetric.__members__)

    _default = None

    def __init__(self, other=None):
        if other is None:
            other = self._default
        defaults = (
            .25, .002, .8, 0., QEasingCurve(QEasingCurve.OutQuad), .125, .025, 1.,
            .0665, .4, 1.5, .5, .3, .5, .5, .5, .5, self.OvershootWhenScrollable,
            self.OvershootWhenScrollable, self.Standard,
        )
        self._metrics = self._copy_metrics(other._metrics if other is not None else defaults)

    @staticmethod
    def _copy_metrics(metrics):
        return [QEasingCurve(value) if isinstance(value, QEasingCurve) else value for value in metrics]

    @staticmethod
    def setDefaultScrollerProperties(properties):
        """Copy the default settings used by future scrollers."""
        QScrollerProperties._default = QScrollerProperties(properties)

    @staticmethod
    def unsetDefaultScrollerProperties():
        """Restore the toolkit defaults for future scrollers."""
        QScrollerProperties._default = None

    def scrollMetric(self, metric):
        """Return the value of a scroll metric."""
        value = self._metrics[self.ScrollMetric(metric)]
        return QEasingCurve(value) if isinstance(value, QEasingCurve) else value

    def setScrollMetric(self, metric, value):
        """Set the given metric, converting it to the appropriate value type."""
        metric = self.ScrollMetric(metric)
        converters = {
            QScrollerProperties.ScrollingCurve: QEasingCurve, QScrollerProperties.FrameRate: self.FrameRates,
            QScrollerProperties.HorizontalOvershootPolicy: self.OvershootPolicy, QScrollerProperties.VerticalOvershootPolicy: self.OvershootPolicy,
        }
        self._metrics[metric] = converters.get(metric, float)(value)

    def __eq__(self, other):
        if not isinstance(other, QScrollerProperties):
            return False
        def values(properties):
            return [v.__dict__ if isinstance(v, QEasingCurve) else v for v in properties._metrics]
        return values(self) == values(other)


class _SnapInterval(NamedTuple):
    start: float
    interval: float


def _norm(point):
    return hypot(point.x(), point.y())


class QScroller(QObject):
    """Drive drag, release, snap, and programmatic scroll sequences."""

    class State(IntEnum):
        """State of the content interaction."""

        Inactive = 0
        Pressed = 1
        Dragging = 2
        Scrolling = 3

    class Input(IntEnum):
        """Input transitions accepted by handleInput."""

        InputPress = 1
        InputMove = 2
        InputRelease = 3

    class ScrollerGestureType(IntEnum):
        """Pointer sequences a scroller can grab."""

        TouchGesture = 0
        LeftMouseButtonGesture = 1
        RightMouseButtonGesture = 2
        MiddleMouseButtonGesture = 3

    locals().update(State.__members__)
    locals().update(Input.__members__)
    locals().update(ScrollerGestureType.__members__)
    stateChanged = Signal(State)
    scrollerPropertiesChanged = Signal(QScrollerProperties)

    _scrollers = WeakKeyDictionary()
    _gesture_type = Qt.GestureType(int(Qt.CustomGesture) + 0x10000)

    def __init__(self, target):
        super().__init__(target)
        self._target = target
        self._input_widget = None
        self._gesture = None
        self._saved_touch = False
        self._press_event = None
        self._replaying = False
        self._contact_id = None
        self._state = self.Inactive
        self._settings = QScrollerProperties()
        self._driver = _AnimationDriver.instance()
        self._range = QRectF()
        self._view_size = QSizeF()
        self._position = self._velocity = self._overshoot = QPointF()
        self._phase = None
        self._last_tick = 0.
        self._sequence_started = False
        self._snap = [(), ()]

    @staticmethod
    def hasScroller(target):
        """Return whether a scroller has already been associated with the target."""
        return target in QScroller._scrollers

    @staticmethod
    def scroller(target):
        """Return or create the scroller for a scroll receiver."""
        result = QScroller._scrollers.get(target)
        if result is None or result._deleted:
            result = QScroller._scrollers[target] = QScroller(target)
        return result

    @staticmethod
    def activeScrollers():
        """Return the scrollers currently receiving or animating a sequence."""
        return [s for s in QScroller._scrollers.values() if s.state() != s.Inactive]

    @staticmethod
    def grabGesture(target, scrollGestureType=TouchGesture):
        """Install the selected input gesture on the target or its viewport."""
        scroller = QScroller.scroller(target)
        scroller._ungrab()
        scroller._gesture = QScroller.ScrollerGestureType(scrollGestureType)
        from .abstractitemview import QAbstractItemView
        from .abstractscrollarea import QAbstractScrollArea

        area = target if isinstance(target, QAbstractScrollArea) else getattr(target, "parentWidget", lambda: None)()
        if isinstance(area, QAbstractItemView) and target in (area, area.viewport()):
            area.setHorizontalScrollMode(area.ScrollPerPixel)
            area.setVerticalScrollMode(area.ScrollPerPixel)
        scroller._attach(target.viewport() if isinstance(target, QAbstractScrollArea) else target)
        return QScroller._gesture_type

    @staticmethod
    def grabbedGesture(target):
        """Return the registered gesture type, or zero if there is no grab."""
        scroller = QScroller._scrollers.get(target)
        return QScroller._gesture_type if scroller is not None and scroller._gesture is not None else 0

    @staticmethod
    def ungrabGesture(target):
        """Remove the target's kinetic pointer gesture."""
        scroller = QScroller._scrollers.get(target)
        if scroller is not None:
            scroller._ungrab()

    def _attach(self, widget):
        self._input_widget = widget
        widget.installEventFilter(self)
        if self._gesture == self.TouchGesture and hasattr(widget, "setAttribute"):
            self._saved_touch = widget.testAttribute(Qt.WA_AcceptTouchEvents)
            widget.setAttribute(Qt.WA_AcceptTouchEvents)

    def _ungrab(self):
        widget = self._input_widget
        if widget is not None and not widget._deleted:
            widget.removeEventFilter(self)
            if self._gesture == self.TouchGesture and hasattr(widget, "setAttribute"):
                widget.setAttribute(Qt.WA_AcceptTouchEvents, self._saved_touch)
        self._gesture = self._input_widget = None
        type(self).stop(self)

    def _destroy(self):
        if not self._deleted and not self._destroying:
            self._ungrab()
            if self._scrollers.get(self._target) is self:
                self._scrollers.pop(self._target, None)
            super()._destroy()

    def target(self):
        """Return the object receiving the scrolling protocol."""
        return self._target

    def state(self):
        """Return the current scrolling state."""
        return self._state

    def _set_state(self, state):
        if state != self._state:
            self._state = state
            _signal(self, "stateChanged").emit(state)

    def scrollerProperties(self):
        """Return a copy of the current settings."""
        return QScrollerProperties(self._settings)

    def setScrollerProperties(self, properties):
        """Copy new settings and announce changes."""
        properties = QScrollerProperties(properties)
        if self._settings != properties:
            self._settings = properties
            _signal(self, "scrollerPropertiesChanged").emit(QScrollerProperties(properties))

    def pixelPerMeter(self):
        """Return the estimated logical pixels per physical metre on each axis."""
        target = self._target
        screen = target.screen() if hasattr(target, "screen") else None
        dpi = screen.logicalDotsPerInch() / screen.devicePixelRatio() if screen else 96
        scale = dpi / .0254
        return QPointF(scale, scale)

    def velocity(self):
        """Return current scroll speed in metres per second."""
        units = type(self).pixelPerMeter(self)
        return QPointF(self._velocity.x() / units.x(), self._velocity.y() / units.y())

    def finalPosition(self):
        """Return the current animation's clamped destination."""
        return QPointF(self._phase[2] if self._phase is not None else self._position)

    def _metric(self, key):
        return self._settings._metrics[key]

    def _now(self):
        return self._driver._timestamp() / 1_000_000

    def _prepare(self, point):
        if self._target._deleted or self._target._destroying:
            return False
        event = QScrollPrepareEvent(point)
        event.ignore()
        QCoreApplication.sendEvent(self._target, event)
        if not event.isAccepted():
            return False
        self._range = event.contentPosRange().normalized()
        self._view_size = event.viewportSize()
        self._position = self._clamp(event.contentPos())
        return True

    def resendPrepareEvent(self):
        """Refresh viewport geometry and valid positions from the receiver."""
        self._prepare(QPointF())

    def _clamp(self, point):
        bounds = self._range
        return QPointF(max(bounds.left(), min(point.x(), bounds.right())),
                       max(bounds.top(), min(point.y(), bounds.bottom())))

    def _send(self, point, overshoot=QPointF(), *, finish=False):
        self._position, self._overshoot = QPointF(point), QPointF(overshoot)
        if self._target._deleted or self._target._destroying or (finish and not self._sequence_started):
            return
        state = (QScrollEvent.ScrollFinished if finish else
                 QScrollEvent.ScrollUpdated if self._sequence_started else QScrollEvent.ScrollStarted)
        self._sequence_started = not finish
        QCoreApplication.sendEvent(self._target, QScrollEvent(point, overshoot, state))

    def _limit_overshoot(self, overshoot, distance_factor):
        values = []
        for value, viewport, content, policy in (
            (overshoot.x(), self._view_size.width(), self._range.width(), QScrollerProperties.HorizontalOvershootPolicy),
            (overshoot.y(), self._view_size.height(), self._range.height(), QScrollerProperties.VerticalOvershootPolicy),
        ):
            mode = self._metric(policy)
            limit = max(0., viewport * distance_factor)
            enabled = mode == self._settings.OvershootAlwaysOn or (
                content > 0 and mode == self._settings.OvershootWhenScrollable)
            values.append(copysign(min(limit, abs(value)), value) if enabled else 0.)
        return QPointF(*values)

    def _drag_to(self, point):
        delta = self._press - point
        if self._locked_axis == Qt.Horizontal:
            delta.setY(0)
        elif self._locked_axis == Qt.Vertical:
            delta.setX(0)
        position = self._origin + delta
        clamped = self._clamp(position)
        over = (position - clamped) * self._metric(QScrollerProperties.OvershootDragResistanceFactor)
        self._send(clamped, self._limit_overshoot(over, self._metric(QScrollerProperties.OvershootDragDistanceFactor)))

    def _sample(self, point, now):
        elapsed = now - self._pointer_time
        change = self._pointer - point
        if elapsed > 0 and _norm(change):
            velocity = change / elapsed
            factor = min(1., max(0., self._metric(QScrollerProperties.DragVelocitySmoothingFactor)))
            self._velocity = velocity if self._last_motion is None else self._velocity * (1 - factor) + velocity * factor
            self._last_motion = now
        self._pointer, self._pointer_time = QPointF(point), now

    def handleInput(self, input, position, timestamp=0):
        """Feed a press, move or release in viewport coordinates and milliseconds."""
        action = self.Input(input)
        point = QPointF(position)
        now = float(timestamp) / 1000 if timestamp else self._now()
        if action == self.InputPress:
            type(self).stop(self)
            if not self._prepare(point):
                return False
            self._press = self._pointer = point
            self._pointer_time = now
            self._last_motion = None
            self._origin = QPointF(self._position)
            self._locked_axis = None
            self._set_state(self.Pressed)
            return False
        if self._state not in (self.Pressed, self.Dragging):
            return False
        self._sample(point, now)
        if self._state == self.Pressed:
            if action == self.InputRelease:
                type(self).stop(self)
                return False
            delta = self._press - point
            if _norm(delta) < max(0., self._metric(QScrollerProperties.DragStartDistance)) * type(self).pixelPerMeter(self).x():
                return False
            ratio = max(0., self._metric(QScrollerProperties.AxisLockThreshold))
            if abs(delta.y()) < abs(delta.x()) * ratio:
                self._locked_axis = Qt.Horizontal
            elif abs(delta.x()) < abs(delta.y()) * ratio:
                self._locked_axis = Qt.Vertical
            self._set_state(self.Dragging)
        self._drag_to(point)
        if action == self.InputRelease:
            self._release(now)
        return True

    def _release(self, now):
        velocity = self._velocity
        if self._locked_axis == Qt.Horizontal:
            velocity.setY(0)
        elif self._locked_axis == Qt.Vertical:
            velocity.setX(0)
        max_speed = self._metric(QScrollerProperties.MaximumVelocity) * type(self).pixelPerMeter(self).x()
        speed = _norm(velocity)
        if max_speed >= 0 and speed > max_speed:
            velocity = velocity * (max_speed / speed)
            speed = max_speed
        if (self._last_motion is None or now - self._last_motion > .15 or
                speed < self._metric(QScrollerProperties.MinimumVelocity) * type(self).pixelPerMeter(self).x()):
            velocity = QPointF()
            speed = 0.
        deceleration = max(.01, self._metric(QScrollerProperties.DecelerationFactor))
        duration = min(1.5, speed / (type(self).pixelPerMeter(self).x() * deceleration * 12))
        proposed = self._position + velocity * (duration / 2)
        target = self._snap_to(proposed)
        overshoot = self._limit_overshoot(proposed - self._clamp(proposed),
                                          self._metric(QScrollerProperties.OvershootScrollDistanceFactor))
        if not self._overshoot.isNull():
            overshoot = QPointF()
        self._animate(target, duration, over=overshoot, kinetic=True)

    def _snap_to(self, point):
        point = self._clamp(point)
        result = []
        for value, snaps, minimum, maximum in (
            (point.x(), self._snap[0], self._range.left(), self._range.right()),
            (point.y(), self._snap[1], self._range.top(), self._range.bottom()),
        ):
            if isinstance(snaps, _SnapInterval):
                start, interval = snaps
                index = (value - start) / interval
                lower = start + int(index // 1) * interval
                upper = lower + interval
                snaps = (lower, upper)
            candidates = sorted(p for p in snaps if minimum <= p <= maximum)
            if not candidates:
                result.append(value)
                continue
            lower = max((p for p in candidates if p <= value), default=candidates[0])
            upper = min((p for p in candidates if p >= value), default=candidates[-1])
            ratio = self._metric(QScrollerProperties.SnapPositionRatio)
            result.append(lower if value - lower < (upper - lower) * ratio else upper)
        return QPointF(*result)

    def _set_snap(self, axis, positions, interval):
        if interval is None:
            self._snap[axis] = tuple(sorted({float(p) for p in positions}))
        elif interval > 0:
            self._snap[axis] = _SnapInterval(float(positions), float(interval))
        else:
            self._snap[axis] = ()

    def setSnapPositionsX(self, positions, interval=None):
        """Set explicit horizontal snap positions or a repeating interval."""
        self._set_snap(0, positions, interval)

    def setSnapPositionsY(self, positions, interval=None):
        """Set explicit vertical snap positions or a repeating interval."""
        self._set_snap(1, positions, interval)

    def _animate(self, target, duration, *, over=QPointF(), kinetic=False):
        start = self._position + self._overshoot
        end = target + over
        if kinetic and duration == 0 and target != self._position:
            duration = self._metric(QScrollerProperties.SnapTime)
        if duration <= 0 or start == end:
            if not self._overshoot.isNull():
                duration = max(.001, self._metric(QScrollerProperties.OvershootScrollTime))
            else:
                if target != self._position:
                    self._send(target)
                type(self).stop(self)
                return
        self._phase = (self._now(), QPointF(start), QPointF(target), QPointF(end), duration, False)
        self._last_tick = float("-inf")
        self._set_state(self.Scrolling)
        if not self._sequence_started:
            self._send(self._position, self._overshoot)
        self._driver._add_tick(self._tick)

    def _tick(self, now):
        if self._phase is None:
            return
        began, start, target, end, duration, returning = self._phase
        progress = min(1., max(0., (now - began) / duration))
        rate = {self._settings.Fps30: 30, self._settings.Fps20: 20}.get(self._metric(QScrollerProperties.FrameRate), 60)
        if progress < 1 and now - self._last_tick < .95 / rate:
            return
        curve = self._metric(QScrollerProperties.ScrollingCurve)
        new = end if progress >= 1 else start + (end - start) * curve.valueForProgress(progress)
        elapsed = now - self._last_tick
        if 0 < elapsed < float("inf"):
            self._velocity = (new - (self._position + self._overshoot)) / elapsed
        self._last_tick = now
        if progress < 1:
            position = self._clamp(new)
            self._send(position, new - position)
        elif not returning and end != target:
            self._phase = (began + duration, end, target, target,
                           max(.001, self._metric(QScrollerProperties.OvershootScrollTime)), True)
            self._tick(now)
        else:
            self._position = target
            type(self).stop(self)

    def stop(self):
        """Stop immediately, returning overshoot to the content range."""
        self._driver._remove_tick(self._tick)
        self._phase = None
        self._velocity = QPointF()
        self._press_event = self._contact_id = None
        self._send(self._position, finish=True)
        self._set_state(self.Inactive)

    def scrollTo(self, pos, scrollTime=300):
        """Animate the content origin to a position in the valid range."""
        type(self).stop(self)
        if self._prepare(QPointF()):
            self._animate(self._clamp(QPointF(pos)), max(0., float(scrollTime)) / 1000)

    def ensureVisible(self, rect, xmargin, ymargin, scrollTime=300):
        """Scroll the smallest distance needed to reveal a content rectangle."""
        type(self).stop(self)
        if not self._prepare(QPointF()):
            return
        rect = QRectF(rect).adjusted(-xmargin, -ymargin, xmargin, ymargin)
        result = []
        for near, far, current, extent in (
            (rect.left(), rect.right(), self._position.x(), self._view_size.width()),
            (rect.top(), rect.bottom(), self._position.y(), self._view_size.height()),
        ):
            result.append(near if near < current else max(current, min(near, far - extent)))
        self._animate(self._clamp(QPointF(*result)), max(0., float(scrollTime)) / 1000)

    def eventFilter(self, watched, event):
        """Convert a grabbed mouse or touch sequence to scroller input."""
        if self._replaying or watched is not self._input_widget:
            return False
        kind = event.type()
        if kind in (QEvent.Hide, QEvent.TouchCancel):
            type(self).stop(self)
        if self._gesture == self.TouchGesture:
            return self._touch_input(event)
        return self._mouse_input(event)

    def _touch_input(self, event):
        kind = event.type()
        if kind not in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd):
            return False
        points = event.touchPoints()
        if kind == QEvent.TouchBegin and points:
            type(self).handleInput(self, self.InputPress, points[0].pos())
            if type(self).state(self) == self.Pressed:
                self._contact_id = points[0].id()
        else:
            point = next((p for p in points if p.id() == self._contact_id), None)
            if point is None:
                return False
            action = self.InputRelease if point.state() == Qt.TouchPointReleased else self.InputMove
            type(self).handleInput(self, action, point.pos())
        if self._contact_id is not None or kind == QEvent.TouchEnd:
            event.accept()
            return True
        return False

    def _mouse_input(self, event):
        kind = event.type()
        if kind == QEvent.MouseMove and self._state in (self.Pressed, self.Dragging):
            return type(self).handleInput(self, self.InputMove, event.localPos())
        if kind not in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
            return False
        button = {self.LeftMouseButtonGesture: Qt.LeftButton, self.RightMouseButtonGesture: Qt.RightButton,
                  self.MiddleMouseButtonGesture: Qt.MiddleButton}.get(self._gesture)
        if event.button() != button:
            return False
        if kind != QEvent.MouseButtonRelease:
            type(self).handleInput(self, self.InputPress, event.localPos())
            if type(self).state(self) == self.Pressed:
                self._press_event = event
                event.accept()
                return True
        else:
            press = self._press_event
            if type(self).handleInput(self, self.InputRelease, event.localPos()):
                self._press_event = None
                event.accept()
                return True
            if press is not None:
                self._replaying = True
                try:
                    QCoreApplication.sendEvent(self._input_widget, press)
                finally:
                    self._replaying = False
        return False
