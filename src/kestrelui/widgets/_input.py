"""Pointer hit testing, captures, and raw mouse event translation."""

from weakref import WeakSet

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QPoint, QPointF, Qt
from kestrelui.gui import QCursor
from kestrelui.gui._windowkeys import _key_text
from kestrelui.gui.events import QContextMenuEvent, QEnterEvent, QHoverEvent, QMouseEvent, QWheelEvent
from kestrelui.platform.base import MouseButtonEvent, MouseMoveEvent, WheelEvent


def _available(widget):
    return widget is not None and not widget._deleted and widget._visible and type(widget).isEnabled(widget)


def _contains(window, position):
    return 0 <= position.x() < type(window).width(window) and 0 <= position.y() < type(window).height(window)


class _MouseRouter:
    def _init_mouse(self):
        self._hover_chain = []
        self._hover_pos = None
        self._mouse_grabber = None
        self._implicit_grabber = None
        self._last_press = None

    def _mouse_event(self, window, raw):
        self._modifiers = Qt.KeyboardModifier(raw.modifiers)
        if not isinstance(raw, WheelEvent):
            self._mouse_buttons = Qt.MouseButton(raw.buttons)
        global_pos = QPointF(type(window).x(window) + raw.x, type(window).y(window) + raw.y)
        self._cursor_pos = global_pos.toPoint()
        press = isinstance(raw, MouseButtonEvent) and raw.pressed
        tooltips = getattr(self, "_tooltip_controller", None)
        if tooltips is not None:
            if press:
                type(tooltips).hide(tooltips)
            else:
                type(tooltips).follow_pointer(tooltips, self._cursor_pos)
        if press:
            self._eaten_buttons &= ~Qt.MouseButton(raw.button)
        if isinstance(raw, MouseButtonEvent) and not press and self._eaten_buttons & raw.button:
            self._eaten_buttons &= ~Qt.MouseButton(raw.button)
            return
        window = self._mouse_target_window(window, global_pos, press)
        if window is None:
            if press:
                self._eaten_buttons |= Qt.MouseButton(raw.button)
            return
        if press:
            window._set_keyboard_focus_mode(False)
        window_pos = QPointF(global_pos.x() - type(window).x(window), global_pos.y() - type(window).y(window))
        target = None
        if _contains(window, window_pos) and not type(window).testAttribute(window, Qt.WA_TransparentForMouseEvents):
            target = window._child_at(window_pos.x(), window_pos.y()) or window

        popup = type(window).windowType(window) == Qt.Popup
        if isinstance(raw, WheelEvent):
            if target is None and popup:
                target = window
            if _available(target):
                self._focus_from_pointer(target, Qt.WheelFocus)
                self._send_wheel(target, raw, global_pos)
            return

        grabber = self._mouse_grabber or self._implicit_grabber
        if not _available(grabber):
            grabber = None
            self._transition_hover(target, global_pos, window_pos,
                                   moving=isinstance(raw, MouseMoveEvent))
        receiver = grabber or target or (window if popup else None)

        if _available(receiver):
            if isinstance(raw, MouseMoveEvent):
                if grabber is None and not raw.buttons:
                    while receiver is not None and not type(receiver).hasMouseTracking(receiver):
                        if type(receiver).isWindow(receiver):
                            receiver = None
                            break
                        receiver = type(receiver).parentWidget(receiver)
                if receiver is not None:
                    self._send_mouse(receiver, QEvent.MouseMove, raw, global_pos)
            elif press:
                self._focus_from_pointer(receiver, Qt.ClickFocus)
                focus = self._focus
                if (raw.source == Qt.MouseEventSynthesizedByQt and type(self).autoSipEnabled(self) and focus is not None
                        and type(focus).testAttribute(focus, Qt.WA_InputMethodEnabled)):
                    type(self).inputMethod().show()
                self._mouse_press(receiver, raw, global_pos, grabber)
            else:
                self._send_mouse(receiver, QEvent.MouseButtonRelease, raw, global_pos)

        if isinstance(raw, MouseButtonEvent) and not press:
            if not raw.buttons:
                self._implicit_grabber = None
                if self._mouse_grabber is None and grabber is not None:
                    if target is not None and (target._deleted or not target._visible):
                        target = None
                    self._transition_hover(target, global_pos, window_pos)
            if raw.button == Qt.RightButton and _available(target):
                self._send_context_menu(target, QContextMenuEvent.Mouse, global_pos)

    def _mouse_press(self, receiver, raw, global_pos, grabber):
        now = self._clock()
        previous = self._last_press
        double = False
        if previous:
            widget, button, pos, time = previous
            double = (widget is receiver and button == raw.button and
                      0 <= now - time <= type(self).doubleClickInterval() / 1000 and
                      abs(pos.x() - global_pos.x()) + abs(pos.y() - global_pos.y()) <= self._double_click_distance)
        kind = QEvent.MouseButtonDblClick if double else QEvent.MouseButtonPress
        self._last_press = None if double else (receiver, raw.button, global_pos, now)
        accepted = self._send_mouse(receiver, kind, raw, global_pos)
        if grabber is None and self._mouse_buttons & raw.button and _available(accepted):
            self._implicit_grabber = accepted

    def _send_mouse(self, widget, kind, raw, global_pos):
        button = raw.button if isinstance(raw, MouseButtonEvent) else Qt.NoButton
        window_pos = _class_method(type(widget).window(widget), "mapFromGlobal")(global_pos)
        timestamp = round(self._clock() * 1000)
        while _available(widget):
            event = QMouseEvent(kind, type(widget).mapFromGlobal(widget, global_pos), windowPos=window_pos,
                                globalPos=global_pos, button=button, buttons=raw.buttons,
                                modifiers=raw.modifiers, source=raw.source)
            event.setTimestamp(timestamp)
            event._spontaneous = True
            type(self).sendEvent(widget, event)
            if event.isAccepted():
                return widget
            widget = self._input_parent(widget)
        return None

    def _send_wheel(self, widget, raw, global_pos):
        delta = QPoint(round(raw.dx * 120), round(raw.dy * 120))
        pixels = QPoint(round(raw.dx), round(raw.dy)) if raw.precise else QPoint()
        while _available(widget):
            event = QWheelEvent(type(widget).mapFromGlobal(widget, global_pos), global_pos, pixels, delta,
                                self._mouse_buttons, raw.modifiers, Qt.NoScrollPhase, raw.inverted,
                                scenePos=_class_method(type(widget).window(widget), "mapFromGlobal")(global_pos))
            event.setTimestamp(round(self._clock() * 1000))
            event._spontaneous = True
            type(self).sendEvent(widget, event)
            if event.isAccepted():
                return
            widget = self._input_parent(widget)

    def _send_context_menu(self, widget, reason, global_pos):
        global_pos = global_pos.toPoint() if isinstance(global_pos, QPointF) else global_pos
        while _available(widget):
            policy = type(widget).contextMenuPolicy(widget)
            if policy == Qt.PreventContextMenu:
                return
            if policy != Qt.NoContextMenu:
                local = type(widget).mapFromGlobal(widget, global_pos)
                if policy == Qt.CustomContextMenu:
                    _signal(widget, "customContextMenuRequested").emit(local)
                    return
                if policy == Qt.ActionsContextMenu and type(widget).actions(widget):
                    from .menu import QMenu

                    menu = QMenu(widget)
                    menu._is_context_menu = True
                    menu.addActions(type(widget).actions(widget))
                    menu.aboutToHide.connect(menu.deleteLater)
                    menu.popup(global_pos)
                    return
                if policy == Qt.DefaultContextMenu:
                    event = QContextMenuEvent(reason, local, global_pos, self._modifiers)
                    event._spontaneous = True
                    type(self).sendEvent(widget, event)
                    if event.isAccepted():
                        return
            widget = self._input_parent(widget)

    @staticmethod
    def _input_parent(widget):
        if not widget._deleted and not type(widget).isWindow(widget) and not type(widget).testAttribute(widget, Qt.WA_NoMousePropagation):
            return type(widget).parentWidget(widget)
        return None

    def _transition_hover(self, target, global_pos, window_pos=None, *, moving=False):
        old = self._hover_chain
        tooltips = getattr(self, "_tooltip_controller", None)
        if old and old[-1] is target:
            if moving:
                if tooltips is not None:
                    type(tooltips).hover_moved(tooltips, target)
                self._hover_move(old, global_pos)
            self._hover_pos = global_pos
            return
        if target is None:
            new = []
        else:
            new = [target]
            widget = target
            while not type(widget).isWindow(widget):
                widget = type(widget).parentWidget(widget)
                new.append(widget)
            new.reverse()
        self._hover_chain = new
        if tooltips is not None:
            type(tooltips).hover_changed(tooltips, target)
        shared = 0
        while shared < min(len(old), len(new)) and old[shared] is new[shared]:
            shared += 1
        for widget in reversed(old[shared:]):
            if widget._deleted:
                continue
            widget._set_attr(Qt.WA_UnderMouse, False)
            widget._send(QEvent.Leave)
            if _available(widget) and type(widget).testAttribute(widget, Qt.WA_Hover):
                widget._send(QHoverEvent(QEvent.HoverLeave, QPointF(-1, -1),
                                         type(widget).mapFromGlobal(widget, self._hover_pos or global_pos),
                                         self._modifiers, globalPos=global_pos, scenePos=window_pos))
        for widget in new[shared:]:
            if widget._deleted or not widget._visible:
                continue
            widget._set_attr(Qt.WA_UnderMouse, True)
            local = type(widget).mapFromGlobal(widget, global_pos)
            widget._send(QEnterEvent(local, window_pos, global_pos))
            if _available(widget) and type(widget).testAttribute(widget, Qt.WA_Hover):
                widget._send(QHoverEvent(QEvent.HoverEnter, local, QPointF(-1, -1), self._modifiers,
                                         globalPos=global_pos, scenePos=window_pos))
        if moving:
            self._hover_move(new[:shared], global_pos)
        self._hover_pos = global_pos
        self._update_cursor()
        old_tip = next((item for item in reversed(old) if type(item).statusTip(item)), None)
        new_tip = next((item for item in reversed(new) if type(item).statusTip(item)), None)
        if old_tip is not new_tip:
            from ._app_support import status_tip

            if old_tip is not None:
                status_tip(old_tip, "")
            if new_tip is not None:
                status_tip(new_tip, new_tip.statusTip())

    def _hover_move(self, chain, pos):
        for widget in chain:
            if Qt.WA_Hover in widget._attrs and _available(widget):
                widget._send(QHoverEvent(QEvent.HoverMove, type(widget).mapFromGlobal(widget, pos),
                                         type(widget).mapFromGlobal(widget, self._hover_pos or pos), self._modifiers,
                                         globalPos=pos,
                                         scenePos=_class_method(type(widget).window(widget), "mapFromGlobal")(pos)))

    def _mouse_widget_lost(self, widget):
        if self._implicit_grabber is widget:
            self._implicit_grabber = None
        if self._mouse_grabber is widget:
            self._mouse_grabber = None
        if self._last_press and self._last_press[0] is widget:
            self._last_press = None
        if not widget._visible and widget in self._hover_chain:
            target = type(widget).parentWidget(widget) if not type(widget).isWindow(widget) else None
            if target is not None and not target._visible:
                target = None
            position = self._hover_pos or QPointF()
            self._transition_hover(target, position,
                                   type(target).window(target).mapFromGlobal(position) if target else None)

    def _update_cursor(self):
        cursor_widget = next((widget for widget in reversed(self._hover_chain)
                              if Qt.WA_SetCursor in widget._attrs), None)
        super()._update_cursor(cursor_widget._cursor.shape() if cursor_widget else Qt.ArrowCursor)


