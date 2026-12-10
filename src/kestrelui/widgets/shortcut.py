"""Widget-owned shortcuts with multi-chord key sequences."""

from itertools import count

from kestrelui.core._dispatch import _signal
from kestrelui.core import QEvent, QObject, Qt, Signal
from kestrelui.gui import QKeySequence


class QShortcut(QObject):
    """Bind a key sequence to a widget and emit on activation."""

    activated = Signal()
    activatedAmbiguously = Signal()
    _ids = count(1)

    def __init__(self, key, parent, member=None, ambiguousMember=None, context=Qt.WindowShortcut):
        from .widget import QWidget

        if not isinstance(parent, QWidget):
            raise TypeError("QShortcut requires a QWidget parent")
        if isinstance(ambiguousMember, Qt.ShortcutContext):
            context, ambiguousMember = ambiguousMember, None
        self._key = QKeySequence(key)
        self._enabled = True
        self._auto_repeat = True
        self._context = Qt.ShortcutContext(context)
        self._id = next(self._ids)
        super().__init__(parent)
        self._kestrel_app = parent._kestrel_app
        self._kestrel_app._shortcuts[self] = None
        if member is not None:
            _signal(self, "activated").connect(member)
        if ambiguousMember is not None:
            _signal(self, "activatedAmbiguously").connect(ambiguousMember)

    def key(self):
        """Return the shortcut's key sequence."""
        return QKeySequence(self._key)

    def setKey(self, key):
        """Change the key sequence."""
        self._key = QKeySequence(key)
        self._kestrel_app._cancel_shortcut_sequence()

    def id(self):
        """Return this shortcut's unique identifier."""
        return self._id

    def setEnabled(self, enabled):
        """Control whether this shortcut can be entered."""
        self._enabled = bool(enabled)

    def isEnabled(self):
        """Return whether this shortcut is enabled."""
        return self._enabled

    def setAutoRepeat(self, enabled):
        """Control whether a held key can re-trigger this shortcut."""
        self._auto_repeat = bool(enabled)

    def autoRepeat(self):
        """Return whether this shortcut accepts repeating keys."""
        return self._auto_repeat

    def setContext(self, context):
        """Set the scope within which the shortcut is enabled."""
        self._context = Qt.ShortcutContext(context)

    def context(self):
        """Return the shortcut's scope."""
        return self._context

    def event(self, event):
        """Emit the appropriate signal on a shortcut event."""
        if event.type() == QEvent.Shortcut and event.shortcutId() == self._id:
            if event.isAmbiguous():
                _signal(self, "activatedAmbiguously").emit()
            else:
                _signal(self, "activated").emit()
            return True
        return super().event(event)

    def _destroy(self):
        self._kestrel_app._shortcuts.pop(self, None)
        super()._destroy()
