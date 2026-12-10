"""Kernel routing for in-process drags and native file and text drops."""

from math import ceil
from pathlib import Path
import sys

import skia
from time import monotonic
from weakref import WeakKeyDictionary

from kestrelui.core._dispatch import _signal
from kestrelui.core import QEventLoop, QMimeData, QPoint, QPointF, QRect, QTimer, Qt
from kestrelui.gui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent
from kestrelui.platform.base import ExternalDropEvent, KeyEvent, MouseButtonEvent, MouseMoveEvent

from ._input import _available, _contains
from ._paint import _clip


def _proposed(actions, default, modifiers):
    if sys.platform == "darwin":
        requested = Qt.CopyAction if modifiers & Qt.AltModifier else Qt.IgnoreAction
    else:
        control = bool(modifiers & Qt.ControlModifier)
        shift = bool(modifiers & Qt.ShiftModifier)
        requested = (Qt.LinkAction if control and shift else Qt.CopyAction if control
                     else Qt.MoveAction if shift else Qt.IgnoreAction)
    return requested if requested & actions else default


def _drop_target(window, point):
    if window is None or not _contains(window, window.mapFromGlobal(point)):
        return None
    local = window.mapFromGlobal(point)
    target = window._child_at(local.x(), local.y()) or window
    while target is not None:
        if _available(target) and target.acceptDrops():
            return target
        target = None if target.isWindow() else target.parentWidget()
    return None


