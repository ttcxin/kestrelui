"""Native raster windows and the window facade for QWidget."""

from enum import IntEnum
from math import ceil, floor
from weakref import ref

import skia

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QObject, QEvent, QPoint, QPointF, QRect, QSize, Qt, Signal
from kestrelui.platform._raster import _make_surface
from kestrelui.platform.base import (
    KeyEvent, MouseButtonEvent, MouseMoveEvent, WheelEvent, WindowEvent, WindowEventKind,
    WindowFlags, WindowKind,
)

from .cursor import QCursor
from .events import (
    QCloseEvent, QFocusEvent, QHideEvent, QKeyEvent, QMouseEvent, QMoveEvent, QPaintEvent,
    QResizeEvent, QShowEvent, QWheelEvent, QWindowStateChangeEvent,
)
from .icon import QIcon
from .image import QImage
from .paintdevice import QPaintDevice, _SkiaCanvasDevice
from .region import QRegion
from .surface import QSurface, QSurfaceFormat
from .windowevents import QExposeEvent, QPlatformSurfaceEvent


_STATES = {
    Qt.WindowNoState: 2, Qt.WindowMinimized: 3, Qt.WindowMaximized: 4, Qt.WindowFullScreen: 5,
}


def _set_native_icon(native, icon):
    if native is None:
        return
    if icon.isNull():
        native.setIcon(0, 0, b"")
        return
    size = max(icon.availableSizes(), key=lambda size: size.width() * size.height(), default=QSize(64, 64))
    image = icon.pixmap(size).toImage().convertToFormat(QImage.Format_RGBA8888)
    native.setIcon(image.width(), image.height(), bytes(image.constBits()))


def _pixels(rect, dpr):
    x, y = floor(rect.x() * dpr), floor(rect.y() * dpr)
    return x, y, ceil((rect.x() + rect.width()) * dpr) - x, ceil((rect.y() + rect.height()) * dpr) - y


def _clip(canvas, region):
    clip = skia.Path()
    for rect in region.rects():
        clip.addRect(skia.Rect.MakeXYWH(rect.x(), rect.y(), rect.width(), rect.height()))
    canvas.clipPath(clip)


