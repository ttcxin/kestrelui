"""The widget tree, window lifecycle, geometry, and layout host."""

from os.path import basename
import sys as _sys

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui._lazy import exports as _exports
from kestrelui.core import QObject, QEvent, QMargins, QPoint, QRect, QSize, QTimer, Qt, Signal
from kestrelui.core._locale_name import _system_locale_name
from kestrelui.gui import QCursor, QFont, QFontInfo, QFontMetrics, QIcon, QPaintDevice, QPalette, QRegion
from kestrelui.gui.events import QCloseEvent, QHideEvent, QMoveEvent, QResizeEvent, QShowEvent, QWindowStateChangeEvent
from kestrelui.gui.window import QWindow, _set_native_icon
from kestrelui.gui.windowevents import QHelpEvent, QPlatformSurfaceEvent
from kestrelui.platform.base import WindowFlags, WindowKind
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._focus import _WidgetFocus
from ._input import _WidgetKeyboard, _WidgetMouse
from ._paint import _WidgetPaint
from .application import QApplication
from .layout import QLayout, QSizePolicy
from .layouts.items import _measurement_pass

__getattr__, __dir__ = _exports(globals(), aliases={"QLocale": ("kestrelui.core", "QLocale")}, wildcard=True)

_MAX_SIZE = 16777215
_WINDOW_BIT = int(Qt.Window)
_EMPTY_FONT = QFont()
_EMPTY_PALETTE = QPalette()
_DEFAULT_SIZE_POLICY = QSizePolicy()
_EMPTY_ICON = QIcon()
_ARROW_CURSOR = QCursor()
_ZERO_SIZE = QSize(0, 0)
_PENDING_SIZE = QSize()
_ZERO_POINT = QPoint()
_DEFAULT_MAXIMUM = QSize(_MAX_SIZE, _MAX_SIZE)
_DEFAULT_ATTRS = frozenset((Qt.WA_QuitOnClose, Qt.WA_PendingMoveEvent, Qt.WA_PendingResizeEvent))