class _DragSession:
    def __init__(self, app, drag):
        self.app, self.drag = app, drag
        self.loop = QEventLoop()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._flush_move)
        self.position = None
        self.window = None
        self.target = None
        self.entered = False
        self.answer = QRect()
        self.response = None
        self.action = Qt.IgnoreAction
        self.result = Qt.IgnoreAction
        self.finished = False
        self.pending = False
        self.next_move = 0
        self.overlay = QRect()
        self.overlay_parts = []
        self.custom_cursor = False

    def _event(self, cls):
        local = type(self.target).mapFromGlobal(self.target, self.position)
        event = cls(local, self.drag.supportedActions(), self.drag.mimeData(),
                    self.app.mouseButtons(), self.app.keyboardModifiers())
        event._scene_pos = type(self.window).mapFromGlobal(self.window, self.position)
        event._global_pos = QPointF(self.position)
        event._source = self.drag.source()
        event._receiver = self.target
        event._proposed = event._action = self._proposal()
        event._spontaneous = True
        return event

    def _proposal(self):
        return _proposed(self.drag.supportedActions(), self.drag.defaultAction(),
                         self.app.keyboardModifiers())

    def _send(self, cls):
        target = self.target
        event = self._event(cls)
        self.app.sendEvent(target, event)
        if self.finished or self.target is not target:
            return
        if not _available(target):
            self._leave()
            return
        if cls is QDragEnterEvent:
            self.entered = event.isAccepted()
            if self.entered:
                self._set_target(target)
                if self.finished:
                    return
        if isinstance(event, QDragMoveEvent):
            self.answer = event.answerRect() if event._cache else QRect()
        self.response = (self.position, event.proposedAction(), event.keyboardModifiers(),
                         event.mouseButtons(), event.isAccepted())
        self._set_action(event.dropAction() if event.isAccepted() else Qt.IgnoreAction)
        return event

    def _set_action(self, action):
        if action != self.action:
            self.action = action
            _signal(self.drag, "actionChanged").emit(action)

    def _set_target(self, target):
        if target is not self.drag._target:
            self.drag._target = target
            _signal(self.drag, "targetChanged").emit(target)

    def _leave(self):
        target, self.target = self.target, None
        entered, self.entered = self.entered, False
        self.answer = QRect()
        self.response = None
        self.pending = False
        if entered and target is not None and not target._deleted:
            event = QDragLeaveEvent()
            event._spontaneous = True
            self.app.sendEvent(target, event)
        self._set_target(None)
        self._set_action(Qt.IgnoreAction)

    def _retarget(self):
        target = _drop_target(self.window, self.position)
        if target is self.target:
            return False
        self._leave()
        if target is not None and not self.finished:
            self.target = target
            self._send(QDragEnterEvent)
        return True

    def _response_current(self):
        if self.response is None:
            return False
        position, proposal, mods, buttons, _ = self.response
        return (proposal == self._proposal() and mods == self.app.keyboardModifiers()
                and buttons == self.app.mouseButtons() and
                (position == self.position or self.answer.contains(
                    self.target.mapFromGlobal(self.position).toPoint())))

    def move(self, window, point, *, release=False):
        old = self.window
        self.window, self.position = window, point
        if old is not window and old is not None:
            old._request_update(self.overlay)
            self.overlay = QRect()
        changed = self._retarget()
        if self.finished:
            return
        if release:
            # The release removes the initiating button. A cached rejection
            # still applies when position and modifiers did not change.
            rejected = False
            if self.response is not None:
                previous, proposal, mods, _, accepted = self.response
                rejected = (not accepted and proposal == self._proposal()
                            and mods == self.app.keyboardModifiers()
                            and (previous == point or self.answer.contains(
                                self.target.mapFromGlobal(point).toPoint())))
            if self.entered and not rejected:
                event = self._send(QDropEvent)
                if event is not None and event.isAccepted() and event.dropAction():
                    self.finish(event.dropAction())
                    return
            self.finish()
            return
        if self.entered and (not changed or not self.answer.isEmpty()):
            if not self._response_current():
                self.pending = True
                remaining = self.next_move - monotonic()
                if remaining <= 0:
                    self._flush_move()
                elif not self.timer.isActive():
                    self.timer.start(ceil(remaining * 1000))
        self._update_overlay()

    def _flush_move(self):
        if not self.finished and self.pending and self.entered:
            self.pending = False
            if not self._response_current():
                self.next_move = monotonic() + 1 / 60
                self._send(QDragMoveEvent)
                self._update_overlay()

    def _update_overlay(self):
        if self.finished:
            return
        cursor = self.drag._cursors.get(self.action)
        custom_cursor = bool(cursor is not None and not cursor.isNull())
        if custom_cursor != self.custom_cursor:
            self.custom_cursor = custom_cursor
            if custom_cursor:
                self.app.setOverrideCursor(Qt.BlankCursor)
            else:
                self.app.restoreOverrideCursor()
        if self.window is None:
            return
        point = self.window.mapFromGlobal(self.position).toPoint()
        parts = [(self.drag._pixmap, point - self.drag.hotSpot(), 0.8)]
        if custom_cursor:
            parts.append((cursor, point, 1.0))
        damage = QRect()
        for pixmap, origin, _ in parts:
            if not pixmap.isNull():
                dpr = pixmap.devicePixelRatio()
                damage = damage.united(QRect(origin.x(), origin.y(), ceil(pixmap.width() / dpr),
                                             ceil(pixmap.height() / dpr)))
        self.window._request_update(self.overlay.united(damage))
        self.overlay, self.overlay_parts = damage, parts

    def paint(self, canvas, damage):
        if self.overlay.isEmpty():
            return
        saved = canvas.save()
        try:
            _clip(canvas, damage)
            for pixmap, point, opacity in self.overlay_parts:
                if not pixmap.isNull():
                    scale = pixmap.devicePixelRatio()
                    destination = skia.Rect.MakeXYWH(point.x(), point.y(), pixmap.width() / scale,
                                                      pixmap.height() / scale)
                    canvas.drawImageRect(pixmap._skia_image(), destination, skia.SamplingOptions(),
                                         skia.Paint(Alphaf=opacity))
        finally:
            canvas.restoreToCount(saved)

    def finish(self, result=Qt.IgnoreAction):
        if self.finished:
            return
        self.finished = True
        self.result = result
        self.timer.stop()
        if self.window is not None:
            self.window._request_update(self.overlay)
        if self.custom_cursor:
            self.app.restoreOverrideCursor()
        self.window = None
        if result == Qt.IgnoreAction:
            self.app._eaten_buttons |= self.app.mouseButtons()
            self.app._implicit_grabber = None
            self._leave()
        self.loop.quit()


