"""Inline menu titles and keyboard access to application menus."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QEvent, QPoint, QRect, QSize, Qt, Signal
from kestrelui.gui import QPainter

from ._app_support import action_args, mnemonic, status_tip
from .action import QAction
from .menu import QMenu
from .style import QStyle, QStyleOption
from .style.kestrel._menus import discard_item_feedback
from .widget import QWidget


class QMenuBar(QWidget):
    """Display application menus across the top of a window."""

    _qss_background_mode = "auto"

    triggered = Signal(QAction)
    hovered = Signal(QAction)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active = self._open_menu = None
        self._links = {}
        self._corner_widgets = {}
        self._menu_keyboard_mode = self._alt_pending = False
        type(self).setMouseTracking(self, True)
        type(self._kestrel_app).installEventFilter(self._kestrel_app, self)

    def addAction(self, *args):
        """Append an existing action or create one with an optional receiver."""
        action = action_args(self, args)
        type(self).insertAction(self, None, action)
        return action

    def addMenu(self, *args):
        """Append a menu instance or create a menu from title and optional icon."""
        if len(args) == 1 and isinstance(args[0], QMenu):
            return type(self).insertMenu(self, None, args[0])
        menu = QMenu(args[-1], self)
        if len(args) == 2:
            menu.setIcon(args[0])
        type(self).insertMenu(self, None, menu)
        return menu

    def insertMenu(self, before, menu):
        """Insert a menu before another action and return its menu action."""
        action = menu.menuAction()
        type(self).insertAction(self, before, action)
        return action

    def addSeparator(self):
        """Append a separator action."""
        return type(self).insertSeparator(self, None)

    def insertSeparator(self, before):
        """Insert a separator before an existing action."""
        action = QAction(self)
        action.setSeparator(True)
        type(self).insertAction(self, before, action)
        return action

    def clear(self):
        """Remove all menu bar actions."""
        for action in type(self).actions(self):
            type(self).removeAction(self, action)
            if action.parent() is self and not action.associatedWidgets() and action.menu() is None:
                action.deleteLater()

    def activeAction(self):
        """Return the highlighted title."""
        return self._active

    def setActiveAction(self, action):
        """Highlight an available title and open its menu."""
        if action is None:
            self._close()
        elif action in self._widget_actions and action.isEnabled() and not action.isSeparator():
            self._select(action, opening=True)

    def setCornerWidget(self, widget, corner=Qt.TopRightCorner):
        """Put an auxiliary widget at the chosen end of the bar."""
        if corner not in (Qt.TopLeftCorner, Qt.TopRightCorner):
            return
        old = self._corner_widgets.pop(corner, None)
        if old is not None:
            old.hide()
        if widget is not None:
            self._corner_widgets[corner] = widget
            widget.setParent(self)
            type(widget).show(widget)
        self._layout_corners()
        type(self).updateGeometry(self)
        self._request_update()

    def cornerWidget(self, corner=Qt.TopRightCorner):
        """Return the auxiliary widget in the selected corner."""
        return self._corner_widgets.get(corner)

    def isNativeMenuBar(self):
        """Return whether the system owns this menu bar."""
        return False

    def setNativeMenuBar(self, native):
        """Store the requested native-menu preference."""
        self._native_requested = bool(native)

    def _close(self):
        menu = self._open_menu
        self._active = self._open_menu = None
        self._menu_keyboard_mode = False
        if menu is not None:
            menu.hide()
        self._request_update()

    def _menu_hidden(self, menu):
        if self._open_menu is menu:
            self._open_menu = self._active = None
            self._menu_keyboard_mode = False
            status_tip(self, "")
            self._request_update()
        if menu._bar is self:
            menu._bar = None
        for widget in self._kestrel_app._popups:
            widget._request_update()

    def _select(self, action, *, opening):
        if action is self._active and (not opening or self._open_menu is not None):
            return
        menu = action.menu() if opening else None
        old, self._open_menu = self._open_menu, menu
        if old is not None and old is not menu:
            old.hide()
        self._active = action
        action.hover()
        _signal(self, "hovered").emit(action)
        status_tip(self, action.statusTip())
        if menu is not None and not menu.isVisible():
            menu._bar = self
            rect = type(self).actionGeometry(self, action)
            rect.moveTopLeft(type(self).mapToGlobal(self, rect.topLeft()))
            point = rect.topLeft() - QPoint(0, menu.sizeHint().height()) if type(self).isDefaultUp(self) else rect.bottomLeft() + QPoint(0, 1)
            menu._popup_at(point, anchor=rect)
        self._request_update()

    def _step(self, direction, *, opening):
        actions = [act for act in self._widget_actions if act.isEnabled() and not act.isSeparator()]
        if actions:
            index = actions.index(self._active) if self._active in actions else (-1 if direction > 0 else 0)
            self._select(actions[(index + direction) % len(actions)], opening=opening)

    def _hover_global(self, point):
        action = type(self).actionAt(self, type(self).mapFromGlobal(self, point))
        if action is None or not action.isEnabled() or action.isSeparator():
            return False
        self._select(action, opening=self._open_menu is not None)
        return True

    def eventFilter(self, watched, event):
        """Route Alt and menu-title mnemonics within the active window."""
        kind = event.type()
        if kind not in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride):
            return False
        if not type(self).isVisible(self) or type(self).window(self) is not type(self._kestrel_app).activeWindow():
            return False
        if type(self._kestrel_app).activePopupWidget() is not None and self._open_menu is None:
            return False
        key = event.key()
        matching = None
        if event.modifiers() & Qt.AltModifier and 32 <= key < 0x01000000:
            letter = chr(key).casefold()
            matching = next((act for act in self._widget_actions if act.isEnabled() and not act.isSeparator()
                             and mnemonic(act.text()) == letter), None)
        if kind == QEvent.ShortcutOverride:
            if matching is not None:
                event.accept()
                return True
            return False
        if key == Qt.Key_Alt:
            if kind == QEvent.KeyPress and not event.isAutoRepeat():
                self._alt_pending = True
            elif kind == QEvent.KeyRelease and self._alt_pending:
                self._alt_pending = False
                if self._menu_keyboard_mode or self._open_menu is not None:
                    self._close()
                else:
                    self._menu_keyboard_mode = True
                    self._active = None
                    self._step(1, opening=False)
            return False
        if kind == QEvent.KeyRelease:
            return False
        self._alt_pending = False
        if matching is not None:
            self._menu_keyboard_mode = True
            type(self).window(self)._set_keyboard_focus_mode(True)
            if matching.menu() is not None:
                self._select(matching, opening=True)
            else:
                matching.trigger()
        elif self._menu_keyboard_mode and self._open_menu is None:
            if key in (Qt.Key_Left, Qt.Key_Right):
                step = 1 if key == Qt.Key_Right else -1
                self._step(step if type(self).layoutDirection(self) == Qt.LeftToRight else -step, opening=False)
            elif key in (Qt.Key_Down, Qt.Key_Return, Qt.Key_Enter) and self._active is not None:
                if self._active.menu() is not None:
                    self._select(self._active, opening=True)
                else:
                    self._active.trigger()
                    self._close()
            elif key == Qt.Key_Escape:
                self._close()
            else:
                return False
        else:
            return False
        event.accept()
        return True

    def actionEvent(self, event):
        """Relay action and submenu signals and update title geometry."""
        action = event.action()
        old = self._links.pop(action, None)
        if old is not None:
            old_menu, trigger, hide = old
            action.triggered.disconnect(trigger)
            if old_menu is not None:
                old_menu.triggered.disconnect(_signal(self, "triggered"))
                old_menu.hovered.disconnect(_signal(self, "hovered"))
                old_menu.aboutToHide.disconnect(hide)
        if event.type() == QEvent.ActionRemoved:
            discard_item_feedback(self, action)
        else:
            menu = action.menu()

            def trigger(checked=False):
                _signal(self, "triggered").emit(action)

            def hide():
                self._menu_hidden(menu)

            action.triggered.connect(trigger)
            if menu is not None:
                menu.triggered.connect(_signal(self, "triggered"))
                menu.hovered.connect(_signal(self, "hovered"))
                menu.aboutToHide.connect(hide)
            self._links[action] = menu, trigger, hide
        if action is self._active and (event.type() == QEvent.ActionRemoved or not action.isEnabled()):
            self._close()
        type(self).updateGeometry(self)
        self._request_update()

    def _items(self, width=None):
        height = type(self).height(self)
        width = type(self).width(self) if width is None else width
        left = self._corner_widgets.get(Qt.TopLeftCorner)
        right = self._corner_widgets.get(Qt.TopRightCorner)
        available = width - (max(0, right.sizeHint().width()) if right is not None else 0)
        x = max(0, left.sizeHint().width()) if left is not None else 0
        metrics = type(self).fontMetrics(self)
        context = self._qss_context
        if context is not None:
            from .style.kestrel._qss_menus import menu_row
            from .style.kestrel._qss_parts import dimensions

            parent = self._qss_rule()
            if parent.box:
                top, right, bottom, leading = parent.metrics(self).insets
                x += leading
                available -= right
            else:
                top, bottom = 0, 0
            gap = self._qss_layout_spacing(0)
        else:
            top, bottom, gap = 0, 0, 0
        for action in self._widget_actions:
            if action.isVisible():
                length = (8 if action.isSeparator() else 20 + metrics.size(Qt.TextHideMnemonic, action.text()).width()
                          + (20 if not action.icon().isNull() else 0))
                if context is not None and not action.isSeparator():
                    part = menu_row(self, action, bar=True, sizing=True)
                    if part.values:
                        text = metrics.size(Qt.TextHideMnemonic, action.text()).width()
                        content = text + (20 if not action.icon().isNull() else 0)
                        length = dimensions(self, part, QSize(content if part.box else length, height)).width()
                rect = QRect(x, top, max(0, min(length, available - x)), max(0, height - top - bottom))
                yield action, QStyle.visualRect(type(self).layoutDirection(self), QRect(0, 0, width, height), rect)
                x += length + gap

    def actionAt(self, point):
        """Return the action at a bar-local coordinate."""
        return next((action for action, rect in self._items() if rect.contains(point)), None)

    def actionGeometry(self, action):
        """Return the local rectangle of a title."""
        return next((rect for item, rect in self._items() if item is action), QRect())

    def sizeHint(self):
        """Return the preferred bar size for all titles and corner widgets."""
        items = tuple(self._items(16777215))
        width = sum(rect.width() for _, rect in items) + self._qss_layout_spacing(0) * max(0, len(items) - 1)
        if self._qss_context is not None and (parent := self._qss_rule()).box:
            top, right, bottom, left = parent.metrics(self).insets
            width += left + right
            height = 32 + top + bottom
        else:
            height = 32
        hints = [widget.sizeHint() for widget in self._corner_widgets.values()]
        return QSize(width + sum(max(0, size.width()) for size in hints),
                     max([height, *(size.height() for size in hints)]))

    def minimumSizeHint(self):
        """Return the bar height with flexible width."""
        return QSize(0, _virtual(self, "sizeHint")().height())

    def _layout_corners(self):
        for corner, widget in self._corner_widgets.items():
            hint = widget.sizeHint().expandedTo(widget.minimumSize())
            width = max(0, hint.width())
            x = 0 if corner == Qt.TopLeftCorner else max(0, type(self).width(self) - width)
            widget.setGeometry(x, 0, width, type(self).height(self))

    def resizeEvent(self, event):
        """Move auxiliary widgets to their corners."""
        self._layout_corners()

    def mouseMoveEvent(self, event):
        """Highlight the title under the pointer."""
        if not self._hover_global(event.globalPos()) and self._open_menu is None:
            self._active = None
            self._request_update()
        event.accept()

    def leaveEvent(self, event):
        """Clear passive hover when the pointer leaves the bar."""
        if self._open_menu is None and not self._menu_keyboard_mode:
            self._active = None
            status_tip(self, "")
            self._request_update()

    def mousePressEvent(self, event):
        """Open a menu or trigger a standalone title."""
        action = type(self).actionAt(self, event.pos())
        if event.button() != Qt.LeftButton or action is None or not action.isEnabled() or action.isSeparator():
            event.ignore()
            return
        self._menu_keyboard_mode = False
        self._select(action, opening=True)
        if action.menu() is None:
            action.trigger()
        event.accept()

    mouseDoubleClickEvent = mousePressEvent


    def isDefaultUp(self):
        """Return whether menus prefer to open above the bar."""
        return getattr(self, "_default_up", False)

    def setDefaultUp(self, up):
        """Choose the preferred opening direction of the bar's menus."""
        self._default_up = bool(up)

    def initStyleOption(self, option, action):
        """Initialize the style option for a menu bar action."""
        option.initFrom(self)
        option.rect = type(self).actionGeometry(self, action)
        option.action = action
        option.text = action.text()
        option.icon = action.icon()
        if not action.isEnabled():
            option.state &= ~QStyle.State_Enabled
        if action is type(self).activeAction(self):
            option.state |= QStyle.State_Selected

    def paintEvent(self, event):
        """Draw the background and visible titles through the style registry."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            style = type(self).style(self)
            _virtual(style, "drawControl")(QStyle.CE_MenuBarEmptyArea, option, painter, self)
            for action, rect in self._items():
                if not action.isSeparator() and not rect.isEmpty():
                    type(self).initStyleOption(self, option, action)
                    option.rect = rect
                    style.drawControl(QStyle.CE_MenuBarItem, option, painter, self)