class QWindow(QObject, QSurface):
    """A window backed by the platform or representing a top-level QWidget."""

    class Visibility(IntEnum):
        """Visibility and presentation modes."""

        Hidden = 0
        AutomaticVisibility = 1
        Windowed = 2
        Minimized = 3
        Maximized = 4
        FullScreen = 5

    locals().update(Visibility.__members__)

    xChanged = Signal(int)
    yChanged = Signal(int)
    widthChanged = Signal(int)
    heightChanged = Signal(int)
    minimumWidthChanged = Signal(int)
    minimumHeightChanged = Signal(int)
    maximumWidthChanged = Signal(int)
    maximumHeightChanged = Signal(int)
    visibleChanged = Signal(bool)
    visibilityChanged = Signal(Visibility)
    activeChanged = Signal()
    screenChanged = Signal(object)
    windowStateChanged = Signal(Qt.WindowState)
    windowTitleChanged = Signal(str)
    modalityChanged = Signal(Qt.WindowModality)
    opacityChanged = Signal(float)
    transientParentChanged = Signal(object)

    _qobject_window_type = True

    def __init__(self, parent=None, *, _widget=None):
        from .guiapplication import QGuiApplication
        from .screen import QScreen

        self._kestrel_app = QGuiApplication.instance()
        if self._kestrel_app is None:
            raise RuntimeError("QWindow requires a QGuiApplication")
        self._widget = _widget
        self._screen = parent if isinstance(parent, QScreen) else None
        owner = parent if isinstance(parent, QWindow) else _widget
        QObject.__init__(self, owner)
        QSurface.__init__(self, self.Window)
        self._native = None
        self._container = None
        self._destroying_surface = False
        self._geometry = QRect(0, 0, 0, 0)
        self._title = ""
        self._icon = QIcon()
        self._flags = Qt.Window
        self._modality = Qt.NonModal
        self._state = Qt.WindowNoState
        self._minimum, self._maximum = QSize(0, 0), QSize(16777215, 16777215)
        self._base, self._increment = QSize(), QSize()
        self._opacity = 1.
        self._visible = self._exposed = self._active = self._update_pending = False
        self._format = QSurfaceFormat.defaultFormat()
        self._surface_type = self.RasterSurface
        self._cursor = QCursor()
        self._transient = None
        self._last_screen = type(self).screen(self)
        self._last_visibility = self.Hidden
        if _widget is None:
            self._kestrel_app._gui_windows[self] = None
        else:
            _signal(_widget, "windowTitleChanged").connect(_signal(self, "windowTitleChanged").emit)
            type(_widget).installEventFilter(_widget, self)

    @property
    def _handle(self):
        return self._widget._platform_window if self._widget is not None else self._native

    def _send(self, event):
        return type(self._kestrel_app).sendEvent(self, event)

    def create(self):
        """Allocate the native window if needed."""
        if self._widget is not None:
            self._widget.create()
            return
        if self._native is not None or self._container is not None:
            return
        kind = {Qt.Dialog: WindowKind.DIALOG, Qt.Popup: WindowKind.POPUP,
                Qt.ToolTip: WindowKind.TOOLTIP}.get(type(self).type(self), WindowKind.NORMAL)
        flags = WindowFlags.RESIZABLE if self._minimum != self._maximum else WindowFlags(0)
        if self._flags & Qt.FramelessWindowHint:
            flags |= WindowFlags.FRAMELESS
        if self._flags & Qt.WindowStaysOnTopHint:
            flags |= WindowFlags.STAYS_ON_TOP
        if self._format.hasAlpha():
            flags |= WindowFlags.TRANSPARENT
        native = self._kestrel_app._platform.createWindow(
            kind, self._title, type(self).x(self), type(self).y(self), max(1, type(self).width(self)), max(1, type(self).height(self)), flags)
        self._native = native
        self._kestrel_app._windows[native.id] = self
        native.setMinimumSize(self._minimum.width(), self._minimum.height())
        native.setMaximumSize(self._maximum.width(), self._maximum.height())
        if self._opacity != 1.:
            native.setOpacity(self._opacity)
        icon = QWindow.icon(self)
        if not icon.isNull():
            _set_native_icon(native, icon)
        self._sync_modality()
        self._send(QPlatformSurfaceEvent(QPlatformSurfaceEvent.SurfaceCreated))

    def destroy(self):
        """Hide the window and release its native resources."""
        if self._destroying_surface:
            return
        self._destroying_surface = True
        try:
            type(self).hide(self)
            if self._kestrel_app._cursor_window is self:
                self._kestrel_app._cursor_window = None
            if self._widget is not None:
                self._widget._destroy_native()
            elif self._native is not None:
                native = self._native
                self._send(QPlatformSurfaceEvent(QPlatformSurfaceEvent.SurfaceAboutToBeDestroyed))
                self._native = None
                self._kestrel_app._windows.pop(native.id, None)
                native.destroy()
        finally:
            self._destroying_surface = False

    def _destroy(self):
        if not self._deleted and not self._destroying:
            if self._widget is None:
                type(self).destroy(self)
                self._kestrel_app._gui_windows.pop(self, None)
            super()._destroy()

    def winId(self):
        """Create the surface if needed and return its native identifier."""
        type(self).create(self)
        return self._handle.id if self._handle is not None else 0

    def geometry(self):
        """Return the client rectangle in logical coordinates."""
        return type(self._widget).geometry(self._widget) if self._widget is not None else QRect(self._geometry)

    frameGeometry = geometry

    def setGeometry(self, *args):
        """Set the client rectangle using a QRect or four integers."""
        if self._widget is not None:
            self._widget.setGeometry(*args)
        else:
            rect = QRect(*args)
            minimum, maximum = type(self).minimumSize(self), type(self).maximumSize(self)
            rect.setWidth(max(minimum.width(), min(maximum.width(), rect.width())))
            rect.setHeight(max(minimum.height(), min(maximum.height(), rect.height())))
            self._apply_geometry(rect)

    def _apply_geometry(self, rect, *, native=False):
        old = self._geometry
        if rect == old:
            return
        self._geometry = rect
        if self._native is not None and not native:
            self._native.setGeometry(type(self).x(self), type(self).y(self), max(1, type(self).width(self)), max(1, type(self).height(self)))
        self._geometry_changed(old)

    def _geometry_changed(self, old):
        current = type(self).geometry(self)
        for name in ("x", "y", "width", "height"):
            before, after = getattr(old, name)(), getattr(current, name)()
            if before != after:
                _signal(self, name + "Changed").emit(after)
        self._check_screen()
        if self._widget is None:
            if current.topLeft() != old.topLeft():
                self._send(QMoveEvent(current.topLeft(), old.topLeft()))
            if current.size() != old.size():
                self._send(QResizeEvent(current.size(), old.size()))
                self._needs_repaint()

    def position(self):
        """Return the top-left client position."""
        return type(self).geometry(self).topLeft()

    def setPosition(self, *args):
        """Move to a point or pair of coordinates."""
        type(self).setGeometry(self, QRect(QPoint(*args), type(self).size(self)))

    def size(self):
        """Return the client dimensions in logical pixels."""
        return type(self).geometry(self).size()

    def resize(self, *args):
        """Set the client size in logical pixels."""
        type(self).setGeometry(self, QRect(type(self).position(self), QSize(*args)))

    def x(self):
        """Return the horizontal client position."""
        return type(self).position(self).x()

    def y(self):
        """Return the vertical client position."""
        return type(self).position(self).y()

    def width(self):
        """Return the logical client width."""
        return type(self).size(self).width()

    def height(self):
        """Return the logical client height."""
        return type(self).size(self).height()

    def setX(self, x):
        """Set the horizontal position."""
        type(self).setPosition(self, x, type(self).y(self))

    def setY(self, y):
        """Set the vertical position."""
        type(self).setPosition(self, type(self).x(self), y)

    def setWidth(self, width):
        """Set the logical client width."""
        type(self).resize(self, width, type(self).height(self))

    def setHeight(self, height):
        """Set the logical client height."""
        type(self).resize(self, type(self).width(self), height)

    def minimumSize(self):
        """Return the smallest requested size."""
        return type(self._widget).minimumSize(self._widget) if self._widget is not None else QSize(self._minimum)

    def maximumSize(self):
        """Return the largest requested size."""
        return type(self._widget).maximumSize(self._widget) if self._widget is not None else QSize(self._maximum)

    def setMinimumSize(self, size):
        """Set the smallest allowed client size."""
        self._set_bound("minimum", size)

    def setMaximumSize(self, size):
        """Set the largest allowed client size."""
        self._set_bound("maximum", size)

    def _set_bound(self, bound, size):
        old = getattr(self, bound + "Size")()
        size = QSize(max(0, size.width()), max(0, size.height()))
        if old == size:
            return
        setter = "set" + bound.capitalize() + "Size"
        if self._widget is not None:
            getattr(self._widget, setter)(size)
            return
        setattr(self, "_" + bound, size)
        if self._native is not None:
            getattr(self._native, setter)(size.width(), size.height())
        self._bound_changed(bound, old)
        type(self).resize(self, type(self).size(self))

    def _bound_changed(self, bound, old):
        current = getattr(self, bound + "Size")()
        for dimension in ("Width", "Height"):
            getter = dimension.lower()
            previous, value = getattr(old, getter)(), getattr(current, getter)()
            if previous != value:
                _signal(self, bound + dimension + "Changed").emit(value)

    def minimumWidth(self):
        """Return the minimum logical width."""
        return type(self).minimumSize(self).width()

    def minimumHeight(self):
        """Return the minimum logical height."""
        return type(self).minimumSize(self).height()

    def maximumWidth(self):
        """Return the maximum logical width."""
        return type(self).maximumSize(self).width()

    def maximumHeight(self):
        """Return the maximum logical height."""
        return type(self).maximumSize(self).height()

    def setMinimumWidth(self, width):
        """Set the minimum logical width."""
        type(self).setMinimumSize(self, QSize(width, type(self).minimumHeight(self)))

    def setMinimumHeight(self, height):
        """Set the minimum logical height."""
        type(self).setMinimumSize(self, QSize(type(self).minimumWidth(self), height))

    def setMaximumWidth(self, width):
        """Set the maximum logical width."""
        type(self).setMaximumSize(self, QSize(width, type(self).maximumHeight(self)))

    def setMaximumHeight(self, height):
        """Set the maximum logical height."""
        type(self).setMaximumSize(self, QSize(type(self).maximumWidth(self), height))

    def baseSize(self):
        """Return the base size for sizing hints."""
        return self._widget.baseSize() if self._widget is not None else QSize(self._base)

    def setBaseSize(self, size):
        """Set the base size hint."""
        if self._widget is not None:
            self._widget.setBaseSize(size)
        else:
            self._base = QSize(size)

    def sizeIncrement(self):
        """Return the preferred steps for interactive resizing."""
        return self._widget.sizeIncrement() if self._widget is not None else QSize(self._increment)

    def setSizeIncrement(self, size):
        """Store preferred interactive resize increments."""
        if self._widget is not None:
            self._widget.setSizeIncrement(size)
        else:
            self._increment = QSize(size)

    def title(self):
        """Return the window title."""
        return self._widget.windowTitle() if self._widget is not None else self._title

    def setTitle(self, title):
        """Set the title displayed by the platform."""
        if self._widget is not None:
            self._widget.setWindowTitle(title)
        elif self._title != str(title):
            self._title = str(title)
            if self._native is not None:
                self._native.setTitle(self._title)
            _signal(self, "windowTitleChanged").emit(self._title)

    def icon(self):
        """Return the stored window icon."""
        if self._widget is not None:
            return type(self._widget).windowIcon(self._widget)
        return self._kestrel_app.windowIcon() if self._icon.isNull() else QIcon(self._icon)

    def setIcon(self, icon):
        """Set the icon displayed by the native window system."""
        if self._widget is not None:
            self._widget.setWindowIcon(icon)
        else:
            self._icon = QIcon(icon)
            _set_native_icon(self._native, QWindow.icon(self))

    def flags(self):
        """Return the Qt window type and hints."""
        return self._widget.windowFlags() if self._widget is not None else self._flags

    def setFlags(self, flags):
        """Set the window type and hints, recreating the native handle as needed."""
        flags = Qt.WindowType(flags)
        if self._widget is not None:
            self._widget.setWindowFlags(flags)
        elif flags != self._flags:
            created, visible = self._native is not None, self._visible
            if created:
                type(self).destroy(self)
            self._flags = flags
            if created:
                type(self).create(self)
            if visible:
                type(self).show(self)

    def setFlag(self, flag, on=True):
        """Enable or disable a window hint."""
        type(self).setFlags(self, type(self).flags(self) | flag if on else type(self).flags(self) & ~flag)

    def type(self):
        """Return the window type portion of the flags."""
        return type(self).flags(self) & Qt.WindowType_Mask

    def modality(self):
        """Return how this window blocks input to other windows."""
        return self._widget.windowModality() if self._widget is not None else self._modality

    def isModal(self):
        """Return whether the window has a modal setting."""
        return type(self).modality(self) != Qt.NonModal

    def setModality(self, modality):
        """Request the given type of input blocking."""
        modality = Qt.WindowModality(modality)
        if modality == type(self).modality(self):
            return
        if self._widget is not None:
            self._widget.setWindowModality(modality)
        else:
            self._modality = modality
            self._sync_modality()
            _signal(self, "modalityChanged").emit(modality)

    def opacity(self):
        """Return the requested opacity between zero and one."""
        return self._widget.windowOpacity() if self._widget is not None else self._opacity

    def setOpacity(self, level):
        """Set the requested native window opacity."""
        level = max(0., min(1., float(level)))
        if level == type(self).opacity(self):
            return
        if self._widget is not None:
            self._widget.setWindowOpacity(level)
        else:
            self._opacity = level
            if self._native is not None:
                self._native.setOpacity(level)
            _signal(self, "opacityChanged").emit(level)

    def transientParent(self):
        """Return the logical owner of this transient window."""
        if self._transient is not None:
            window = self._transient()
            return window if window is not None and not window._deleted else None
        parent = self._widget.parentWidget() if self._widget is not None else type(self).parent(self)
        return parent.window().windowHandle() if self._widget is not None and parent else parent

    def setTransientParent(self, parent):
        """Associate the window with a logical owner for native modality."""
        owner = parent
        while owner is not None:
            if owner is self:
                raise ValueError("transient window parents cannot form a cycle")
            owner = owner.transientParent()
        if parent is not type(self).transientParent(self):
            self._transient = ref(parent) if parent is not None else None
            self._sync_modality()
            _signal(self, "transientParentChanged").emit(parent)

    def _sync_modality(self):
        parent = type(self).transientParent(self)
        if self._handle is not None:
            self._handle.setModalFor(parent._handle if type(self).isModal(self) and parent is not None else None)

    def screen(self):
        """Return the assigned screen or the screen containing the window."""
        if self._screen is not None:
            return self._screen
        if self._widget is not None:
            return type(self._widget).screen(self._widget)
        center = type(self).geometry(self).center()
        return next((s for s in self._kestrel_app.screens() if s.geometry().contains(center)), self._kestrel_app.primaryScreen())

    def setScreen(self, screen):
        """Assign a logical screen and move a window outside that screen onto it."""
        self._screen = screen
        if screen is not None and not screen.geometry().contains(type(self).geometry(self).center()):
            type(self).setPosition(self, screen.availableGeometry().topLeft())
        self._check_screen()

    def _check_screen(self):
        screen = type(self).screen(self)
        if screen is not self._last_screen:
            self._last_screen = screen
            _signal(self, "screenChanged").emit(screen)

    def devicePixelRatio(self):
        """Return the native or assigned screen's physical pixels per logical pixel."""
        if self._container is not None:
            return self._container.devicePixelRatio()
        handle, screen = self._handle, type(self).screen(self)
        return handle.devicePixelRatio() if handle is not None else screen.devicePixelRatio() if screen else 1.

    def format(self):
        """Return a copy of the window's format preferences."""
        return QSurfaceFormat(self._format)

    requestedFormat = format

    def setFormat(self, format):
        """Store surface format preferences for window creation."""
        self._format = QSurfaceFormat(format)

    def surfaceType(self):
        """Return the requested surface rendering type."""
        return self._surface_type

    def setSurfaceType(self, type):
        """Store the requested surface rendering type."""
        self._surface_type = self.SurfaceType(type)

    def setVisible(self, visible):
        """Show or hide the window."""
        visible = bool(visible)
        if self._widget is not None:
            self._widget.setVisible(visible)
            return
        if self._visible == visible:
            return
        if visible:
            if type(self).size(self).isEmpty():
                type(self).resize(self, max(type(self).width(self), 160), max(type(self).height(self), 120))
            type(self).create(self)
            if self._native is not None:
                self._native.setVisible(True)
                if self._state:
                    self._native.setWindowState(self._state)
                if type(self).type(self) not in (Qt.Popup, Qt.ToolTip) and not type(self).flags(self) & Qt.WindowDoesNotAcceptFocus:
                    type(self).requestActivate(self)
            elif self._container is not None:
                self._container.show()
        elif self._native is not None:
            self._native.setVisible(False)
        elif self._container is not None:
            self._container.hide()
        if self._container is not None:
            return
        self._visible = visible
        _signal(self, "visibleChanged").emit(visible)
        self._check_visibility()
        self._send(QShowEvent() if visible else QHideEvent())
        if not visible:
            self._kestrel_app._cancel_touch(self)
            self._set_exposed(False)
            if self._active:
                self._kestrel_app._set_gui_focus(self, False)

    def show(self):
        """Show the window with its current state."""
        type(self).setVisible(self, True)

    def hide(self):
        """Hide the window."""
        type(self).setVisible(self, False)

    def isVisible(self):
        """Return whether the window is shown."""
        return type(self._widget).isVisible(self._widget) if self._widget is not None else self._visible

    def isExposed(self):
        """Return whether the window is ready for presentation."""
        if self._widget is not None:
            return self._handle is not None and self._handle.isExposed()
        return self._exposed

    def visibility(self):
        """Return the current presentation mode."""
        if not type(self).isVisible(self):
            return self.Hidden
        state = type(self).windowState(self)
        for flag in (Qt.WindowMinimized, Qt.WindowFullScreen, Qt.WindowMaximized):
            if state & flag:
                return self.Visibility(_STATES[flag])
        return self.Windowed

    def setVisibility(self, visibility):
        """Select a presentation mode and show or hide the window."""
        mode = self.Visibility(visibility)
        if mode == self.Hidden:
            type(self).hide(self)
        elif mode == self.AutomaticVisibility:
            type(self).show(self)
        else:
            state = next(state for state, value in _STATES.items() if value == mode)
            type(self).setWindowState(self, state)
            type(self).show(self)

    def _check_visibility(self):
        mode = type(self).visibility(self)
        if self._last_visibility != mode:
            self._last_visibility = mode
            _signal(self, "visibilityChanged").emit(mode)

    def windowState(self):
        """Return the requested window state."""
        return type(self._widget).windowState(self._widget) if self._widget is not None else self._state

    windowStates = windowState

    def setWindowState(self, state):
        """Request normal, minimized, maximized, or full-screen state."""
        if self._widget is not None:
            self._widget.setWindowState(state)
        else:
            self._apply_state(Qt.WindowState(state))

    setWindowStates = setWindowState

    def _apply_state(self, state, *, native=False):
        if self._state != state:
            previous, self._state = self._state, state
            if self._native is not None and not native:
                self._native.setWindowState(state)
            self._send(QWindowStateChangeEvent(previous))
            _signal(self, "windowStateChanged").emit(state)
            self._check_visibility()

    def showNormal(self):
        """Show at the normal size and position."""
        type(self).setVisibility(self, self.Windowed)

    def showMinimized(self):
        """Show the window in its minimized state."""
        type(self).setVisibility(self, self.Minimized)

    def showMaximized(self):
        """Show the window in its maximized state."""
        type(self).setVisibility(self, self.Maximized)

    def showFullScreen(self):
        """Show the window full-screen."""
        type(self).setVisibility(self, self.FullScreen)

    def close(self):
        """Send a close event and hide the window if it is accepted."""
        if self._widget is not None:
            return self._widget.close()
        event = QCloseEvent()
        self._send(event)
        if not event.isAccepted():
            return False
        was_visible = type(self).isVisible(self)
        type(self).hide(self)
        if was_visible:
            self._kestrel_app._closed_gui_window(self)
        return True

    def requestActivate(self):
        """Ask the native window system to focus the window."""
        if self._handle is not None:
            self._handle.activate()

    def isActive(self):
        """Return whether the window has input focus."""
        return self._widget.isActiveWindow() if self._widget is not None else self._active

    def raise_(self):
        """Raise the window in the platform stacking order."""
        if self._widget is not None:
            self._widget.raise_()
        elif self._handle is not None:
            self._handle.raise_()

    def lower(self):
        """Lower this window where the platform can reorder it."""
        if self._widget is not None:
            self._widget.lower()
        elif self._handle is not None:
            lower = getattr(self._handle, "lower", None)
            if lower is not None:
                lower()

    def cursor(self):
        """Return the requested pointer cursor."""
        return self._widget.cursor() if self._widget is not None else QCursor(self._cursor)

    def setCursor(self, cursor):
        """Set the pointer cursor while the pointer is over this window."""
        if self._widget is not None:
            self._widget.setCursor(cursor)
        else:
            self._cursor = QCursor(cursor)
            if self._kestrel_app._cursor_window is self:
                from .guiapplication import QGuiApplication
                QGuiApplication._update_cursor(self._kestrel_app, self._cursor.shape())

    def unsetCursor(self):
        """Restore the default pointer cursor."""
        if self._widget is not None:
            self._widget.unsetCursor()
        else:
            type(self).setCursor(self, QCursor())

    def mapToGlobal(self, point):
        """Map a logical client point to the desktop."""
        if self._widget is not None:
            return self._widget.mapToGlobal(point)
        if self._container is not None:
            return self._container.mapToGlobal(point)
        return point + type(point)(type(self).position(self))

    def mapFromGlobal(self, point):
        """Map a desktop point into the logical client rectangle."""
        if self._widget is not None:
            return self._widget.mapFromGlobal(point)
        if self._container is not None:
            return self._container.mapFromGlobal(point)
        return point - type(point)(type(self).position(self))

    def requestUpdate(self):
        """Queue one UpdateRequest for the next dispatcher pass."""
        if not self._update_pending and not self._deleted:
            self._update_pending = True
            self._kestrel_app.postEvent(self, QEvent(QEvent.UpdateRequest))

    def event(self, event):
        """Dispatch an event to the corresponding window handler."""
        handler = _WINDOW_EVENTS.get(event.type())
        if handler is not None:
            _virtual(self, handler)(event)
            return True
        return super().event(event)

    def eventFilter(self, watched, event):
        """Reflect lifecycle events from the QWidget owned by this handle."""
        if watched is self._widget:
            kind = event.type()
            if kind in (QEvent.Show, QEvent.Hide):
                _signal(self, "visibleChanged").emit(kind == QEvent.Show)
                self._check_visibility()
            elif kind == QEvent.WindowStateChange:
                _signal(self, "windowStateChanged").emit(type(self).windowState(self))
                self._check_visibility()
        return False

    def _before_event(self, event):
        if event.type() == QEvent.UpdateRequest:
            self._update_pending = False

    def _set_exposed(self, exposed, *, force=False, spontaneous=False):
        if exposed != self._exposed or force:
            self._exposed = exposed
            event = QExposeEvent(QRegion(QRect(QPoint(), type(self).size(self))) if exposed else QRegion())
            event._spontaneous = spontaneous
            self._send(event)
            if exposed:
                self._needs_repaint()

    def _needs_repaint(self):
        pass

    def _raw_event(self, raw):
        if isinstance(raw, WindowEvent):
            self._native_event(raw)
            return
        if not type(self).isVisible(self) or self._kestrel_app._window_input_blocked(self):
            return
        if isinstance(raw, KeyEvent):
            from ._windowkeys import _key_text
            self._kestrel_app._modifiers = Qt.KeyboardModifier(raw.modifiers)
            event = QKeyEvent(QEvent.KeyPress if raw.pressed else QEvent.KeyRelease,
                              raw.key, raw.modifiers, text=_key_text(raw.key, raw.modifiers, False),
                              autorep=raw.repeat, nativeScanCode=raw.scancode)
        elif isinstance(raw, (MouseButtonEvent, MouseMoveEvent, WheelEvent)):
            point = QPointF(raw.x, raw.y)
            global_pos = type(self).mapToGlobal(self, point)
            self._kestrel_app._cursor_pos = global_pos.toPoint()
            self._kestrel_app._modifiers = Qt.KeyboardModifier(raw.modifiers)
            if isinstance(raw, WheelEvent):
                pixels = QPoint(round(raw.dx), round(raw.dy)) if raw.precise else QPoint()
                event = QWheelEvent(point, global_pos, pixels, QPoint(round(raw.dx * 120), round(raw.dy * 120)),
                                    self._kestrel_app.mouseButtons(), raw.modifiers, Qt.NoScrollPhase, raw.inverted)
            else:
                self._kestrel_app._mouse_buttons = Qt.MouseButton(raw.buttons)
                is_button = isinstance(raw, MouseButtonEvent)
                kind = (QEvent.MouseButtonPress if raw.pressed else QEvent.MouseButtonRelease) if is_button else QEvent.MouseMove
                event = QMouseEvent(kind, point, point, global_pos, raw.button if is_button else Qt.NoButton,
                                    raw.buttons, raw.modifiers, Qt.MouseEventSource(raw.source))
        else:
            return
        event.setTimestamp(round(self._kestrel_app._clock() * 1000))
        event._spontaneous = True
        self._send(event)

    def _native_event(self, raw):
        kind = raw.kind
        if kind == WindowEventKind.CLOSE_REQUESTED:
            if not self._kestrel_app._window_input_blocked(self):
                type(self).close(self)
        elif kind in (WindowEventKind.SHOWN, WindowEventKind.EXPOSED, WindowEventKind.HIDDEN):
            exposed = type(self).isVisible(self) and self._handle is not None and self._handle.isExposed()
            # SDL's offscreen driver may report SHOWN without a separate EXPOSED.
            # Backends that report both can share the already-posted raster update.
            refresh = exposed and kind == WindowEventKind.EXPOSED and not self._update_pending
            self._set_exposed(exposed, force=refresh, spontaneous=True)
        elif kind in (WindowEventKind.MOVED, WindowEventKind.RESIZED) and self._native is not None:
            self._apply_geometry(QRect(*self._native.geometry()), native=True)
        elif kind == WindowEventKind.DPR_CHANGED:
            self._check_screen()
            self._needs_repaint()
        elif kind in _NATIVE_STATES:
            if self._widget is None and not self._state & Qt.WindowFullScreen:
                self._apply_state(_NATIVE_STATES[kind], native=True)
            if self._handle is not None:
                self._set_exposed(type(self).isVisible(self) and self._handle.isExposed(), spontaneous=True)
        elif kind in (WindowEventKind.FOCUS_IN, WindowEventKind.FOCUS_OUT):
            if kind == WindowEventKind.FOCUS_OUT:
                self._kestrel_app._cancel_touch(self)
            active = kind == WindowEventKind.FOCUS_IN and type(self).isVisible(self)
            if self._active != active:
                self._kestrel_app._set_gui_focus(self, active)
        elif kind == WindowEventKind.ENTER:
            self._kestrel_app._cursor_window = self
            type(self).setCursor(self, self._cursor)
        elif kind == WindowEventKind.LEAVE and self._kestrel_app._cursor_window is self:
            self._kestrel_app._cursor_window = None

    def _focus_changed(self, active):
        self._active = active
        self._send(QFocusEvent(QEvent.FocusIn if active else QEvent.FocusOut, Qt.ActiveWindowFocusReason))
        _signal(self, "activeChanged").emit()

    def exposeEvent(self, event):
        """Handle exposure of a native surface."""

    def resizeEvent(self, event):
        """Handle a change in client size."""

    def moveEvent(self, event):
        """Handle a change in client position."""

    def showEvent(self, event):
        """Handle the window becoming visible."""

    def hideEvent(self, event):
        """Handle the window becoming hidden."""

    def closeEvent(self, event):
        """Accept closing by default."""

    def keyPressEvent(self, event):
        """Handle a key press."""
        event.ignore()

    def keyReleaseEvent(self, event):
        """Handle a key release."""
        event.ignore()

    def mousePressEvent(self, event):
        """Handle a pointer press."""
        event.ignore()

    def mouseReleaseEvent(self, event):
        """Handle a pointer release."""
        event.ignore()

    def mouseDoubleClickEvent(self, event):
        """Handle a pointer double click."""
        _virtual(self, "mousePressEvent")(event)

    def mouseMoveEvent(self, event):
        """Handle pointer movement."""
        event.ignore()

    def wheelEvent(self, event):
        """Handle wheel movement."""
        event.ignore()

    def touchEvent(self, event):
        """Handle touch input."""
        event.ignore()

    def focusInEvent(self, event):
        """Handle the window gaining focus."""

    def focusOutEvent(self, event):
        """Handle the window losing focus."""