class _DragRouter:
    def _init_dragdrop(self):
        self._drag_session = None
        self._drop_pointer = WeakKeyDictionary()
        self._file_drops = WeakKeyDictionary()

    def _exec_drag(self, drag):
        self._last_press = None
        session = self._drag_session = _DragSession(self, drag)
        source = drag.source()

        def cancel_destroyed():
            session.finish()

        try:
            source.destroyed.connect(cancel_destroyed)
            if self._cursor_pos is not None:
                point = QPointF(self._cursor_pos)
                session.move(self._drag_window(point), point)
            session.loop.exec()
            return session.result
        finally:
            session.finish()
            if not source._deleted:
                source.destroyed.disconnect(cancel_destroyed)
            self._drag_session = None

    def _drag_window(self, point):
        popup = self.activePopupWidget()
        windows = (popup,) if popup is not None else reversed(tuple(self._shown_windows))
        return next((window for window in windows if _available(window)
                     and not self._blocking_window(window)
                     and not window.testAttribute(Qt.WA_TransparentForMouseEvents)
                     and _contains(window, window.mapFromGlobal(point))), None)

    def _drag_leaves_window(self, window):
        session = self._drag_session
        if session is not None and session.window is window:
            session.move(None, session.position)

    def _drag_pointer_event(self, window, raw):
        self._drop_pointer[window] = QPointF(raw.x, raw.y)
        session = self._drag_session
        if session is None or session.finished:
            return False
        self._modifiers = Qt.KeyboardModifier(raw.modifiers)
        if isinstance(raw, (MouseMoveEvent, MouseButtonEvent)):
            self._mouse_buttons = Qt.MouseButtons(raw.buttons)
            point = window.mapToGlobal(self._drop_pointer[window])
            self._cursor_pos = point.toPoint()
            released = isinstance(raw, MouseButtonEvent) and not raw.pressed and not raw.buttons
            if released:
                self._implicit_grabber = None
            session.move(self._drag_window(point), point, release=released)
        return True

    def _drag_key_event(self, raw):
        session = self._drag_session
        if session is None:
            return False
        if isinstance(raw, KeyEvent):
            old = self._modifiers
            self._modifiers = Qt.KeyboardModifier(raw.modifiers)
            if raw.pressed and raw.key == Qt.Key_Escape:
                session.finish()
            elif old != self._modifiers and session.position is not None:
                session.move(session.window, session.position)
        return True

    def _external_drop_event(self, window, raw):
        if isinstance(raw, ExternalDropEvent):
            self._deliver_external_drop(window, QPointF(raw.x, raw.y), raw.mime)
            return
        if raw.phase == "begin":
            self._file_drops[window] = ([], [])
            return
        files, texts = self._file_drops.setdefault(window, ([], []))
        if raw.phase == "file":
            files.append(raw.text)
        elif raw.phase == "text":
            texts.append(raw.text)
        elif raw.phase == "complete":
            self._file_drops.pop(window, None)
            mime = QMimeData()
            if files:
                mime.setUrls([Path(path).absolute().as_uri() for path in files])
            if texts:
                mime.setText("\n".join(texts))
            if mime.formats():
                point = self._drop_pointer.get(window, QPointF(window.width() / 2, window.height() / 2))
                self._deliver_external_drop(window, point, mime)

    def _deliver_external_drop(self, window, point, mime):
        if self._blocking_window(window):
            return
        global_point = type(window).mapToGlobal(window, point)
        target = _drop_target(window, global_point)
        if target is None:
            return
        arguments = (type(target).mapFromGlobal(target, global_point), Qt.CopyAction, mime,
                     Qt.NoButton, Qt.NoModifier)
        event = QDragEnterEvent(*arguments)
        event._scene_pos, event._global_pos = QPointF(point), QPointF(global_point)
        event._spontaneous = True
        event._receiver = target
        self.sendEvent(target, event)
        if event.isAccepted() and _available(target) and target.acceptDrops():
            drop = QDropEvent(*arguments)
            drop._scene_pos, drop._global_pos = QPointF(point), QPointF(global_point)
            drop._spontaneous = True
            drop._receiver = target
            self.sendEvent(target, drop)
