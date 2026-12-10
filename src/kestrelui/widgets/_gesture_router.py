"""Recognize gesture sequences from touch and SDL multi-gesture input."""

from math import atan2, degrees, hypot

from kestrelui.core import QEvent, QPointF, Qt
from kestrelui.core.animation import _AnimationDriver

from .gestures import (
    QGestureEvent, QGestureRecognizer, QPanGesture, QPinchGesture, QSwipeGesture,
    QTapAndHoldGesture, QTapGesture,
)


_BUILTINS = {
    Qt.PanGesture: QPanGesture, Qt.PinchGesture: QPinchGesture, Qt.SwipeGesture: QSwipeGesture,
    Qt.TapGesture: QTapGesture, Qt.TapAndHoldGesture: QTapAndHoldGesture,
}


def _length(point):
    return hypot(point.x(), point.y())


def _angle(point):
    return degrees(atan2(point.y(), point.x()))


def _difference(angle, previous):
    return (angle - previous + 180) % 360 - 180


def _time():
    return _AnimationDriver.instance()._timestamp() / 1_000_000


def _send(app, target, gestures):
    event = QGestureEvent(gestures)
    dispatch = getattr(target, "_dispatch_gesture", None)
    if dispatch is None:
        event.setWidget(target)
        handled = app.sendEvent(target, event)
    else:
        handled = dispatch(event)
    return {g for g in gestures if (handled or g.gestureType() in event._accepted_gestures)
            and event.isAccepted(g)}


