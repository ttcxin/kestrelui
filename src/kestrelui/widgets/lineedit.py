"""Single-line Unicode editing, validation, history, clipboard and IME."""

from enum import IntEnum
from dataclasses import replace
from unicodedata import bidirectional

from kestrelui.core import QEvent, QMargins, QMimeData, QPoint, QRect, QSize, QTimer, Qt, Signal
from kestrelui.gui import QCursor, QDrag, QPainter, QValidator
from kestrelui.gui.text import LayoutOptions, TextDirection, TextLayout
from kestrelui.gui.accessible import QAccessible as _Accessible
from kestrelui.gui.accessible import QAccessibleTextCursorEvent, QAccessibleTextSelectionEvent

from . import _accessible_notify as _a11y

from ._lineedit_keys import command, printable
from ._lineedit_mask import InputMask
from .application import QApplication
from .layout import QSizePolicy
from .style import KestrelStyle, QStyle, QStyleOption, QStyleOptionFrame
from .style.kestrel._dnd import DROP_CARET
from .style.kestrel._inputs import CONTROL_HEIGHT, EDITOR_CONTENTS, INPUT_PADDING, clear_rect, draw_empty_editor, editor_rect
from .widget import QWidget

_SINGLE_LINE = str.maketrans({char: " " for char in "\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029"})