_WINDOW_EVENTS = {
    QEvent.Expose: "exposeEvent", QEvent.Resize: "resizeEvent", QEvent.Move: "moveEvent",
    QEvent.Show: "showEvent", QEvent.Hide: "hideEvent", QEvent.Close: "closeEvent",
    QEvent.KeyPress: "keyPressEvent", QEvent.KeyRelease: "keyReleaseEvent",
    QEvent.MouseButtonPress: "mousePressEvent", QEvent.MouseButtonRelease: "mouseReleaseEvent",
    QEvent.MouseButtonDblClick: "mouseDoubleClickEvent", QEvent.MouseMove: "mouseMoveEvent",
    QEvent.Wheel: "wheelEvent", QEvent.FocusIn: "focusInEvent", QEvent.FocusOut: "focusOutEvent",
    **dict.fromkeys((QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel), "touchEvent"),
}
_NATIVE_STATES = {
    WindowEventKind.MINIMIZED: Qt.WindowMinimized, WindowEventKind.MAXIMIZED: Qt.WindowMaximized,
    WindowEventKind.RESTORED: Qt.WindowNoState,
}


class QBackingStore:
    """Provide a DPR-aware raster buffer for painting and partial presentation."""

    def __init__(self, window):
        self._window = window
        self._size = QSize()
        self._surface = self._device = self._save = None

    def window(self):
        """Return the window associated with this store."""
        return self._window

    def size(self):
        """Return the current logical size of the buffer."""
        return QSize(self._size)

    def resize(self, size):
        """Set the requested logical size of the raster buffer."""
        if self._save is not None:
            raise RuntimeError("cannot resize during a backing-store paint")
        self._size = QSize(size)

    def beginPaint(self, region):
        """Open the paint device and clip drawing to the supplied region."""
        if self._save is not None:
            raise RuntimeError("backing-store paint is already active")
        dpr = self._window.devicePixelRatio()
        w, h = max(1, ceil(self._size.width() * dpr)), max(1, ceil(self._size.height() * dpr))
        native = self._window._handle
        if native is not None and self._size == self._window.size():
            self._surface = native.backingStore()
        elif self._surface is None or (self._surface.width(), self._surface.height()) != (w, h):
            self._surface = _make_surface(w, h)
        canvas = self._surface.getCanvas()
        self._save = canvas.save()
        transform = canvas.getTotalMatrix()
        canvas.scale(dpr, dpr)
        _clip(canvas, QRegion(region))
        canvas.setMatrix(transform)
        self._device = _SkiaCanvasDevice(canvas, self._surface.width(), self._surface.height(), dpr)

    def paintDevice(self):
        """Return the current paint device between beginPaint and endPaint."""
        return self._device

    def endPaint(self):
        """Complete drawing into the raster buffer."""
        if self._save is not None:
            self._surface.getCanvas().restoreToCount(self._save)
            self._save = self._device = None

    def flush(self, region, window=None, offset=QPoint()):
        """Present the indicated region, copying from the given source offset."""
        window = self._window if window is None else window
        native = window._handle
        if native is None or self._surface is None:
            return
        dest = native.backingStore()
        rects = [_pixels(rect, window.devicePixelRatio()) for rect in QRegion(region).rects()]
        if dest is not self._surface or not offset.isNull():
            source = self._surface.makeImageSnapshot()
            canvas = dest.getCanvas()
            sx, sy = round(offset.x() * window.devicePixelRatio()), round(offset.y() * window.devicePixelRatio())
            paint = skia.Paint(BlendMode=skia.BlendMode.kSrc)
            for x, y, w, h in rects:
                with skia.AutoCanvasRestore(canvas, True):
                    canvas.clipRect(skia.Rect.MakeXYWH(x, y, w, h))
                    canvas.drawImage(source, -sx, -sy, skia.SamplingOptions(), paint)
        native.flush(rects)


