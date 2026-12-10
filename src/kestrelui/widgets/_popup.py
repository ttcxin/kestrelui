"""Popup stacks and input restrictions imposed by modal windows."""

from kestrelui.core import Qt

from ._input import _contains


class _WindowRouting:
    def _init_window_routing(self):
        self._popups = []
        self._modal_windows = []
        self._popup_focus = {}
        self._modal_previous = {}
        self._eaten_buttons = Qt.NoButton

    @staticmethod
    def activePopupWidget():
        """Return the topmost visible popup widget."""
        from .application import QApplication
        app = QApplication.instance()
        return app._popups[-1] if app and app._popups else None

    @staticmethod
    def activeModalWidget():
        """Return the latest visible modal window."""
        from .application import QApplication
        app = QApplication.instance()
        return app._modal_windows[-1] if app and app._modal_windows else None

    def _keyboard_window(self):
        return self.activePopupWidget() or self._active_window

    def _window_did_show(self, window):
        if window.windowType() == Qt.Popup:
            window._set_attr(Qt.WA_NoMouseReplay, False)
            self._popup_focus[window] = self._focus
            self._popups.append(window)
            self._cancel_shortcut_sequence()
            self._implicit_grabber = None
            if self._mouse_grabber is not None:
                self._mouse_grabber.releaseMouse()
            if self._keyboard_grabber is not None:
                self._keyboard_grabber.releaseKeyboard()
            self._restore_window_focus(window, Qt.PopupFocusReason)
        if window.isModal():
            self._modality_changed(window)

    def _window_did_hide(self, window):
        if window in self._popups:
            top = self.activePopupWidget() is window
            self._popups.remove(window)
            remembered = self._popup_focus.pop(window, None)
            for popup, target in tuple(self._popup_focus.items()):
                if target is not None and not target._deleted and target.window() is window:
                    self._popup_focus[popup] = remembered
            if top:
                self._cancel_shortcut_sequence()
                keyboard_window = self._keyboard_window()
                if remembered is not None and not remembered._deleted and remembered.window() is keyboard_window:
                    keyboard_window._window_focus = remembered
                self._restore_window_focus(keyboard_window, Qt.PopupFocusReason)
        if window in self._modal_windows:
            self._modal_windows.remove(window)
            previous = self._modal_previous.pop(window, None)
            if previous is not None and not previous._deleted and previous._visible and not self._blocking_window(previous):
                previous.activateWindow()
                self._set_active_window(previous)

    def _modality_changed(self, window):
        if window.isModal() and window._visible and window.isWindow():
            if window not in self._modal_windows:
                current = self._active_window
                self._modal_previous[window] = current if current is not window else None
                self._modal_windows.append(window)
            if self._implicit_grabber and self._blocking_window(self._implicit_grabber.window()):
                self._implicit_grabber = None
            if self._mouse_grabber and self._blocking_window(self._mouse_grabber.window()):
                self._mouse_grabber.releaseMouse()
            if self._keyboard_grabber and self._blocking_window(self._keyboard_grabber.window()):
                self._keyboard_grabber.releaseKeyboard()
        elif window in self._modal_windows:
            self._modal_windows.remove(window)
            self._modal_previous.pop(window, None)

    def _blocking_window(self, window):
        modal = self.activeModalWidget()
        if modal is None or modal is window or modal in window._ancestors():
            return None
        if modal.windowModality() == Qt.ApplicationModal:
            return modal
        owner = modal.parentWidget()
        while owner is not None:
            owner_window = owner.window()
            if owner_window is window:
                return modal
            owner = owner_window.parentWidget()
        return None

    def _mouse_target_window(self, window, global_pos, press):
        popup = self.activePopupWidget()
        if popup is not None:
            if press and not any(_contains(item, item.mapFromGlobal(global_pos)) for item in self._popups):
                # Explicit menu replay policy opts in to targeting another widget.
                policy = getattr(popup, "_no_replay_for", None)
                target = self.widgetAt(global_pos.toPoint()) if policy is not None else None
                replay = target is not None and all(item is not policy() for item in target._ancestors())
                for item in reversed(self._popups.copy()):
                    if not item._deleted and item._visible:
                        item._set_attr(Qt.WA_NoMouseReplay, not replay)
                        if not type(item).close(item):
                            return None
                if not replay or target._deleted:
                    return None
                window = type(target).window(target)
            # Nested menus may return pointer control to a parent popup.
            else:
                parent_menu = getattr(popup, "_parent_menu", None)
                window = popup
                while parent_menu is not None and not _contains(window, window.mapFromGlobal(global_pos)):
                    if _contains(parent_menu, parent_menu.mapFromGlobal(global_pos)):
                        window = parent_menu
                        break
                    parent_menu = parent_menu._parent_menu
        blocked = self._blocking_window(window)
        if blocked is not None:
            if press:
                self.beep()
                blocked.activateWindow()
            return None
        return window
