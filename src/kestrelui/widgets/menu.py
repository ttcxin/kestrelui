"""Popup command lists with nested navigation and action presentations."""

from bisect import bisect_right

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QEventLoop, QPoint as _QPoint, QRect, QSize, Qt, QTimer, Signal, QVariantAnimation, QEasingCurve
from kestrelui.gui import QFont, QFontMetrics, QKeySequence, QPainter

from ._app_support import action_args, mnemonic, status_tip
from .action import QAction
from .style import QStyle, QStyleOption, QStyleOptionMenuItem as _QStyleOptionMenuItem
from .style.kestrel._menus import MENU_PANEL, discard_item_feedback
from .widget import QWidget
from .widgetaction import QWidgetAction


class QMenu(QWidget):
    """Present a popup list of commands, embedded controls, and submenus."""

    _qss_background_mode = "auto"

    aboutToShow = Signal()
    aboutToHide = Signal()
    triggered = Signal(QAction)
    hovered = Signal(QAction)

    def __init__(self, title="", parent=None):
        if isinstance(title, QWidget) or title is None:
            title, parent = "", title
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self._menu_action = QAction(title, self)
        type(self._menu_action).setMenu(self._menu_action, self)
        self._active = self._default = self._pressed = None
        self._parent_menu = self._child_menu = self._bar = None
        self._submenu_links = {}
        self._embeds = {}
        self._links = {}
        self._rows = None
        self._offset = 0
        self._tear_off = False
        self._torn_menu = None
        self._detached = False
        self._collapse = True
        self._tips = self._is_context_menu = False
        self._loop = self._chosen = None
        self._submenu_timer = QTimer(self)
        type(self._submenu_timer).setSingleShot(self._submenu_timer, True)
        _signal(self._submenu_timer, "timeout").connect(self._open_submenu)
        self._fade = QVariantAnimation(self)
        type(self._fade).setDuration(self._fade, 100)
        type(self._fade).setStartValue(self._fade, 0.0)
        type(self._fade).setEndValue(self._fade, 1.0)
        type(self._fade).setEasingCurve(self._fade, QEasingCurve.OutCubic)
        _signal(self._fade, "valueChanged").connect(self._animate)
        self._final_y = 0
        type(self).setMouseTracking(self, True)
        type(self).setFocusPolicy(self, Qt.StrongFocus)

    def title(self):
        """Return the title used in parent menus and menu bars."""
        return self._menu_action.text()

    def setTitle(self, title):
        """Set the title used in parent menus and menu bars."""
        self._menu_action.setText(title)

    def icon(self):
        """Return the icon used when this menu is embedded."""
        return self._menu_action.icon()

    def setIcon(self, icon):
        """Set the icon used when this menu is embedded."""
        self._menu_action.setIcon(icon)

    def setEnabled(self, enabled):
        """Set popup availability and update the associated menu action."""
        super().setEnabled(enabled)
        type(self._menu_action).setEnabled(self._menu_action, enabled)

    def menuAction(self):
        """Return the action that represents the menu."""
        return self._menu_action

    def addAction(self, *args):
        """Associate an action or create one from a label and optional icon."""
        action = action_args(self, args)
        type(self).insertAction(self, None, action)
        return action

    def addMenu(self, *args):
        """Add a submenu by instance or by title and optional icon."""
        if len(args) == 1 and isinstance(args[0], QMenu):
            return type(self).insertMenu(self, None, args[0])
        menu = QMenu(args[-1], self)
        if len(args) == 2:
            menu.setIcon(args[0])
        type(self).insertMenu(self, None, menu)
        return menu

    def insertMenu(self, before, menu):
        """Insert the given submenu and return its menu action."""
        action = menu.menuAction()
        type(self).insertAction(self, before, action)
        return action

    def addSeparator(self):
        """Append a separator and return its action."""
        return type(self).insertSeparator(self, None)

    def insertSeparator(self, before):
        """Insert a separator before an action."""
        action = QAction(self)
        type(action).setSeparator(action, True)
        type(self).insertAction(self, before, action)
        return action

    def addSection(self, *args):
        """Append a labelled separator."""
        return type(self).insertSection(self, None, *args)

    def insertSection(self, before, *args):
        """Insert a labelled separator with an optional icon."""
        action = action_args(self, args)
        action.setSeparator(True)
        type(self).insertAction(self, before, action)
        return action

    def columnCount(self):
        """Return the number of displayed menu columns."""
        return 1 if type(self).isVisible(self) else 0

    def initStyleOption(self, option, action):
        """Initialize a style option describing a menu action."""
        option.initFrom(self)
        option.rect = type(self).actionGeometry(self, action)
        option.text = action.text()
        option.icon = action.icon()
        option.font = self._font_for(action)
        option.menuRect = type(self).rect(self)
        option.checked = action.isChecked()
        option.checkType = (_QStyleOptionMenuItem.Exclusive if action.actionGroup() is not None
                            and action.actionGroup().isExclusive() else _QStyleOptionMenuItem.NonExclusive
                            ) if action.isCheckable() else _QStyleOptionMenuItem.NotCheckable
        option.menuItemType = (_QStyleOptionMenuItem.Separator if action.isSeparator()
                               else _QStyleOptionMenuItem.SubMenu if action.menu() is not None
                               else _QStyleOptionMenuItem.DefaultItem if action is self._default
                               else _QStyleOptionMenuItem.Normal)
        if not action.isEnabled():
            option.state &= ~QStyle.State_Enabled
        if action is self._active:
            option.state |= QStyle.State_Selected

    def setNoReplayFor(self, widget):
        """Suppress replay of a popup-dismissal click to the given widget."""
        from weakref import ref

        self._no_replay_for = ref(widget) if widget is not None else None

    def clear(self):
        """Remove all actions and dispose of commands owned only by this menu."""
        for action in type(self).actions(self):
            type(self).removeAction(self, action)
            if action.parent() is self and not action.associatedWidgets() and action.menu() is None:
                action.deleteLater()

    def isEmpty(self):
        """Return whether any action can be presented."""
        return not any(action.isVisible() for action in self._widget_actions)

    def activeAction(self):
        """Return the highlighted action."""
        return self._active

    def setActiveAction(self, action):
        """Highlight an action and scroll it into view when necessary."""
        if action is not None and (action not in self._widget_actions or not self._selectable(action)):
            return
        if action is self._active:
            return
        type(self._submenu_timer).stop(self._submenu_timer)
        old = self._active
        self._active = action
        if self._child_menu is not None and (action is None or action.menu() is not self._child_menu):
            self._child_menu.hide()
        if action is not None:
            self._reveal(action)
            type(action).hover(action)
            _signal(self, "hovered").emit(action)
            status_tip(self, type(action).statusTip(action))
            if self._tips and type(self).underMouse(self) and action.toolTip():
                from .tooltip import QToolTip
                QToolTip.showText(self._kestrel_app._cursor_pos, action.toolTip(), self)
        elif old is not None:
            status_tip(self, "")
        self._request_update()

    def defaultAction(self):
        """Return the default action for this menu."""
        return self._default

    def setDefaultAction(self, action):
        """Emphasize the supplied default action."""
        self._default = action
        self._invalidate_rows()

    def isTearOffEnabled(self):
        """Return the stored tear-off preference."""
        return self._tear_off

    def setTearOffEnabled(self, enabled):
        """Store the preference for a detachable menu."""
        self._tear_off = bool(enabled)
        if not enabled:
            type(self).hideTearOffMenu(self)
        self._invalidate_rows()

    def isTearOffMenuVisible(self):
        """Return whether a torn-off menu is visible."""
        return self._torn_menu is not None and self._torn_menu.isVisible()

    def hideTearOffMenu(self):
        """Close the detached command window."""
        if self._torn_menu is not None:
            self._torn_menu.close()

    def showTearOffMenu(self, pos=None):
        """Open a detached copy of the menu at the chosen screen point."""
        self._detach_menu(self._kestrel_app._cursor_pos if pos is None else _QPoint(pos))

    def _detach_menu(self, position=None):
        if self._torn_menu is None:
            self._torn_menu = QMenu(type(self).title(self), self)
            self._torn_menu._detached = True
            self._torn_menu.setWindowFlags(Qt.Tool)
        window = self._torn_menu
        window.clear()
        window.addActions([action for action in type(self).actions(self) if not isinstance(action, QWidgetAction)])
        position = type(self).pos(self) if position is None else position
        type(self).hide(self)
        window.resize(window.sizeHint().boundedTo(type(self).screen(self).availableGeometry().size()))
        window.move(position)
        window.show()

    def _menu_insets(self):
        part = self._qss_rule()
        return part.metrics(self).insets if part.box else (4, 4, 4, 4)

    def _scrollable_strips(self):
        if self._qss_context is None:
            return False
        declared = self._qss_rule().get("menu-scrollable")
        strips = bool(declared) if declared is not None else bool(self._qss_rule("scroller").values)
        if not strips:
            return False
        self._measure()
        return self._hint.height() > type(self).height(self)

    def _rows_clip(self):
        from .style.kestrel._qss_menus import scroll_rects, tear_rect

        top, right, bottom, left = self._menu_insets()
        before, after = scroll_rects(self)
        return type(self).rect(self).adjusted(left, top + before.height() + tear_rect(self).height(),
                                    -right, -bottom - after.height())

    def separatorsCollapsible(self):
        """Return whether adjacent and edge separators are collapsed."""
        return self._collapse

    def setSeparatorsCollapsible(self, collapse):
        """Choose whether repeated and edge separators are collapsed."""
        self._collapse = bool(collapse)
        self._invalidate_rows()

    def toolTipsVisible(self):
        """Return whether the menu shows action tooltips."""
        return self._tips

    def setToolTipsVisible(self, visible):
        """Choose whether to show action tooltips."""
        self._tips = bool(visible)

    @property
    def _menu_keyboard_mode(self):
        owner = self._bar or self._parent_menu
        return bool(owner and owner._menu_keyboard_mode)

    def _action_shortcut_hosts(self, seen=None):
        seen = set() if seen is None else seen
        if self in seen:
            return
        seen.add(self)
        if type(self).isVisible(self):
            yield self
        if self._menu_action.isEnabled():
            for widget in self._menu_action.associatedWidgets():
                if isinstance(widget, QMenu):
                    yield from widget._action_shortcut_hosts(seen)
                else:
                    yield from widget._action_shortcut_hosts()

    def actionEvent(self, event):
        """Maintain action signals, embedded widgets, and row geometry."""
        action = event.action()
        if event.type() == QEvent.ActionAdded:
            def trigger(checked=False):
                _signal(self, "triggered").emit(action)

            _signal(action, "triggered").connect(trigger)
            self._links[action] = trigger
        elif event.type() == QEvent.ActionRemoved:
            _signal(action, "triggered").disconnect(self._links.pop(action))
            discard_item_feedback(self, action)
            widget = self._embeds.pop(action, None)
            if widget is not None:
                action.releaseWidget(widget)
            if self._default is action:
                self._default = None
            if self._active is action:
                type(self).setActiveAction(self, None)
        if event.type() != QEvent.ActionRemoved and isinstance(action, QWidgetAction) and action not in self._embeds:
            widget = action.requestWidget(self)
            if widget is not None:
                self._embeds[action] = widget
        old_menu = self._submenu_links.get(action)
        menu = type(action).menu(action) if event.type() != QEvent.ActionRemoved else None
        if old_menu is not menu:
            if old_menu is not None:
                old_menu.triggered.disconnect(_signal(self, "triggered"))
                old_menu.hovered.disconnect(_signal(self, "hovered"))
                self._submenu_links.pop(action)
            if menu is not None and menu is not self:
                menu.triggered.connect(_signal(self, "triggered"))
                menu.hovered.connect(_signal(self, "hovered"))
                self._submenu_links[action] = menu
        if action is self._active and not self._selectable(action):
            type(self).setActiveAction(self, None)
        self._invalidate_rows()

    def changeEvent(self, event):
        """Refresh measurements after font or style changes."""
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._invalidate_rows()

    def _invalidate_rows(self):
        self._rows = None
        if type(self).isVisible(self):
            self._layout_embeds()
            self._request_update()

    @staticmethod
    def _selectable(action):
        return type(action).isEnabled(action) and type(action).isVisible(action) and not type(action).isSeparator(action)

    def _font_for(self, action):
        font = type(action).font(action).resolve(type(self).font(self))
        if action is self._default or type(action).isSeparator(action):
            font.setWeight(QFont.DemiBold)
        return font

    def _measure(self):
        if self._rows is not None:
            return
        rows, starts = [], []
        clean = []
        pending = None
        for action in self._widget_actions:
            if not type(action).isVisible(action):
                continue
            if self._collapse and type(action).isSeparator(action) and not type(action).text(action):
                if clean:
                    pending = action
                continue
            if pending is not None:
                clean.append(pending)
                pending = None
            clean.append(action)
        from .style.kestrel._qss_menus import menu_row
        from .style.kestrel._qss_parts import dimensions

        top, right, bottom, left = self._menu_insets()
        tear = self._qss_rule("tearoff")
        if self._tear_off and tear.values:
            top += dimensions(self, tear, QSize(0, 12)).height()
        width, y = 180, top
        metrics = {}
        for action in clean:
            widget = self._embeds.get(action)
            font = self._font_for(action)
            part = menu_row(self, action, sizing=True) if self._qss_context is not None else None
            if part is not None and part.font:
                font = part.apply_font(font)
            key = font.key()
            if key not in metrics:
                metrics[key] = QFontMetrics(font)
            fm = metrics[key]
            shortcut = self._shortcut_text(action)
            text_width = fm.size(Qt.TextHideMnemonic, type(action).text(action)).width()
            row_width = 72 + text_width + (20 + fm.horizontalAdvance(shortcut) if shortcut else 0)
            height = 9 if type(action).isSeparator(action) and not type(action).text(action) else 28
            if part is not None and part.values:
                content_height = 1 if action.isSeparator() and not action.text() else max(20, fm.height())
                measured = dimensions(self, part, QSize(row_width, content_height if part.box else height))
                row_width, height = measured.width(), measured.height()
            if widget is not None:
                hint = widget.sizeHint().expandedTo(widget.minimumSize())
                row_width = max(row_width, hint.width() + 16)
                height = max(height, hint.height())
            starts.append(y)
            rows.append((action, y, height, font, shortcut))
            y += height
            width = max(width, row_width)
        self._rows = rows
        self._starts = starts
        self._row_indices = {row[0]: i for i, row in enumerate(rows)}
        self._hint = QSize(width + left + right - 8, y + bottom)

    def _shortcut_text(self, action):
        if not self._is_context_menu or action.isShortcutVisibleInContextMenu():
            return type(action).shortcut(action).toString(QKeySequence.NativeText)
        return ""

    def sizeHint(self):
        """Return the unscrolled menu size."""
        self._measure()
        return QSize(self._hint)

    def minimumSizeHint(self):
        """Return the width of a usable menu and one row."""
        return QSize(180, 36)

    def _row_rect(self, index):
        _, y, height, _, _ = self._rows[index]
        from .style.kestrel._qss_menus import scroll_rects

        _, right, _, left = self._menu_insets()
        leading = scroll_rects(self)[0].height()
        return QRect(left, y - self._offset + leading, max(0, type(self).width(self) - left - right), height)

    def actionGeometry(self, action):
        """Return the local rectangle of a represented action."""
        self._measure()
        index = self._row_indices.get(action)
        return QRect() if index is None else self._row_rect(index)

    def actionAt(self, point):
        """Return the action at a menu-local position."""
        self._measure()
        if not self._rows_clip().contains(point):
            return None
        from .style.kestrel._qss_menus import scroll_rects

        index = bisect_right(self._starts, point.y() + self._offset - scroll_rects(self)[0].height()) - 1
        if index >= 0 and self._row_rect(index).contains(point):
            return self._rows[index][0]
        return None

    def _scroll(self, offset):
        from .style.kestrel._qss_menus import scroll_rects

        reserve = sum(rect.height() for rect in scroll_rects(self))
        self._offset = max(0, min(offset, _virtual(self, "sizeHint")().height() + reserve - type(self).height(self)))
        self._layout_embeds()
        self._request_update()

    def _reveal(self, action):
        rect = type(self).actionGeometry(self, action)
        clip = self._rows_clip()
        if rect.top() < clip.top():
            self._scroll(self._offset + rect.top() - clip.top())
        elif rect.bottom() > clip.bottom():
            self._scroll(self._offset + rect.bottom() - clip.bottom())

    def _layout_embeds(self):
        for action, widget in self._embeds.items():
            row = type(self).actionGeometry(self, action)
            show = not row.isEmpty() and self._rows_clip().contains(row)
            if show:
                widget.setGeometry(row)
                widget.setEnabled(action.isEnabled())
            if widget.isHidden() == show:
                widget.setVisible(show)

    def resizeEvent(self, event):
        """Position custom presentations alongside painted menu rows."""
        self._layout_embeds()

    def popup(self, pos, action=None):
        """Open at a global position, with an optional action at that height."""
        self._popup_at(pos, action)

    def _popup_at(self, pos, action=None, anchor=None, side=False):
        if type(self).isVisible(self):
            type(self).hide(self)
        self._chosen = self._active = self._pressed = None
        self._offset = 0
        _signal(self, "aboutToShow").emit()
        hint = _virtual(self, "sizeHint")()
        screen = next((screen for screen in type(self._kestrel_app).screens() if type(screen).geometry(screen).contains(pos)),
                      type(self).screen(self)).availableGeometry()
        width = min(hint.width(), screen.width())
        height = min(hint.height(), screen.height())
        x, y = pos.x(), pos.y()
        if side and anchor is not None:
            left, right = anchor.left() - width + 2, anchor.right() - 1
            if type(self).layoutDirection(self) == Qt.RightToLeft:
                x = left if left >= screen.left() else right
            else:
                x = right if right + width <= screen.right() + 1 else left
        elif x + width > screen.right() + 1:
            x = (anchor.right() + 1 if anchor is not None else x) - width
        if action is not None:
            y -= type(self).actionGeometry(self, action).y()
        if y + height > screen.bottom() + 1 and not side:
            y = (anchor.top() if anchor is not None else y) - height
        x = max(screen.left(), min(x, screen.right() + 1 - width))
        y = max(screen.top(), min(y, screen.bottom() + 1 - height))
        self._final_y = y
        type(self).setGeometry(self, x, y, width, height)
        self._layout_embeds()
        type(self).setActiveAction(self, action)
        animate = type(self._kestrel_app).isEffectEnabled(Qt.UI_General) and type(self._kestrel_app).isEffectEnabled(Qt.UI_AnimateMenu)
        if animate:
            self._animate(0.0)
        type(self).show(self)
        if animate:
            type(self._fade).start(self._fade)

    def _animate(self, fraction):
        type(self).setWindowOpacity(self, fraction)
        type(self).move(self, type(self).x(self), max(_class_method(type(self).screen(self), "availableGeometry")().top(),
                                self._final_y - round(4 * (1 - fraction))))

    def exec_(self=None, *args, **kwargs):
        """Run a nested menu loop, including the static actions overload."""
        if not isinstance(self, QMenu):
            actions = self if self is not None else kwargs.pop("actions")
            pos = args[0] if args else kwargs.pop("pos")
            at = args[1] if len(args) > 1 else kwargs.pop("at", None)
            parent = args[2] if len(args) > 2 else kwargs.pop("parent", None)
            menu = QMenu(parent)
            menu.addActions(actions)
            try:
                return menu.exec_(pos, at)
            finally:
                menu.deleteLater()
        if self._loop is not None:
            return None
        pos = args[0] if args else kwargs.pop("pos", self._kestrel_app._cursor_pos)
        action = args[1] if len(args) > 1 else kwargs.pop("action", None)
        loop = self._loop = QEventLoop()
        try:
            type(self).popup(self, pos, action)
            if type(self).isVisible(self):
                loop.exec_()
            return self._chosen
        finally:
            self._loop = None

    exec = exec_

    def hideEvent(self, event):
        """Close descendants and release the nested loop on dismissal."""
        type(self._submenu_timer).stop(self._submenu_timer)
        type(self._fade).stop(self._fade)
        type(self).setWindowOpacity(self, 1.0)
        if self._child_menu is not None:
            self._child_menu.hide()
        if self._parent_menu is not None:
            self._parent_menu._child_menu = None
            self._parent_menu = None
        if self._active is not None:
            status_tip(self, "")
        self._active = self._pressed = None
        for action in self._widget_actions:
            discard_item_feedback(self, action)
        if self._loop is not None:
            self._loop.quit()
        _signal(self, "aboutToHide").emit()

    def _open_submenu(self, keyboard=False):
        action = self._active
        menu = action.menu() if action is not None and self._selectable(action) else None
        ancestor = self
        while ancestor is not None:
            if menu is ancestor:
                return
            ancestor = ancestor._parent_menu
        if menu is None or menu is self._child_menu:
            return
        if menu.isVisible():
            menu.hide()
        self._child_menu = menu
        menu._parent_menu = self
        rect = type(self).actionGeometry(self, action)
        rect.moveTopLeft(type(self).mapToGlobal(self, rect.topLeft()))
        menu._popup_at(rect.topRight(), anchor=rect, side=True)
        if keyboard:
            menu._move_selection(1)

    def _activate(self, action):
        if action is None or not self._selectable(action):
            return
        if action.menu() is not None:
            self._open_submenu(keyboard=True)
            return
        root = self
        while root._parent_menu is not None:
            root._chosen = action
            root = root._parent_menu
        root._chosen = action
        if not root._detached:
            root.hide()
        elif root._child_menu is not None:
            root._child_menu.hide()
        action.trigger()

    def _move_selection(self, step):
        rows = [action for action in self._widget_actions if self._selectable(action)]
        if rows:
            index = rows.index(self._active) if self._active in rows else (-1 if step > 0 else 0)
            type(self).setActiveAction(self, rows[(index + step) % len(rows)])

    def event(self, event):
        """Keep popup navigation and unmodified mnemonics local."""
        if event.type() == QEvent.ShortcutOverride and (
                event.key() in _MENU_KEYS or self._mnemonic_key(event)):
            event.accept()
            return True
        return super().event(event)

    def _mnemonic_key(self, event):
        if event.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            return ""
        key = event.key()
        return chr(key).casefold() if 32 <= key < 0x01000000 else ""

    def keyPressEvent(self, event):
        """Navigate, open, dismiss, or activate by mnemonic."""
        key = event.key()
        forward = Qt.Key_Left if type(self).layoutDirection(self) == Qt.RightToLeft else Qt.Key_Right
        backward = Qt.Key_Right if forward == Qt.Key_Left else Qt.Key_Left
        if key == Qt.Key_Escape or (key == backward and self._parent_menu is not None):
            type(self).hide(self)
        elif key in (Qt.Key_Down, Qt.Key_Up):
            self._move_selection(1 if key == Qt.Key_Down else -1)
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self._activate(self._active or self._default)
        elif key == forward and self._active is not None and self._active.menu() is not None:
            self._open_submenu(keyboard=True)
        elif key in (forward, backward) and self._parent_menu is None and self._bar is not None:
            self._bar._step(1 if key == forward else -1, opening=True)
        else:
            letter = self._mnemonic_key(event)
            action = next((item for item in self._widget_actions if letter and self._selectable(item)
                           and mnemonic(item.text()) == letter), None)
            if action is None:
                event.ignore()
                return
            type(self).setActiveAction(self, action)
            self._activate(action)
        event.accept()

    def mouseMoveEvent(self, event):
        """Highlight enabled entries and schedule submenu opening."""
        root = self
        while root._parent_menu is not None:
            root = root._parent_menu
        if root._bar is not None and root._bar._hover_global(event.globalPos()):
            event.accept()
            return
        action = type(self).actionAt(self, event.pos())
        if action is not None and self._selectable(action) and action is not self._active:
            type(self).setActiveAction(self, action)
            if action.menu() is not None:
                self._submenu_timer.start(180)
        event.accept()

    def mousePressEvent(self, event):
        """Record a pending click on an enabled row."""
        from .style.kestrel._qss_menus import scroll_rects, tear_rect

        if event.button() == Qt.LeftButton:
            if tear_rect(self).contains(event.pos()):
                self._detach_menu()
                event.accept()
                return
            for step, rect in zip((-1, 1), scroll_rects(self)):
                if rect.contains(event.pos()):
                    self._scroll(self._offset + step * 28)
                    event.accept()
                    return
        action = type(self).actionAt(self, event.pos())
        self._pressed = action if action is not None and self._selectable(action) else None
        if self._pressed is not None:
            type(self).setActiveAction(self, self._pressed)
            self._request_update()
        event.accept()

    mouseDoubleClickEvent = mousePressEvent

    def mouseReleaseEvent(self, event):
        """Activate the row selected by a complete click."""
        pressed, self._pressed = self._pressed, None
        if event.button() == Qt.LeftButton and pressed is type(self).actionAt(self, event.pos()):
            self._activate(pressed)
        if pressed is not None:
            self._request_update()
        event.accept()

    def wheelEvent(self, event):
        """Scroll long menus by three rows per wheel notch."""
        self._scroll(self._offset - round(event.angleDelta().y() * 84 / 120))
        event.accept()

    def paintEvent(self, event):
        """Draw the panel and visible rows through the style registry."""
        self._measure()
        option = QStyleOption()
        option.initFrom(self)
        option._menu_style_options = {}
        if type(self).initStyleOption is not QMenu.initStyleOption:
            for action, _, _, _ in self._visible_rows():
                item = _QStyleOptionMenuItem()
                type(self).initStyleOption(self, item, action)
                option._menu_style_options[action] = item
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(MENU_PANEL, option, painter, self)

    def _visible_rows(self):
        clip = self._rows_clip()
        top = self._starts[0] if self._starts else 0
        first = max(0, bisect_right(self._starts, self._offset + top) - 1)
        for index in range(first, len(self._rows)):
            rect = self._row_rect(index)
            if rect.top() > clip.bottom():
                break
            action, _, _, font, shortcut = self._rows[index]
            if action not in self._embeds:
                yield action, rect, font, shortcut


_MENU_KEYS = (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter,
              Qt.Key_Escape, Qt.Key_Space)