class QLineEdit(QWidget):
    """Edit a single line of Unicode text with logical cursor positions."""

    _qss_background_mode = "auto"

    class EchoMode(IntEnum):
        """Control the visibility of the editor contents."""

        Normal = 0
        NoEcho = 1
        Password = 2
        PasswordEchoOnEdit = 3

    Normal, NoEcho, Password, PasswordEchoOnEdit = EchoMode

    class ActionPosition(IntEnum):
        """Place an embedded action at the start or end of the editor."""

        LeadingPosition, TrailingPosition = range(2)

    LeadingPosition, TrailingPosition = ActionPosition

    textChanged = Signal(str)
    textEdited = Signal(str)
    cursorPositionChanged = Signal(int, int)
    selectionChanged = Signal()
    returnPressed = Signal()
    editingFinished = Signal()
    inputRejected = Signal()

    def __init__(self, text="", parent=None):
        if isinstance(text, QWidget) or text is None:
            parent, text = text, ""
        super().__init__(parent)
        self._buffer = ""
        self._cursor_pos = self._anchor = 0
        self._max_length = 32767
        self._mask = None
        self._mask_source = ""
        self._placeholder = ""
        self._echo = self.Normal
        self._revealed = self._read_only = self._drag_enabled = False
        self._password_index = None
        self._password_timer = None
        self._frame = True
        self._embedded = self._clear_enabled = self._clear_press = False
        self._tabular = False
        self._edit_limits = None
        self._alignment = Qt.AlignLeft | Qt.AlignVCenter
        self._move_style = Qt.LogicalMoveStyle
        self._hints = Qt.ImhNone
        self._validator = self._completer = None
        self._invalid = False
        self._undo, self._redo = [], []
        self._group = None
        self._clean_text = ""
        self._modified = False
        self._text_margins = QMargins()
        self._scroll = 0.0
        self._layout_key = self._text_layout = None
        self._preedit = ""
        self._preedit_pos = 0
        self._preedit_caret = True
        self._ime_pending = False
        self._caret_on = False
        self._blink = QTimer(self)
        self._blink.timeout.connect(self._blink_caret)
        self._drag_timer = QTimer(self)
        self._drag_timer.timeout.connect(self._drag_scroll)
        self._drag_point = None
        self._text_drag_press = self._drop_position = None
        self.setAcceptDrops(True)
        self._double_click = None
        self._edited_since_finish = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(QCursor(Qt.IBeamCursor))
        self.setAttribute(Qt.WA_InputMethodEnabled)
        if text:
            self.setText(text)

    def text(self):
        """Return committed text, omitting the blank positions of an input mask."""
        return self._mask.strip(self._buffer) if self._mask else self._buffer

    def setText(self, text):
        """Replace the text, clear history and put the cursor after the text."""
        self._set_text(str(text), self.text())

    def _set_text(self, text, old_text):
        old = self._snapshot()
        if self._mask:
            buffer, cursor, _ = self._mask.replace(self._mask.empty(), 0, 0, text)
        else:
            buffer = text[:self._max_length]
            cursor = len(buffer)
        self._undo.clear()
        self._redo.clear()
        self._group = None
        self._preedit = ""
        self._revealed = self._invalid = False
        if self._password_index is not None:
            self._mask_password()
        self._edited_since_finish = False
        self._modified = False
        self._clean_text = buffer
        self._apply(buffer, cursor, cursor, old, old_text=old_text)
        if self.isVisible() and len(buffer) > 256:
            self._visual().prepareDrawing()

    def displayText(self):
        """Return text in its current visual echo mode, including mask blanks."""
        if self._echo == self.NoEcho:
            return ""
        if self._echo == self.Password or self._echo == self.PasswordEchoOnEdit and not self._revealed:
            character = self._password_character()
            index = self._password_index
            if index is not None and 0 <= index < len(self._buffer):
                return character * index + self._buffer[index] + character * (len(self._buffer) - index - 1)
            return character * len(self._buffer)
        return self._buffer

    def _password_character(self):
        if self._qss_context is not None:
            value = self.style().styleHint(QStyle.SH_LineEdit_PasswordCharacter, None, self)
            if 0 < value <= 0x10ffff and not 0xd800 <= value <= 0xdfff:
                return chr(value)
        return "•"

    def _mask_password(self):
        self._password_index = None
        if self._password_timer is not None:
            self._password_timer.stop()
        self._request_update()

    def _reveal_password_character(self, index):
        delay = self.style().styleHint(QStyle.SH_LineEdit_PasswordMaskDelay, None, self)
        if delay <= 0:
            return
        if self._password_timer is None:
            self._password_timer = QTimer(self)
            self._password_timer.setSingleShot(True)
            self._password_timer.timeout.connect(self._mask_password)
        self._password_index = index
        self._password_timer.start(min(delay, 2147483647))

    def _effective_alignment(self):
        return self._qss_rule().get("text-align", self._alignment) if self._qss_context is not None else self._alignment

    def placeholderText(self):
        """Return the empty-field hint."""
        return self._placeholder

    def setPlaceholderText(self, text):
        """Set the empty-field hint."""
        self._placeholder = str(text)
        self._request_update()

    def maxLength(self):
        """Return the maximum number of characters, or the mask width."""
        return len(self._mask.slots) if self._mask else self._max_length

    def setMaxLength(self, length):
        """Set the unmasked text limit and truncate existing text if needed."""
        if not self._mask:
            self._max_length = max(0, int(length))
            if len(self._buffer) > self._max_length:
                self.setText(self._buffer)

    def echoMode(self):
        """Return the echo mode."""
        return self._echo

    def setEchoMode(self, mode):
        """Set whether the contents are shown, hidden, or replaced by bullets."""
        self._echo = self.EchoMode(mode)
        if self._password_index is not None:
            self._mask_password()
        self._revealed = False
        self._refresh()

    def isReadOnly(self):
        """Return whether user editing is disabled."""
        return self._read_only

    def setReadOnly(self, readOnly):
        """Enable or disable user editing while retaining selection and copy."""
        previous = self._read_only
        self._read_only = bool(readOnly)
        self._preedit = ""
        self.setAttribute(Qt.WA_InputMethodEnabled, not self._read_only)
        self._refresh()
        if _Accessible._active and previous != self._read_only:
            _a11y.state(self, readOnly=True, editable=True)

    def alignment(self):
        """Return the text alignment flags."""
        return self._alignment

    def setAlignment(self, alignment):
        """Set the alignment of short text within the editor."""
        self._alignment = Qt.AlignmentFlag(alignment)
        self._refresh()

    def hasFrame(self):
        """Return whether the editor draws its frame."""
        return self._frame

    def setFrame(self, frame):
        """Show or hide the editor frame."""
        self._frame = bool(frame)
        self._request_update()

    def cursorPosition(self):
        """Return the logical caret position."""
        return self._cursor_pos

    def cursorPositionAt(self, point):
        """Return the closest text cursor position to a local point."""
        return self._hit(point)

    def cursorRect(self):
        """Return the caret's local rectangle."""
        return QLineEdit.inputMethodQuery(self, Qt.ImCursorRectangle)

    def isModified(self):
        """Return whether the editor has changed since it was marked clean."""
        return self._modified

    def setModified(self, modified):
        """Set the modified flag without replacing the text or undo history."""
        self._modified = bool(modified)
        if not self._modified:
            self._clean_text = self._buffer

    def textMargins(self):
        """Return a copy of the margins around the text viewport."""
        return QMargins(self._text_margins)

    def getTextMargins(self):
        """Return left, top, right and bottom text margins as integers."""
        margins = self._text_margins
        return margins.left(), margins.top(), margins.right(), margins.bottom()

    def setTextMargins(self, *args):
        """Set text margins with a QMargins or four integer edges."""
        margins = QMargins(*args)
        if margins != self._text_margins:
            self._text_margins = margins
            self.updateGeometry()
            self._refresh()

    def setCursorPosition(self, position):
        """Move the caret and clear the selection."""
        self._move(position)

    def cursorForward(self, mark, steps=1):
        """Move forward by graphemes, optionally extending the selection."""
        self._move_steps(mark, steps)

    def cursorBackward(self, mark, steps=1):
        """Move backward by graphemes, optionally extending the selection."""
        self._move_steps(mark, -steps)

    def _move_steps(self, mark, steps):
        pos = self._cursor_pos
        if self._buffer.isascii() and "\r\n" not in self._buffer:
            pos += steps
        else:
            layout = TextLayout(self._buffer, self.font()._spec())
            move = layout.nextCursorPosition if steps >= 0 else layout.previousCursorPosition
            for _ in range(min(abs(steps), len(self._buffer))):
                pos = move(pos)
        self._move(pos, mark, edit_bounds=True)

    def _word(self, forward):
        pos = self._cursor_pos
        layout = TextLayout(self._buffer, self.font()._spec())
        if forward:
            pos = layout.nextWordBoundary(pos)
            while pos < len(self._buffer) and self._buffer[pos].isspace():
                pos = layout.nextWordBoundary(pos)
        else:
            pos = layout.previousWordBoundary(pos)
            while pos and self._buffer[pos].isspace():
                pos = layout.previousWordBoundary(pos)
        return pos

    def cursorWordForward(self, mark):
        """Move to the start of the next word."""
        self._move(self._word(True), mark, edit_bounds=True)

    def cursorWordBackward(self, mark):
        """Move to the start of the previous word."""
        self._move(self._word(False), mark, edit_bounds=True)

    def home(self, mark):
        """Move to the logical start of the text."""
        self._move(0, mark, edit_bounds=True)

    def end(self, mark):
        """Move to the logical end of the text."""
        self._move(len(self._buffer), mark, edit_bounds=True)

    def backspace(self):
        """Delete the selection or previous grapheme."""
        self._delete(True)

    def del_(self):
        """Delete the selection or next grapheme."""
        self._delete(False)

    def insert(self, text):
        """Replace the selection with text or insert it at the caret."""
        self._insert(str(text), "insert")

    def clear(self):
        """Clear the editor, preserving any mask literals."""
        self._replace(0, len(self._buffer), "", user=False, validate=False)

    def selectAll(self):
        """Select all editor contents."""
        self.setSelection(0, len(self._buffer))

    def deselect(self):
        """Clear the selection without moving the caret."""
        self._move(self._cursor_pos)

    def setSelection(self, start, length):
        """Select from start through start + length, accepting negative lengths."""
        if 0 <= start <= len(self._buffer):
            self._move(start + length, anchor=start)

    def selectedText(self):
        """Return the selected committed text."""
        if not self.hasSelectedText():
            return ""
        return self._buffer[self.selectionStart():self.selectionEnd()]

    def selectionStart(self):
        """Return the lower selection endpoint or -1."""
        return min(self._anchor, self._cursor_pos) if self.hasSelectedText() else -1

    def selectionEnd(self):
        """Return the upper selection endpoint or -1."""
        return max(self._anchor, self._cursor_pos) if self.hasSelectedText() else -1

    def selectionLength(self):
        """Return the selected character count."""
        return abs(self._cursor_pos - self._anchor)

    def hasSelectedText(self):
        """Return whether the editor has a nonempty selection."""
        return self._cursor_pos != self._anchor

    def undo(self):
        """Restore the state before the latest edit group."""
        self._history(self._undo, self._redo)

    def redo(self):
        """Reapply the latest undone edit group."""
        self._history(self._redo, self._undo)

    def isUndoAvailable(self):
        """Return whether undo can restore a previous state."""
        return not self._read_only and bool(self._undo)

    def isRedoAvailable(self):
        """Return whether redo can reapply an edit."""
        return not self._read_only and bool(self._redo)

    def cut(self):
        """Copy the selection when visible and remove it when editable."""
        if not self._read_only and self.hasSelectedText():
            self.copy()
            self._insert("", None)

    def copy(self):
        """Copy a selection to the clipboard in normal echo mode."""
        if self._echo == self.Normal and self.hasSelectedText():
            QApplication.clipboard().setText(self.selectedText())

    def paste(self):
        """Insert text from the clipboard when editable."""
        if not self._read_only:
            self._insert(QApplication.clipboard().text(), None)

    def validator(self):
        """Return the installed validator."""
        return self._validator

    def setValidator(self, validator):
        """Install a validator or remove validation with None."""
        self._validator = validator
        self._invalid = False
        self._request_update()

    def hasAcceptableInput(self):
        """Check required mask slots and the installed validator."""
        return ((not self._mask or self._mask.acceptable(self._buffer))
                and self._validation(self.text(), self._cursor_pos)[0] == QValidator.Acceptable)

    def inputMask(self):
        """Return the configured input mask."""
        return self._mask_source

    def setInputMask(self, mask):
        """Parse a fixed-position mask and reapply it to the existing text."""
        text = self.text()
        self._mask_source = str(mask)
        self._mask = InputMask(self._mask_source) if self._mask_source else None
        self._set_text(text, text)

    def isClearButtonEnabled(self):
        """Return whether a clear button may be shown."""
        return self._clear_enabled

    def setClearButtonEnabled(self, enable):
        """Enable or disable the clear button."""
        self._clear_enabled = bool(enable)
        self._refresh()

    def dragEnabled(self):
        """Return whether drag initiation is enabled."""
        return self._drag_enabled

    def setDragEnabled(self, enable):
        """Enable or disable dragging selected text."""
        self._drag_enabled = bool(enable)

    def cursorMoveStyle(self):
        """Return logical (0) or visual (1) movement mode."""
        return self._move_style

    def setCursorMoveStyle(self, style):
        """Choose logical or visual arrow-key motion."""
        self._move_style = Qt.CursorMoveStyle(style)

    def completer(self):
        """Return the completer attached to this editor."""
        return self._completer

    def setCompleter(self, completer):
        """Attach a completer to receive user edits from this field."""
        if completer is self._completer:
            return
        if self._completer is not None and self._completer.widget() is self:
            self._completer.setWidget(None)
        self._completer = completer
        if completer is not None:
            completer.setWidget(self)

    def createStandardContextMenu(self, position=None):
        """Create a menu for the editing operations currently available."""
        from .menu import QMenu

        menu = QMenu(self)
        menu._is_context_menu = True
        writable = not self.isReadOnly()
        selection = self.hasSelectedText()
        copyable = self.echoMode() == self.Normal and selection
        clipboard = self._kestrel_app.clipboard().text()
        entries = (
            ("&Undo", self.undo, writable and self.isUndoAvailable()),
            ("&Redo", self.redo, writable and self.isRedoAvailable()),
            None,
            ("Cu&t", self.cut, writable and copyable),
            ("&Copy", self.copy, copyable),
            ("&Paste", self.paste, writable and bool(clipboard)),
            ("&Delete", self.del_, writable and selection),
            None,
            ("Select &All", self.selectAll, bool(self.text()) and len(self.selectedText()) < len(self.text())),
        )
        for entry in entries:
            if entry is None:
                menu.addSeparator()
            else:
                text, callback, enabled = entry
                menu.addAction(text, callback).setEnabled(enabled)
        return menu

    def contextMenuEvent(self, event):
        """Open the standard editor menu at the requested screen position."""
        menu = self.createStandardContextMenu(event.pos())
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def inputMethodHints(self):
        """Return the editor's input method hints."""
        hidden = Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
        return self._hints | (hidden if self._echo != self.Normal else 0)

    def setInputMethodHints(self, hints):
        """Set hints used by input methods."""
        self._hints = Qt.InputMethodHint(hints)
        self._kestrel_app.inputMethod().update(Qt.ImHints)

    def _snapshot(self):
        return self._buffer, self._cursor_pos, self._anchor

    def _apply(self, buffer, pos, anchor, old, user=False, old_text=None, edit_start=None):
        previous, cursor, old_anchor = old
        if old_text is None:
            old_text = self._mask.strip(previous) if self._mask else previous
        if self._password_index is not None and previous != buffer:
            self._mask_password()
        self._buffer, self._cursor_pos, self._anchor = buffer, pos, anchor
        new_text = self.text()
        if buffer != previous and user:
            self._modified = buffer != self._clean_text
        if _Accessible._active and new_text != old_text and self._echo != self.NoEcho:
            if self._echo != self.Normal:
                mask = self._password_character()
                _a11y.text_diff(self, mask * len(old_text), mask * len(new_text), pos, edit_start)
            else:
                _a11y.text_diff(self, old_text, new_text, pos, edit_start)
            _a11y.event(self, _Accessible.NameChanged)
        if new_text != old_text:
            if user:
                self._edited_since_finish = True
                self.textEdited.emit(new_text)
            self.textChanged.emit(new_text)
        if cursor != pos:
            if _Accessible._active and self._echo != self.NoEcho:
                _Accessible.updateAccessibility(QAccessibleTextCursorEvent(self, pos))
            self.cursorPositionChanged.emit(cursor, pos)
        old_selection = sorted((cursor, old_anchor)) if cursor != old_anchor else None
        selection = sorted((pos, anchor)) if pos != anchor else None
        if selection != old_selection or selection and previous != buffer:
            if _Accessible._active and self._echo != self.NoEcho:
                _Accessible.updateAccessibility(QAccessibleTextSelectionEvent(self, *(selection or (-1, -1))))
            self.selectionChanged.emit()
        self._refresh()
        if user and new_text != old_text and self._completer is not None:
            self._completer._editor_edited(new_text)

    def _move(self, pos, mark=False, *, anchor=None, edit_bounds=False):
        self._preedit = ""
        low, high = self._edit_limits(self._buffer) if edit_bounds and self._edit_limits else (0, len(self._buffer))
        pos = max(low, min(high, pos))
        if anchor is None:
            anchor = self._anchor if mark else pos
        if (pos, anchor) != (self._cursor_pos, self._anchor):
            self._group = None
        self._apply(self._buffer, pos, anchor, self._snapshot())

    def _validation(self, text, pos):
        return self._validator.validate(text, pos) if self._validator else (QValidator.Acceptable, text, pos)

    def _insert(self, text, group, *, user=True):
        start, end = sorted((self._cursor_pos, self._anchor))
        self._replace(start, end, text, group, user=user)

    def _replace(self, start, end, text, group=None, *, user=True, validate=True):
        old = self._snapshot()
        reveal = user and self._echo == self.PasswordEchoOnEdit and not self._revealed
        if reveal and text:
            start, end = 0, len(self._buffer)
        if self._mask:
            buffer, pos, rejected = self._mask.replace(self._buffer, start, end, text)
        else:
            limit = self._max_length - len(self._buffer) + end - start
            rejected = len(text) > limit
            text = text[:max(0, limit)]
            pos = start + len(text)
            buffer = self._buffer[:start] + text + self._buffer[end:]
        candidate = self._mask.strip(buffer) if self._mask else buffer
        state, adjusted, adjusted_pos = (self._validation(candidate, pos) if validate
                                          else (QValidator.Acceptable, candidate, pos))
        if state == QValidator.Invalid or rejected:
            self.inputRejected.emit()
        if state == QValidator.Invalid or rejected and buffer == self._buffer:
            return
        if not self._mask:
            if adjusted != candidate:
                buffer = adjusted[:self._max_length]
            pos = min(len(buffer), max(0, adjusted_pos))
        self._preedit = ""
        self._invalid = False
        edit_start = start if _Accessible._active and not self._mask and adjusted == candidate else None
        if buffer != self._buffer:
            if not group or group != self._group or start != end and group == "insert":
                self._undo.append((old, edit_start) if edit_start is not None else old)
            elif self._undo and len(self._undo[-1]) == 2:
                snapshot, previous_start = self._undo[-1]
                self._undo[-1] = (snapshot, min(previous_start, edit_start)) if edit_start is not None else snapshot
            self._redo.clear()
            self._group = group
            self._revealed |= reveal
        self._apply(buffer, pos, pos, old, user=user, edit_start=edit_start)
        if (self._qss_context is not None and user and text and buffer != old[0]
                and pos > 0 and self._echo == self.Password and not self._deleted):
            self._reveal_password_character(pos - 1)

    def _history(self, source, target):
        if self._read_only or not source:
            return
        old = self._snapshot()
        entry = source.pop()
        if len(entry) == 2:
            state, start = entry
            target.append((old, start))
        else:
            state, start = entry, None
            target.append(old)
        self._group = None
        self._preedit = ""
        self._invalid = False
        if _Accessible._active and start is None and not self._mask:
            delta = len(old[0]) - len(state[0])
            candidate = min(old[1], state[1])
            if delta > 0:
                candidate = min(candidate, old[1] - delta)
            elif delta < 0:
                candidate = min(candidate, state[1] + delta)
            if candidate >= 0 and old[0][:candidate] == state[0][:candidate]:
                start = candidate
        self._apply(*state, old, user=True, edit_start=start)

    def _delete(self, backward):
        if self.hasSelectedText():
            self._insert("", None)
            return
        pos = self._cursor_pos
        if self._mask:
            other = self._mask.previous(pos) if backward else min(len(self._buffer), pos + 1)
        elif self._buffer.isascii() and "\r\n" not in self._buffer:
            other = max(0, pos - 1) if backward else min(len(self._buffer), pos + 1)
        else:
            layout = TextLayout(self._buffer, self.font()._spec())
            other = layout.previousCursorPosition(pos) if backward else layout.nextCursorPosition(pos)
        if self._edit_limits:
            low, high = self._edit_limits(self._buffer)
            if not low <= other <= high:
                return
        self._replace(min(pos, other), max(pos, other), "", "backspace" if backward else "delete")

    def _delete_word_backward(self):
        self._delete_to(self._word(False))

    def _delete_word_forward(self):
        self._delete_to(self._word(True))

    def _delete_to_end(self):
        self._delete_to(len(self._buffer))

    def _delete_line(self):
        self._replace(0, len(self._buffer), "")

    def _delete_to(self, pos):
        if self.hasSelectedText():
            self._insert("", None)
        else:
            if self._edit_limits:
                low, high = self._edit_limits(self._buffer)
                pos = max(low, min(high, pos))
            start, end = sorted((self._cursor_pos, pos))
            self._replace(start, end, "")

    def _finish(self, returning):
        if not self.hasAcceptableInput() and self._validator:
            fixed = self._validator.fixup(self.text())
            if isinstance(fixed, str) and self._validation(fixed, len(fixed))[0] == QValidator.Acceptable:
                self._replace(0, len(self._buffer), fixed, user=False)
        acceptable = self.hasAcceptableInput()
        self._invalid = self._validation(self.text(), self._cursor_pos)[0] == QValidator.Invalid
        self._request_update()
        if acceptable and (returning or self._edited_since_finish):
            self._edited_since_finish = False
            if returning:
                self.returnPressed.emit()
            self.editingFinished.emit()
        return acceptable

    def _update_ime(self):
        self._ime_pending = False
        if self.hasFocus():
            self._kestrel_app.inputMethod().update(Qt.ImCursorRectangle)

    def _refresh(self):
        self._caret_on = self.hasFocus()
        if self._caret_on:
            self._blink.start(530)
            if not self._read_only and not self._ime_pending:
                self._ime_pending = True
                QTimer.singleShot(0, self._update_ime)
        else:
            self._blink.stop()
        # Read the cursor lazily when the pending paint or platform queries it.
        self._request_update()

    def _blink_caret(self):
        self._caret_on = not self._caret_on
        self._request_update()

    def _visual(self):
        text = self.displayText().translate(_SINGLE_LINE)
        composing = self._preedit and self._echo != self.NoEcho
        preedit = None
        if composing:
            string = self._preedit.translate(_SINGLE_LINE)
            if self._echo == self.Password:
                string = self._password_character() * len(string)
            start, end = sorted((self._cursor_pos, self._anchor))
            text = text[:start] + text[end:]
            preedit = (start, string, self._preedit_pos)
        direction = TextDirection.RightToLeft if self.layoutDirection() == Qt.RightToLeft else TextDirection.Auto
        spec = self.font()._spec()
        if self._tabular:
            spec = replace(spec, features=(*spec.features, ("tnum", 1)))
        key = text, preedit, direction, spec
        if key != self._layout_key:
            self._layout_key = key
            self._text_layout = TextLayout(text, spec, LayoutOptions(direction=direction, preedit=preedit))
        return self._text_layout

    def _placement(self):
        layout = self._visual()
        area = editor_rect(self)
        left, top, right, bottom = QLineEdit.getTextMargins(self)
        area.adjust(left, top, -right, -bottom)
        width = layout.width
        pos = layout.preeditCursor if layout.preeditCursor is not None else min(self._cursor_pos, len(layout.text))
        caret, _, _, height = layout.cursorRect(pos)
        available = max(0, area.width() - 1)
        if width <= available:
            self._scroll = 0
            extra = available - width
            alignment = QStyle.visualAlignment(self.layoutDirection(), self._effective_alignment())
            margin = extra / 2 if alignment & Qt.AlignHCenter else extra if alignment & Qt.AlignRight else 0
        else:
            margin = 0
            self._scroll = min(max(0, width - available), self._scroll)
            self._scroll = max(caret - available, min(caret, self._scroll))
        vertical = self._effective_alignment() & Qt.AlignVertical_Mask
        extra = max(0, area.height() - height)
        offset = extra if vertical == Qt.AlignBottom else 0 if vertical == Qt.AlignTop else extra / 2
        return layout, area, area.x() + margin - self._scroll, area.y() + offset, caret, height

    def _hit(self, point):
        layout, _, x, y, _, _ = self._placement()
        return layout.hitTest(point.x() - x, point.y() - y)

    def _set_drag_point(self, point):
        self._drag_point = QPoint(point)
        area = editor_rect(self)
        if point.x() < area.left() or point.x() > area.right():
            if not self._drag_timer.isActive():
                self._drag_timer.start(35)
        else:
            self._drag_timer.stop()
        self._move(self._hit(point), True)

    def _drag_scroll(self):
        if self._drag_point is None:
            self._drag_timer.stop()
            return
        layout, area, x, y, _, _ = self._placement()
        delta = -12 if self._drag_point.x() < area.left() else 12
        self._move(layout.hitTest(self._drag_point.x() - x + delta, self._drag_point.y() - y), True)

    def event(self, event):
        """Reserve editor shortcuts before the application's shortcut map."""
        if event.type() == QEvent.ShortcutOverride:
            return_key = (event.key() in (Qt.Key_Return, Qt.Key_Enter)
                          and not event.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
            if command(event) or printable(event) or return_key:
                event.accept()
                return True
        if event.type() == QEvent.DynamicPropertyChange:
            self._request_update()
        return super().event(event)

    def _logical_rtl(self):
        if self.layoutDirection() == Qt.RightToLeft:
            return True
        for char in self.displayText():
            bidi = bidirectional(char)
            if bidi in ("L", "R", "AL"):
                return bidi != "L"
        return False

    def keyPressEvent(self, event):
        """Dispatch platform editing shortcuts and printable key input."""
        key = event.key()
        action = command(event)
        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._finish(True)
            event.ignore()
        elif action:
            method, args = action
            movements = ("cursorForward", "cursorBackward", "cursorWordForward", "cursorWordBackward")
            if method in movements and not self._move_style and self._logical_rtl():
                method = movements[movements.index(method) ^ 1]
            if method in movements and not args[0] and self.hasSelectedText():
                forward = method in movements[::2]
                self._move(self.selectionEnd() if forward else self.selectionStart())
            elif method in movements[:2] and self._move_style and self._echo != self.NoEcho:
                self._preedit = ""
                layout = self._visual()
                move = layout.rightCursorPosition if method == "cursorForward" else layout.leftCursorPosition
                self._move(move(self._cursor_pos), *args, edit_bounds=True)
            elif not self._read_only or method in (*movements, "home", "end", "selectAll", "deselect", "copy"):
                getattr(self, method)(*args)
            event.accept()
        elif printable(event) and not self._read_only:
            self._insert(event.text(), "insert")
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        """Position the caret or begin a drag selection."""
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self._clear_press = clear_rect(self).contains(event.pos())
        if not self._clear_press:
            stamp = self._kestrel_app._clock()
            triple = (self._double_click is not None
                      and stamp - self._double_click[0] <= self._kestrel_app.doubleClickInterval() / 1000
                      and (event.pos() - self._double_click[1]).manhattanLength() <= self._kestrel_app._double_click_distance)
            self._double_click = None
            hit = self._hit(event.pos())
            if (self._drag_enabled and self._echo == self.Normal and not event.modifiers() & Qt.ShiftModifier
                    and self.hasSelectedText() and self.selectionStart() <= hit < self.selectionEnd()):
                self._text_drag_press = event.pos()
            elif triple:
                self.selectAll()
            else:
                self._move(hit, bool(event.modifiers() & Qt.ShiftModifier), edit_bounds=True)
            self._drag_point = event.pos()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Select the Unicode word segment at the pointer."""
        if event.button() != Qt.LeftButton or clear_rect(self).contains(event.pos()):
            self.mousePressEvent(event)
            return
        pos = self._hit(event.pos())
        start, end = TextLayout(self._buffer, self.font()._spec()).wordAt(pos)
        self.setSelection(start, end - start)
        self._double_click = self._kestrel_app._clock(), event.pos()
        self._drag_point = None
        event.accept()

    def mouseMoveEvent(self, event):
        """Extend the selection during a left-button drag."""
        if event.buttons() & Qt.LeftButton and not self._clear_press:
            press = self._text_drag_press
            if press is None:
                self._set_drag_point(event.pos())
            elif (event.pos() - press).manhattanLength() >= self._kestrel_app.startDragDistance():
                self._text_drag_press = self._drag_point = None
                self._drag_timer.stop()
                self._start_text_drag()
            event.accept()
        else:
            event.ignore()

    def mouseReleaseEvent(self, event):
        """Finish selection or apply a clear-button click."""
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self._drag_point = None
        self._drag_timer.stop()
        if self._text_drag_press is not None:
            self._text_drag_press = None
            self._move(self._hit(event.pos()), edit_bounds=True)
        if self._clear_press:
            self._clear_press = False
            if clear_rect(self).contains(event.pos()):
                self.clear()
                self._edited_since_finish = True
                self.textEdited.emit("")
        event.accept()

    def _start_text_drag(self):
        mime = QMimeData()
        mime.setText(self.selectedText())
        before = self._buffer
        start, end = self.selectionStart(), self.selectionEnd()
        drag = QDrag(self)
        drag.setMimeData(mime)
        actions = Qt.CopyAction if self._read_only else Qt.CopyAction | Qt.MoveAction
        try:
            result = drag.exec(actions, Qt.MoveAction)
            if result == Qt.MoveAction and drag.target() is not self and not self._read_only and self._buffer == before:
                self._replace(start, end, "")
        finally:
            drag.deleteLater()

    def dragEnterEvent(self, event):
        """Accept a text payload in a writable field."""
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):
        """Show the insertion position for a dragged text payload."""
        if self._read_only or not event.mimeData().hasText():
            self.dragLeaveEvent(event)
            event.ignore()
            return
        self._drop_position = self._hit(event.pos())
        self._request_update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Clear the drop caret."""
        self._drop_position = None
        self._request_update()

    def dropEvent(self, event):
        """Insert the dragged text and relocate a moved local selection."""
        self.dragLeaveEvent(event)
        if self._read_only or not event.mimeData().hasText():
            event.ignore()
            return
        position = self._hit(event.pos())
        text = event.mimeData().text().translate(_SINGLE_LINE)
        before = self._buffer
        if event.source() is self and event.dropAction() == Qt.MoveAction and self.hasSelectedText():
            start, end = self.selectionStart(), self.selectionEnd()
            if start <= position <= end:
                event.acceptProposedAction()
                return
            if position < start:
                self._replace(position, end, text + before[position:start])
            else:
                self._replace(start, position, before[end:position] + text)
        else:
            self._replace(position, position, text)
        event.setAccepted(self._buffer != before)

    def focusInEvent(self, event):
        """Restart the caret and select text on tab traversal."""
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self.selectAll()
        self._refresh()

    def focusOutEvent(self, event):
        """Finish valid input and stop the blink timer."""
        self._blink.stop()
        if self._password_index is not None:
            self._mask_password()
        self._drag_timer.stop()
        self._drag_point = None
        self._caret_on = self._revealed = False
        self._preedit = ""
        self._group = None
        if event.reason() != Qt.PopupFocusReason:
            self._finish(False)
        self._request_update()

    def inputMethodEvent(self, event):
        """Display inline composition and apply commits at their replacement range."""
        if self._read_only:
            event.ignore()
            return
        commit = event.commitString()
        if commit or event.replacementLength():
            start, end = sorted((self._anchor, self._cursor_pos))
            if event.replacementStart() or event.replacementLength():
                start = max(0, min(len(self._buffer), self._cursor_pos + event.replacementStart()))
                end = max(start, min(len(self._buffer), start + event.replacementLength()))
            self._replace(start, end, commit, "insert")
        self._preedit = event.preeditString()
        self._preedit_pos = len(self._preedit)
        self._preedit_caret = True
        for attribute in event.attributes():
            if attribute.type == event.Cursor:
                self._preedit_pos = min(len(self._preedit), max(0, attribute.start))
                self._preedit_caret = bool(attribute.length)
        self._refresh()
        event.accept()

    def inputMethodQuery(self, query):
        """Return editor state and widget-relative caret geometry for IME."""
        if query == Qt.ImCursorRectangle:
            _, area, x, y, caret, height = self._placement()
            return QRect(round(min(max(area.left(), x + caret), max(area.left(), area.right()))),
                         round(y), 1, min(area.height(), round(height)))
        return {
            Qt.ImEnabled: not self._read_only, Qt.ImSurroundingText: self.text(),
            Qt.ImCursorPosition: self._cursor_pos, Qt.ImAnchorPosition: self._anchor,
            Qt.ImCurrentSelection: self.selectedText(), Qt.ImHints: self.inputMethodHints(),
            Qt.ImMaximumTextLength: self.maxLength(), Qt.ImFont: self.font(),
        }.get(query)

    _focus_ring_for_text_input = True

    def _focus_ring_target(self):
        parent = self.parentWidget()
        if self._embedded and parent is not None and parent.focusProxy() is self:
            return parent
        return self

    def _focus_ring_option(self):
        option = QStyleOption._from_widget(self)
        if self.isReadOnly():
            option.state |= QStyle.State_ReadOnly
        option.invalid = self._invalid or bool(self.property("invalid"))
        return option

    def paintEvent(self, event):
        """Draw the input panel and its text through the Kestrel style."""
        style = self.style()
        if (type(self) is QLineEdit and type(style) is KestrelStyle and self._paint_canvas is not None
                and not self.paintingActive() and not self._embedded and
                not (self._buffer or self._preedit or self._caret_on or self._placeholder
                     or self._drop_position is not None)):
            self._scroll = 0.
            draw_empty_editor(style, self, self._paint_canvas, self._paint_dpr)
            return
        option = QStyleOptionFrame()
        type(self).initStyleOption(self, option)
        with QPainter(self) as painter:
            if self._frame and not self._embedded:
                style.drawPrimitive(QStyle.PE_PanelLineEdit, option, painter, self)
            style.drawPrimitive(EDITOR_CONTENTS, option, painter, self)
            if self._drop_position is not None:
                layout, area, x, y, _, _ = self._placement()
                left, top, _, height = layout.cursorRect(self._drop_position)
                option.rect = QRect(round(x + left), round(y + top), 1, round(height)).intersected(area)
                style.drawPrimitive(DROP_CARET, option, painter, self)

    def initStyleOption(self, option):
        """Fill a frame style option with the editor's current state."""
        if option is None:
            return
        option.initFrom(self)
        option.lineWidth = self.style().pixelMetric(QStyle.PM_DefaultFrameWidth, option, self) if self._frame else 0
        option.midLineWidth = 0
        if self._read_only:
            option.state |= QStyle.State_ReadOnly
        option.invalid = self._invalid or bool(self.property("invalid"))

    def sizeHint(self):
        """Return the preferred width and Kestrel control height."""
        metrics = self.fontMetrics()
        left, top, right, bottom = QLineEdit.getTextMargins(self)
        return self._qss_size(QSize(max(160, metrics.horizontalAdvance("M" * 15) + 2 * INPUT_PADDING) + left + right,
                                    max(CONTROL_HEIGHT, metrics.height() + 10) + top + bottom), add=True)

    def minimumSizeHint(self):
        """Allow a short, horizontally scrolling editor."""
        left, top, right, bottom = QLineEdit.getTextMargins(self)
        return self._qss_size(QSize(48 + left + right, max(CONTROL_HEIGHT, self.fontMetrics().height() + 10)
                                    + top + bottom), add=True)
