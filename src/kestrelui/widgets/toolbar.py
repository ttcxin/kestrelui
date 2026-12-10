"""Rows or columns of shared command presentations."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QPoint, QRect, QSize, Qt, Signal
from kestrelui.gui import QPainter

from ._app_chrome import ChromeButton
from ._app_support import action_args, oriented, view_action
from .action import QAction
from .menu import QMenu
from .style import QStyle, QStyleOption
from .toolbutton import QToolButton
from .widget import QWidget
from .widgetaction import QWidgetAction


class QToolBar(QWidget):
    """Present actions and custom widgets with overflow on short edges."""

    _qss_background_mode = "auto"

    actionTriggered = Signal(QAction)
    allowedAreasChanged = Signal(Qt.ToolBarArea)
    iconSizeChanged = Signal(QSize)
    movableChanged = Signal(bool)
    orientationChanged = Signal(Qt.Orientation)
    toolButtonStyleChanged = Signal(Qt.ToolButtonStyle)
    visibilityChanged = Signal(bool)
    topLevelChanged = Signal(bool)

    def __init__(self, title="", parent=None):
        if isinstance(title, QWidget) or title is None:
            title, parent = "", title
        super().__init__(parent)
        self._orientation = Qt.Horizontal
        self._icon_size = QSize(20, 20)
        self._button_style = Qt.ToolButtonIconOnly
        self._explicit_icon = self._explicit_style = False
        self._allowed_areas = Qt.AllToolBarAreas
        self._movable = self._floatable = True
        self._presentations = {}
        self._sizes = {}
        self._links = {}
        self._geometries = {}
        self._separators = []
        self._overflowed = []
        self._overflow = QMenu(self)
        self._borrowed = {}
        _signal(self._overflow, "aboutToHide").connect(self._restore_embeds)
        self._extension = ChromeButton("more", self)
        type(self._extension).setFocusPolicy(self._extension, Qt.NoFocus)
        type(self._extension).setObjectName(self._extension, "qt_toolbar_ext_button")
        type(self._extension).setToolTip(self._extension, "More")
        _signal(self._extension, "clicked").connect(self._show_overflow)
        type(self._extension).hide(self._extension)
        type(self).setWindowTitle(self, title)
        self._toggle = view_action(self, title)
        _signal(self, "windowTitleChanged").connect(_class_method(self._toggle, "setText"))

    def addAction(self, *args):
        """Append an existing action or create one with optional icon and receiver."""
        action = action_args(self, args)
        type(self).insertAction(self, None, action)
        return action

    def addWidget(self, widget):
        """Append a widget and return the action that owns it."""
        return type(self).insertWidget(self, None, widget)

    def insertWidget(self, before, widget):
        """Insert a custom widget before the given action."""
        action = QWidgetAction(self)
        action.setDefaultWidget(widget)
        type(self).insertAction(self, before, action)
        return action

    def addSeparator(self):
        """Append a separator and return its action."""
        return type(self).insertSeparator(self, None)

    def insertSeparator(self, before):
        """Insert a separator before the given action."""
        action = QAction(self)
        action.setSeparator(True)
        type(self).insertAction(self, before, action)
        return action

    def clear(self):
        """Remove all toolbar actions."""
        for action in type(self).actions(self):
            type(self).removeAction(self, action)
            if action.parent() is self and not action.associatedWidgets():
                action.deleteLater()

    def orientation(self):
        """Return the direction of the action strip."""
        return self._orientation

    def setOrientation(self, orientation):
        """Choose a horizontal or vertical strip."""
        orientation = Qt.Orientation(orientation)
        if orientation != self._orientation:
            self._orientation = orientation
            self._refresh()
            _signal(self, "orientationChanged").emit(orientation)

    def iconSize(self):
        """Return the preferred action icon dimensions."""
        return QSize(self._icon_size)

    def setIconSize(self, size):
        """Set the action icon size or reset to the default size."""
        self._explicit_icon = size.isValid()
        self._set_icon_size(size if self._explicit_icon else QSize(20, 20))

    def _set_icon_size(self, size):
        if size != self._icon_size:
            self._icon_size = QSize(size)
            for widget in self._presentations.values():
                if isinstance(widget, QToolButton):
                    widget.setIconSize(size)
            self._refresh()
            _signal(self, "iconSizeChanged").emit(type(self).iconSize(self))

    def toolButtonStyle(self):
        """Return the toolbar's icon and text arrangement."""
        return self._button_style

    def setToolButtonStyle(self, style):
        """Set the icon and text arrangement for action buttons."""
        self._explicit_style = True
        self._set_button_style(style)

    def _set_button_style(self, style):
        style = Qt.ToolButtonStyle(style)
        if style != self._button_style:
            self._button_style = style
            for widget in self._presentations.values():
                if isinstance(widget, QToolButton):
                    widget.setToolButtonStyle(style)
            self._refresh()
            _signal(self, "toolButtonStyleChanged").emit(style)

    def isMovable(self):
        """Return whether movement has been enabled."""
        return self._movable

    def setMovable(self, movable):
        """Store the preference for user-driven movement."""
        if bool(movable) != self._movable:
            self._movable = bool(movable)
            _signal(self, "movableChanged").emit(self._movable)

    def isFloatable(self):
        """Return the stored floating preference."""
        return self._floatable

    def setFloatable(self, floatable):
        """Store whether user-driven floating would be allowed."""
        self._floatable = bool(floatable)

    def isFloating(self):
        """Return whether the toolbar is floating."""
        return False

    def allowedAreas(self):
        """Return the allowed toolbar-area flags."""
        return self._allowed_areas

    def setAllowedAreas(self, areas):
        """Store the allowed toolbar-area flags."""
        areas = Qt.ToolBarArea(areas)
        if areas != self._allowed_areas:
            self._allowed_areas = areas
            _signal(self, "allowedAreasChanged").emit(areas)

    def isAreaAllowed(self, area):
        """Return whether the requested area is allowed."""
        return bool(self._allowed_areas & area)

    def toggleViewAction(self):
        """Return the action controlling toolbar visibility."""
        return self._toggle

    def widgetForAction(self, action):
        """Return the widget presenting an action, if any."""
        return self._presentations.get(action)

    def actionGeometry(self, action):
        """Return the local rectangle of a visible action presentation."""
        return QRect(self._geometries.get(action, QRect()))

    def actionAt(self, *args):
        """Return the action at the given point or x and y coordinates."""
        from kestrelui.core import QPoint
        point = QPoint(*args)
        return next((action for action, rect in self._geometries.items() if rect.contains(point)), None)

    def actionEvent(self, event):
        """Keep action presentations and forwarding connections synchronized."""
        action = event.action()
        kind = event.type()
        if kind == QEvent.ActionAdded:
            def trigger(checked=False):
                _signal(self, "actionTriggered").emit(action)

            action.triggered.connect(trigger)
            self._links[action] = trigger
        elif kind == QEvent.ActionRemoved:
            action.triggered.disconnect(self._links.pop(action))
            self._overflow.removeAction(action)
        widget = self._presentations.get(action)
        if kind == QEvent.ActionRemoved or action.isSeparator():
            if widget is not None:
                self._presentations.pop(action)
                if isinstance(action, QWidgetAction):
                    action.releaseWidget(widget)
                else:
                    widget.setDefaultAction(None)
                    widget.hide()
                    widget.deleteLater()
        elif widget is None:
            if isinstance(action, QWidgetAction):
                widget = action.requestWidget(self)
            else:
                widget = QToolButton(self)
                widget.setFocusPolicy(Qt.NoFocus)
                widget._toolbar_managed = True
                widget.setAutoRaise(True)
                widget.setDefaultAction(action)
                widget.setToolButtonStyle(self._button_style)
                widget.setIconSize(self._icon_size)
            if widget is not None:
                self._presentations[action] = widget
        elif not isinstance(action, QWidgetAction):
            widget._sync_action()
        self._sizes.pop(action, None)
        self._refresh()

    def _refresh(self):
        if type(self._overflow).isVisible(self._overflow):
            self._overflow.hide()
        type(self).updateGeometry(self)
        self._layout_strip()
        self._request_update()
        owner = type(self).parentWidget(self)
        if owner is not None and hasattr(owner, "_toolbar_contents_changed"):
            owner._toolbar_contents_changed(self)

    def _entries(self):
        for action in self._widget_actions:
            if not action.isVisible():
                continue
            widget = self._presentations.get(action)
            if action.isSeparator() or widget is None:
                if action.isSeparator() and self._qss_context is not None:
                    from .style.kestrel._qss_parts import dimensions

                    horizontal = self._orientation == Qt.Horizontal
                    size = dimensions(self, self._qss_rule("separator"),
                                      QSize(9, 20) if horizontal else QSize(20, 9))
                    yield action, widget, *oriented(self._orientation, size.width(), size.height())
                else:
                    yield action, widget, 9 if action.isSeparator() else 0, 0
                continue
            size = self._sizes.get(action)
            if size is None:
                size = widget.sizeHint().expandedTo(widget.minimumSize())
                self._sizes[action] = size
            length, breadth = oriented(self._orientation, size.width(), size.height())
            yield action, widget, max(24, length), max(24, breadth)

    def sizeHint(self):
        """Return the preferred strip size including all action presentations."""
        entries = list(self._entries())
        length = 8 + self._handle_extent() + sum(entry[2] + 4 for entry in entries)
        breadth = max(40, 8 + max((entry[3] for entry in entries), default=0))
        return QSize(*oriented(self._orientation, length, breadth))

    def minimumSizeHint(self):
        """Return a strip large enough for the extension control."""
        return QSize(*oriented(self._orientation, 40, 40))

    def _handle_extent(self):
        if self._qss_context is None:
            return 0
        from .style.kestrel._qss_chrome import toolbar_handle

        option = QStyleOption()
        option.initFrom(self)
        rect = toolbar_handle(option, self)
        return rect.width() if self._orientation == Qt.Horizontal else rect.height()

    def _layout_strip(self):
        length, breadth = oriented(self._orientation, type(self).width(self), type(self).height(self))
        entries = list(self._entries())
        handle = self._handle_extent()
        total = 8 + handle + sum(extent + 4 for _, _, extent, _ in entries)
        overflow = total > length + 4
        limit = length - (40 if overflow else 4)
        x = 4 + handle
        self._geometries = {}
        self._separators = []
        self._overflowed = []
        overflowing = False
        for action, widget, extent, cross in entries:
            fits = not overflowing and x + extent <= limit and extent > 0
            overflowing = overflowing or (extent > 0 and not fits)
            if fits:
                cross = min(breadth, cross) if cross else min(breadth, 32)
                rect = self._strip_rect(x, (breadth - cross) // 2, extent, cross)
                self._geometries[action] = rect
                if widget is not None and widget.geometry() != rect:
                    widget.setGeometry(rect)
                if action.isSeparator():
                    self._separators.append(rect)
                x += extent + 4
            elif overflowing:
                self._overflowed.append(action)
            if widget is not None:
                if isinstance(action, QWidgetAction):
                    widget.setEnabled(action.isEnabled())
                if widget.isHidden() == fits:
                    widget.setVisible(fits)
        show_extension = any(not action.isSeparator() for action in self._overflowed)
        if show_extension:
            rect = self._strip_rect(max(0, length - 36), max(0, (breadth - 32) // 2), 32, 32)
            if self._extension.geometry() != rect:
                self._extension.setGeometry(rect)
        if type(self._extension).isHidden(self._extension) == show_extension:
            self._extension.setVisible(show_extension)

    def _strip_rect(self, length, breadth, extent, cross):
        x, y = oriented(self._orientation, length, breadth)
        w, h = oriented(self._orientation, extent, cross)
        rect = QRect(x, y, w, h)
        if self._orientation == Qt.Horizontal:
            return QStyle.visualRect(type(self).layoutDirection(self), type(self).rect(self), rect)
        return rect

    def _show_overflow(self):
        self._overflow.clear()
        for action in self._overflowed:
            if isinstance(action, QWidgetAction) and action in self._presentations:
                widget = self._presentations[action]
                if widget is action.defaultWidget():
                    action.releaseWidget(widget)
                    self._borrowed[action] = widget
            self._overflow.addAction(action)
        rect = self._extension.geometry()
        rect.moveTopLeft(type(self).mapToGlobal(self, rect.topLeft()))
        self._overflow._popup_at(rect.bottomLeft() + QPoint(0, 1), anchor=rect)

    def _restore_embeds(self):
        if not self._borrowed:
            return
        borrowed, self._borrowed = self._borrowed, {}
        for action, widget in borrowed.items():
            self._overflow.removeAction(action)
            if action in self._widget_actions and not action._deleted:
                replacement = action.requestWidget(self)
                if replacement is not None:
                    self._presentations[action] = replacement
            elif self._presentations.get(action) is widget:
                self._presentations.pop(action)
        self._layout_strip()

    def showEvent(self, event):
        """Update the action controlling visibility."""
        type(self._toggle).setChecked(self._toggle, True)
        _signal(self, "visibilityChanged").emit(True)

    def hideEvent(self, event):
        """Dismiss the extension popup and update visibility state."""
        type(self._overflow).hide(self._overflow)
        type(self._toggle).setChecked(self._toggle, False)
        _signal(self, "visibilityChanged").emit(False)

    def changeEvent(self, event):
        """Remeasure the toolbar after presentation settings change."""
        if event.type() in (QEvent.FontChange, QEvent.StyleChange, QEvent.LayoutDirectionChange):
            self._sizes.clear()
            self._refresh()

    def resizeEvent(self, event):
        """Relayout visible presentations and the overflow button."""
        if type(self._overflow).isVisible(self._overflow):
            self._overflow.hide()
        self._layout_strip()

    def paintEvent(self, event):
        """Draw toolbar chrome through the style registry."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawControl")(QStyle.CE_ToolBar, option, painter, self)


def _register_alias():
    from sys import modules

    compat = modules.get("kestrelui.compat")
    if compat is not None:
        compat._mark_toolbar(QToolBar)


_register_alias()
