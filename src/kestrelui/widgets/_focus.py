"""Focus chains, activation, and input-method focus synchronization."""

from kestrelui.core import QEvent, Qt
from kestrelui.gui.events import QFocusEvent
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y


def _focus_available(widget):
    if widget is None or widget._deleted or not widget.isEnabled():
        return False
    for ancestor in widget._ancestors():
        if not ancestor._visible:
            return False
        if ancestor.isWindow():
            return True
    return False


class _FocusManager:
    def _init_focus(self):
        self._focus = None
        self._focus_serial = 0

    @staticmethod
    def focusWidget():
        """Return the widget receiving keyboard focus."""
        from .application import QApplication
        app = QApplication.instance()
        return app._focus if app is not None else None

    def _set_active_window(self, window):
        previous = self._active_window
        if window is previous:
            return
        old_focus_window = self.focusWindow()
        self._active_window = window
        self._cancel_shortcut_sequence()
        if previous is not None:
            self._notify_activation(previous, QEvent.WindowDeactivate)
            if _Accessible._active:
                _a11y.event(previous, _Accessible.WindowDeactivate)
            if previous._window_handle is not None:
                previous._window_handle.activeChanged.emit()
        if window is not None:
            self._notify_activation(window, QEvent.WindowActivate)
            if _Accessible._active:
                _a11y.event(window, _Accessible.WindowActivate)
            if window._window_handle is not None:
                window._window_handle.activeChanged.emit()
        else:
            self._set_alt_down(False)
        self._restore_window_focus(self._keyboard_window(), Qt.ActiveWindowFocusReason)
        focus_window = self.focusWindow()
        if old_focus_window is not focus_window:
            self.focusWindowChanged.emit(focus_window)
        self._set_application_state(Qt.ApplicationActive if self._active_window or self._native_focus else Qt.ApplicationInactive)

    @staticmethod
    def _notify_activation(window, event):
        for widget in list(window._subtree()):
            widget._send(event)
            widget._send(QEvent.ActivationChange)

    def _restore_window_focus(self, window, reason):
        widget = window._window_focus if window else None
        if not _focus_available(widget):
            widget = window._next_focus(None, True) if window else None
        if window is not None:
            window._window_focus = widget
            if widget is None and window.focusProxy() is not None:
                widget = window._focus_target()
                if not _focus_available(widget) or self._blocking_window(widget.window()):
                    widget = None
        self._set_focus(widget, reason)

    def _set_focus(self, widget, reason):
        old = self._focus
        if old is widget:
            return
        self._focus_serial += 1
        serial = self._focus_serial
        self._focus = widget
        if old is not None:
            old.window()._schedule_focus_ring_update()
            old._send(QFocusEvent(QEvent.FocusOut, reason))
        if serial != self._focus_serial:
            return
        if widget is not None:
            widget.window()._schedule_focus_ring_update()
            widget._send(QFocusEvent(QEvent.FocusIn, reason))
        if serial == self._focus_serial:
            self._sync_input_method()
            self.focusChanged.emit(old, widget)
            if serial == self._focus_serial and self._native_focus is None:
                self.focusObjectChanged.emit(widget)

    def _sync_input_method(self):
        method = self.inputMethod()
        if _focus_available(self._focus) and self._focus.testAttribute(Qt.WA_InputMethodEnabled):
            if method.isVisible():
                method.update(Qt.ImCursorRectangle)
            else:
                method.show()
        else:
            method.hide()

    def _focus_from_pointer(self, target, policy):
        for widget in target._ancestors():
            if widget.focusPolicy() & policy == policy:
                widget.setFocus(Qt.MouseFocusReason)
                break
            if widget.isWindow():
                break


