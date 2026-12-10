"""Keyboard shortcut recording in a line-edit control."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import QEvent, QTimer, Qt, Signal
from kestrelui.gui import QKeySequence

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .layout import QHBoxLayout
from .lineedit import QLineEdit
from .widget import QWidget

_MODIFIERS = {Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt, Qt.Key_AltGr, Qt.Key_Meta, Qt.Key_unknown}


class QKeySequenceEdit(_WidgetProperties, QWidget):
    """Capture up to four shortcut chords and finish after a pause."""

    _property_readers = {"keySequence": None}

    keySequenceChanged = Signal(QKeySequence)
    editingFinished = Signal()

    def __init__(self, keySequence=None, parent=None):
        if isinstance(keySequence, QWidget):
            parent, keySequence = keySequence, None
        super().__init__(parent)
        self._editor = _Recorder(self)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setFocusProxy(self, self._editor)
        row = QHBoxLayout(self)
        type(row).setContentsMargins(row, 0, 0, 0, 0)
        type(row).addWidget(row, self._editor)
        type(self).setSizePolicy(self, type(self._editor).sizePolicy(self._editor))
        if keySequence is not None:
            type(self).setKeySequence(self, keySequence)

    def keySequence(self):
        """Return a copy of the recorded shortcut."""
        return QKeySequence(self._editor._sequence)

    def setKeySequence(self, keySequence):
        """Set the shortcut and discard any pending recording."""
        self._editor.set_sequence(QKeySequence(keySequence))

    def clear(self):
        """Remove all recorded chords."""
        type(self).setKeySequence(self, QKeySequence())


class _Recorder(QLineEdit):
    def __init__(self, parent):
        super().__init__(parent)
        self._owner = parent
        self._sequence = QKeySequence()
        self._before_recording = None
        self._held = set()
        self._finish_timer = QTimer(self)
        type(self._finish_timer).setSingleShot(self._finish_timer, True)
        type(self._finish_timer).setInterval(self._finish_timer, 1000)
        _signal(self._finish_timer, "timeout").connect(self._finish_recording)
        type(self).setAttribute(self, Qt.WA_InputMethodEnabled, False)
        type(self).setContextMenuPolicy(self, Qt.NoContextMenu)
        type(self).setPlaceholderText(self, "Press shortcut")

    def set_sequence(self, sequence):
        old = self._before_recording if self._before_recording is not None else self._sequence
        self._finish_timer.stop()
        self._before_recording = None
        self._held.clear()
        self._set_sequence(sequence)
        if old != self._sequence:
            _signal(self._owner, "keySequenceChanged").emit(self._owner.keySequence())

    def _set_sequence(self, sequence):
        self._sequence = sequence
        type(self).setText(self, sequence.toString(QKeySequence.NativeText))

    def event(self, event):
        """Give the recorder first refusal on shortcut chords."""
        if event.type() == QEvent.ShortcutOverride:
            if event.key() not in (Qt.Key_Tab, Qt.Key_Backtab) or event.modifiers() & (
                    Qt.AltModifier | Qt.ControlModifier | Qt.MetaModifier):
                event.accept()
                return True
        return super().event(event)

    def keyPressEvent(self, event):
        """Record a key press, including Escape and Backspace chords."""
        event.accept()
        key = event.key()
        if event.isAutoRepeat() or key in _MODIFIERS:
            return
        type(self._finish_timer).stop(self._finish_timer)
        if self._before_recording is None:
            self._before_recording = self._sequence
            self._sequence = QKeySequence()
        self._held.add(key)
        if self._sequence.count() < 4:
            chord = int(key) | int(event.modifiers())
            self._set_sequence(QKeySequence(*self._sequence, chord))

    def keyReleaseEvent(self, event):
        """Start the idle interval after the last recorded key is released."""
        event.accept()
        if event.isAutoRepeat() or event.key() not in self._held:
            return
        self._held.discard(event.key())
        if self._held:
            return
        if self._sequence.count() == 4:
            self._finish_recording()
        else:
            type(self._finish_timer).start(self._finish_timer)

    def focusOutEvent(self, event):
        """Commit pending chords when keyboard focus leaves the recorder."""
        self._finish_recording()
        super().focusOutEvent(event)

    def _finish_recording(self):
        old = self._before_recording
        if old is None:
            return
        self._before_recording = None
        self._held.clear()
        type(self._finish_timer).stop(self._finish_timer)
        if old != self._sequence:
            _signal(self._owner, "keySequenceChanged").emit(type(self._owner).keySequence(self._owner))
        _signal(self._owner, "editingFinished").emit()
