"""Context filtering and chord matching for widget shortcuts."""

from weakref import WeakKeyDictionary

from kiteui.core import Qt
from kiteui.gui.events import QShortcutEvent


class _ShortcutMap:
    def _init_shortcuts(self):
        self._shortcuts = WeakKeyDictionary()
        self._shortcut_prefix = ()
        self._shortcut_deadline = 0.0
        self._ambiguous_ids = ()
        self._ambiguous_index = 0

    def _cancel_shortcut_sequence(self):
        self._shortcut_prefix = ()

    def _shortcut_candidates(self, target, raw, chord):
        for shortcut in list(self._shortcuts):
            if shortcut._deleted or not shortcut.isEnabled() or shortcut._key.isEmpty():
                continue
            if raw.repeat and not shortcut.autoRepeat():
                continue
            parent = shortcut.parent()
            if parent is None or not parent.isEnabled() or self._blocking_window(parent.window()):
                continue
            context = shortcut.context()
            if context != Qt.ApplicationShortcut:
                if not parent.isVisible():
                    continue
                if context == Qt.WindowShortcut and parent.window() is not self._keyboard_window():
                    continue
                if context == Qt.WidgetShortcut and self._focus is not parent:
                    continue
                if context == Qt.WidgetWithChildrenShortcut and not (
                        self._focus is parent or parent.isAncestorOf(self._focus)):
                    continue
            sequence = tuple(shortcut._key)
            if sequence[:len(chord)] == chord:
                yield shortcut, len(sequence) == len(chord)

    def _shortcut_key(self, target, key, raw):
        if not self._shortcuts or key in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt,
                                          Qt.Key_Meta, Qt.Key_AltGr):
            return False
        now = self._clock()
        stroke = key | (raw.modifiers & ~int(Qt.KeypadModifier))
        prefix = self._shortcut_prefix if now < self._shortcut_deadline else ()
        self._cancel_shortcut_sequence()
        chord = (*prefix, stroke)
        matches = list(self._shortcut_candidates(target, raw, chord))
        if not matches and prefix:
            chord = (stroke,)
            matches = list(self._shortcut_candidates(target, raw, chord))
        exact = [shortcut for shortcut, complete in matches if complete]
        if exact:
            self._activate_shortcut(exact)
        elif matches:
            self._shortcut_prefix = chord
            self._shortcut_deadline = now + 1.5
        else:
            self._ambiguous_ids = ()
        return bool(matches)

    def _activate_shortcut(self, matches):
        ambiguous = len(matches) > 1
        ids = tuple(shortcut.id() for shortcut in matches)
        self._ambiguous_index = (self._ambiguous_index + 1) % len(matches) if ids == self._ambiguous_ids else 0
        self._ambiguous_ids = ids if ambiguous else ()
        owner = matches[self._ambiguous_index]
        owner.parent().window()._set_keyboard_focus_mode(True)
        window = self._keyboard_window()
        if window is not None:
            window._set_keyboard_focus_mode(True)
        self.sendEvent(owner, QShortcutEvent(owner._key, owner.id(), ambiguous))
