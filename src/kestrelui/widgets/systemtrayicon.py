"""Stateful system-tray API for backends without native tray integration."""

from enum import IntEnum
from weakref import ref

from kestrelui.core import QObject, QRect, Signal
from kestrelui.gui import QIcon

from ._buttons_properties import _ButtonProperties as _WidgetProperties


class QSystemTrayIcon(_WidgetProperties, QObject):
    """Store system tray preferences on platforms without a native tray."""

    _property_readers = {"icon": None, "toolTip": None, "visible": "isVisible"}

    class ActivationReason(IntEnum):
        """Possible native tray activation reasons."""
        Unknown = 0
        Context = 1
        DoubleClick = 2
        Trigger = 3
        MiddleClick = 4

    class MessageIcon(IntEnum):
        """Standard tray notification categories."""
        NoIcon = 0
        Information = 1
        Warning = 2
        Critical = 3

    Unknown, Context, DoubleClick, Trigger, MiddleClick = ActivationReason
    NoIcon, Information, Warning, Critical = MessageIcon

    activated = Signal(ActivationReason)
    messageClicked = Signal()

    def __init__(self, icon=None, parent=None):
        if isinstance(icon, QObject):
            parent, icon = icon, None
        super().__init__(parent)
        self._icon = QIcon() if icon is None else QIcon(icon)
        self._visible = False
        self._tool_tip = ""
        self._menu = None
        self._message = None

    @staticmethod
    def isSystemTrayAvailable():
        """Return whether Kestrel can create a native tray item."""
        return False

    @staticmethod
    def supportsMessages():
        """Return whether Kestrel can deliver native tray notifications."""
        return False

    def icon(self):
        """Return the requested tray icon."""
        return QIcon(self._icon)

    def setIcon(self, icon):
        """Store the requested tray icon."""
        self._icon = QIcon(icon)

    def toolTip(self):
        """Return the requested tooltip."""
        return self._tool_tip

    def setToolTip(self, tip):
        """Store the tooltip text."""
        self._tool_tip = str(tip)

    def contextMenu(self):
        """Return the associated menu if it still exists."""
        menu = self._menu() if self._menu is not None else None
        return None if menu is None or menu._deleted else menu

    def setContextMenu(self, menu):
        """Associate a menu without transferring ownership."""
        self._menu = ref(menu) if menu is not None else None

    def geometry(self):
        """Return the native tray geometry, which is empty on SDL."""
        return QRect()

    def isVisible(self):
        """Return the requested visibility."""
        return self._visible

    def setVisible(self, visible):
        """Store the requested visibility."""
        self._visible = bool(visible)

    def show(self):
        """Request visibility."""
        type(self).setVisible(self, True)

    def hide(self):
        """Clear requested visibility."""
        type(self).setVisible(self, False)

    def showMessage(self, title, message, icon=MessageIcon.Information, msecs=10000):
        """Store the most recent notification without sending it to the desktop."""
        icon = QIcon(icon) if isinstance(icon, QIcon) else self.MessageIcon(icon)
        self._message = str(title), str(message), icon, int(msecs)