class QPaintDeviceWindow(QWindow, QPaintDevice):
    """Deliver coalesced paint events on a window paint device."""

    def __init__(self, parent=None):
        QWindow.__init__(self, parent)
        QPaintDevice.__init__(self)
        self._dirty = QRegion()
        self._canvas = self._paint_painter = None
        self._paint_dpr = 1.
        self._store = QBackingStore(self)

    def update(self, *args):
        """Invalidate the whole window, rectangle, or region for painting."""
        rect = QRect(QPoint(), type(self).size(self))
        region = QRegion(rect) if not args else QRegion(*args)
        self._dirty = self._dirty.united(region.intersected(QRegion(rect)))
        if self._container is not None:
            self._container.update(region)
        elif self._dirty and type(self).isExposed(self):
            type(self).requestUpdate(self)

    def _needs_repaint(self):
        type(self).update(self)

    def _begin_paint(self):
        return self._canvas

    def _paint_parameters(self):
        return self._paint_dpr, type(self).size(self), self._kestrel_app.font()

    def _painter_started(self, painter):
        self._paint_painter = ref(painter)

    def _paint(self, canvas, region, dpr):
        previous = self._canvas, self._paint_dpr, self._paint_painter
        self._canvas, self._paint_dpr, self._paint_painter = canvas, dpr, None
        try:
            self._send(QPaintEvent(region))
        finally:
            if self._paint_painter is not None:
                painter = self._paint_painter()
                if painter is not None and painter.device() is self:
                    painter.end()
            self._canvas, self._paint_dpr, self._paint_painter = previous

    def event(self, event):
        """Deliver updates and paint events on the raster surface."""
        if event.type() == QEvent.Paint:
            _virtual(self, "paintEvent")(event)
            return True
        if event.type() == QEvent.UpdateRequest:
            if type(self).isExposed(self) and self._container is None:
                self._draw()
            return True
        return super().event(event)

    def _draw(self):
        region = self._dirty.intersected(QRegion(QRect(QPoint(), type(self).size(self))))
        self._dirty = QRegion()
        if not region:
            return
        self._store.resize(type(self).size(self))
        self._store.beginPaint(region)
        try:
            device = self._store.paintDevice()
            self._paint(device._begin_paint(), region, device.devicePixelRatio())
        finally:
            self._store.endPaint()
        self._store.flush(region)

    def paintEvent(self, event):
        """Paint the damaged area with QPainter(self)."""


class QRasterWindow(QPaintDeviceWindow):
    """A window whose paint events draw into a raster backing store."""