class _GestureTrack:
    def __init__(self, app, target, event, grabs):
        self.app, self.target, self.grabs = app, target, grabs
        self.gestures, self.recognizers, self.receivers = {}, {}, {}
        point = event.touchPoints()[0]
        self.primary = point.id()
        self.start = point.screenPos()
        self.start_time = self.last_time = _time()
        self.last_speed = 0.
        self.distance = 0.
        self.pair = None
        self.held = False
        self.max_fingers = 0
        self._deliveries = {}
        self._finished_types = set()
        self._driver = _AnimationDriver.instance()
        for type, widget in grabs.items():
            recognizer = QGestureRecognizer._registered.get(type)
            gesture = _BUILTINS[type]() if type in _BUILTINS else recognizer.create(getattr(widget, "item", widget)) if recognizer else None
            if gesture is not None:
                gesture._type = type
                self.gestures[type] = gesture
                if recognizer is not None:
                    self.recognizers[type] = recognizer
        if Qt.TapAndHoldGesture in self.gestures:
            self._driver._add_tick(self._hold_tick)

    def _hold_tick(self, now):
        gesture = self.gestures.get(Qt.TapAndHoldGesture)
        if (gesture is not None and not self.held and self.max_fingers == 1 and self.distance < 10
                and now - self.start_time >= QTapAndHoldGesture.timeout() / 1000):
            gesture.setPosition(self.grabs[Qt.TapAndHoldGesture].mapFromGlobal(self.start))
            gesture.setHotSpot(self.start)
            self.held = True
            self._driver._remove_tick(self._hold_tick)
            self._emit(gesture, Qt.GestureFinished)
            self._flush()

    def _emit(self, gesture, state):
        gesture._state = state
        if state in (Qt.GestureFinished, Qt.GestureCanceled):
            self._finished_types.add(gesture.gestureType())
        widget = self.receivers.get(gesture.gestureType(), self.grabs[gesture.gestureType()])
        self._deliveries.setdefault(widget, []).append(gesture)

    def _flush(self):
        deliveries, self._deliveries = self._deliveries, {}
        accepted = set()
        for widget, gestures in deliveries.items():
            if widget._deleted:
                continue
            gestures = [g for g in gestures if g.gestureType() in widget._gesture_grabs]
            if not gestures:
                continue
            handled = _send(self.app, widget, gestures)
            for gesture in gestures:
                type = gesture.gestureType()
                if gesture in handled:
                    accepted.add(gesture)
                    self.receivers[type] = widget
                elif gesture.state() == Qt.GestureStarted or (
                        widget._gesture_grabs[type] & Qt.IgnoredGesturesPropagateToParent):
                    for parent in widget._ancestors():
                        flags = parent._gesture_grabs.get(type)
                        if parent is not widget and flags is not None and (
                                gesture.state() == Qt.GestureStarted or flags & Qt.ReceivePartialGestures):
                            if gesture in _send(self.app, parent, [gesture]):
                                self.receivers[type] = parent
                                accepted.add(gesture)
                                break
                        if parent.isWindow():
                            break
        for gesture in accepted:
            if gesture.gestureCancelPolicy() == gesture.CancelAllInContext and gesture.state() == Qt.GestureStarted:
                for other in self.gestures.values():
                    if other not in accepted and other.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                        self._emit(other, Qt.GestureCanceled)
        if self._deliveries:
            self._flush()

    def _update_pan(self, pos, elapsed):
        pan = self.gestures.get(Qt.PanGesture)
        if pan is None or (pan.state() == Qt.NoGesture and self.distance < 2):
            return
        offset = pos - self.start
        pan.setLastOffset(pan.offset())
        pan.setOffset(offset)
        if elapsed > 0:
            speed = _length(pan.delta()) / elapsed
            pan.setAcceleration((speed - self.last_speed) / elapsed)
            self.last_speed = speed
        pan.setHotSpot(pos)
        self._emit(pan, Qt.GestureStarted if pan.state() == Qt.NoGesture else Qt.GestureUpdated)

    def _update_pinch(self, points):
        pinch = self.gestures.get(Qt.PinchGesture)
        if pinch is None:
            return
        live = [p for p in points if p.state() != Qt.TouchPointReleased]
        if len(live) < 2:
            if self.pair is not None and pinch.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                self._emit(pinch, Qt.GestureFinished)
            self.pair = None
            return
        first, second = live[:2]
        pair = first.id(), second.id()
        vector = second.screenPos() - first.screenPos()
        radius, angle = _length(vector), _angle(vector)
        screen_center = (first.screenPos() + second.screenPos()) / 2
        center = self.grabs[Qt.PinchGesture].mapFromGlobal(screen_center)
        if pair != self.pair:
            self.pair = pair
            self._base_radius, self._last_radius, self._last_angle = radius, radius, angle
            pinch.setStartCenterPoint(center)
            pinch.setCenterPoint(center)
            pinch.setLastCenterPoint(center)
            return
        scale = radius / self._last_radius if self._last_radius else 1.
        rotation = _difference(angle, self._last_angle)
        change = QPinchGesture.ChangeFlags(0)
        if abs(scale - 1) > 1e-9:
            change |= pinch.ScaleFactorChanged
        if abs(rotation) > 1e-9:
            change |= pinch.RotationAngleChanged
        if center != pinch.centerPoint():
            change |= pinch.CenterPointChanged
        if change:
            pinch.setLastScaleFactor(pinch.scaleFactor())
            pinch.setScaleFactor(scale)
            pinch.setTotalScaleFactor(radius / self._base_radius if self._base_radius else 1.)
            pinch.setLastRotationAngle(pinch.rotationAngle())
            pinch.setRotationAngle(rotation)
            pinch.setTotalRotationAngle(pinch.totalRotationAngle() + rotation)
            pinch.setLastCenterPoint(pinch.centerPoint())
            pinch.setCenterPoint(center)
            pinch.setHotSpot(screen_center)
            pinch.setChangeFlags(change)
            pinch.setTotalChangeFlags(pinch.totalChangeFlags() | change)
            first_update = pinch.state() in (Qt.NoGesture, Qt.GestureFinished)
            self._emit(pinch, Qt.GestureStarted if first_update else Qt.GestureUpdated)
        self._last_radius, self._last_angle = radius, angle

    def _custom(self, event):
        consumed = False
        for type, recognizer in self.recognizers.items():
            if type in self._finished_types:
                continue
            gesture = self.gestures[type]
            receiver = self.grabs[type]
            result = recognizer.recognize(gesture, getattr(receiver, "item", receiver), event)
            consumed |= bool(result & recognizer.ConsumeEventHint)
            state = result & recognizer.ResultState_Mask
            if state == recognizer.TriggerGesture:
                self._emit(gesture, Qt.GestureStarted if gesture.state() == Qt.NoGesture else Qt.GestureUpdated)
            elif state == recognizer.FinishGesture:
                self._emit(gesture, Qt.GestureFinished)
            elif state == recognizer.CancelGesture and gesture.state() != Qt.NoGesture:
                self._emit(gesture, Qt.GestureCanceled)
        return consumed

    def handle(self, event):
        now = _time()
        points = event.touchPoints()
        self.max_fingers = max(self.max_fingers, len(points))
        primary = next((p for p in points if p.id() == self.primary), None)
        cancel = event.type() == QEvent.TouchCancel
        finish = event.type() in (QEvent.TouchEnd, QEvent.TouchCancel)
        if primary is not None:
            delta = primary.screenPos() - self.start
            self.distance = max(self.distance, _length(delta))
            if self.distance >= 10 or self.max_fingers > 1:
                self._driver._remove_tick(self._hold_tick)
            elif event.type() == QEvent.TouchEnd:
                self._hold_tick(now)
            if not finish and primary.state() == Qt.TouchPointMoved:
                self._update_pan(primary.screenPos(), now - self.last_time)

        if not cancel:
            self._update_pinch(points)
        consumed = self._custom(event)
        if finish:
            self._driver._remove_tick(self._hold_tick)
            if not cancel and primary is not None:
                pan = self.gestures.get(Qt.PanGesture)
                if pan is not None and pan.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                    pan.setLastOffset(pan.offset())
                    pan.setOffset(delta)
                tap = self.gestures.get(Qt.TapGesture)
                if tap is not None and self.max_fingers == 1 and self.distance < 10 and not self.held:
                    tap.setPosition(self.grabs[Qt.TapGesture].mapFromGlobal(primary.screenPos()))
                    tap.setHotSpot(primary.screenPos())
                    self._emit(tap, Qt.GestureFinished)
                swipe = self.gestures.get(Qt.SwipeGesture)
                duration = max(.001, now - self.start_time)
                if swipe is not None and _length(delta) >= 40 and _length(delta) / duration >= 350:
                    swipe.setSwipeAngle(-_angle(delta) % 360)
                    swipe.setHotSpot(primary.screenPos())
                    self._emit(swipe, Qt.GestureFinished)
            for gesture in self.gestures.values():
                if gesture.state() in (Qt.GestureStarted, Qt.GestureUpdated):
                    self._emit(gesture, Qt.GestureCanceled if cancel or gesture.gestureType() in self.recognizers
                               else Qt.GestureFinished)
        self.last_time = now
        self._flush()
        if finish:
            for type, recognizer in self.recognizers.items():
                recognizer.reset(self.gestures[type])
        return consumed