class _WidgetFocus:
    def _init_focus_state(self):
        self._focus_policy = Qt.NoFocus
        self._focus_proxy = None
        self._window_focus = None
        self._keyboard_focus_mode = False
        self._focus_chain = []

    def _set_keyboard_focus_mode(self, keyboard):
        if self._keyboard_focus_mode != keyboard:
            self._keyboard_focus_mode = keyboard
            if self._window_focus is not None:
                self._window_focus._request_update()
                self._schedule_focus_ring_update()

    def _add_focus_members(self, members=None):
        window = self.window()
        if members is None and not self._children:
            window._focus_chain.append(self)
        else:
            window._focus_chain.extend(self._subtree() if members is None else members)

    def _remove_focus_members(self):
        window = self.window()
        subtree = set(self._subtree())
        members = [widget for widget in window._focus_chain if widget in subtree]
        window._focus_chain[:] = [widget for widget in window._focus_chain if widget not in subtree]
        if window._window_focus in subtree:
            window._window_focus = None
        return members

    def focusPolicy(self):
        """Return the style of focus accepted by the widget."""
        return self._focus_policy

    def setFocusPolicy(self, policy):
        """Set how this widget accepts focus."""
        self._focus_policy = Qt.FocusPolicy(policy)
        proxy = self.focusProxy()
        if proxy is not None and proxy.window() is self.window():
            proxy.setFocusPolicy(policy)

    def focusProxy(self):
        """Return the widget that handles this widget's focus, if set."""
        proxy = self._focus_proxy
        return proxy if proxy is not None and not proxy._deleted else None

    def setFocusProxy(self, widget):
        """Route focus to another widget, which may live in a different window."""
        proxy = widget
        while proxy is not None:
            if proxy is self:
                raise ValueError("focus proxy would create a cycle")
            proxy = proxy.focusProxy()
        had_focus = self.hasFocus()
        self._focus_proxy = widget
        if widget is not None and widget.window() is self.window():
            widget.setFocusPolicy(self.focusPolicy())
        if had_focus:
            self.setFocus()

    def _focus_target(self):
        widget = self
        while (proxy := widget.focusProxy()) is not None:
            widget = proxy
        return widget

    def setFocus(self, reason=Qt.OtherFocusReason):
        """Set or remember focus in the containing window."""
        target = self._focus_target()
        if not target.isEnabled():
            return
        window = target.window()
        if window._graphics_proxy is not None:
            window._graphics_proxy.setFocus(reason)
            window._graphics_proxy._focus_target(target, reason)
            return
        if reason in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason):
            window._set_keyboard_focus_mode(True)
        window._window_focus = target
        if self._kestrel_app._keyboard_window() is window and _focus_available(target):
            self._kestrel_app._set_focus(target, reason)

    def clearFocus(self):
        """Clear focus from this widget or its proxy."""
        target = self._focus_target()
        window = target.window()
        if window._graphics_proxy is not None:
            proxy = window._graphics_proxy
            if proxy._widget_focus is target:
                proxy._focus_target(None, Qt.OtherFocusReason)
            return
        if window._window_focus is target:
            window._window_focus = None
        if self._kestrel_app._focus is target:
            self._kestrel_app._set_focus(None, Qt.OtherFocusReason)

    def hasFocus(self):
        """Return whether this widget or its proxy receives keyboard focus."""
        target = self._focus_target()
        proxy = target.window()._graphics_proxy
        if proxy is not None:
            return proxy.hasFocus() and proxy._widget_focus is target
        return self._kestrel_app._focus is target

    def focusWidget(self):
        """Return the last focus widget for this widget's window."""
        return self.window()._window_focus

    def nextInFocusChain(self):
        """Return the next widget in the circular window focus chain."""
        chain = self.window()._focus_chain
        return chain[(chain.index(self) + 1) % len(chain)]

    def previousInFocusChain(self):
        """Return the preceding widget in the circular window focus chain."""
        chain = self.window()._focus_chain
        return chain[chain.index(self) - 1]

    @staticmethod
    def setTabOrder(first, second):
        """Place the second widget and its focus proxy after the first."""
        window = first.window()
        if first is second or window is not second.window():
            return
        chain = window._focus_chain
        after = first._focus_target()
        if after.window() is not window:
            after = first
        group = [second]
        while (proxy := group[-1].focusProxy()) is not None and proxy.window() is window:
            group.append(proxy)
        if after in group:
            return
        order = [widget for widget in chain if widget not in group]
        index = order.index(after) + 1
        chain[:] = order[:index] + group + order[index:]

    def _next_focus(self, start, forward):
        chain = self._focus_chain
        step = 1 if forward else -1
        start_index = chain.index(start) if start in chain else -1 if forward else 0
        for offset in range(1, len(chain) + 1):
            candidate = chain[(start_index + step * offset) % len(chain)]
            if candidate.focusPolicy() & Qt.TabFocus and _focus_available(candidate):
                target = candidate._focus_target()
                if target is not start and _focus_available(target):
                    return target
        return None

    def focusNextPrevChild(self, next):
        """Move focus forward or backward in the window's tab order."""
        window = self.window()
        target = window._next_focus(window._window_focus, next)
        if target is None:
            return False
        target.setFocus(Qt.TabFocusReason if next else Qt.BacktabFocusReason)
        return True

    def focusNextChild(self):
        """Move focus forward in the window's tab order."""
        return self.focusNextPrevChild(True)

    def focusPreviousChild(self):
        """Move focus backward in the window's tab order."""
        return self.focusNextPrevChild(False)

    def _focus_widget_lost(self):
        window = self.window()
        if window in self._kestrel_app._popups and not window._visible:
            return
        if window._window_focus is self and not _focus_available(self):
            replacement = window._next_focus(self, True)
            window._window_focus = replacement
            if self._kestrel_app._focus is self:
                self._kestrel_app._set_focus(replacement, Qt.OtherFocusReason)

    def focusInEvent(self, event):
        """Handle the widget gaining keyboard focus."""
        self._request_update()

    def focusOutEvent(self, event):
        """Handle the widget losing keyboard focus."""
        self._request_update()
