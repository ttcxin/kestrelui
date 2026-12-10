"""Application-wide GUI services and the platform event dispatcher."""

from collections import defaultdict, deque
from time import monotonic
from weakref import WeakKeyDictionary, WeakValueDictionary, ref

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import AbstractEventDispatcher, QCoreApplication, QEvent, QPoint, Qt, Signal
from kestrelui.platform import createPlatform
from kestrelui.platform.base import ClipboardChangedEvent, FileDropEvent, QuitRequestedEvent, ScreensChangedEvent, TouchEvent, WakeUpEvent

from .clipboard import QClipboard
from .cursor import QCursor
from .font import QFont
from .icon import QIcon
from .inputmethod import QInputMethod
from .palette import QPalette, kestrelLightPalette
from .platformcompat import QSessionManager
from .screen import QScreen
from .stylehints import QStyleHints
from .touch import _route_touch
from .window import QWindow, _set_native_icon
from .windowevents import QFileOpenEvent


class PlatformEventDispatcher(AbstractEventDispatcher):
    """Feed a platform event batch to the GUI application."""

    _paint_after_native = True

    def __init__(self, app):
        self._app = ref(app)
        self._platform = app._platform
        self._pending = deque()
        self._native_activity = False
        install = getattr(self._platform, "_set_native_event_filter", None)
        if install is not None:
            install(self._filter_native)

    def _filter_native(self, event_type, address):
        app = self._app()
        dispatcher = app._thread_data._public_dispatcher if app is not None else None
        if dispatcher is not None and not dispatcher._deleted and dispatcher._filter_native(event_type, address):
            self._native_activity = True
            return True
        return False

    def processNative(self, timeout):
        """Wait for native events and deliver the drained batch."""
        self._native_activity = False
        events = [event for event in self._platform.waitEvents(0 if self._pending else timeout)
                  if not isinstance(event, WakeUpEvent)]
        app = self._app()
        self._pending.extend(events)
        pending = bool(self._pending)
        if pending and app is not None and not app._deleted:
            app._handle_raw_batch(self._pending)
        return pending or self._native_activity

    def wakeUp(self):
        """Interrupt a wait for native events."""
        self._platform.wakeUp()