class _NativePinch:
    def __init__(self, app, widget):
        self.app, self.widget = app, widget
        self.gesture = QPinchGesture()
        self._driver = _AnimationDriver.instance()
        self._driver._add_tick(self.tick)
        self.last_time = _time()

    def update(self, screen, raw):
        g = self.gesture
        center = self.widget.mapFromGlobal(screen)
        if g.state() == Qt.NoGesture:
            g.setStartCenterPoint(center)
        g.setLastCenterPoint(g.centerPoint())
        g.setCenterPoint(center)
        g.setLastRotationAngle(g.rotationAngle())
        g.setRotationAngle(degrees(raw.angle))
        g.setTotalRotationAngle(g.totalRotationAngle() + g.rotationAngle())
        g.setLastScaleFactor(g.scaleFactor())
        g.setScaleFactor(max(.01, 1. + raw.distance))
        g.setTotalScaleFactor(g.totalScaleFactor() * g.scaleFactor())
        g.setChangeFlags(g.ScaleFactorChanged | g.RotationAngleChanged | g.CenterPointChanged)
        g.setTotalChangeFlags(g.changeFlags())
        g.setHotSpot(screen)
        g._state = Qt.GestureStarted if g.state() == Qt.NoGesture else Qt.GestureUpdated
        self.last_time = _time()
        _send(self.app, self.widget, [g])

    def tick(self, now):
        if self.widget._deleted or not self.widget.isVisible() or now - self.last_time >= .12:
            self.finish()

    def finish(self):
        self._driver._remove_tick(self.tick)
        if not self.widget._deleted and self.gesture.state() != Qt.GestureFinished:
            self.gesture._state = Qt.GestureFinished
            _send(self.app, self.widget, [self.gesture])


class _GestureRouter:
    def _init_gestures(self):
        self._gesture_tracks = {}
        self._native_pinches = {}

    @staticmethod
    def _grabbers(target, point):
        result = {}
        view = target.parentWidget()
        if view is not None and hasattr(view, "_item_gesture_targets"):
            for type, item_target in view._item_gesture_targets(target, point):
                result.setdefault(type, item_target)
        for parent in target._ancestors():
            for type, flags in parent._gesture_grabs.items():
                if parent is target or not flags & Qt.DontStartGestureOnChildren:
                    result.setdefault(type, parent)
            if parent.isWindow():
                break
        return result

    def _recognize_touch(self, target, event):
        if not hasattr(target, "_gesture_grabs"):
            return False
        key = event.window(), event.device()
        if event.type() == QEvent.TouchBegin:
            grabs = self._grabbers(target, event.touchPoints()[0].screenPos())
            if not grabs:
                return False
            self._gesture_tracks[key] = _GestureTrack(self, target, event, grabs)
        track = self._gesture_tracks.get(key)
        if track is None:
            return False
        if event.type() in (QEvent.TouchCancel, QEvent.TouchEnd):
            self._gesture_tracks.pop(key, None)
        return track.handle(event)

    def _native_gesture(self, window, event):
        if event.fingers < 2 or not window.isVisible():
            return
        sequence = self._touch_sequences.get((event.window_id, event.device_id))
        if sequence is not None and len(sequence.points) >= 2:
            return
        position = QPointF(event.x * window.width(), event.y * window.height())
        target = self._touch_target(window, position)
        if target is None:
            return
        screen = window.mapToGlobal(position)
        widget = self._grabbers(target, screen).get(Qt.PinchGesture)
        if widget is None:
            return
        track = self._native_pinches.get(event.device_id)
        if track is None or getattr(track.widget, "item", track.widget) is not getattr(widget, "item", widget) or track.gesture.state() == Qt.GestureFinished:
            if track is not None:
                track.finish()
            track = self._native_pinches[event.device_id] = _NativePinch(self, widget)
        track.update(screen, event)

    def _finish_gestures(self):
        for track in self._gesture_tracks.values():
            track._driver._remove_tick(track._hold_tick)
        self._gesture_tracks.clear()
        for track in self._native_pinches.values():
            track.finish()
        self._native_pinches.clear()