class _WidgetMouse:
    def setMouseTracking(self, enabled):
        """Control whether unbuttoned pointer moves are sent to the widget."""
        if bool(enabled) != type(self).hasMouseTracking(self):
            type(self).setAttribute(self, Qt.WA_MouseTracking, enabled)
            self._send(QEvent.MouseTrackingChange)

    def hasMouseTracking(self):
        """Return whether unbuttoned pointer movement is sent to the widget."""
        return type(self).testAttribute(self, Qt.WA_MouseTracking)

    def setCursor(self, cursor):
        """Set the cursor used over this widget and its inheriting children."""
        self._cursor = QCursor(cursor)
        type(self).setAttribute(self, Qt.WA_SetCursor)
        self._kestrel_app._update_cursor()
        self._send(QEvent.CursorChange)

    def unsetCursor(self):
        """Restore the cursor inherited from the parent."""
        type(self).setAttribute(self, Qt.WA_SetCursor, False)
        self._kestrel_app._update_cursor()
        self._send(QEvent.CursorChange)

    def cursor(self):
        """Return the cursor resolved through the widget tree."""
        for widget in self._ancestors():
            if Qt.WA_SetCursor in widget._attrs:
                return QCursor(widget._cursor)
            if type(widget).isWindow(widget):
                break
        return QCursor()

    def grabMouse(self, cursor=None):
        """Receive all pointer events until the explicit grab is released."""
        if _available(self):
            app = self._kestrel_app
            if app._mouse_grabber is not None:
                app._mouse_grabber.releaseMouse()
            app._mouse_grabber = self
            if cursor is not None:
                app.setOverrideCursor(cursor)
                self._grab_cursor = True
            self._send(QEvent.GrabMouse)

    def releaseMouse(self):
        """Release this widget's explicit pointer grab."""
        app = self._kestrel_app
        if app._mouse_grabber is self:
            app._mouse_grabber = None
            if self._grab_cursor:
                self._grab_cursor = False
                app.restoreOverrideCursor()
            self._send(QEvent.UngrabMouse)

    @staticmethod
    def mouseGrabber():
        """Return the current explicit or implicit pointer grabber."""
        from .application import QApplication

        app = QApplication.instance()
        return (app._mouse_grabber or app._implicit_grabber) if app else None

    def mousePressEvent(self, event):
        """Handle a mouse button press."""
        event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Handle a double-click, with press handling as the default."""
        _virtual(self, "mousePressEvent")(event)

    def mouseReleaseEvent(self, event):
        """Handle a mouse button release."""
        event.ignore()

    def mouseMoveEvent(self, event):
        """Handle pointer movement."""
        event.ignore()

    def wheelEvent(self, event):
        """Handle a wheel scroll."""
        event.ignore()

    def enterEvent(self, event):
        """Handle the pointer entering the widget."""

    def leaveEvent(self, event):
        """Handle the pointer leaving the widget."""

    def contextMenuEvent(self, event):
        """Handle a request to open a context menu."""
        event.ignore()


_NAVIGATION_KEYS = {Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Left, Qt.Key_Right,
                    Qt.Key_Up, Qt.Key_Down}


class _KeyboardRouter:
    def _init_keyboard(self):
        self._caps_lock = False
        self._keyboard_grabber = None
        self._alt_down = False
        self._mnemonic_widgets = WeakSet()

    def _set_alt_down(self, down):
        if self._alt_down != down:
            self._alt_down = down
            for widget in self._mnemonic_widgets:
                if not widget._deleted:
                    widget._request_update()

    def _keyboard_receiver(self, source):
        from ._focus import _focus_available

        explicit = getattr(self, "_test_keyboard_target", None)
        if (explicit is not None and not explicit._deleted and type(self).activePopupWidget() is None
                and explicit.window() is source):
            return explicit
        window = self._keyboard_window() or source
        target = self._keyboard_grabber
        if not _focus_available(target):
            target = window._window_focus
        return target if _focus_available(target) else window

    def _handle_raw_batch(self, events):
        from kestrelui.platform.base import KeyEvent, TextInputEvent

        while events and not self._deleted:
            raw = events.popleft()
            if self._drag_session is None and isinstance(raw, KeyEvent) and raw.pressed and events:
                paired = events[0]
                if isinstance(paired, TextInputEvent) and paired.window_id == raw.window_id:
                    window = self._windows.get(raw.window_id)
                    if window is not None and hasattr(window, "_window_focus") and window._visible and not self._blocking_window(window):
                        target = self._keyboard_receiver(window)
                        if type(target).testAttribute(target, Qt.WA_InputMethodEnabled):
                            events.popleft()
                            self._key_event(window, raw, paired.text)
                            continue
            self._handleRawEvent(raw)

    def _key_event(self, source, raw, paired_text=None):
        from kestrelui.gui.events import QKeyEvent

        target = self._keyboard_receiver(source)
        self._modifiers = Qt.KeyboardModifier(raw.modifiers)
        if raw.key == Qt.Key_Alt:
            self._set_alt_down(raw.pressed)
        if raw.key == Qt.Key_CapsLock and raw.pressed and not raw.repeat:
            self._caps_lock = not self._caps_lock
        if not _available(target) or self._blocking_window(type(target).window(target)):
            return
        key = raw.key
        if key == Qt.Key_Tab and raw.modifiers & Qt.ShiftModifier:
            key = Qt.Key_Backtab
        text = paired_text if paired_text is not None else _key_text(
            key, self._modifiers, self._caps_lock,
            ime=type(target).testAttribute(target, Qt.WA_InputMethodEnabled))
        timestamp = round(self._clock() * 1000)

        def make_event(kind):
            event = QKeyEvent(kind, key, raw.modifiers, text=text,
                              autorep=raw.repeat, count=max(1, len(text)),
                              nativeScanCode=raw.scancode)
            event.setTimestamp(timestamp)
            event._spontaneous = True
            return event

        if raw.pressed:
            if key in _NAVIGATION_KEYS:
                type(target).window(target)._set_keyboard_focus_mode(True)
            tooltips = getattr(self, "_tooltip_controller", None)
            if tooltips is not None:
                type(tooltips).hide(tooltips)
            override = make_event(QEvent.ShortcutOverride)
            widget = target
            while _available(widget):
                type(self).sendEvent(widget, override)
                if override.isAccepted():
                    self._cancel_shortcut_sequence()
                    break
                widget = type(widget).parentWidget(widget) if not widget._deleted and not type(widget).isWindow(widget) else None
            if not override.isAccepted() and self._shortcut_key(target, key, raw):
                return
        kind = QEvent.KeyPress if raw.pressed else QEvent.KeyRelease
        widget = target
        while _available(widget):
            event = make_event(kind)
            type(self).sendEvent(widget, event)
            if event.isAccepted():
                break
            widget = type(widget).parentWidget(widget) if not widget._deleted and not type(widget).isWindow(widget) else None
        if raw.pressed and key == Qt.Key_Menu and _available(target):
            self._send_context_menu(target, QContextMenuEvent.Keyboard,
                                    type(target).mapToGlobal(target, type(target).rect(target).center()))

    def _text_event(self, source, raw):
        from kestrelui.gui import QFont
        from kestrelui.gui.events import QInputMethodEvent
        from kestrelui.platform.base import TextInputEvent

        target = self._keyboard_receiver(source)
        if (not _available(target) or self._blocking_window(type(target).window(target))
                or not type(target).testAttribute(target, Qt.WA_InputMethodEnabled)):
            return
        if isinstance(raw, TextInputEvent):
            event = QInputMethodEvent()
            event.setCommitString(raw.text)
        else:
            attribute = QInputMethodEvent.Attribute
            underline = QFont()
            underline.setUnderline(True)
            event = QInputMethodEvent(raw.preedit, [
                attribute(QInputMethodEvent.Cursor, raw.cursor, 1),
                attribute(QInputMethodEvent.TextFormat, 0, len(raw.preedit), underline),
            ])
        event._spontaneous = True
        type(self).sendEvent(target, event)


class _WidgetKeyboard:
    def keyPressEvent(self, event):
        """Handle a key press, ignoring it by default so it can propagate."""
        event.ignore()

    def keyReleaseEvent(self, event):
        """Handle a key release, ignoring it by default so it can propagate."""
        event.ignore()

    def inputMethodEvent(self, event):
        """Handle IME composition or commit input."""
        event.ignore()

    def inputMethodQuery(self, query):
        """Return the widget's basic text-service properties."""
        if query == Qt.ImEnabled:
            return type(self).testAttribute(self, Qt.WA_InputMethodEnabled)
        if query == Qt.ImFont:
            return type(self).font(self)
        if query == Qt.ImCursorRectangle:
            return type(self).rect(self)
        return None

    def grabKeyboard(self):
        """Route key input to this widget while it is available."""
        if _available(self):
            if self._kestrel_app._keyboard_grabber is not None:
                self._kestrel_app._keyboard_grabber.releaseKeyboard()
            self._kestrel_app._keyboard_grabber = self
            self._send(QEvent.GrabKeyboard)

    def releaseKeyboard(self):
        """Release this widget's explicit keyboard grab."""
        if self._kestrel_app._keyboard_grabber is self:
            self._kestrel_app._keyboard_grabber = None
            self._send(QEvent.UngrabKeyboard)

    @staticmethod
    def keyboardGrabber():
        """Return the current explicit keyboard grabber."""
        from .application import QApplication

        app = QApplication.instance()
        return app._keyboard_grabber if app else None