class QGuiApplication(QCoreApplication):
    """Own the GUI platform, screens, and shared GUI settings."""

    paletteChanged = Signal(QPalette)
    screenAdded = Signal(object)
    screenRemoved = Signal(object)
    lastWindowClosed = Signal()
    applicationStateChanged = Signal(object)
    commitDataRequest = Signal(QSessionManager)
    saveStateRequest = Signal(QSessionManager)
    applicationDisplayNameChanged = Signal()
    focusObjectChanged = Signal(object)
    focusWindowChanged = Signal(QWindow)
    fontChanged = Signal(QFont)
    fontDatabaseChanged = Signal()
    layoutDirectionChanged = Signal(Qt.LayoutDirection)
    primaryScreenChanged = Signal(QScreen)

    _desktop_settings_aware = True
    _display_name = None
    _desktop_file_name = ""
    _layout_direction = Qt.LeftToRight
    _fallback_session_management = True
    _double_click_distance = 8
    _dpi_rounding_policy = Qt.PassThrough

    def __init__(self, argv, *, platform=None, clock=None):
        super().__init__(argv)
        try:
            self._platform = createPlatform() if platform is None else platform
            self._clock = monotonic if clock is None else clock
            self._windows = WeakValueDictionary()
            self._gui_windows = WeakKeyDictionary()
            self._native_focus = self._cursor_window = None
            self._touch_devices, self._touch_sequences = {}, {}
            self._screens = []
            self._cursor_stack = []
            self._cursor_shape = None
            self._cursor_pos = None
            self._modifiers = Qt.NoModifier
            self._mouse_buttons = Qt.NoButton
            self._active_window = None
            self._application_state = Qt.ApplicationInactive
            self._quit_on_last = True
            self._font = QFont()
            self._window_icon = QIcon()
            self._palette = kestrelLightPalette()
            self._palette_explicit = False
            self._clipboard = QClipboard(self)
            self._input_method = QInputMethod(self)
            self._style_hints = QStyleHints(self)
            self._sync_screens()
            self._install_dispatcher(PlatformEventDispatcher(self))
            if clock is not None:
                self._thread_data._set_timer_clock(clock)
            QCursor._provider = self
        except BaseException:
            if hasattr(self, "_platform"):
                self._platform.shutdown()
            super()._destroy()
            raise

    @staticmethod
    def platformName():
        """Return the active GUI backend identifier."""
        app = QGuiApplication.instance()
        return app._platform.name if isinstance(app, QGuiApplication) else ""

    def isSavingSession(self):
        """Return whether a session save callback is being processed."""
        return bool(getattr(self, "_saving_session", False))

    def isSessionRestored(self):
        """Return whether this application has restored session data."""
        return bool(type(self).sessionId(self))

    def sessionId(self):
        """Return the desktop session ID if the backend supplies one."""
        return str(getattr(self._platform, "session_id", ""))

    def sessionKey(self):
        """Return the desktop session key if the backend supplies one."""
        return str(getattr(self._platform, "session_key", ""))

    @staticmethod
    def setHighDpiScaleFactorRoundingPolicy(policy):
        """Store the requested policy; the backend supplies its native scale."""
        QGuiApplication._dpi_rounding_policy = Qt.HighDpiScaleFactorRoundingPolicy(policy)

    @staticmethod
    def highDpiScaleFactorRoundingPolicy():
        """Return the requested DPI scale factor rounding policy."""
        return QGuiApplication._dpi_rounding_policy

    @staticmethod
    def setWindowIcon(icon):
        """Set the default icon for application windows without their own icon."""
        app = QGuiApplication.instance()
        app._window_icon = QIcon(icon)
        for window in list(app._windows.values()):
            if isinstance(window, QWindow):
                if window._icon.isNull():
                    _set_native_icon(window._native, app._window_icon)
            elif window._window_icon.isNull():
                _set_native_icon(window._platform_window, app._window_icon)

    @staticmethod
    def windowIcon():
        """Return a copy of the application window icon."""
        app = QGuiApplication.instance()
        return QIcon() if app is None else QIcon(app._window_icon)

    def _sync_screens(self):
        old_primary = next(iter(self._screens), None)
        previous = defaultdict(deque)
        for screen in self._screens:
            previous[screen.name()].append(screen)
        screens, added = [], []
        for info in self._platform.screens():
            if previous[info.name]:
                screen = previous[info.name].popleft()
                screen._replace_info(info)
            else:
                screen = QScreen(info, self)
                added.append(screen)
            screens.append(screen)
        self._screens = screens
        for screens in previous.values():
            for screen in screens:
                _signal(self, "screenRemoved").emit(screen)
                screen.deleteLater()
        for screen in added:
            _signal(self, "screenAdded").emit(screen)
        primary = next(iter(self._screens), None)
        if primary is not old_primary:
            _signal(self, "primaryScreenChanged").emit(primary)

    def _handle_raw_batch(self, events):
        while events and not self._deleted:
            self._handleRawEvent(events.popleft())

    def _handleRawEvent(self, event):
        window = self._windows.get(getattr(event, "window_id", None))
        if isinstance(event, FileDropEvent) and event.phase == "file" and event.window_id == 0:
            type(self).sendEvent(self, QFileOpenEvent(event.text))
        elif isinstance(event, TouchEvent) and window is not None:
            _route_touch(self, window, event)
        elif isinstance(window, QWindow):
            window._raw_event(event)
        elif isinstance(event, QuitRequestedEvent):
            if self._close_gui_windows():
                type(self).quit()
        elif isinstance(event, ScreensChangedEvent):
            self._sync_screens()
            for window in type(self).topLevelWindows():
                window._check_screen()
        elif isinstance(event, ClipboardChangedEvent):
            self._clipboard._native_changed()

    def _touch_target(self, window, position):
        return None if self._window_input_blocked(window) else window

    def _touch_receivers(self, target):
        yield target

    def _recognize_touch(self, target, event):
        return False

    def _touch_mouse(self, window, event):
        window._raw_event(event)

    def _cancel_touch(self, target):
        for (window_id, device_id), sequence in tuple(self._touch_sequences.items()):
            if target in (sequence.window, sequence.target, sequence.receiver):
                window = self._windows.get(window_id)
                if window is not None:
                    _route_touch(self, window, TouchEvent(window_id, device_id, (), cancel=True))

    def _set_application_state(self, state):
        if state != self._application_state:
            self._application_state = state
            _signal(self, "applicationStateChanged").emit(state)

    @staticmethod
    def screens():
        """Return the current screens in platform order."""
        return list(QGuiApplication.instance()._screens)

    @staticmethod
    def primaryScreen():
        """Return the primary screen, if present."""
        return next(iter(QGuiApplication.screens()), None)

    @staticmethod
    def screenAt(point):
        """Return the first screen containing the global logical point."""
        return next((screen for screen in QGuiApplication.screens()
                     if QScreen.geometry(screen).contains(point)), None)

    @staticmethod
    def clipboard():
        """Return the shared clipboard."""
        return QGuiApplication.instance()._clipboard

    @staticmethod
    def keyboardModifiers():
        """Return the modifier state of the most recent input event."""
        return QGuiApplication.instance()._modifiers

    @staticmethod
    def queryKeyboardModifiers():
        """Return the latest modifier state available from the dispatcher."""
        app = QGuiApplication.instance()
        query = getattr(app._platform, "keyboardModifiers", None)
        return Qt.KeyboardModifier(query()) if query else app._modifiers

    @staticmethod
    def mouseButtons():
        """Return the current logical button mask."""
        return QGuiApplication.instance()._mouse_buttons

    @staticmethod
    def setOverrideCursor(cursor):
        """Push a cursor onto the application's override stack."""
        app = QGuiApplication.instance()
        app._cursor_stack.append(QCursor(cursor))
        app._update_cursor()

    @staticmethod
    def changeOverrideCursor(cursor):
        """Replace the top override cursor if the stack is nonempty."""
        app = QGuiApplication.instance()
        if app._cursor_stack:
            app._cursor_stack[-1] = QCursor(cursor)
            app._update_cursor()

    @staticmethod
    def restoreOverrideCursor():
        """Pop the top override cursor, restoring the previous cursor."""
        app = QGuiApplication.instance()
        if app._cursor_stack:
            app._cursor_stack.pop()
            app._update_cursor()

    @staticmethod
    def overrideCursor():
        """Return the current override cursor, if set."""
        stack = QGuiApplication.instance()._cursor_stack
        return QCursor(stack[-1]) if stack else None

    def _update_cursor(self, fallback=Qt.ArrowCursor):
        cursor = type(self).overrideCursor()
        shape = cursor.shape() if cursor else fallback
        if shape != self._cursor_shape:
            self._platform.setCursor(int(shape))
            self._cursor_shape = shape

    def pos(self):
        """Return the global cursor position."""
        if self._cursor_pos is not None:
            return QPoint(self._cursor_pos)
        _, x, y = self._platform.mouseButtonsAndPosition()
        return QPoint(round(x), round(y))

    def setPos(self, point):
        """Set the global cursor position through the platform when supported."""
        self._cursor_pos = None
        warp = getattr(self._platform, "setCursorPosition", None)
        if warp is not None:
            warp(point.x(), point.y())
        else:
            self._cursor_pos = QPoint(point)

    @staticmethod
    def inputMethod():
        """Return the application's text input service."""
        return QGuiApplication.instance()._input_method

    @staticmethod
    def font():
        """Return a copy of the application font."""
        return QFont(QGuiApplication.instance()._font)

    @staticmethod
    def setFont(font):
        """Replace the application font."""
        app = QGuiApplication.instance()
        old = app._font
        app._font = QFont(font)
        app._appearance_changed(old, font, "font")
        if old != app._font:
            _signal(app, "fontChanged").emit(QFont(app._font))

    @staticmethod
    def palette():
        """Return a copy of the application palette."""
        return QPalette(QGuiApplication.instance()._palette)

    @staticmethod
    def setPalette(palette):
        """Replace the application palette."""
        QGuiApplication.instance()._set_application_palette(palette, explicit=True)

    def _set_application_palette(self, palette, *, explicit):
        old = self._palette
        self._palette_explicit = explicit
        palette = QPalette(palette)
        style = getattr(self, "_style", None)
        polished = _virtual(style, "polish")(palette) if style is not None else None
        self._palette = polished if polished is not None else palette
        if self._palette != old:
            _signal(self, "paletteChanged").emit(QPalette(self._palette))
        self._appearance_changed(old, self._palette, "palette")
        self._style_hints._notify_color_scheme(old)

    def _appearance_changed(self, old, new, kind):
        pass

    @staticmethod
    def focusWindow():
        """Return the QWindow receiving keyboard input."""
        app = QGuiApplication.instance()
        if app._native_focus is not None:
            return app._native_focus
        keyboard_window = getattr(app, "_keyboard_window", None)
        window = keyboard_window() if keyboard_window is not None else app._active_window
        return type(window).windowHandle(window) if window is not None else None

    @staticmethod
    def focusObject():
        """Return the focused widget or raster window receiving input events."""
        app = QGuiApplication.instance()
        return (app._native_focus or getattr(app, "_focus", None)) if app is not None else None

    @staticmethod
    def allWindows():
        """Return the application's live window objects, including child windows."""
        app = QGuiApplication.instance()
        if app is None:
            return []
        widgets = [obj.windowHandle() for obj in app._windows.values() if not isinstance(obj, QWindow)]
        return widgets + list(app._gui_windows)

    @staticmethod
    def topLevelAt(point):
        """Return the visible top-level window covering a desktop point."""
        app = QGuiApplication.instance()
        if app is None:
            return None
        widgets = tuple(getattr(app, "_shown_windows", ()))
        windows = [w.windowHandle() for w in widgets]
        windows.extend(w for w in app._gui_windows if w.parent() is None and w._container is None)
        return next((window for window in reversed(windows)
                     if window is not None and window.isVisible() and window.geometry().contains(point)), None)

    @staticmethod
    def modalWindow():
        """Return the top visible modal window, if any."""
        app = QGuiApplication.instance()
        if app is None:
            return None
        modal_widget = getattr(type(app), "activeModalWidget", None)
        modal = modal_widget() if modal_widget is not None else None
        if modal is not None:
            return modal.windowHandle()
        return next((window for window in reversed(tuple(app._gui_windows))
                     if window.isVisible() and window.isModal()), None)

    @staticmethod
    def devicePixelRatio():
        """Return the maximum device-pixel ratio among the available screens."""
        app = QGuiApplication.instance()
        return max((screen.devicePixelRatio() for screen in app._screens), default=1.) if app is not None else 1.

    @staticmethod
    def topLevelWindows():
        """Return the application's top-level QWindow objects."""
        app = QGuiApplication.instance()
        widgets = [obj.windowHandle() for obj in app._windows.values() if not isinstance(obj, QWindow)]
        return widgets + [w for w in app._gui_windows if w.parent() is None and w._container is None]

    def notify(self, receiver, event):
        """Dispatch GUI events, clearing pending window updates before delivery."""
        if isinstance(receiver, QWindow):
            receiver._before_event(event)
        return super().notify(receiver, event)

    def _set_gui_focus(self, window, active):
        previous = self._native_focus
        former_window = QGuiApplication.focusWindow()
        former_object = QGuiApplication.focusObject()
        if active:
            self._native_focus = window
            if previous is not None and previous is not window:
                previous._focus_changed(False)
            window._focus_changed(True)
        elif previous is window:
            self._native_focus = None
            window._focus_changed(False)
        self._set_application_state(
            Qt.ApplicationActive if self._native_focus or self._active_window else Qt.ApplicationInactive)
        now_window = QGuiApplication.focusWindow()
        now_object = QGuiApplication.focusObject()
        if former_window is not now_window:
            _signal(self, "focusWindowChanged").emit(now_window)
        if former_object is not now_object:
            _signal(self, "focusObjectChanged").emit(now_object)

    def _window_input_blocked(self, window):
        for modal in reversed(tuple(self._gui_windows)):
            if modal is window or not modal.isVisible() or not modal.isModal():
                continue
            owner = window.transientParent()
            while owner is not None and owner is not modal:
                owner = owner.transientParent()
            if owner is modal:
                continue
            if modal.modality() == Qt.ApplicationModal or modal.transientParent() is window:
                return True
        return False

    def _close_gui_windows(self):
        for window in reversed(tuple(self._gui_windows)):
            if window.isVisible() and not window.close():
                return False
        return True

    def _closed_gui_window(self, window):
        auxiliary = (Qt.Popup, Qt.ToolTip, Qt.Tool)
        if window.type() in auxiliary or window._container is not None:
            return
        if any(w.isVisible() and w.type() not in auxiliary for w in type(self).topLevelWindows()):
            return
        _signal(self, "lastWindowClosed").emit()
        if self._quit_on_last:
            type(self).quit()

    @staticmethod
    def setQuitOnLastWindowClosed(enabled):
        """Control whether closing the last primary window quits the event loop."""
        QGuiApplication.instance()._quit_on_last = bool(enabled)

    @staticmethod
    def quitOnLastWindowClosed():
        """Return whether closing the last primary window quits the loop."""
        return QGuiApplication.instance()._quit_on_last

    @staticmethod
    def applicationState():
        """Return the current application activation state."""
        return QGuiApplication.instance()._application_state

    @staticmethod
    def styleHints():
        """Return the active GUI application's shared style hints."""
        return getattr(QGuiApplication.instance(), "_style_hints", None)

    @staticmethod
    def doubleClickInterval():
        """Return the double-click interval in milliseconds."""
        return QStyleHints._settings["mouseDoubleClickInterval"]

    @staticmethod
    def startDragDistance():
        """Return the pointer movement threshold in logical pixels."""
        return QStyleHints._settings["startDragDistance"]

    @staticmethod
    def setStartDragDistance(distance):
        """Set the drag threshold in logical pixels."""
        QStyleHints._set("startDragDistance", max(0, int(distance)))

    @staticmethod
    def startDragTime():
        """Return the drag time hint in milliseconds."""
        return QStyleHints._settings["startDragTime"]

    @staticmethod
    def setStartDragTime(milliseconds):
        """Set the drag time hint in milliseconds."""
        QStyleHints._set("startDragTime", max(0, int(milliseconds)))

    @staticmethod
    def cursorFlashTime():
        """Return the cursor flash interval in milliseconds."""
        return QStyleHints._settings["cursorFlashTime"]

    @staticmethod
    def wheelScrollLines():
        """Return the standard number of lines per wheel notch."""
        return QStyleHints._settings["wheelScrollLines"]

    @staticmethod
    def keyboardInputInterval():
        """Return the keyboard input interval in milliseconds."""
        return QStyleHints._settings["keyboardInputInterval"]

    @staticmethod
    def setDoubleClickInterval(milliseconds):
        """Set the double-click interval in milliseconds."""
        QStyleHints._set("mouseDoubleClickInterval", max(0, int(milliseconds)))

    @staticmethod
    def setCursorFlashTime(milliseconds):
        """Set the text cursor blink cycle in milliseconds."""
        QStyleHints._set("cursorFlashTime", max(0, int(milliseconds)))

    @staticmethod
    def setWheelScrollLines(lines):
        """Set the number of lines moved by a wheel notch."""
        QStyleHints._set("wheelScrollLines", max(0, int(lines)))

    @staticmethod
    def setKeyboardInputInterval(milliseconds):
        """Set the keyboard input interval in milliseconds."""
        QStyleHints._set("keyboardInputInterval", max(0, int(milliseconds)))

    @staticmethod
    def setApplicationDisplayName(name):
        """Set the human-readable application name."""
        previous = QGuiApplication.applicationDisplayName()
        QGuiApplication._display_name = str(name)
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication) and previous != QGuiApplication.applicationDisplayName():
            _signal(app, "applicationDisplayNameChanged").emit()

    @staticmethod
    def desktopFileName():
        """Return the desktop integration file base name."""
        return QGuiApplication._desktop_file_name

    @staticmethod
    def setDesktopFileName(name):
        """Record the desktop launcher identifier for this application."""
        QGuiApplication._desktop_file_name = str(name)

    @staticmethod
    def layoutDirection():
        """Return the default direction for application layouts."""
        return QGuiApplication._layout_direction

    @staticmethod
    def setLayoutDirection(direction):
        """Change the default direction and update widgets that inherit it."""
        direction = Qt.LayoutDirection(direction)
        if direction == Qt.LayoutDirectionAuto or direction == QGuiApplication._layout_direction:
            return
        app = QGuiApplication.instance()
        top = getattr(type(app), "topLevelWidgets", None)
        widgets = [(widget, widget._direction_snapshot()) for widget in top()] if top is not None else []
        QGuiApplication._layout_direction = direction
        for widget, snapshot in widgets:
            widget._notify_direction_changes(snapshot)
        if isinstance(app, QGuiApplication):
            _signal(app, "layoutDirectionChanged").emit(direction)

    @staticmethod
    def isLeftToRight():
        """Return whether the default layout direction is left to right."""
        return QGuiApplication.layoutDirection() == Qt.LeftToRight

    @staticmethod
    def isRightToLeft():
        """Return whether the default layout direction is right to left."""
        return QGuiApplication.layoutDirection() == Qt.RightToLeft

    @staticmethod
    def isFallbackSessionManagementEnabled():
        """Return the requested fallback desktop-session policy."""
        return QGuiApplication._fallback_session_management

    @staticmethod
    def setFallbackSessionManagementEnabled(enabled):
        """Set the fallback policy for requests from a desktop session manager."""
        QGuiApplication._fallback_session_management = bool(enabled)

    @staticmethod
    def sync():
        """Apply queued changes, pump platform events and apply resulting changes."""
        QCoreApplication.sendPostedEvents()
        QCoreApplication.processEvents()
        QCoreApplication.sendPostedEvents()

    @staticmethod
    def applicationDisplayName():
        """Return the human-readable application name."""
        return QGuiApplication._display_name or QCoreApplication.applicationName()

    @staticmethod
    def setDesktopSettingsAware(enabled):
        """Record whether to use desktop appearance settings."""
        QGuiApplication._desktop_settings_aware = bool(enabled)

    @staticmethod
    def desktopSettingsAware():
        """Return whether desktop settings awareness is enabled."""
        return QGuiApplication._desktop_settings_aware

    def _destroy(self):
        if not self._deleted and not self._destroying:
            for window in tuple(self._gui_windows):
                window._destroy()
            if QCursor._provider is self:
                QCursor._provider = None
            self._thread_data._set_timer_clock(monotonic)
            super()._destroy()
            self._platform.shutdown()
