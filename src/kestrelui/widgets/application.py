"""The application registry and widget-specific platform dispatch."""

from weakref import WeakKeyDictionary

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QSize as _QSize, Qt, Signal, delete
from kestrelui.gui import QAccessible, QFontMetrics as _QFontMetrics, QGuiApplication
from kestrelui.platform.a11y import _start_bridge
from kestrelui.gui.window import QWindow
from kestrelui.platform.base import (
    ExternalDropEvent, FileDropEvent, KeyEvent, MouseButtonEvent, MouseMoveEvent, MultiGestureEvent,
    QuitRequestedEvent, TextEditingEvent,
    TextInputEvent, WheelEvent, WindowEvent,
    WindowEventKind as Kind,
)

from ._dragdrop import _DragRouter
from ._focus import _FocusManager
from ._gesture_router import _GestureRouter
from ._input import _KeyboardRouter, _MouseRouter
from ._popup import _WindowRouting
from ._shortcut import _ShortcutMap


class QApplication(_GestureRouter, _DragRouter, _WindowRouting, _ShortcutMap, _FocusManager, _KeyboardRouter, _MouseRouter, QGuiApplication):
    """Run a widget application and manage its windows."""


    NormalColor = 0
    CustomColor = 1
    ManyColor = 2
    _color_spec = NormalColor
    _global_strut = _QSize(0, 0)
    _auto_sip_enabled = True

    @staticmethod
    def aboutQt():
        """Show the compatibility toolkit's information dialog."""
        from .messagebox import QMessageBox

        QMessageBox.aboutQt(QApplication.activeWindow())

    @staticmethod
    def alert(widget, duration=0):
        """Request attention from a window when the platform supports it."""
        window = type(widget).window(widget)
        if window is not QApplication.activeWindow() and window._platform_window is not None:
            request = getattr(window._platform_window, "alert", None)
            if request is not None:
                request(max(0, int(duration)))

    @staticmethod
    def colorSpec():
        """Return the requested legacy color allocation policy."""
        return QApplication._color_spec

    @staticmethod
    def setColorSpec(spec):
        """Set the compatibility color allocation preference."""
        QApplication._color_spec = int(spec)

    @staticmethod
    def globalStrut():
        """Return the application-wide minimum control size."""
        return _QSize(QApplication._global_strut)

    @staticmethod
    def setGlobalStrut(size):
        """Set the minimum space reserved for controls by managed layouts."""
        QApplication._global_strut = _QSize(size)
        if QApplication.instance() is not None:
            for widget in QApplication.allWidgets():
                type(widget).updateGeometry(widget)

    @staticmethod
    def fontMetrics():
        """Return metrics for the current application font."""
        return _QFontMetrics(QApplication.font())

    def autoSipEnabled(self):
        """Return whether touch focus can request the input panel."""
        return self._auto_sip_enabled

    def setAutoSipEnabled(self, enabled):
        """Choose whether touch focus automatically requests the input panel."""
        self._auto_sip_enabled = bool(enabled)

    focusChanged = Signal(object, object)

    def __init__(self, argv, **kwargs):
        super().__init__(argv, **kwargs)
        self._widgets = WeakKeyDictionary()
        self._shown_windows = {}
        self._style = None
        self._style_sheet = ""
        self._qss_engine = None
        self._effects = set(Qt.UIEffect)
        self._init_mouse()
        self._init_gestures()
        self._init_dragdrop()
        self._init_focus()
        self._init_keyboard()
        self._init_window_routing()
        self._init_shortcuts()
        type(self).setStyle("Kestrel")
        from .tooltip import _controller
        _controller()
        from .whatsthis import _help
        _help()
        self._accessibility_bridge = _start_bridge(self, QAccessible)

    @staticmethod
    def desktop():
        """Return the application-owned legacy desktop screen accessor."""
        from .desktopwidget import QDesktopWidget

        app = QApplication.instance()
        desktop = getattr(app, "_desktop_widget", None)
        if desktop is None or desktop._deleted:
            desktop = app._desktop_widget = QDesktopWidget()
        return desktop

    def _sync_screens(self):
        super()._sync_screens()
        desktop = getattr(self, "_desktop_widget", None)
        if desktop is not None and not desktop._deleted:
            desktop._screens_changed()

    def event(self, event):
        """Distribute language changes to the current widget tree."""
        if event.type() == QEvent.LanguageChange:
            for widget in type(self).allWidgets():
                if not widget._deleted:
                    type(self).sendEvent(widget, QEvent(QEvent.LanguageChange))
            return True
        return super().event(event)

    @staticmethod
    def allWidgets():
        """Return all live widgets."""
        return list(QApplication.instance()._widgets)

    @staticmethod
    def topLevelWidgets():
        """Return the widgets that act as windows."""
        return [widget for widget in QApplication.allWidgets() if type(widget).isWindow(widget)]

    @staticmethod
    def widgetAt(*args):
        """Return the topmost widget at a global point."""
        from kestrelui.core import QPoint

        for window in reversed(tuple(QApplication.instance()._shown_windows)):
            point = type(window).mapFromGlobal(window, QPoint(*args))
            if type(window).rect(window).contains(point) and not type(window).testAttribute(window, Qt.WA_TransparentForMouseEvents):
                return type(window).childAt(window, point) or window
        return None

    @staticmethod
    def topLevelAt(*args):
        """Return the outer widget at a desktop point or x and y coordinates."""
        widget = QApplication.widgetAt(*args)
        return type(widget).window(widget) if widget is not None else None

    @staticmethod
    def activeWindow():
        """Return the currently active widget window."""
        return QApplication.instance()._active_window

    @staticmethod
    def setActiveWindow(widget):
        """Change the active window to the one containing the widget."""
        app = QApplication.instance()
        app._set_active_window(type(widget).window(widget) if widget else None)

    @staticmethod
    def closeAllWindows():
        """Close visible windows until one rejects its close event."""
        app = QApplication.instance()
        for window in reversed(tuple(app._shown_windows)):
            if not window._deleted and type(window).isVisible(window) and not type(window).close(window):
                return

    def _closed_window(self, window):
        if (window._is_primary() and not any(w._is_primary() for w in self._shown_windows)
                and not any(w.isVisible() and w._container is None
                            and w.type() not in (Qt.Tool, Qt.Popup, Qt.ToolTip) for w in self._gui_windows)):
            _signal(self, "lastWindowClosed").emit()
            if self._quit_on_last and not any(w._is_primary() for w in self._shown_windows):
                type(self).quit()

    @staticmethod
    def beep():
        """Request the platform alert sound when one is provided."""
        beep = getattr(QApplication.instance()._platform, "beep", None)
        if beep is not None:
            beep()

    @staticmethod
    def setEffectEnabled(effect, enable=True):
        """Enable or disable a GUI effect preference."""
        effects = QApplication.instance()._effects
        (effects.add if enable else effects.discard)(effect)

    @staticmethod
    def isEffectEnabled(effect):
        """Return whether a GUI effect preference is enabled."""
        return effect in QApplication.instance()._effects

    @staticmethod
    def style():
        """Return the application style."""
        app = QApplication.instance()
        if app._qss_engine is not None and app._qss_engine.application is not None:
            return app._qss_engine.proxy(app._style)
        return app._style

    @staticmethod
    def setStyle(style):
        """Install a style instance or create one by name."""
        from .layout import setDefaultLayoutMetrics
        from .style import QStyle, QStyleFactory

        app = QApplication.instance()
        if isinstance(style, str):
            style = QStyleFactory.create(style)
            if style is None:
                return None
        if not isinstance(style, QStyle):
            raise TypeError("style must implement QStyle")
        old = app._style
        if old is style:
            return style
        widgets = [widget for widget in type(app).allWidgets() if widget._style_override is None]
        if old is not None:
            for widget in widgets:
                if not widget._deleted and widget._polished:
                    old.unpolish(widget)
            old.unpolish(app)
        type(style).setParent(style, app)
        app._style = style
        _virtual(style, "polish")(app)
        setDefaultLayoutMetrics(_virtual(style, "pixelMetric")(QStyle.PM_LayoutLeftMargin),
                                _virtual(style, "pixelMetric")(QStyle.PM_LayoutHorizontalSpacing))
        palette = app.palette() if app._palette_explicit else _virtual(style, "standardPalette")()
        replacement = _virtual(style, "polish")(palette)
        old_palette = app._palette
        app._palette = replacement if replacement is not None else palette
        app._appearance_changed(old_palette, app._palette, "palette")
        app._style_hints._notify_color_scheme(old_palette)
        for widget in widgets:
            if not widget._deleted:
                if widget._polished:
                    style.polish(widget)
                if widget._qss_context is not None:
                    app._qss_engine.refresh(widget)
                else:
                    widget._send(QEvent.StyleChange)
                    type(widget).updateGeometry(widget)
                    widget._request_update()
        if (old is not None and not old._deleted and old.parent() is app
                and not any(widget._style_override is old for widget in app.allWidgets())):
            if app._qss_engine is not None:
                app._qss_engine._proxies.pop(old, None)
            delete(old)
        return style

    def setStyleSheet(self, sheet):
        """Apply a stylesheet to existing and subsequently created widgets."""
        sheet = str(sheet)
        if sheet != self._style_sheet:
            self._style_sheet = sheet
            self._style_sheet_engine().set_application_sheet(sheet)

    def _style_sheet_engine(self):
        if self._qss_engine is None:
            from ._qss import Engine

            self._qss_engine = Engine(self)
        return self._qss_engine

    def styleSheet(self):
        """Return the stored style sheet."""
        return self._style_sheet

    def _appearance_changed(self, old, new, kind):
        if old != new:
            app_event = QEvent.ApplicationFontChange if kind == "font" else QEvent.ApplicationPaletteChange
            for widget in type(self).allWidgets():
                if not widget._deleted:
                    type(self).sendEvent(widget, QEvent(app_event))
                    if widget._resolved_appearance(kind, old) != widget._resolved_appearance(kind, new):
                        widget._appearance_event(kind)

    @staticmethod
    def exit(returnCode=0):
        """Exit the application and cancel any nested drag loop."""
        app = QApplication.instance()
        if app is not None and app._drag_session is not None:
            app._drag_session.finish()
        QGuiApplication.exit(returnCode)

    @staticmethod
    def quit():
        """Exit the application with status zero."""
        QApplication.exit()

    def _handleRawEvent(self, event):
        owner = self._windows.get(getattr(event, "window_id", None))
        if isinstance(owner, QWindow):
            super()._handleRawEvent(event)
            return
        if isinstance(event, WindowEvent):
            window = self._windows.get(event.window_id)
            if window is not None and not window._deleted:
                self._window_event(window, event)
        elif isinstance(event, (MouseButtonEvent, MouseMoveEvent, WheelEvent)):
            window = self._windows.get(event.window_id)
            if (window is not None and window._visible
                    and not self._window_input_blocked(type(window).windowHandle(window))
                    and not self._drag_pointer_event(window, event)):
                self._mouse_event(window, event)
        elif isinstance(event, MultiGestureEvent) and owner is not None:
            self._native_gesture(owner, event)
        elif isinstance(event, (ExternalDropEvent, FileDropEvent)):
            window = self._windows.get(event.window_id)
            if window is not None and window._visible:
                self._external_drop_event(window, event)
            elif isinstance(event, FileDropEvent) and event.window_id == 0:
                super()._handleRawEvent(event)
        elif isinstance(event, (KeyEvent, TextInputEvent, TextEditingEvent)):
            if self._drag_key_event(event):
                return
            window = self._windows.get(event.window_id)
            if (window is not None and window._visible and not self._blocking_window(window)
                    and not self._window_input_blocked(type(window).windowHandle(window))):
                if isinstance(event, KeyEvent):
                    self._key_event(window, event)
                else:
                    self._text_event(window, event)
        elif isinstance(event, QuitRequestedEvent):
            if self._drag_session is not None:
                self._drag_session.finish()
            type(self).closeAllWindows()
            if not self._shown_windows and self._close_gui_windows():
                type(self).quit()
        else:
            super()._handleRawEvent(event)

    def _touch_target(self, window, position):
        if isinstance(window, QWindow):
            return super()._touch_target(window, position)
        if self._blocking_window(window) or self._window_input_blocked(type(window).windowHandle(window)):
            return None
        target = type(window).childAt(window, position) or window
        return target if target.isEnabled() else None

    def _touch_receivers(self, target):
        if isinstance(target, QWindow):
            yield target
            return
        for widget in target._ancestors():
            if type(widget).isEnabled(widget) and type(widget).testAttribute(widget, Qt.WA_AcceptTouchEvents):
                yield widget
            if type(widget).isWindow(widget):
                break

    def _touch_mouse(self, window, event):
        if isinstance(window, QWindow):
            super()._touch_mouse(window, event)
        else:
            self._mouse_event(window, event)

    def _window_event(self, window, event):
        kind = event.kind
        if kind in (Kind.FOCUS_OUT, Kind.HIDDEN):
            self._cancel_touch(type(window).windowHandle(window))
        if window._window_handle is not None:
            handle = window._window_handle
            if kind in (Kind.SHOWN, Kind.HIDDEN, Kind.EXPOSED, Kind.DPR_CHANGED,
                        Kind.MINIMIZED, Kind.MAXIMIZED, Kind.RESTORED):
                handle._native_event(event)
        if kind is Kind.CLOSE_REQUESTED:
            if not self._blocking_window(window):
                type(window).close(window)
        elif (kind is Kind.FOCUS_IN and type(window).isVisible(window) and type(window).windowType(window) != Qt.Popup
              and (type(self).activePopupWidget() is None or self._active_window is None)
              and not self._blocking_window(window)):
            self._set_active_window(window)
        elif kind is Kind.FOCUS_OUT and window is self._active_window and type(self).activePopupWidget() is None:
            self._set_active_window(None)
        elif kind in (Kind.MOVED, Kind.RESIZED) and event.data:
            from kestrelui.core import QRect

            # Native acknowledgments can arrive after a newer resize or move.
            # The live client rectangle also gives the size of the backing store.
            native = window._platform_window
            if native is not None:
                window._apply_geometry(QRect(*native.geometry()), native=True)
        elif kind in (Kind.MINIMIZED, Kind.MAXIMIZED, Kind.RESTORED):
            state = {Kind.MINIMIZED: Qt.WindowMinimized, Kind.MAXIMIZED: Qt.WindowMaximized,
                     Kind.RESTORED: Qt.WindowNoState}[kind]
            window._apply_window_state(state, native=True)
        elif kind is Kind.DPR_CHANGED:
            for widget in window._subtree():
                type(self).sendEvent(widget, QEvent(QEvent.ScreenChangeInternal))
                type(self).sendEvent(widget, QEvent(QEvent.DevicePixelRatioChange))
            window._request_update()
        elif kind is Kind.LEAVE:
            self._drag_leaves_window(window)
            if self._hover_chain and self._hover_chain[0] is window and not (
                    self._mouse_grabber or self._implicit_grabber):
                self._transition_hover(None, self._hover_pos)
        elif kind is Kind.ENTER and window._visible:
            if not (self._mouse_grabber or self._implicit_grabber):
                from kestrelui.core import QPointF

                _, x, y = self._platform.mouseButtonsAndPosition()
                position = QPointF(x, y)
                local = type(window).mapFromGlobal(window, position)
                if 0 <= local.x() < type(window).width(window) and 0 <= local.y() < type(window).height(window):
                    self._transition_hover(type(window).childAt(window, local) or window, position, local)
        elif kind in (Kind.SHOWN, Kind.HIDDEN, Kind.EXPOSED):
            window._request_update()

    def _destroy(self):
        if not self._deleted and not self._destroying:
            for widget in type(self).topLevelWidgets():
                if not widget._deleted:
                    widget._destroy()
            if self._accessibility_bridge is not None:
                self._accessibility_bridge.close()
            self._finish_gestures()
            if self._style is not None and not self._style._deleted:
                _virtual(self._style, "unpolish")(self)
            super()._destroy()
            from .layout import setDefaultLayoutMetrics
            setDefaultLayoutMetrics()
