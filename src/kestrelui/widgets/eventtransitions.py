"""State-machine transitions that match keyboard and pointer input."""

from kestrelui.core.qt import Qt
from kestrelui.core.statemachine import QEventTransition
from kestrelui.gui.events import QKeyEvent, QMouseEvent
from kestrelui.gui.path import QPainterPath


class QKeyEventTransition(QEventTransition):
    """Match a key, event type and keyboard modifier combination."""

    def __init__(self, object=None, type=None, key=0, sourceState=None):
        self._key = int(key)
        self._modifiers = Qt.NoModifier
        super().__init__(object, type, sourceState)

    def key(self):
        """Return the key required by this transition."""
        return self._key

    def setKey(self, key):
        """Set the key required by this transition."""
        self._key = int(key)

    def modifierMask(self):
        """Return the required keyboard modifiers."""
        return self._modifiers

    def setModifierMask(self, modifiers):
        """Set the exact modifier combination required for a match."""
        self._modifiers = Qt.KeyboardModifiers(modifiers)

    def eventTest(self, event):
        """Match a wrapped key event with this key and modifiers."""
        if not super().eventTest(event):
            return False
        key = event.event()
        return isinstance(key, QKeyEvent) and key.key() == self._key and key.modifiers() == self._modifiers


class QMouseEventTransition(QEventTransition):
    """Match a mouse button and optional hit path in object coordinates."""

    def __init__(self, object=None, type=None, button=Qt.NoButton, sourceState=None):
        self._button = Qt.MouseButton(button)
        self._modifiers = Qt.NoModifier
        self._path = QPainterPath()
        super().__init__(object, type, sourceState)

    def button(self):
        """Return the mouse button required by this transition."""
        return self._button

    def setButton(self, button):
        """Set the mouse button required by this transition."""
        self._button = Qt.MouseButton(button)

    def modifierMask(self):
        """Return the required keyboard modifiers."""
        return self._modifiers

    def setModifierMask(self, modifiers):
        """Set the exact modifier combination required for a match."""
        self._modifiers = Qt.KeyboardModifiers(modifiers)

    def hitTestPath(self):
        """Return a copy of the path restricting mouse positions."""
        return QPainterPath(self._path)

    def setHitTestPath(self, path):
        """Require mouse positions to fall inside the supplied path if nonempty."""
        self._path = QPainterPath(path)

    def eventTest(self, event):
        """Match the button, modifiers and local position of a wrapped mouse event."""
        if not super().eventTest(event):
            return False
        mouse = event.event()
        return (isinstance(mouse, QMouseEvent) and mouse.button() == self._button
                and mouse.modifiers() == self._modifiers
                and (self._path.isEmpty() or self._path.contains(mouse.localPos())))
