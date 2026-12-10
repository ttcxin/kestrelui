"""Compact, icon-oriented buttons with action and menu hooks."""

from enum import IntEnum

from kestrelui.core import QPoint, QSize, Qt, QTimer, Signal

from .abstractbutton import QAbstractButton
from .sizepolicy import QSizePolicy
from .style import QStyle, QStyleOptionToolButton, QStylePainter


class QToolButton(QAbstractButton):
    """A compact button that can present an icon, an arrow, or action text."""

    _qss_background_mode = "control"

    _property_readers = QAbstractButton._property_readers | dict.fromkeys(
        ("autoRaise", "toolButtonStyle", "arrowType", "popupMode"))

    class ToolButtonPopupMode(IntEnum):
        """Describe how an attached menu opens."""

        DelayedPopup = 0
        MenuButtonPopup = 1
        InstantPopup = 2

    DelayedPopup, MenuButtonPopup, InstantPopup = ToolButtonPopupMode
    triggered = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._auto_raise = False
        self._tool_style = Qt.ToolButtonIconOnly
        self._arrow = Qt.NoArrow
        self._popup_mode = self.DelayedPopup
        self._action = self._menu = self._action_menu = None
        self._toolbar_managed = False
        self._menu_timer = QTimer(self)
        self._menu_timer.setSingleShot(True)
        self._menu_timer.timeout.connect(self._delayed_menu)
        self.pressed.connect(self._start_menu_timer)
        self.released.connect(self._menu_timer.stop)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed, QSizePolicy.ToolButton)
        self.clicked.connect(self._trigger_action)

    def autoRaise(self):
        """Return whether chrome is suppressed at rest."""
        return self._auto_raise

    def setAutoRaise(self, enabled):
        """Suppress the resting fill when enabled."""
        self._auto_raise = bool(enabled)
        self._request_update()

    def toolButtonStyle(self):
        """Return the configured text and icon arrangement."""
        return self._tool_style

    def setToolButtonStyle(self, style):
        """Choose the text and icon arrangement."""
        self._tool_style = Qt.ToolButtonStyle(style)
        self._content_changed()

    def arrowType(self):
        """Return the directional glyph, if one is set."""
        return self._arrow

    def setArrowType(self, arrow):
        """Display a directional glyph in place of the icon."""
        self._arrow = Qt.ArrowType(arrow)
        self._content_changed()

    def popupMode(self):
        """Return the stored menu activation mode."""
        return self._popup_mode

    def setPopupMode(self, mode):
        """Store the activation mode for the P5 menu integration."""
        self._popup_mode = self.ToolButtonPopupMode(mode)
        self._content_changed()

    def menu(self):
        """Return the explicitly associated menu."""
        return self._menu

    def setMenu(self, menu):
        """Attach a menu object or remove it with None."""
        old = self._menu
        self._menu = menu
        if old is not None and hasattr(old, "menuAction") and old is not self._action_menu:
            self.removeAction(old.menuAction())
        if menu is not None and hasattr(menu, "menuAction") and menu is not self._action_menu:
            self.addAction(menu.menuAction())
        self._content_changed()

    def showMenu(self):
        """Use the P5 popup(globalPosition) hook on the attached menu."""
        menu = self._effective_menu()
        popup = getattr(menu, "popup", None)
        if callable(popup):
            rect = self.rect()
            rect.moveTopLeft(self.mapToGlobal(rect.topLeft()))
            pos = rect.bottomLeft() + QPoint(0, 1)
            if hasattr(menu, "_popup_at"):
                menu._popup_at(pos, anchor=rect)
            else:
                popup(pos)

    def defaultAction(self):
        """Return the action associated with the primary button."""
        return self._action

    def setDefaultAction(self, action):
        """Bind an action implementing text(), icon(), isCheckable(), and trigger().

        The P5 action hook also uses isChecked() and changed when provided.
        """
        if action is self._action:
            return
        old = self._action
        old_changed = getattr(old, "changed", None)
        if old_changed is not None:
            old_changed.disconnect(self._sync_action)
        if old in self._widget_actions:
            self.removeAction(old)
        self._action = action
        if action is not None and hasattr(action, "_associate"):
            self.addAction(action)
        self._sync_action()
        changed = getattr(action, "changed", None)
        if changed is not None:
            changed.connect(self._sync_action)

    def _effective_menu(self):
        return self._menu or self._action_menu

    def _sync_action(self):
        action = self._action
        menu = action.menu() if action is not None and hasattr(action, "menu") else None
        if self._action_menu is not menu:
            old = self._action_menu
            self._action_menu = menu
            if old is not None and old is not self._menu and old.menuAction() is not action:
                self.removeAction(old.menuAction())
            if menu is not None and menu is not self._menu and menu.menuAction() is not action:
                self.addAction(menu.menuAction())
        if action is None:
            return
        self.setText(action.text())
        self.setIcon(action.icon())
        self.setCheckable(action.isCheckable())
        checked = getattr(action, "isChecked", None)
        if checked is not None:
            self.setChecked(checked())
        if hasattr(action, "isEnabled"):
            self.setEnabled(action.isEnabled())
            if not self._toolbar_managed:
                if not action.isVisible() or self.parentWidget() is not None and self.parentWidget().isVisible():
                    self.setVisible(action.isVisible())
            self.setToolTip(action.toolTip())
            self.setStatusTip(action.statusTip())
            self.setWhatsThis(action.whatsThis())

    def _trigger_action(self):
        if self._effective_menu() is not None and self._popup_mode == self.InstantPopup:
            self.showMenu()
            return
        action = self._action
        if action is not None:
            action.trigger()
            if not self._deleted:
                self.triggered.emit(action)

    def _start_menu_timer(self):
        if self._effective_menu() is not None and self._popup_mode == self.DelayedPopup:
            self._menu_timer.start(600)

    def _delayed_menu(self):
        if self.isDown() and self.isVisible():
            self._cancel_press()
            self.showMenu()

    def mousePressEvent(self, event):
        """Handle instant and split menu zones before the primary action."""
        if self._effective_menu() is not None and event.button() == Qt.LeftButton and self.hitButton(event.pos()):
            trailing = (event.pos().x() < 16 if self.layoutDirection() == Qt.RightToLeft else
                        event.pos().x() >= self.width() - 16)
            if self._popup_mode == self.MenuButtonPopup and self._qss_context is not None:
                option = QStyleOptionToolButton()
                self.initStyleOption(option)
                trailing = self.style().subControlRect(QStyle.CC_ToolButton, option,
                                                       QStyle.SC_ToolButtonMenu, self).contains(event.pos())
            if self._popup_mode == self.InstantPopup or (self._popup_mode == self.MenuButtonPopup and trailing):
                self.showMenu()
                event.accept()
                return
        super().mousePressEvent(event)

    mouseDoubleClickEvent = mousePressEvent

    def enterEvent(self, event):
        """Relay hovering to the action presentation and the status area."""
        super().enterEvent(event)
        action = self._action
        if action is not None and hasattr(action, "hover"):
            action.hover()


    def nextCheckState(self):
        """Keep checked exclusive actions selected when clicked again."""
        action = self._action
        if action is not None and getattr(action, "isChecked", lambda: False)():
            group = action.actionGroup() if hasattr(action, "actionGroup") else None
            if group is not None and group.exclusionPolicy() == group.Exclusive:
                return
        super().nextCheckState()

    def initStyleOption(self, option):
        """Fill a tool-button style option from the current button."""
        self._init_button_option(option)
        option.font = self.font()
        option.arrowType = self._arrow
        option.toolButtonStyle = self._tool_style
        if self._tool_style == Qt.ToolButtonFollowStyle:
            option.toolButtonStyle = Qt.ToolButtonStyle(
                self.style().styleHint(QStyle.SH_ToolButtonStyle, option, self))
        if (self._toolbar_managed and option.toolButtonStyle == Qt.ToolButtonIconOnly
                and option.icon.isNull() and self._arrow == Qt.NoArrow):
            option.toolButtonStyle = Qt.ToolButtonTextOnly
        if self._auto_raise:
            option.state |= QStyle.State_AutoRaise
        features = option.ToolButtonFeature
        if self._arrow != Qt.NoArrow:
            option.features |= features.Arrow
        if self._effective_menu() is not None:
            option.features |= features.HasMenu
            if self._popup_mode == self.MenuButtonPopup:
                option.features |= features.MenuButtonPopup
            elif self._popup_mode == self.DelayedPopup:
                option.features |= features.PopupDelay

    def sizeHint(self):
        """Return the style's preferred size for the selected arrangement."""
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        return self.style().sizeFromContents(QStyle.CT_ToolButton, option, QSize(32, 32), self)

    def minimumSizeHint(self):
        """Return the preferred tool button size."""
        return self.sizeHint()

    def paintEvent(self, event):
        """Draw the tool button through its current style."""
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        with QStylePainter(self) as painter:
            painter.drawComplexControl(QStyle.CC_ToolButton, option)