class QWidget(_WidgetFocus, _WidgetKeyboard, _WidgetMouse, _WidgetPaint, QObject, QPaintDevice):
    """A lightweight rectangular GUI object or a native top-level window."""

    windowTitleChanged = Signal(str)
    windowIconChanged = Signal(object)
    windowIconTextChanged = Signal(str)
    customContextMenuRequested = Signal(QPoint)

    _qss_background_mode = "attribute"

    _property_setter_aliases = {
        "pos": "move", "size": "resize",
        "childrenRect": None, "focus": None, "frameGeometry": None,
        "height": None, "minimumSizeHint": None, "rect": None, "sizeHint": None,
        "width": None, "x": None, "y": None,
    }

    _qobject_widget_type = True

    def __init__(self, parent=None, flags=Qt.Widget):
        app = QApplication.instance()
        if not isinstance(app, QApplication):
            raise RuntimeError("Must construct a QApplication before a QWidget")
        if parent is not None and not isinstance(parent, QWidget):
            raise TypeError("parent must be a QWidget or None")
        QObject.__init__(self)
        QPaintDevice.__init__(self)
        self._init_paint()
        self._init_focus_state()
        self._kestrel_app = app
        if flags == Qt.Widget:
            self._flags = Qt.Window if parent is None else Qt.Widget
        else:
            self._flags = Qt.WindowType(flags) | (Qt.Window if parent is None else Qt.Widget)
        self._geometry = QRect(0, 0, 640, 480) if parent is None else QRect(0, 0, 100, 30)
        self._explicit_position = self._explicit_size = False
        self._widget_minimum_size = self._user_minimum = _ZERO_SIZE
        self._widget_maximum_size = self._user_maximum = _DEFAULT_MAXIMUM
        self._base_size = self._size_increment = _ZERO_SIZE
        self._size_policy = _DEFAULT_SIZE_POLICY
        self._margins = QMargins()
        self._layout = None
        self._layout_posted = False
        self._laying_out = False
        self._layout_show_pending = False
        self._attrs = set(_DEFAULT_ATTRS)
        self._pending_pos = _ZERO_POINT
        self._pending_size = _PENDING_SIZE
        self._visible = False
        self._hidden = parent is None or bool(int(self._flags) & _WINDOW_BIT) or type(parent).isVisible(parent)
        self._polished = self._closing = False
        self._platform_window = None
        self._window_handle = None
        self._gesture_grabs = {}
        self._title = ""
        self._icon_text = self._window_file = self._window_role = ""
        self._window_icon = _EMPTY_ICON
        self._opacity = 1.0
        self._modality = Qt.NonModal
        self._window_state = Qt.WindowNoState
        self._font_value = _EMPTY_FONT
        self._locale_value = None
        self._palette_value = _EMPTY_PALETTE
        self._foreground_role = QPalette.WindowText
        self._background_role = QPalette.Window
        self._auto_fill = False
        self._style_override = None
        self._style_sheet = ""
        self._qss_sheet = self._qss_context = None
        self._tooltip = self._status_tip = self._whats_this = ""
        self._tooltip_duration = -1
        self._cursor = _ARROW_CURSOR
        self._grab_cursor = False
        self._context_policy = Qt.DefaultContextMenu
        self._widget_actions = []
        self._direction = Qt.LayoutDirectionAuto
        app._widgets[self] = None
        if parent is not None:
            QObject.setParent(self, parent)
        if not self._deleted:
            self._add_focus_members()
            if app._qss_engine is not None:
                app._qss_engine.attach(self)
            if _Accessible._active:
                _a11y.created_later(self)

    def parentWidget(self):
        """Return the widget's parent, if any."""
        return QObject.parent(self)

    def isWindow(self):
        """Return whether the widget draws to a separate native window."""
        return bool(int(self._flags) & _WINDOW_BIT) or QObject.parent(self) is None

    def window(self):
        """Return the window that contains this widget."""
        widget = self
        while not int(widget._flags) & _WINDOW_BIT:
            parent = QObject.parent(widget)
            if parent is None:
                break
            widget = parent
        return widget

    def _widget_children(self):
        return (child for child in tuple(self._children)
                if isinstance(child, QWidget) and not type(child).isWindow(child))

    def _subtree(self):
        yield self
        for child in self._widget_children():
            yield from child._subtree()

    def isAncestorOf(self, child):
        """Return whether the widget is an ancestor in the same window."""
        while child is not None and not type(child).isWindow(child):
            child = type(child).parentWidget(child)
            if child is self:
                return True
        return False

    def setParent(self, parent, flags=Qt.Widget):
        """Reparent the widget and hide it until it is shown again."""
        if parent is not None and not isinstance(parent, QWidget):
            raise TypeError("parent must be a QWidget or None")
        if parent is self or (parent is not None and self in tuple(parent._ancestors())):
            raise ValueError("parenting would create a cycle")
        flags = Qt.WindowType(flags) | (Qt.Window if parent is None else Qt.Widget)
        old = type(self).parentWidget(self)
        if old is parent and self._flags == flags:
            return
        old_locales = self._locale_snapshot()
        old_directions = self._direction_snapshot()
        self._send(QEvent.ParentAboutToChange)
        self._set_visible(False, explicit=False)
        members = self._remove_focus_members()
        self._destroy_native()
        if old is not parent and old is not None:
            layout = old._layout
            if layout is not None:
                layout._remove_widget(self)
        self._flags = flags
        self._hidden = type(self).isWindow(self) if parent is None else bool(flags & Qt.Window) or type(parent).isVisible(parent)
        self._attrs.discard(Qt.WA_WState_ExplicitShowHide)
        QObject.setParent(self, parent)
        self._add_focus_members(members)
        self._send(QEvent.ParentChange)
        if self._kestrel_app._qss_engine is not None:
            self._kestrel_app._qss_engine.subtree(self, reattach=True)
        self._appearance_event("font")
        self._appearance_event("palette")
        self._notify_locale_changes(old_locales)
        self._notify_direction_changes(old_directions)

    def _ancestors(self):
        node = self
        while node is not None:
            yield node
            node = QObject.parent(node)

    def _send(self, event):
        if self._deleted:
            return False
        event = QEvent(event) if isinstance(event, int) else event
        result = type(self._kestrel_app).sendEvent(self, event)
        if self._kestrel_app._qss_engine is not None and not self._deleted and event.type() in _QSS_STATE_EVENTS:
            self._qss_state_changed()
        if _Accessible._active and not self._deleted:
            _a11y.widget_event(self, event.type())
        return result

    def geometry(self):
        """Return a copy of the widget's geometry."""
        self._check_alive()
        return QRect(self._geometry)

    frameGeometry = geometry

    def frameSize(self):
        """Return the size of the widget including its frame."""
        return QWidget.frameGeometry(self).size()

    def rect(self):
        """Return the local client rectangle."""
        return QRect(0, 0, type(self).width(self), type(self).height(self))

    def pos(self):
        """Return the upper-left position."""
        return type(self).geometry(self).topLeft()

    def size(self):
        """Return the widget dimensions in logical pixels."""
        return type(self).geometry(self).size()

    def x(self):
        """Return the horizontal position."""
        return self._geometry.x()

    def y(self):
        """Return the vertical position."""
        return self._geometry.y()

    def width(self):
        """Return the logical width."""
        return self._geometry.width()

    def height(self):
        """Return the logical height."""
        return self._geometry.height()

    def setGeometry(self, *args):
        """Move and resize the widget using a rectangle or four integers."""
        self._explicit_position = self._explicit_size = True
        self._apply_geometry(QRect(*args))

    def move(self, *args):
        """Move to a point in parent or global window coordinates."""
        point = QPoint(*args)
        self._explicit_position = True
        self._apply_geometry(QRect(point, type(self).size(self)))

    def resize(self, *args):
        """Set the widget size, clamped to its bounds."""
        self._explicit_size = True
        self._apply_geometry(QRect(type(self).pos(self), QSize(*args)))

    def _apply_geometry(self, rect, *, native=False):
        layout = self._layout
        if layout is not None and type(self).isWindow(self) and not self._laying_out:
            with layout._measure_for_host():
                self._apply_layout_bounds(rect.width())
                self._commit_geometry(rect, native)
        else:
            self._commit_geometry(rect, native)

    def _effect_geometry(self, geometry):
        if self._effect is None:
            return geometry
        return super()._effect_geometry(geometry)

    def _commit_geometry(self, rect, native):
        rect.setWidth(max(self._widget_minimum_size.width(), min(self._widget_maximum_size.width(), rect.width())))
        rect.setHeight(max(self._widget_minimum_size.height(), min(self._widget_maximum_size.height(), rect.height())))
        old = self._geometry
        if rect == old:
            return
        self._geometry = rect
        if self._platform_window is not None and not native:
            self._platform_window.setGeometry(rect.x(), rect.y(), max(1, rect.width()), max(1, rect.height()))
        x, y, width, height = rect._values
        old_x, old_y, old_width, old_height = old._values
        resized = width != old_width or height != old_height
        if resized and self._layout is not None:
            self._activate_layout()
        if x != old_x or y != old_y:
            if self._visible:
                self._send(QMoveEvent(rect.topLeft(), old.topLeft()))
            else:
                self._attrs.add(Qt.WA_PendingMoveEvent)
        if resized:
            if self._visible:
                self._send(QResizeEvent(rect.size(), old.size()))
            else:
                self._attrs.add(Qt.WA_PendingResizeEvent)
        self._geometry_changed(old)
        if self._window_handle is not None:
            self._window_handle._geometry_changed(old)

    def minimumSize(self):
        """Return the effective minimum size."""
        return QSize(self._widget_minimum_size)

    def maximumSize(self):
        """Return the effective maximum size."""
        return QSize(self._widget_maximum_size)

    def minimumWidth(self):
        """Return the effective minimum width."""
        return self._widget_minimum_size.width()

    def minimumHeight(self):
        """Return the effective minimum height."""
        return self._widget_minimum_size.height()

    def maximumWidth(self):
        """Return the effective maximum width."""
        return self._widget_maximum_size.width()

    def maximumHeight(self):
        """Return the effective maximum height."""
        return self._widget_maximum_size.height()

    def setMinimumSize(self, *args):
        """Set the lower size bound."""
        self._user_minimum = QSize(*args).expandedTo(QSize(0, 0)).boundedTo(QSize(_MAX_SIZE, _MAX_SIZE))
        self._user_maximum = self._user_maximum.expandedTo(self._user_minimum)
        self._size_bounds_changed()

    def setMaximumSize(self, *args):
        """Set the upper size bound."""
        self._user_maximum = QSize(*args).expandedTo(QSize(0, 0)).boundedTo(QSize(_MAX_SIZE, _MAX_SIZE))
        self._user_minimum = self._user_minimum.boundedTo(self._user_maximum)
        self._size_bounds_changed()

    def setMinimumWidth(self, width):
        """Set the lower width bound."""
        type(self).setMinimumSize(self, width, self._user_minimum.height())

    def setMinimumHeight(self, height):
        """Set the lower height bound."""
        type(self).setMinimumSize(self, self._user_minimum.width(), height)

    def setMaximumWidth(self, width):
        """Set the upper width bound."""
        type(self).setMaximumSize(self, width, self._user_maximum.height())

    def setMaximumHeight(self, height):
        """Set the upper height bound."""
        type(self).setMaximumSize(self, self._user_maximum.width(), height)

    def setFixedSize(self, *args):
        """Set equal lower and upper size bounds."""
        size = QSize(*args).expandedTo(QSize(0, 0)).boundedTo(QSize(_MAX_SIZE, _MAX_SIZE))
        self._user_minimum, self._user_maximum = size, QSize(size)
        self._explicit_size = True
        self._size_bounds_changed()

    def setFixedWidth(self, width):
        """Fix the width and leave the height resizable."""
        type(self).setMinimumWidth(self, width)
        type(self).setMaximumWidth(self, width)

    def setFixedHeight(self, height):
        """Fix the height and leave the width resizable."""
        type(self).setMinimumHeight(self, height)
        type(self).setMaximumHeight(self, height)

    def _size_bounds_changed(self):
        self._apply_layout_bounds(type(self).width(self))
        self._apply_geometry(type(self).geometry(self))
        type(self).updateGeometry(self)

    def _set_bounds(self, minimum, maximum):
        maximum = maximum.expandedTo(minimum)
        if minimum != self._widget_minimum_size or maximum != self._widget_maximum_size:
            old_minimum, old_maximum = self._widget_minimum_size, self._widget_maximum_size
            self._widget_minimum_size, self._widget_maximum_size = minimum, maximum
            self._sync_native_bounds()
            if self._window_handle is not None:
                self._window_handle._bound_changed("minimum", old_minimum)
                self._window_handle._bound_changed("maximum", old_maximum)

    def _sync_native_bounds(self):
        native = self._platform_window
        if native is not None:
            native.setMinimumSize(type(self).minimumWidth(self), type(self).minimumHeight(self))
            native.setMaximumSize(type(self).maximumWidth(self), type(self).maximumHeight(self))

    def setSizeIncrement(self, *args):
        """Store the preferred resize step."""
        self._size_increment = QSize(*args)

    def sizeIncrement(self):
        """Return a copy of the preferred resize step."""
        return QSize(self._size_increment)

    def setBaseSize(self, *args):
        """Store the base size for size increments."""
        self._base_size = QSize(*args)

    def baseSize(self):
        """Return the base size for size increments."""
        return QSize(self._base_size)

    def sizeHint(self):
        """Return the natural size reported by the installed layout."""
        return self._host_hint("totalSizeHint")

    def minimumSizeHint(self):
        """Return the minimum size reported by the installed layout."""
        return self._host_hint("totalMinimumSize")

    def _host_hint(self, getter):
        if self._layout is None:
            return self._qss_size(QSize()) if getter != "totalMaximumSize" else QSize()
        size = getattr(type(self._layout), getter)(self._layout)
        left, top, right, bottom = type(self).getContentsMargins(self)
        size += QSize(left + right, top + bottom)
        return self._qss_size(size) if getter != "totalMaximumSize" else size

    def hasHeightForWidth(self):
        """Return whether the widget has a width-dependent preferred height."""
        return _virtual(self._layout, "hasHeightForWidth")() if self._layout else self._size_policy.hasHeightForWidth()

    def heightForWidth(self, width):
        """Return the layout's height for the supplied widget width."""
        if not self._layout:
            return -1
        left, top, right, bottom = type(self).getContentsMargins(self)
        height = type(self._layout).totalHeightForWidth(self._layout, max(0, width - left - right))
        return height + top + bottom if height >= 0 else -1

    def sizePolicy(self):
        """Return a copy of the layout size policy."""
        return QSizePolicy(self._size_policy)

    def setSizePolicy(self, *args):
        """Set a size policy or a pair of horizontal and vertical policies."""
        self._size_policy = QSizePolicy(*args)
        type(self).updateGeometry(self)

    def contentsMargins(self):
        """Return the margins around the content area."""
        base = QMargins(self._margins)
        if self._qss_context is not None and (rule := self._qss_rule()).box:
            base += rule.metrics(self).margins()
        return base

    def getContentsMargins(self):
        """Return the four content margins in left, top, right, bottom order."""
        margins = type(self).contentsMargins(self)
        return margins.left(), margins.top(), margins.right(), margins.bottom()

    def contentsRect(self):
        """Return the widget rectangle less its content margins."""
        left, top, right, bottom = type(self).getContentsMargins(self)
        return QRect(left, top, max(0, type(self).width(self) - left - right), max(0, type(self).height(self) - top - bottom))

    def setContentsMargins(self, *args):
        """Set the margins around the content area."""
        margins = QMargins(*args)
        if margins != self._margins:
            self._margins = margins
            self._contents_changed()

    def _contents_changed(self):
        type(self).updateGeometry(self)
        self._activate_layout()
        self._send(QEvent.ContentsRectChange)
        self._request_update()

    def adjustSize(self):
        """Resize to the preferred content size, within the desktop bounds."""
        hint = _virtual(self, "sizeHint")()
        if not hint.isValid():
            bounds = type(self).childrenRect(self)
            if bounds.isEmpty():
                return
            hint = QSize(bounds.right() + 1, bounds.bottom() + 1)
        if _virtual(self, "hasHeightForWidth")():
            height = _virtual(self, "heightForWidth")(hint.width())
            if height >= 0:
                hint.setHeight(height)
        screen = QWidget.screen(self)
        if type(self).isWindow(self) and screen is not None:
            available = type(screen).availableGeometry(screen)
            hint = hint.boundedTo(QSize(available.width() * 2 // 3, available.height() * 2 // 3))
        self._apply_geometry(QRect(type(self).pos(self), hint))

    def childrenRect(self):
        """Return the bounds of visible non-window children in local coordinates."""
        result = QRect()
        for child in self._widget_children():
            if not child.isHidden():
                result = result.united(child.geometry())
        return result

    def layout(self):
        """Return the installed layout."""
        return self._layout

    def childrenRegion(self):
        """Return the union of visible child rectangles in local coordinates."""
        result = QRegion()
        for child in self._widget_children():
            if not type(child).isHidden(child):
                result |= QRegion(child._geometry)
        return result

    def setLayout(self, layout):
        """Install a root layout and adopt its managed widgets."""
        if layout is None or layout is self._layout:
            return
        if not isinstance(layout, QLayout):
            raise TypeError("layout must be a QLayout")
        if self._layout is not None:
            raise ValueError("widget already has a layout")
        old_host = type(layout).parent(layout)
        if isinstance(old_host, QLayout):
            raise ValueError("cannot install a nested layout")
        self._layout = layout
        layout._reparentChildWidgets(self)
        self._layoutChanged()
        self._invalidate_parent_layout()

    def _layoutAddedChild(self, child):
        explicitly_hidden = type(child).testAttribute(child, Qt.WA_WState_ExplicitShowHide) and type(child).isHidden(child)
        if type(child).parentWidget(child) is not self or type(child).isWindow(child):
            type(child).setParent(child, self)
        if explicitly_hidden:
            type(child).hide(child)
        elif type(self).isVisible(self):
            child._layout_show_pending = True
            QTimer.singleShot(0, child._finish_layout_show)
        else:
            child._hidden = False

    def _finish_layout_show(self):
        if self._layout_show_pending and not self._deleted:
            self._layout_show_pending = False
            parent = type(self).parentWidget(self)
            if parent is not None:
                layout = parent._layout
                if layout is not None and (layout._menu_bar is self or _layout_contains(layout, self)):
                    self._set_visible(True, explicit=False)

    def _layoutChanged(self):
        if not self._layout_posted and not self._deleted and not self._destroying:
            self._layout_posted = True
            type(self._kestrel_app).postEvent(self, QEvent(QEvent.LayoutRequest))
        if not self._deleted and not self._destroying:
            self._invalidate_parent_layout()

    def _invalidate_parent_layout(self):
        parent = type(self).parentWidget(self)
        if parent is not None and not type(self).isWindow(self):
            layout = parent._layout
            if layout is not None:
                _virtual(layout, "invalidate")()

    def updateGeometry(self):
        """Invalidate layout measurements affected by this widget."""
        if self._layout is not None:
            _virtual(self._layout, "invalidate")()
        else:
            self._invalidate_parent_layout()

    @_measurement_pass()
    def _apply_layout_bounds(self, width):
        layout = self._layout
        low, high = self._user_minimum, self._user_maximum
        if self._qss_context is not None and (rule := self._qss_rule()).geometry:
            low, high = rule.metrics(self).bounds(low, high)
        if type(self).isWindow(self) and layout is not None and type(layout).isEnabled(layout):
            constraint = type(layout).sizeConstraint(layout)
            if constraint == QLayout.SetFixedSize:
                low = high = _virtual(self, "sizeHint")().expandedTo(low).boundedTo(high)
            else:
                if constraint in (QLayout.SetDefaultConstraint, QLayout.SetMinimumSize, QLayout.SetMinAndMaxSize):
                    minimum = _virtual(self, "minimumSizeHint")()
                    if _virtual(layout, "hasHeightForWidth")():
                        left, top, right, bottom = type(self).getContentsMargins(self)
                        effective_width = max(minimum.width(), low.width(), min(width, high.width()))
                        height = _virtual(layout, "minimumHeightForWidth")(max(0, effective_width - left - right))
                        minimum.setHeight(max(minimum.height(), height + top + bottom))
                    if constraint == QLayout.SetDefaultConstraint:
                        low = QSize(low.width() or minimum.width(), low.height() or minimum.height())
                    else:
                        low = low.expandedTo(minimum)
                    low = low.boundedTo(high)
                if constraint in (QLayout.SetDefaultConstraint, QLayout.SetMaximumSize, QLayout.SetMinAndMaxSize):
                    high = high.boundedTo(self._host_hint("totalMaximumSize"))
        self._set_bounds(low, high)

    def _activate_layout(self):
        if self._layout is None or self._laying_out:
            return
        self._laying_out = True
        try:
            with self._layout._measure_for_host():
                self._apply_layout_bounds(type(self).width(self))
                self._apply_geometry(type(self).geometry(self))
                type(self._layout).activate(self._layout)
        finally:
            self._laying_out = False

    def ensurePolished(self):
        """Run the widget's initial style polish once."""
        if not self._polished:
            self._polished = True
            style = type(self).style(self)
            if style is not None:
                _virtual(style, "polish")(self)
            self._send(QEvent.Polish)

    def setVisible(self, visible):
        """Show or explicitly hide the widget."""
        self._set_visible(visible, explicit=True)

    def _set_visible(self, visible, *, explicit):
        self._check_alive()
        if explicit:
            self._layout_show_pending = False
            self._attrs.add(Qt.WA_WState_ExplicitShowHide)
        changed = self._hidden == bool(visible)
        self._hidden = not visible
        if changed:
            self._invalidate_parent_layout()
        if self._graphics_proxy is not None:
            self._set_tree_visible(bool(visible))
            return
        if type(self).isWindow(self):
            if visible and not self._visible:
                active = type(self._kestrel_app).activeWindow()
                self._set_keyboard_focus_mode(bool(active and active._keyboard_focus_mode))
                type(self).ensurePolished(self)
                if not self._explicit_size:
                    type(self).adjustSize(self)
                if not self._explicit_position:
                    owner = type(self).parentWidget(self)
                    screen = QWidget.screen(self)
                    area = owner.window().geometry() if owner else type(screen).availableGeometry(screen) if screen else QRect()
                    self._apply_geometry(QRect(
                        area.x() + (area.width() - type(self).width(self)) // 2,
                        area.y() + (area.height() - type(self).height(self)) // 2,
                        type(self).width(self), type(self).height(self)))
                self._activate_layout()
                type(self).create(self)
                self._kestrel_app._shown_windows[self] = None
                if not type(self).testAttribute(self, Qt.WA_DontShowOnScreen):
                    self._platform_window.setVisible(True)
                    if (type(self).windowType(self) not in (Qt.Popup, Qt.ToolTip)
                            and not type(self).testAttribute(self, Qt.WA_ShowWithoutActivating)
                            and not self._flags & Qt.WindowDoesNotAcceptFocus):
                        self._platform_window.activate()
                self._set_tree_visible(True)
                if self._visible:
                    self._window_shown()
            elif not visible and self._visible:
                self._set_tree_visible(False)
                self._kestrel_app._shown_windows.pop(self, None)
                if self._platform_window is not None:
                    self._platform_window.setVisible(False)
                self._window_hidden()
        elif not visible or _class_method(type(self).parentWidget(self), "isVisible")():
            self._set_tree_visible(bool(visible))

    def _window_shown(self):
        self._kestrel_app._window_did_show(self)
        if _Accessible._active:
            _a11y.window_visibility(self, True)

    def _window_hidden(self):
        self._kestrel_app._drag_leaves_window(self)
        self._kestrel_app._window_did_hide(self)
        if _Accessible._active:
            _a11y.window_visibility(self, False)
        if type(self._kestrel_app).activeWindow() is self:
            self._kestrel_app._set_active_window(None)

    def _set_tree_visible(self, visible):
        if visible == self._visible or self._deleted:
            return
        self._visible = visible
        if visible:
            type(self).ensurePolished(self)
            self._activate_layout()
            if Qt.WA_PendingMoveEvent in self._attrs:
                self._attrs.discard(Qt.WA_PendingMoveEvent)
                self._send(QMoveEvent(type(self).pos(self), self._pending_pos))
            if Qt.WA_PendingResizeEvent in self._attrs:
                self._attrs.discard(Qt.WA_PendingResizeEvent)
                self._send(QResizeEvent(type(self).size(self), self._pending_size))
            self._send(QShowEvent())
            if self._visible and not self._deleted:
                window = type(self).window(self)
                if window._window_focus is self and self._kestrel_app._keyboard_window() is window:
                    self._kestrel_app._restore_window_focus(window, Qt.OtherFocusReason)
                for child in self._widget_children():
                    if not type(child).isHidden(child):
                        child._set_tree_visible(True)
                self._request_update()
        else:
            self._pending_pos, self._pending_size = type(self).pos(self), type(self).size(self)
            for child in self._widget_children():
                child._set_tree_visible(False)
            self._send(QHideEvent())
            self._visibility_lost()

    def _visibility_lost(self):
        self._kestrel_app._cancel_touch(self._window_handle or self)
        type(self).releaseMouse(self)
        type(self).releaseKeyboard(self)
        self._focus_widget_lost()
        self._kestrel_app._mouse_widget_lost(self)
        parent = type(self).parentWidget(self)
        if parent is not None and not type(self).isWindow(self):
            parent._request_update(self._effect_geometry(type(self).geometry(self)))

    def graphicsProxyWidget(self):
        """Return the proxy embedding this top-level widget, if any."""
        return self._graphics_proxy

    def show(self):
        """Make the widget visible when its parent is visible."""
        _virtual(self, "setVisible")(True)

    def hide(self):
        """Explicitly hide the widget."""
        _virtual(self, "setVisible")(False)

    def setHidden(self, hidden):
        """Explicitly hide or show this widget."""
        _virtual(self, "setVisible")(not hidden)

    def isVisible(self):
        """Return whether the widget is effectively visible."""
        self._check_alive()
        return self._visible

    def isHidden(self):
        """Return whether the widget itself is in a hidden state."""
        self._check_alive()
        return self._hidden

    def isVisibleTo(self, ancestor):
        """Return whether this widget would be visible if the ancestor were shown."""
        widget = self
        while widget is not ancestor:
            if widget is None:
                return False
            if widget.isHidden():
                return False
            widget = None if widget.isWindow() else widget.parentWidget()
        return True

    def create(self):
        """Create the containing window's platform handle if needed."""
        window = type(self).window(self)
        if window._platform_window is not None:
            return
        parent = type(window).parentWidget(window)
        kind = type(window).windowType(window)
        if kind == Qt.Popup:
            native_kind = WindowKind.POPUP
        elif kind == Qt.ToolTip:
            native_kind = WindowKind.TOOLTIP
        elif kind == Qt.Dialog or parent is not None:
            native_kind = WindowKind.DIALOG
        else:
            native_kind = WindowKind.NORMAL
        flags = WindowFlags(0)
        if window._widget_minimum_size != window._widget_maximum_size:
            flags |= WindowFlags.RESIZABLE
        for flag, native_flag in ((Qt.FramelessWindowHint, WindowFlags.FRAMELESS),
                                  (Qt.WindowStaysOnTopHint, WindowFlags.STAYS_ON_TOP)):
            if window._flags & flag:
                flags |= native_flag
        if kind == Qt.SplashScreen:
            flags |= WindowFlags.SKIP_TASKBAR
        if type(window).testAttribute(window, Qt.WA_TranslucentBackground):
            flags |= WindowFlags.TRANSPARENT
        native = self._kestrel_app._platform.createWindow(
            native_kind, window._native_title(), type(window).x(window), type(window).y(window),
            max(1, type(window).width(window)), max(1, type(window).height(window)), flags)
        window._platform_window = native
        self._kestrel_app._windows[native.id] = window
        window._sync_native_bounds()
        if window._opacity != 1.0:
            native.setOpacity(window._opacity)
        if window._window_state:
            native.setWindowState(window._window_state)
        window._sync_native_modality()
        icon = QWidget.windowIcon(window)
        if not icon.isNull():
            _set_native_icon(native, icon)
        if window._window_handle is None:
            window._window_handle = QWindow(_widget=window)
        window._window_handle._send(QPlatformSurfaceEvent(QPlatformSurfaceEvent.SurfaceCreated))
        window._send(QEvent.WinIdChange)

    def destroy(self, destroyWindow=True, destroySubWindows=True):
        """Release native window resources while leaving the widget usable."""
        if destroySubWindows:
            for child in type(self).findChildren(self, QWidget):
                if child.isWindow() and child._platform_window is not None:
                    QWidget.destroy(child, destroyWindow=True, destroySubWindows=False)
        if destroyWindow and self._platform_window is not None:
            QWidget.hide(self)
            self._destroy_native()

    def _destroy_native(self):
        native = self._platform_window
        if native is not None:
            if self._window_handle is not None:
                self._window_handle._set_exposed(False)
                self._window_handle._send(QPlatformSurfaceEvent(QPlatformSurfaceEvent.SurfaceAboutToBeDestroyed))
            self._platform_window = None
            self._kestrel_app._windows.pop(native.id, None)
            native.destroy()

    def winId(self):
        """Return the platform id of the containing window."""
        type(self).create(self)
        return type(self).window(self)._platform_window.id

    def effectiveWinId(self):
        """Return the existing platform id of the containing native window."""
        native = type(self).window(self)._platform_window
        return native.id if native is not None else 0

    @staticmethod
    def find(id):
        """Look up the widget registered for a live platform window id."""
        app = QApplication.instance()
        widget = app._windows.get(id) if app is not None else None
        return widget if isinstance(widget, QWidget) else None

    def nativeParentWidget(self):
        """Return the closest ancestor with an existing native window."""
        parent = type(self).parentWidget(self)
        while parent is not None:
            if parent._platform_window is not None:
                return parent
            parent = parent.parentWidget()
        return None

    def devType(self):
        """Return the widget paint-device identifier."""
        return 1

    def windowHandle(self):
        """Return the QWindow of this native top-level widget, if created."""
        return self._window_handle if self._platform_window is not None else None

    @staticmethod
    def createWindowContainer(window, parent=None, flags=Qt.Widget):
        """Embed a QRasterWindow in a child widget using raster composition."""
        from ._windowcontainer import _WindowContainer
        return _WindowContainer(window, parent, flags)

    def screen(self):
        """Return the screen containing the window centre or the primary screen."""
        center = _class_method(type(self).window(self), "geometry")().center()
        screens = type(self._kestrel_app).screens()
        return next((screen for screen in screens if type(screen).geometry(screen).contains(center)),
                    screens[0] if screens else None)

    def devicePixelRatio(self):
        """Return the device-pixel ratio of the containing window."""
        native = type(self).window(self)._platform_window
        screen = QWidget.screen(self) if native is None else None
        return native.devicePixelRatio() if native else screen.devicePixelRatio() if screen else 1.0

    def setWindowFlags(self, flags):
        """Set the window flags and recreate a visible native window."""
        flags = Qt.WindowType(flags) | (Qt.Window if type(self).parentWidget(self) is None else Qt.Widget)
        if flags == self._flags:
            return
        visible = type(self).isVisible(self)
        self._set_visible(False, explicit=False)
        self._destroy_native()
        was_window = type(self).isWindow(self)
        if was_window != (type(self).parentWidget(self) is None or bool(flags & Qt.Window)):
            members = self._remove_focus_members()
            self._flags = flags
            self._add_focus_members(members)
        else:
            self._flags = flags
        if visible:
            self._set_visible(True, explicit=False)

    def setWindowFlag(self, flag, on=True):
        """Turn a window flag on or off."""
        type(self).setWindowFlags(self, self._flags | flag if on else self._flags & ~flag)

    def windowFlags(self):
        """Return the window type and hints."""
        return self._flags

    def windowType(self):
        """Return just the window type."""
        return self._flags & Qt.WindowType_Mask

    def setWindowTitle(self, title):
        """Set the widget's window title."""
        title = str(title)
        if title != self._title:
            self._title = title
            if self._platform_window is not None:
                self._platform_window.setTitle(self._native_title())
            self._send(QEvent.WindowTitleChange)
            _signal(self, "windowTitleChanged").emit(QWidget.windowTitle(self))

    def windowTitle(self):
        """Return the title stored on this widget."""
        return self._title or (basename(self._window_file) + "[*]" if self._window_file else "")

    def _native_title(self):
        return QWidget.windowTitle(self).replace("[*]", "*" if QWidget.isWindowModified(self) else "")

    def windowFilePath(self):
        """Return the path associated with the widget's document."""
        return self._window_file

    def setWindowFilePath(self, filename):
        """Associate a path with the window and update its derived title."""
        old = QWidget.windowTitle(self)
        self._window_file = str(filename)
        title = QWidget.windowTitle(self)
        if old != title:
            if self._platform_window is not None:
                self._platform_window.setTitle(self._native_title())
            self._send(QEvent.WindowTitleChange)
            _signal(self, "windowTitleChanged").emit(title)

    def windowIconText(self):
        """Return the legacy icon caption for this window."""
        return self._icon_text

    def setWindowIconText(self, text):
        """Set the legacy icon caption and signal a change."""
        text = str(text)
        if text != self._icon_text:
            self._icon_text = text
            _signal(self, "windowIconTextChanged").emit(text)

    def windowRole(self):
        """Return the role string stored on this window."""
        return self._window_role

    def setWindowRole(self, role):
        """Store a grouping role for this window."""
        self._window_role = str(role)

    def isWindowModified(self):
        """Return whether the window has been marked as modified."""
        return Qt.WA_WindowModified in self._attrs

    def setWindowModified(self, modified):
        """Set the modified flag and update the native title marker."""
        if bool(modified) != QWidget.isWindowModified(self):
            QWidget.setAttribute(self, Qt.WA_WindowModified, bool(modified))
            if self._platform_window is not None:
                self._platform_window.setTitle(self._native_title())
            self._send(QEvent.ModifiedChange)

    def setWindowIcon(self, icon):
        """Set the icon stored for this window."""
        self._window_icon = QIcon(icon)
        _set_native_icon(self._platform_window, QWidget.windowIcon(self))
        self._send(QEvent.WindowIconChange)
        _signal(self, "windowIconChanged").emit(QIcon(icon))

    def windowIcon(self):
        """Return the window icon."""
        return type(self._kestrel_app).windowIcon() if self._window_icon.isNull() else QIcon(self._window_icon)

    def setWindowModality(self, modality):
        """Set how the window blocks input to other windows."""
        old = self._modality
        self._modality = Qt.WindowModality(modality)
        self._sync_native_modality()
        if old != self._modality and self._window_handle is not None:
            _signal(self._window_handle, "modalityChanged").emit(self._modality)
        self._kestrel_app._modality_changed(self)

    def _sync_native_modality(self):
        parent = type(self).parentWidget(self)
        if self._platform_window is not None and type(self).windowType(self) != Qt.Popup:
            owner = parent.window()._platform_window if parent and type(self).isModal(self) else None
            self._platform_window.setModalFor(owner)

    def windowModality(self):
        """Return the window's modality setting."""
        return self._modality

    def isModal(self):
        """Return whether the window has a modal setting."""
        return self._modality != Qt.NonModal

    def setWindowOpacity(self, opacity):
        """Set window opacity, clamped between zero and one."""
        old = self._opacity
        self._opacity = max(0.0, min(1.0, float(opacity)))
        if self._platform_window is not None:
            self._platform_window.setOpacity(self._opacity)
        if old != self._opacity and self._window_handle is not None:
            _signal(self._window_handle, "opacityChanged").emit(self._opacity)

    def windowOpacity(self):
        """Return the requested window opacity."""
        return self._opacity

    def setWindowState(self, state):
        """Request a top-level window state."""
        type(self).window(self)._apply_window_state(Qt.WindowState(state))

    def _apply_window_state(self, state, *, native=False):
        if native and self._window_state & Qt.WindowFullScreen:
            state |= Qt.WindowFullScreen
        if state != self._window_state:
            old = self._window_state
            self._window_state = state
            if self._platform_window is not None and not native:
                self._platform_window.setWindowState(state)
            self._send(QWindowStateChangeEvent(old))

    def windowState(self):
        """Return the containing window's state flags."""
        return type(self).window(self)._window_state

    def isMaximized(self):
        """Return whether the containing window is maximized."""
        return bool(type(self).windowState(self) & Qt.WindowMaximized)

    def isMinimized(self):
        """Return whether the containing window is minimized."""
        return bool(type(self).windowState(self) & Qt.WindowMinimized)

    def isFullScreen(self):
        """Return whether the containing window is full-screen."""
        return bool(type(self).windowState(self) & Qt.WindowFullScreen)

    def showMaximized(self):
        """Show the window in maximized state."""
        type(self).setWindowState(self, Qt.WindowMaximized)
        type(self).show(self)

    def showMinimized(self):
        """Show the window in minimized state."""
        type(self).setWindowState(self, Qt.WindowMinimized)
        type(self).show(self)

    def showFullScreen(self):
        """Show the window full-screen."""
        type(self).setWindowState(self, Qt.WindowFullScreen)
        type(self).show(self)

    def showNormal(self):
        """Show the window with its normal state."""
        type(self).setWindowState(self, Qt.WindowNoState)
        type(self).show(self)

    def activateWindow(self):
        """Request native activation of the containing window."""
        native = type(self).window(self)._platform_window
        if native is not None:
            native.activate()

    def isActiveWindow(self):
        """Return whether the containing window is active."""
        return type(self).window(self) is type(self._kestrel_app).activeWindow()

    def _is_primary(self):
        return type(self).isWindow(self) and type(self).windowType(self) not in (Qt.Popup, Qt.ToolTip, Qt.Tool) and type(self).testAttribute(self, Qt.WA_QuitOnClose)

    def close(self):
        """Deliver a close request and hide the widget if accepted."""
        self._check_alive()
        if self._closing:
            return True
        self._closing = True
        try:
            was_visible = type(self).isVisible(self)
            event = QCloseEvent()
            self._send(event)
            if not event.isAccepted():
                return False
            if not self._deleted:
                type(self).hide(self)
                if type(self).testAttribute(self, Qt.WA_DeleteOnClose):
                    type(self).deleteLater(self)
            if was_visible and not self._deleted:
                self._kestrel_app._closed_window(self)
            return True
        finally:
            self._closing = False

    def mapToParent(self, point):
        """Translate a point to parent coordinates."""
        return type(point)(point.x() + type(self).x(self), point.y() + type(self).y(self))

    def mapFromParent(self, point):
        """Translate a point from parent coordinates."""
        return type(point)(point.x() - type(self).x(self), point.y() - type(self).y(self))

    def mapToGlobal(self, point):
        """Translate a local point to global desktop coordinates."""
        widget = self
        while True:
            point = type(widget).mapToParent(widget, point)
            if type(widget).isWindow(widget):
                return point
            widget = type(widget).parentWidget(widget)

    def mapFromGlobal(self, point):
        """Translate a global desktop point to widget coordinates."""
        origin = type(self).mapToGlobal(self, QPoint())
        return type(point)(point.x() - origin.x(), point.y() - origin.y())

    def mapTo(self, parent, point):
        """Translate a local point into another widget's coordinates."""
        point = type(self).mapToGlobal(self, point)
        return type(parent).mapFromGlobal(parent, point) if parent is not None else point

    def mapFrom(self, parent, point):
        """Translate another widget's point into local coordinates."""
        return type(self).mapFromGlobal(self, parent.mapToGlobal(point) if parent is not None else point)

    def childAt(self, *args):
        """Find the topmost visible mouse-sensitive child at a local point."""
        point = args[0] if len(args) == 1 else QPoint(*args)
        x, y = point.x(), point.y()
        if 0 <= x < type(self).width(self) and 0 <= y < type(self).height(self):
            return self._child_at(x, y)
        return None

    def _child_at(self, x, y):
        window_bit = int(Qt.Window)
        transparent = Qt.WA_TransparentForMouseEvents
        for child in reversed(self._children):
            if not isinstance(child, QWidget):
                continue
            left, top, width, height = child._geometry._values
            if (left <= x < left + width and top <= y < top + height and child._visible
                    and not int(child._flags) & window_bit and transparent not in child._attrs):
                return child._child_at(x - left, y - top) or child
        return None

    def underMouse(self):
        """Return whether the pointer is over this widget or a child."""
        return type(self).testAttribute(self, Qt.WA_UnderMouse)

    def _restack(self, index):
        siblings = self._kestrel_app._shown_windows if type(self).isWindow(self) else type(self).parentWidget(self)._children
        if isinstance(siblings, dict):
            if self in siblings:
                siblings.pop(self)
                order = list(siblings)
                order.insert(index, self)
                siblings.clear()
                siblings.update(dict.fromkeys(order))
        else:
            siblings.remove(self)
            siblings.insert(index, self)
        self._send(QEvent.ZOrderChange)
        self._request_update()

    def raise_(self):
        """Place the widget above its siblings."""
        self._restack(2**31)
        if self._platform_window is not None:
            self._platform_window.raise_()

    def lower(self):
        """Place the widget below its siblings."""
        self._restack(0)

    def stackUnder(self, widget):
        """Place this widget just below the given sibling."""
        if widget is not self and widget.parentWidget() is type(self).parentWidget(self) and widget.isWindow() == type(self).isWindow(self):
            siblings = list(self._kestrel_app._shown_windows) if type(self).isWindow(self) else type(self).parentWidget(self)._children
            if self in siblings and widget in siblings:
                self._restack(siblings.index(widget) - int(siblings.index(self) < siblings.index(widget)))

    def setEnabled(self, enabled):
        """Set whether the widget and its descendants may receive input."""
        before = [(widget, type(widget).isEnabled(widget)) for widget in self._subtree()]
        self._set_attr(Qt.WA_Disabled, not enabled)
        for widget, old in before:
            if not widget._deleted and old != type(widget).isEnabled(widget):
                widget._send(QEvent.EnabledChange)
                widget._request_update()
                if not type(widget).isEnabled(widget):
                    widget._visibility_lost()

    def setDisabled(self, disabled):
        """Disable or enable the widget."""
        type(self).setEnabled(self, not disabled)

    def isEnabled(self):
        """Return whether the widget and all relevant ancestors are enabled."""
        return type(self).isEnabledTo(self, None)

    def isEnabledTo(self, ancestor):
        """Return whether the path up to the ancestor is enabled."""
        for widget in self._ancestors():
            if widget is ancestor:
                break
            if Qt.WA_Disabled in widget._attrs:
                return False
            if type(widget).isWindow(widget):
                break
        return True

    def _appearance_event(self, kind):
        self._send(QEvent.FontChange if kind == "font" else QEvent.PaletteChange)
        if kind == "font":
            type(self).updateGeometry(self)
        self._request_update()

    def _set_appearance(self, kind, value, attr):
        resolve = getattr(QWidget, kind)
        widgets = [(widget, resolve(widget)) for widget in self._subtree()]
        setattr(self, f"_{kind}_value", value)
        self._set_attr(attr, bool(value.resolve()))
        for widget, old in widgets:
            if not widget._deleted and resolve(widget) != old:
                widget._appearance_event(kind)

    def locale(self):
        """Return a copy of the inherited or explicitly assigned locale."""
        from kestrelui.core import QLocale

        widget = self
        while widget is not None:
            if widget._locale_value is not None:
                return QLocale(widget._locale_value)
            if type(widget).isWindow(widget):
                break
            widget = type(widget).parentWidget(widget)
        return QLocale()

    def setLocale(self, locale):
        """Assign a locale and notify descendants that inherit it."""
        from kestrelui.core import QLocale

        old = self._locale_snapshot()
        self._locale_value = QLocale(locale)
        self._notify_locale_changes(old)

    def unsetLocale(self):
        """Restore inheritance of the parent or application default locale."""
        old = self._locale_snapshot()
        self._locale_value = None
        self._notify_locale_changes(old)

    def _locale_snapshot(self):
        snapshots = []
        for widget in self._subtree():
            if type(widget).locale is QWidget.locale and "kestrelui.core.locale" not in _sys.modules:
                # Until QLocale loads, every standard widget uses the system default.
                snapshots.append((widget, _system_locale_name(), True))
            else:
                snapshots.append((widget, type(widget).locale(widget), False))
        return snapshots

    @staticmethod
    def _notify_locale_changes(previous):
        for widget, locale, deferred in previous:
            if widget._deleted:
                continue
            if deferred:
                if "kestrelui.core.locale" not in _sys.modules and locale == _system_locale_name():
                    continue
                from kestrelui.core import QLocale

                locale = QLocale(locale)
            if type(widget).locale(widget) != locale:
                widget._send(QEvent.LocaleChange)
                widget.updateGeometry()
                widget._request_update()

    def font(self):
        """Return this widget's font with inherited attributes resolved."""
        return self._effective_font()

    def _effective_font(self):
        font = self._resolved_appearance("font", self._kestrel_app._font)
        context = self._qss_context
        if context is not None and (rule := context.resolve(self)).font:
            font = rule.apply_font(font)
        return font

    def setFont(self, font):
        """Set the explicit font attributes for this widget."""
        self._set_appearance("font", QFont(font), Qt.WA_SetFont)

    def fontMetrics(self):
        """Return metrics for the resolved widget font."""
        return QFontMetrics(self._effective_font(), self)

    def fontInfo(self):
        """Return information about the resolved widget font."""
        return QFontInfo(self._effective_font())

    def palette(self):
        """Return this widget's palette with inherited roles resolved."""
        palette = self._qss_base_palette()
        context = self._qss_context
        if context is not None and (rule := context.resolve(self)).palette:
            palette = rule.apply_palette(palette, self._background_role)
        return palette

    def _qss_base_palette(self):
        palette = self._resolved_appearance("palette", self._kestrel_app._palette)
        palette.setCurrentColorGroup(QPalette.Active if type(self).isEnabled(self) else QPalette.Disabled)
        return palette

    def _resolved_appearance(self, kind, base):
        name = "_font_value" if kind == "font" else "_palette_value"
        widget = self
        while widget is not None:
            value = getattr(widget, name)
            parent = QObject.parent(widget)
            if value.resolve():
                inherited = parent._resolved_appearance(kind, base) if parent is not None else base
                return value.resolve(inherited)
            widget = parent
        return type(base)(base)

    def setPalette(self, palette):
        """Set the explicit palette roles for this widget."""
        self._set_appearance("palette", QPalette(palette), Qt.WA_SetPalette)

    def setForegroundRole(self, role):
        """Set the palette role for foreground content."""
        self._foreground_role = role
        self._request_update()

    def foregroundRole(self):
        """Return the widget's foreground palette role."""
        return self._foreground_role

    def setBackgroundRole(self, role):
        """Set the palette role used for background filling."""
        self._background_role = role
        self._request_update()

    def backgroundRole(self):
        """Return the widget's background palette role."""
        return self._background_role

    def setAutoFillBackground(self, enabled):
        """Control whether the palette brush fills the widget before painting."""
        self._auto_fill = bool(enabled)
        if self._qss_context is not None:
            self._qss_context.suppress_auto_fill = False
        self._request_update()

    def autoFillBackground(self):
        """Return whether the widget fills its palette background."""
        context = self._qss_context
        return self._auto_fill and (context is None or not context.suppress_auto_fill)

    def _set_attr(self, attribute, enabled):
        (self._attrs.add if enabled else self._attrs.discard)(attribute)

    def setAttribute(self, attribute, on=True):
        """Set a widget attribute."""
        self._check_alive()
        if attribute == Qt.WA_Disabled:
            type(self).setDisabled(self, on)
        else:
            self._set_attr(attribute, on)
            self._attribute_changed(attribute)

    def _attribute_changed(self, attribute):
        if attribute == Qt.WA_InputMethodEnabled and type(self).hasFocus(self):
            self._kestrel_app._sync_input_method()

    def testAttribute(self, attribute):
        """Return whether the widget attribute is set."""
        if attribute == Qt.WA_WState_Visible:
            return type(self).isVisible(self)
        if attribute == Qt.WA_WState_Hidden:
            return type(self).isHidden(self)
        return attribute in self._attrs

    def _draw_style_background(self, painter):
        from .style import QStyle, QStyleOption

        option = QStyleOption()
        option.initFrom(self)
        _virtual(type(self).style(self), "drawPrimitive")(QStyle.PE_Widget, option, painter, self)

    def style(self):
        """Return the widget's explicit style or the current application style."""
        base = self._style_override or self._kestrel_app._style
        context = self._qss_context
        return context.engine.proxy(base) if context is not None else base

    def styleSheet(self):
        """Return the stylesheet explicitly set on this widget."""
        return self._style_sheet

    def setStyleSheet(self, sheet):
        """Apply a local stylesheet to this widget and its descendants."""
        self._check_alive()
        sheet = str(sheet)
        if sheet != self._style_sheet:
            self._style_sheet = sheet
            self._kestrel_app._style_sheet_engine().set_widget_sheet(self, sheet)

    def setObjectName(self, name):
        """Change the object name and invalidate stylesheet ID selectors."""
        previous = self._object_name
        super().setObjectName(name)
        engine = self._kestrel_app._qss_engine
        if engine is not None and previous != self._object_name and not self._deleted:
            engine.subtree(self)

    def property(self, name):
        """Read a declared widget or dynamic QObject property."""
        if name in ("accessibleName", b"accessibleName"):
            return type(self).accessibleName(self)
        if name in ("accessibleDescription", b"accessibleDescription"):
            return type(self).accessibleDescription(self)
        return super().property(name)

    def setProperty(self, name, value):
        """Set a property and refresh any stylesheet selectors that use it."""
        if name in ("accessibleName", b"accessibleName"):
            type(self).setAccessibleName(self, value)
            return True
        if name in ("accessibleDescription", b"accessibleDescription"):
            type(self).setAccessibleDescription(self, value)
            return True
        engine = self._kestrel_app._qss_engine
        if engine is None or name in ("objectName", b"objectName"):
            return super().setProperty(name, value)
        name = name.decode() if isinstance(name, bytes) else name
        watched = engine.uses_property(name)
        before = self._properties.get(name) if watched else None
        result = super().setProperty(name, value)
        if watched and not self._deleted and (result or before is not self._properties.get(name)):
            engine.subtree(self)
        return result

    def _qss_state_changed(self):
        context = self._qss_context
        engine = self._kestrel_app._qss_engine
        if context is not None and context.plan.states:
            engine.refresh(self, force=False)
        if engine.ancestor_states:
            engine.state_subtree(self)
        parent = type(self).parentWidget(self)
        if parent is not None and parent._qss_context is not None and (
                "handle" in parent._qss_context.plan.groups or "separator" in parent._qss_context.plan.groups):
            self._request_update()

    def _qss_rule(self, part="", states=None):
        from ._qss.computed import EMPTY

        context = self._qss_context
        return context.resolve(self, part, states) if context is not None else EMPTY

    def _qss_size(self, size, *, add=False):
        context = self._qss_context
        if context is not None and (rule := context.resolve(self)).geometry:
            return rule.metrics(self).size(size, add=add and rule.box)
        return size

    def _qss_layout_spacing(self, default):
        context = self._qss_context
        if context is not None and (rule := context.resolve(self)).get("spacing") is not None:
            return rule.metrics(self).length("spacing")
        return default

    def setStyle(self, style):
        """Set a style for this widget, or use the application style."""
        old = type(self).style(self)
        if self._polished and old is not None:
            old.unpolish(self)
        self._style_override = style
        if self._polished and type(self).style(self) is not None:
            type(self).style(self).polish(self)
        self._send(QEvent.StyleChange)
        type(self).updateGeometry(self)
        self._request_update()

    def layoutDirection(self):
        """Return the resolved direction for laying out content."""
        widget = self
        while widget is not None:
            if widget._direction != Qt.LayoutDirectionAuto:
                return widget._direction
            widget = QObject.parent(widget)
        return QApplication.layoutDirection()

    def setLayoutDirection(self, direction):
        """Set the direction used to lay out content."""
        previous = self._direction_snapshot()
        self._direction = Qt.LayoutDirection(direction)
        self._notify_direction_changes(previous)

    def _direction_snapshot(self):
        return [(widget, type(widget).layoutDirection(widget)) for widget in self._subtree()]

    @staticmethod
    def _notify_direction_changes(previous):
        for widget, direction in previous:
            if not widget._deleted and type(widget).layoutDirection(widget) != direction:
                widget._send(QEvent.LayoutDirectionChange)
                widget.updateGeometry()
                widget._request_update()

    def unsetLayoutDirection(self):
        """Inherit the layout direction from the parent."""
        type(self).setLayoutDirection(self, Qt.LayoutDirectionAuto)

    def isLeftToRight(self):
        """Return whether this widget lays out content left to right."""
        return type(self).layoutDirection(self) == Qt.LeftToRight

    def isRightToLeft(self):
        """Return whether this widget lays out content right to left."""
        return type(self).layoutDirection(self) == Qt.RightToLeft

    def hasTabletTracking(self):
        """Return whether the widget requests passive tablet motion events."""
        return Qt.WA_TabletTracking in self._attrs

    def setTabletTracking(self, enabled):
        """Set passive tablet tracking and deliver a change event."""
        if bool(enabled) != QWidget.hasTabletTracking(self):
            QWidget.setAttribute(self, Qt.WA_TabletTracking, bool(enabled))
            self._send(QEvent.TabletTrackingChange)

    def tabletEvent(self, event):
        """Decline tablet input unless a subclass handles it."""
        event.ignore()

    def updateMicroFocus(self):
        """Refresh the input method's focused caret rectangle."""
        if self._kestrel_app._focus is self:
            self._kestrel_app.inputMethod().update(Qt.ImCursorRectangle)

    def accessibleName(self):
        """Return the application-supplied accessible name."""
        return getattr(self, "_accessible_name", "")

    def setAccessibleName(self, name):
        """Set the explicit accessible name for assistive technology."""
        name = str(name)
        if name != type(self).accessibleName(self):
            self._accessible_name = name
            if _Accessible._active:
                _a11y.event(self, _Accessible.NameChanged)

    def accessibleDescription(self):
        """Return the application-supplied accessible description."""
        return getattr(self, "_accessible_description", "")

    def setAccessibleDescription(self, description):
        """Set supplemental text for assistive technology."""
        description = str(description)
        if description != type(self).accessibleDescription(self):
            self._accessible_description = description
            if _Accessible._active:
                _a11y.event(self, _Accessible.DescriptionChanged)

    def setToolTip(self, text):
        """Store the widget's tooltip text."""
        self._tooltip = str(text)
        if self._tooltip:
            from .tooltip import _controller

            _controller()
        self._send(QEvent.ToolTipChange)

    def toolTip(self):
        """Return the widget's tooltip text."""
        return self._tooltip

    def setToolTipDuration(self, duration):
        """Set the tooltip duration in milliseconds."""
        self._tooltip_duration = int(duration)

    def toolTipDuration(self):
        """Return the requested tooltip duration."""
        return self._tooltip_duration

    def setStatusTip(self, text):
        """Store a short description for the status area."""
        self._status_tip = str(text)

    def statusTip(self):
        """Return the status area description."""
        return self._status_tip

    def setWhatsThis(self, text):
        """Store contextual help text."""
        self._whats_this = str(text)

    def whatsThis(self):
        """Return the contextual help text."""
        return self._whats_this

    def addAction(self, action):
        """Associate an action with the widget."""
        type(self).insertAction(self, None, action)

    def addActions(self, actions):
        """Associate several actions with the widget."""
        type(self).insertActions(self, None, actions)

    def insertActions(self, before, actions):
        """Associate several actions before the supplied action."""
        for action in actions:
            type(self).insertAction(self, before, action)

    def insertAction(self, before, action):
        """Associate an action before an existing one, or append it."""
        from kestrelui.gui.events import QActionEvent

        if before is action:
            return
        if action in self._widget_actions:
            type(self).removeAction(self, action)
        self._widget_actions.insert(self._widget_actions.index(before) if before in self._widget_actions else len(self._widget_actions), action)
        if hasattr(action, "_associate"):
            action._associate(self)
        self._send(QActionEvent(QEvent.ActionAdded, action, before))

    def removeAction(self, action):
        """Remove the widget's association with an action."""
        from kestrelui.gui.events import QActionEvent

        if action in self._widget_actions:
            self._widget_actions.remove(action)
            if hasattr(action, "_dissociate"):
                action._dissociate(self)
            self._send(QActionEvent(QEvent.ActionRemoved, action))

    def actions(self):
        """Return the actions in insertion order."""
        return self._widget_actions.copy()

    def setContextMenuPolicy(self, policy):
        """Set how the widget handles context-menu requests."""
        self._context_policy = Qt.ContextMenuPolicy(policy)

    def contextMenuPolicy(self):
        """Return the widget's context-menu policy."""
        return self._context_policy

    def acceptDrops(self):
        """Return whether this widget is a drop target."""
        return type(self).testAttribute(self, Qt.WA_AcceptDrops)

    def setAcceptDrops(self, enabled):
        """Enable or disable drag and drop delivery to this widget."""
        type(self).setAttribute(self, Qt.WA_AcceptDrops, bool(enabled))

    def dragEnterEvent(self, event):
        """Ignore a new drag unless a subclass accepts it."""
        event.ignore()

    def dragMoveEvent(self, event):
        """Keep the drag's proposed action unless overridden."""
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Handle a drag leaving or being canceled."""

    def dropEvent(self, event):
        """Ignore dropped data unless a subclass consumes it."""
        event.ignore()

    def event(self, event):
        """Dispatch generic widget events to their virtual handlers."""
        kind = event.type()
        if kind == QEvent.UpdateRequest:
            self._paint_posted = False
            self._deliver_paint()
            return True
        if kind == QEvent.LayoutRequest:
            self._layout_posted = False
            self._activate_layout()
            layout = self._layout
            if layout is not None:
                handler = _virtual(layout, "widgetEvent")
                if getattr(handler, "__func__", None) is not QLayout.widgetEvent:
                    handler(event)
            return True
        if kind == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            if not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
                forward = event.key() == Qt.Key_Tab and not event.modifiers() & Qt.ShiftModifier
                if _virtual(self, "focusNextPrevChild")(forward):
                    event.accept()
                    return True
        if kind == QEvent.ToolTip and type(self).toolTip(self) and isinstance(event, QHelpEvent):
            from .tooltip import QToolTip

            QToolTip.showText(event.globalPos(), type(self).toolTip(self), self,
                              msecShowTime=type(self).toolTipDuration(self))
            event.accept()
            return True
        if kind == QEvent.WhatsThis and type(self).whatsThis(self) and isinstance(event, QHelpEvent):
            from .whatsthis import QWhatsThis

            QWhatsThis.showText(event.globalPos(), type(self).whatsThis(self), self)
            event.accept()
            return True
        if kind == QEvent.InputMethodQuery:
            for query in Qt.InputMethodQuery:
                if event.queries() & query:
                    event.setValue(query, _virtual(self, "inputMethodQuery")(query))
            return True
        if kind in (QEvent.ActionAdded, QEvent.ActionRemoved, QEvent.ActionChanged):
            _virtual(self, "actionEvent")(event)
            return True
        handler = _WIDGET_EVENTS.get(kind)
        if handler is not None:
            _virtual(self, handler)(event)
            return True
        return super().event(event)

    def grabGesture(self, type, flags=Qt.GestureFlags(0)):
        """Subscribe to a built-in or registered gesture type."""
        self._gesture_grabs[Qt.GestureType(type)] = Qt.GestureFlags(flags)

    def ungrabGesture(self, type):
        """Remove a gesture subscription."""
        self._gesture_grabs.pop(type, None)

    def touchEvent(self, event):
        """Handle a touch sequence delivered to this widget."""
        event.ignore()

    def actionEvent(self, event):
        """Handle changes to the widget's associated actions."""

    def _action_shortcut_hosts(self):
        yield self

    def moveEvent(self, event):
        """Handle a change in widget position."""

    def resizeEvent(self, event):
        """Handle a change in widget size."""

    def showEvent(self, event):
        """Handle the widget becoming visible."""

    def hideEvent(self, event):
        """Handle the widget becoming invisible."""

    def closeEvent(self, event):
        """Accept a close request by default."""
        event.accept()

    def changeEvent(self, event):
        """Handle a change in widget state or settings."""

    def childEvent(self, event):
        """Discard a layout or layout item when its owner detaches it."""
        if event.removed():
            child = event.child()
            if child is self._layout:
                self._layout = None
                if not self._destroying:
                    self._size_bounds_changed()
            elif not self._destroying and isinstance(child, QWidget) and self._layout is not None:
                self._layout._remove_widget(child)
        super().childEvent(event)

    def _destroy(self):
        if not self._deleted and not self._destroying:
            if self._visible:
                self._set_visible(False, explicit=False)
            style = type(self).style(self)
            if self._polished and style is not None and not style._deleted:
                _virtual(style, "unpolish")(self)
            for action in type(self).actions(self):
                type(self).removeAction(self, action)
            self._remove_focus_members()
            self._destroy_native()
            if self._effect is not None:
                self._effect._destroy()
            if self._graphics_proxy is not None:
                self._graphics_proxy.setWidget(None)
            if _Accessible._active:
                _a11y.event(self, _Accessible.ObjectDestroyed)
            self._kestrel_app._widgets.pop(self, None)
            super()._destroy()


_QSS_STATE_EVENTS = frozenset((QEvent.Enter, QEvent.Leave, QEvent.FocusIn, QEvent.FocusOut,
                               QEvent.EnabledChange, QEvent.WindowActivate, QEvent.WindowDeactivate,
                               QEvent.WindowStateChange, QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                               QEvent.KeyPress, QEvent.KeyRelease, QEvent.Show, QEvent.Hide))

_WIDGET_EVENTS = {
    QEvent.DragEnter: "dragEnterEvent", QEvent.DragMove: "dragMoveEvent",
    QEvent.DragLeave: "dragLeaveEvent", QEvent.Drop: "dropEvent",
    QEvent.MouseButtonPress: "mousePressEvent", QEvent.MouseButtonRelease: "mouseReleaseEvent",
    QEvent.MouseButtonDblClick: "mouseDoubleClickEvent", QEvent.MouseMove: "mouseMoveEvent",
    QEvent.Wheel: "wheelEvent", QEvent.Enter: "enterEvent", QEvent.Leave: "leaveEvent",
    **dict.fromkeys((QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease), "tabletEvent"),
    QEvent.ContextMenu: "contextMenuEvent", QEvent.KeyPress: "keyPressEvent",
    QEvent.KeyRelease: "keyReleaseEvent", QEvent.FocusIn: "focusInEvent",
    QEvent.FocusOut: "focusOutEvent", QEvent.InputMethod: "inputMethodEvent",
    **dict.fromkeys((QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel), "touchEvent"),
    QEvent.Paint: "paintEvent", QEvent.Move: "moveEvent", QEvent.Resize: "resizeEvent", QEvent.Show: "showEvent",
    QEvent.Hide: "hideEvent", QEvent.Close: "closeEvent",
    **dict.fromkeys((QEvent.EnabledChange, QEvent.FontChange, QEvent.PaletteChange,
                    QEvent.ActivationChange, QEvent.StyleChange, QEvent.WindowStateChange,
                    QEvent.LayoutDirectionChange, QEvent.LanguageChange,
                    QEvent.LocaleChange, QEvent.ModifiedChange, QEvent.TabletTrackingChange), "changeEvent"),
}

def _layout_contains(layout, widget):
    if layout.indexOf(widget) >= 0:
        return True
    for index in range(layout.count()):
        nested = layout.itemAt(index).layout()
        if nested is not None and _layout_contains(nested, widget):
            return True
    return False
