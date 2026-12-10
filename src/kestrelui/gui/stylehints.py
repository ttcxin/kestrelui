"""Application style hints and their change notifications."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, Qt, Signal


class QStyleHints(QObject):
    """Expose the current GUI application's interaction settings."""

    cursorFlashTimeChanged = Signal(int)
    keyboardInputIntervalChanged = Signal(int)
    mouseDoubleClickIntervalChanged = Signal(int)
    mousePressAndHoldIntervalChanged = Signal(int)
    showShortcutsInContextMenusChanged = Signal(bool)
    startDragDistanceChanged = Signal(int)
    startDragTimeChanged = Signal(int)
    tabFocusBehaviorChanged = Signal(Qt.TabFocusBehavior)
    wheelScrollLinesChanged = Signal(int)

    _settings = {
        "cursorFlashTime": 1060,
        "keyboardInputInterval": 400,
        "mouseDoubleClickInterval": 400,
        "mousePressAndHoldInterval": 800,
        "showShortcutsInContextMenus": True,
        "startDragDistance": 10,
        "startDragTime": 500,
        "tabFocusBehavior": Qt.TabFocusAllControls,
        "wheelScrollLines": 3,
    }

    @classmethod
    def _set(cls, name, value):
        if cls._settings[name] == value:
            return
        cls._settings[name] = value
        from .guiapplication import QGuiApplication

        hints = QGuiApplication.styleHints()
        if hints is not None:
            _signal(hints, name + "Changed").emit(value)

    def mouseDoubleClickInterval(self):
        """Return the maximum interval between the two clicks of a double-click."""
        return self._settings["mouseDoubleClickInterval"]

    def setMouseDoubleClickInterval(self, milliseconds):
        """Set the double-click interval in milliseconds."""
        self._set("mouseDoubleClickInterval", max(0, int(milliseconds)))

    def startDragDistance(self):
        """Return the minimum pointer movement for starting a drag."""
        return self._settings["startDragDistance"]

    def setStartDragDistance(self, pixels):
        """Set the drag distance in logical pixels."""
        self._set("startDragDistance", max(0, int(pixels)))

    def startDragTime(self):
        """Return the suggested delay before a drag starts."""
        return self._settings["startDragTime"]

    def setStartDragTime(self, milliseconds):
        """Set the drag delay in milliseconds."""
        self._set("startDragTime", max(0, int(milliseconds)))

    def keyboardInputInterval(self):
        """Return the interval used for consecutive keyboard inputs."""
        return self._settings["keyboardInputInterval"]

    def setKeyboardInputInterval(self, milliseconds):
        """Set the keyboard input interval in milliseconds."""
        self._set("keyboardInputInterval", max(0, int(milliseconds)))

    def cursorFlashTime(self):
        """Return the text cursor blink cycle in milliseconds."""
        return self._settings["cursorFlashTime"]

    def setCursorFlashTime(self, milliseconds):
        """Set the text cursor blink cycle in milliseconds."""
        self._set("cursorFlashTime", max(0, int(milliseconds)))

    def showIsFullScreen(self):
        """Return whether the platform shows ordinary windows full screen by default."""
        return False

    def passwordMaskDelay(self):
        """Return the duration for showing a typed password character."""
        return 0

    def passwordMaskCharacter(self):
        """Return the character used to mask passwords."""
        return "\u2022"

    def fontSmoothingGamma(self):
        """Return the default font smoothing gamma hint."""
        return 1.7

    def useRtlExtensions(self):
        """Return whether extra right-to-left shortcuts are enabled."""
        return False

    def setFocusOnTouchRelease(self):
        """Return whether touch focus is assigned on release."""
        return False

    def tabFocusBehavior(self):
        """Return the platform hint for which control groups accept tab focus."""
        return self._settings["tabFocusBehavior"]

    def setTabFocusBehavior(self, behavior):
        """Set the tab focus hint."""
        self._set("tabFocusBehavior", Qt.TabFocusBehavior(behavior))

    def singleClickActivation(self):
        """Return whether item views should prefer single-click activation."""
        return False

    def mousePressAndHoldInterval(self):
        """Return the delay before a held press is recognized."""
        return self._settings["mousePressAndHoldInterval"]

    def setMousePressAndHoldInterval(self, milliseconds):
        """Set the held-press delay in milliseconds."""
        self._set("mousePressAndHoldInterval", max(0, int(milliseconds)))

    def wheelScrollLines(self):
        """Return the number of lines moved by a wheel notch."""
        return self._settings["wheelScrollLines"]

    def setWheelScrollLines(self, lines):
        """Set the number of lines moved by a wheel notch."""
        self._set("wheelScrollLines", max(0, int(lines)))

    def showShortcutsInContextMenus(self):
        """Return whether context menus should show keyboard shortcuts."""
        return self._settings["showShortcutsInContextMenus"]

    def setShowShortcutsInContextMenus(self, show):
        """Set the preference for shortcut labels in context menus."""
        self._set("showShortcutsInContextMenus", bool(show))
