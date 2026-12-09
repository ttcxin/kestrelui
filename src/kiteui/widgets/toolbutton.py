"""Compact, icon-oriented buttons with action and menu hooks."""

from enum import IntEnum

from kiteui.core import QPoint, QSize, Qt, Signal

from .abstractbutton import QAbstractButton
from .sizepolicy import QSizePolicy
from .style import QStyle, QStyleOptionToolButton, QStylePainter


class QToolButton(QAbstractButton):
    """A compact button that can present an icon, an arrow, or action text."""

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
        self._action = self._menu = None
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed, QSizePolicy.ToolButton)
        self.clicked.connect(self._trigger_action)

    def autoRaise(self):
        """Return whether chrome is suppressed at rest."""
        return self._auto_raise

    def setAutoRaise(self, enabled):
        """Suppress the resting fill when enabled."""
        self._auto_raise = bool(enabled)
        self.update()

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
        self._menu = menu
        self._content_changed()

    def showMenu(self):
        """Use the P5 popup(globalPosition) hook on the attached menu."""
        popup = getattr(self._menu, "popup", None)
        if callable(popup):
            popup(self.mapToGlobal(self.rect().bottomLeft() + QPoint(0, 1)))

    def defaultAction(self):
        """Return the action associated with the primary button."""
        return self._action

    def setDefaultAction(self, action):
        """Bind an action implementing text(), icon(), isCheckable(), and trigger().

        The P5 action hook also uses isChecked() and changed when provided.
        """
        old_changed = getattr(self._action, "changed", None)
        if old_changed is not None:
            old_changed.disconnect(self._sync_action)
        self._action = action
        self._sync_action()
        changed = getattr(action, "changed", None)
        if changed is not None:
            changed.connect(self._sync_action)

    def _sync_action(self):
        action = self._action
        if action is not None:
            self.setText(action.text())
            self.setIcon(action.icon())
            self.setCheckable(action.isCheckable())
            checked = getattr(action, "isChecked", None)
            if checked is not None:
                self.setChecked(checked())

    def _trigger_action(self):
        if self._menu is not None and self._popup_mode == self.InstantPopup:
            self.showMenu()
            return
        action = self._action
        if action is not None:
            action.trigger()
            if not self._deleted:
                self.triggered.emit(action)

    def initStyleOption(self, option):
        """Fill a tool-button style option from the current button."""
        self._init_button_option(option)
        option.font = self.font()
        option.arrowType = self._arrow
        option.toolButtonStyle = self._tool_style
        if self._tool_style == Qt.ToolButtonFollowStyle:
            option.toolButtonStyle = Qt.ToolButtonStyle(
                self.style().styleHint(QStyle.SH_ToolButtonStyle, option, self))
        if self._auto_raise:
            option.state |= QStyle.State_AutoRaise
        features = option.ToolButtonFeature
        if self._arrow != Qt.NoArrow:
            option.features |= features.Arrow
        if self._menu is not None:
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
