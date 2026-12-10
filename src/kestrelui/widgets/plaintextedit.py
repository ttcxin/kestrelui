"""A viewport-based editor for plain text and source code."""

from enum import IntEnum
from weakref import ref

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QMimeData, QPoint, QRect, QRectF as _QRectF, QSize, Qt, QTimer, Signal
from kestrelui.gui import QDrag, QPainter, QPalette, QTextCursor, QTextDocument, QTextDocumentFragment, QTextOption
from kestrelui.gui.accessible import QAccessible as _Accessible
from kestrelui.gui.accessible import QAccessibleTextCursorEvent, QAccessibleTextSelectionEvent

from . import _accessible_notify as _a11y

from ._lineedit_keys import command, printable
from ._textedit_view import _TextEditView
from .abstractscrollarea import QAbstractScrollArea
from .style import QStyleOption
from .style.kestrel._base import CONTROL_HEIGHT
from .style.kestrel._dnd import DROP_CARET
from .style.kestrel._textedit import TEXT_EDIT_CONTENTS, TEXT_EDIT_PANEL
from .widget import QWidget


class _TextEditor(_TextEditView, QAbstractScrollArea):
    """Shared implementation of the plain and rich text editors."""

    class LineWrapMode(IntEnum):
        """Choose between horizontal scrolling and viewport-width wrapping."""

        NoWrap = 0
        WidgetWidth = 1

    NoWrap, WidgetWidth = LineWrapMode
    textChanged = Signal()
    cursorPositionChanged = Signal()
    selectionChanged = Signal()
    blockCountChanged = Signal(int)
    updateRequest = Signal(QRect, int)
    modificationChanged = Signal(bool)
    undoAvailable = Signal(bool)
    redoAvailable = Signal(bool)
    copyAvailable = Signal(bool)
    _focus_ring_for_text_input = True
    _kestrel_focus_control = TEXT_EDIT_PANEL
    _plain_layout = True

    def __init__(self, text="", parent=None):
        if text is None or isinstance(text, QWidget):
            parent, text = text, ""
        super().__init__(parent)
        self._view_ref = ref(self)
        self._interaction_flags = Qt.TextEditorInteraction
        self._interaction_explicit = False
        self._read_only = self._overwrite = self._tab_focus = self._center_on_scroll = False
        self._background_visible = False
        self._placeholder = ""
        self._wrap_mode = self.WidgetWidth
        self._word_wrap = QTextOption.WrapAtWordBoundaryOrAnywhere
        self._fixed_width = 0
        self._extra = []
        self._editing_group = None
        self._cursor_state = (0, 0, 0)
        self._preedit = ""
        self._preedit_pos = 0
        self._preedit_caret = True
        self._caret_on = False
        self._cursor_width = 1
        self._layout_connections = ()
        self._drag_point = self._double_click = None
        self._text_drag_press = self._drop_cursor = None
        type(self).setAcceptDrops(self, True)
        self._dragged = False
        self._ime_pending = False
        self._input_hints = Qt.InputMethodHint(0)
        self._blink = QTimer(self)
        _signal(self._blink, "timeout").connect(self._blink_caret)
        self._drag_timer = QTimer(self)
        _signal(self._drag_timer, "timeout").connect(self._drag_scroll)
        self._init_view()
        self._palette_link = type(self).palette(self).color(QPalette.Link).rgba()
        type(self).setAttribute(self, Qt.WA_InputMethodEnabled)
        type(self).setDocument(self, None)
        if text:
            type(self).setPlainText(self, text)

    def _document_connections(self, document):
        return (
            (_signal(document, "contentsChange"), self._contents_change),
            (_signal(document, "contentsChanged"), self._doc_changed),
            (_signal(document, "blockCountChanged"), _signal(self, "blockCountChanged")),
            (_signal(document, "modificationChanged"), _signal(self, "modificationChanged")),
            (_signal(document, "undoAvailable"), _signal(self, "undoAvailable")),
            (_signal(document, "redoAvailable"), _signal(self, "redoAvailable")),
            (_signal(document, "documentLayoutChanged"), self._connect_document_layout),
        )

    def _connect_document_layout(self):
        for connection in self._layout_connections:
            connection._disconnect()
        layout = type(self._doc).documentLayout(self._doc)
        self._layout_connections = (
            _signal(layout, "update").connect(self._layout_changed),
            layout._connect_viewport_size(self._layout_viewport),
        )
        self._layout_changed()

    def print_(self, device):
        """Print the editor document, honoring selection and current-page requests."""
        from kestrelui.gui._documentprint import print_document

        print_document(type(self).document(self), device, type(self).textCursor(self))

    print = print_

    def document(self):
        """Return the document displayed by the editor."""
        return self._doc

    def setDocument(self, document):
        """Display a document, creating a fresh one when passed None."""
        old = getattr(self, "_doc", None)
        if old is not None and document is old:
            return
        old_count = old.blockCount() if old is not None else None
        old_flags = ((old.isUndoAvailable(), old.isRedoAvailable(), old.isModified())
                     if old is not None else (False, False, False))
        if old is not None:
            for signal, slot in self._document_connections(old):
                signal.disconnect(slot)
        owned = document is None
        self._doc = QTextDocument(self) if owned else document
        if owned and self._plain_layout:
            from . import QPlainTextDocumentLayout

            type(self._doc).setDocumentLayout(self._doc, QPlainTextDocumentLayout(self._doc))
        self._cursor = QTextCursor(self._doc)
        self._cursor._view = self._view_ref
        for signal, slot in self._document_connections(self._doc):
            signal.connect(slot)
        self._connect_document_layout()
        if owned:
            type(self._doc).setDefaultFont(self._doc, type(self).font(self))
        option = type(self._doc).defaultTextOption(self._doc)
        if option.tabStopDistance() <= 0.:
            option.setTabStopDistance(80.)
            type(self._doc).setDefaultTextOption(self._doc, option)
        self._word_wrap = option.wrapMode()
        self._set_document_wrap()
        self._extra.clear()
        self._clear_view_metrics()
        self._reset_view()
        if old is not None:
            if old_count != self._doc.blockCount():
                _signal(self, "blockCountChanged").emit(self._doc.blockCount())
            for signal, before, after in zip((_signal(self, "undoAvailable"), _signal(self, "redoAvailable"), _signal(self, "modificationChanged")), old_flags,
                                            (self._doc.isUndoAvailable(), self._doc.isRedoAvailable(), self._doc.isModified())):
                if before != after:
                    signal.emit(after)
            self._sync_cursor()
            _signal(self, "textChanged").emit()
            if old.parent() is self:
                old.deleteLater()

    def _contents_change(self, pos, removed, added):
        if _Accessible._active:
            change = getattr(self._doc, "_a11y_change", None)
            if change is not None:
                _a11y.text_change(self, *change, self._cursor.position())
        self._last_top = None
        if self._doc.blockCount() != self._known_count or (pos == 0 and added == self._doc.characterCount()):
            self._clear_view_metrics()
        else:
            block = self._doc.findBlock(min(pos, self._doc.characterCount() - 1))
            if block.isValid():
                self._visual_lines.set(block.blockNumber(), 1)
                for lines, _ in self._width_metrics.values():
                    lines.set(block.blockNumber(), 1)
            if self._wrap_mode != self.WidgetWidth:
                self._widest = 0.
                self._width_metrics = {key: (lines, 0.) for key, (lines, _) in self._width_metrics.items()}

    def _doc_changed(self):
        self._known_count = self._doc.blockCount()
        if self._width_key is None:
            self._layout_viewport()
        else:
            (horizontal, vertical), page = self._ranges_for_view(_class_method(type(self).viewport(self), "size")(), *self._top_location())
            if (horizontal[1] != type(self).horizontalScrollBar(self).maximum()
                    or vertical[1] != type(self).verticalScrollBar(self).maximum()):
                self._layout_viewport()
            else:
                self._scroll_page = page
                type(self).verticalScrollBar(self).setPageStep(_class_method(type(self).viewport(self), "height")() if self._doc._container_count else page)
                _signal(self, "updateRequest").emit(_class_method(type(self).viewport(self), "rect")(), 0)
        self._sync_cursor()
        _signal(self, "textChanged").emit()
        self._refresh()

    def _layout_changed(self, dirty=None):
        if dirty is not None and self._width_key is not None and self._width_key[-1] == type(self._doc).documentLayout(self._doc)._generation:
            _class_method(type(self).viewport(self), "update")()
            return
        self._clear_view_metrics()
        self._layout_viewport()
        _class_method(type(self).viewport(self), "update")()

    def _reset_view(self):
        self._known_count = type(self._doc).blockCount(self._doc)
        self._editing_group = None
        self._preedit = ""
        self._last_top = None
        _class_method(type(self).horizontalScrollBar(self), "setValue")(0)
        _class_method(type(self).verticalScrollBar(self), "setValue")(0)
        self._layout_viewport()
        self._refresh()

    def setPlainText(self, text):
        """Replace the document text, undo history and cursor."""
        self._preedit = ""
        self._doc.setPlainText(text)
        self._reset_view()

    def toPlainText(self):
        """Return the entire document as plain text."""
        return self._doc.toPlainText()

    def _append(self, fragment):
        cursor = QTextCursor(self._doc)
        cursor.movePosition(cursor.End)
        at_end = self._cursor.atEnd()
        cursor.beginEditBlock()
        try:
            if not self._doc.isEmpty():
                cursor.insertBlock()
            cursor.insertFragment(fragment)
        finally:
            cursor.endEditBlock()
        self._editing_group = None
        if at_end and type(self).hasFocus(self):
            type(self).ensureCursorVisible(self)

    def appendPlainText(self, text):
        """Append a plain-text paragraph."""
        self._append(QTextDocumentFragment.fromPlainText(text))

    def insertPlainText(self, text):
        """Insert text at the editor's caret or replace its selection."""
        self._execute(self._cursor.insertText, text)

    def textCursor(self):
        """Return a copy of the editor's current live cursor."""
        return QTextCursor(self._cursor)

    def setTextCursor(self, cursor):
        """Install a cursor from this editor's document."""
        if cursor.document() is not self._doc:
            return
        self._cursor = QTextCursor(cursor)
        self._cursor._view = self._view_ref
        self._editing_group = None
        self._preedit = ""
        self._sync_cursor()
        type(self).ensureCursorVisible(self)
        self._refresh()

    def moveCursor(self, operation, mode=QTextCursor.MoveAnchor):
        """Move the editor cursor and optionally keep the selection anchor."""
        cursor = type(self).textCursor(self)
        cursor.movePosition(operation, mode)
        type(self).setTextCursor(self, cursor)

    def _sync_cursor(self):
        cursor = self._cursor
        state = cursor.position(), cursor.selectionStart(), cursor.selectionEnd()
        previous, self._cursor_state = self._cursor_state, state
        if state[0] != previous[0]:
            if _Accessible._active:
                _Accessible.updateAccessibility(QAccessibleTextCursorEvent(self, state[0]))
            _signal(self, "cursorPositionChanged").emit()
        selected, old_selected = state[1] != state[2], previous[1] != previous[2]
        if selected != old_selected or selected and state[1:] != previous[1:]:
            if _Accessible._active:
                _Accessible.updateAccessibility(QAccessibleTextSelectionEvent(self, *(state[1:] if selected else (-1, -1))))
            _signal(self, "selectionChanged").emit()
        if selected != old_selected:
            _signal(self, "copyAvailable").emit(selected)
        self._sync_format()

    def _sync_format(self):
        pass

    def _execute(self, function, *args, group=None):
        cursor = self._cursor
        self._preedit = ""
        before = self._doc._revision
        joined = group is not None and self._editing_group == group and not cursor.hasSelection()
        if joined:
            cursor.joinPreviousEditBlock()
        try:
            function(*args)
        finally:
            if joined:
                cursor.endEditBlock()
        self._editing_group = group if self._doc._revision is not before else None
        self._sync_cursor()
        type(self).ensureCursorVisible(self)
        self._refresh()

    def lineWrapMode(self):
        """Return the editor's line wrapping mode."""
        return self._wrap_mode

    def setLineWrapMode(self, mode):
        """Change the editor's line wrapping mode."""
        mode = self.LineWrapMode(mode)
        if self._wrap_mode != mode:
            self._wrap_mode = mode
            self._set_document_wrap()
            self._layout_changed()

    def _set_document_wrap(self):
        option = type(self._doc).defaultTextOption(self._doc)
        mode = QTextOption.NoWrap if self._wrap_mode == self.NoWrap else self._word_wrap
        if option.wrapMode() != mode:
            option.setWrapMode(mode)
            self._doc.setDefaultTextOption(option)

    def wordWrapMode(self):
        """Return the paragraph word wrapping policy."""
        return self._word_wrap

    def setWordWrapMode(self, mode):
        """Set the paragraph word wrapping policy."""
        self._word_wrap = QTextOption.WrapMode(mode)
        self._set_document_wrap()


    def documentTitle(self):
        """Return the title stored in the current document."""
        return self._doc.metaInformation(QTextDocument.DocumentTitle)

    def setDocumentTitle(self, title):
        """Set the current document's title."""
        self._doc.setMetaInformation(QTextDocument.DocumentTitle, title)

    def textInteractionFlags(self):
        """Return the current text editing, selection and link policies."""
        return self._interaction_flags

    def setTextInteractionFlags(self, flags):
        """Apply the requested input and selection policy to this editor."""
        flags = Qt.TextInteractionFlags(flags)
        type(self).setReadOnly(self, not bool(flags & Qt.TextEditable))
        self._interaction_flags = flags
        self._interaction_explicit = True
        type(self).setFocusPolicy(self, Qt.StrongFocus if flags & (Qt.TextEditable | Qt.TextSelectableByKeyboard)
                            else Qt.ClickFocus if flags & Qt.TextSelectableByMouse else Qt.NoFocus)

    def isReadOnly(self):
        """Return whether user edits are disabled."""
        return self._read_only

    def setReadOnly(self, readOnly):
        """Enable or disable user edits while retaining navigation and copying."""
        if self._read_only != bool(readOnly):
            self._read_only = bool(readOnly)
            if self._read_only:
                self._interaction_flags &= ~Qt.TextEditable
            else:
                self._interaction_flags |= Qt.TextEditable
            self._preedit = ""
            type(self).setAttribute(self, Qt.WA_InputMethodEnabled, not self._read_only)
            self._refresh()
            self._request_update()
            if _Accessible._active:
                _a11y.state(self, readOnly=True, editable=True)

    def overwriteMode(self):
        """Return whether typing replaces the next grapheme."""
        return self._overwrite

    def setOverwriteMode(self, overwrite):
        """Switch between insertion and overwrite."""
        self._overwrite = bool(overwrite)
        self._refresh()

    def tabChangesFocus(self):
        """Return whether Tab leaves the editor."""
        return self._tab_focus

    def setTabChangesFocus(self, enable):
        """Choose whether Tab traverses focus or inserts a tab character."""
        self._tab_focus = bool(enable)

    def tabStopDistance(self):
        """Return the tab interval in logical pixels, defaulting to 80."""
        distance = self._doc.defaultTextOption().tabStopDistance()
        return distance if distance > 0 else 80.

    def setTabStopDistance(self, distance):
        """Set the tab interval in logical pixels."""
        option = self._doc.defaultTextOption()
        option.setTabStopDistance(max(1., float(distance)))
        self._doc.setDefaultTextOption(option)

    tabStopWidth = tabStopDistance
    setTabStopWidth = setTabStopDistance

    def placeholderText(self):
        """Return the text displayed while the editor is empty."""
        return self._placeholder

    def setPlaceholderText(self, text):
        """Set the empty-editor hint."""
        self._placeholder = str(text)
        _class_method(type(self).viewport(self), "update")()

    def blockCount(self):
        """Return the document's paragraph count."""
        return self._doc.blockCount()

    def cursorWidth(self):
        """Return the width of the insertion caret in logical pixels."""
        return self._cursor_width

    def setCursorWidth(self, width):
        """Set the width of the insertion caret. Zero hides it."""
        self._cursor_width = max(0, int(width))
        _class_method(type(self).viewport(self), "update")()

    def maximumBlockCount(self):
        """Return the maximum retained paragraph count."""
        return self._doc.maximumBlockCount()

    def setMaximumBlockCount(self, count):
        """Limit paragraph count and discard the oldest paragraphs."""
        self._doc.setMaximumBlockCount(count)

    def backgroundVisible(self):
        """Return whether the viewport is filled beyond the document."""
        return self._background_visible

    def setBackgroundVisible(self, visible):
        """Control whether the viewport is filled below the last paragraph."""
        self._background_visible = bool(visible)
        _class_method(type(self).viewport(self), "update")()

    def centerOnScroll(self):
        """Return whether cursor scrolling centers the caret."""
        return self._center_on_scroll

    def setCenterOnScroll(self, enabled):
        """Enable centered cursor scrolling and permit scrolling beyond the text."""
        self._center_on_scroll = bool(enabled)
        self._layout_viewport()

    def extraSelections(self):
        """Return copies of the additional display selections."""
        from .textedit import QTextEdit

        return [QTextEdit.ExtraSelection(item.cursor, item.format) for item in self._extra]

    def setExtraSelections(self, selections):
        """Show additional formatted ranges without changing the document."""
        from .textedit import QTextEdit

        self._extra = [QTextEdit.ExtraSelection(item.cursor, item.format) for item in selections]
        _class_method(type(self).viewport(self), "update")()

    def find(self, expression, options=QTextDocument.FindFlags(0)):
        """Select the next matching range and return whether a match was found."""
        cursor = self._doc.find(expression, self._cursor, options)
        if cursor.isNull():
            return False
        type(self).setTextCursor(self, cursor)
        return True

    def undo(self):
        """Undo one edit command in an editable document."""
        if not self._read_only:
            self._execute(self._doc.undo, self._cursor)

    def redo(self):
        """Redo one edit command in an editable document."""
        if not self._read_only:
            self._execute(self._doc.redo, self._cursor)

    def isUndoRedoEnabled(self):
        """Return whether the document stores undo history."""
        return self._doc.isUndoRedoEnabled()

    def setUndoRedoEnabled(self, enabled):
        """Enable or disable the document's undo history."""
        type(self._doc).setUndoRedoEnabled(self._doc, enabled)

    def cut(self):
        """Copy and remove the selection in an editable document."""
        if not self._read_only and self._cursor.hasSelection():
            type(self).copy(self)
            self._execute(self._cursor.removeSelectedText)

    def copy(self):
        """Copy selected text to the application clipboard."""
        if self._cursor.hasSelection():
            self._kestrel_app.clipboard().setMimeData(type(self).createMimeDataFromSelection(self))

    def canPaste(self):
        """Return whether clipboard text can be inserted."""
        return not self._read_only and type(self).canInsertFromMimeData(self, self._kestrel_app.clipboard().mimeData())

    def paste(self):
        """Insert clipboard content in an editable document."""
        if not self._read_only:
            type(self).insertFromMimeData(self, self._kestrel_app.clipboard().mimeData())

    def createMimeDataFromSelection(self):
        """Return the selected plain text as a MIME payload."""
        mime = QMimeData()
        if self._cursor.hasSelection():
            mime.setText(self._cursor.selection().toPlainText())
        return mime

    def canInsertFromMimeData(self, source):
        """Return whether the MIME payload contains insertable plain text."""
        return source.hasText() and bool(source.text())

    def insertFromMimeData(self, source):
        """Insert the plain-text portion of a MIME payload."""
        if source.hasText():
            type(self).insertPlainText(self, source.text())

    def selectAll(self):
        """Select the full document."""
        cursor = type(self).textCursor(self)
        cursor.select(cursor.Document)
        type(self).setTextCursor(self, cursor)

    def deselect(self):
        """Clear the editor selection while preserving the caret."""
        cursor = type(self).textCursor(self)
        cursor.clearSelection()
        type(self).setTextCursor(self, cursor)

    def clear(self):
        """Clear the text, selection and undo history."""
        type(self).setPlainText(self, "")

    def _zoom(self, amount):
        font = self._doc.defaultFont()
        if font.pixelSize() > 0:
            font.setPixelSize(max(1, round(font.pixelSize() + amount * 4 / 3)))
        else:
            font.setPointSizeF(max(1., font.pointSizeF() + amount))
        self._doc.setDefaultFont(font)
        type(self).ensureCursorVisible(self)

    def zoomIn(self, range=1):
        """Increase the displayed font size by the given point increment."""
        self._zoom(range)

    def zoomOut(self, range=1):
        """Decrease the displayed font size by the given point increment."""
        self._zoom(-range)

    def createStandardContextMenu(self, position=None):
        """Create the editing menu for the current selection and clipboard."""
        from .menu import QMenu

        menu = QMenu(self)
        menu._is_context_menu = True
        selected = self._cursor.hasSelection()
        if not self._read_only:
            menu.addAction("&Undo", _class_method(self, "undo")).setEnabled(self._doc.isUndoAvailable())
            menu.addAction("&Redo", _class_method(self, "redo")).setEnabled(self._doc.isRedoAvailable())
            menu.addSeparator()
            menu.addAction("Cu&t", _class_method(self, "cut")).setEnabled(selected)
        menu.addAction("&Copy", _class_method(self, "copy")).setEnabled(selected)
        if not self._read_only:
            menu.addAction("&Paste", _class_method(self, "paste")).setEnabled(type(self).canPaste(self))
            menu.addAction("&Delete", self._delete_selection).setEnabled(selected)
            menu.addSeparator()
        menu.addAction("Select &All", _class_method(self, "selectAll")).setEnabled(not self._doc.isEmpty())
        return menu

    def _delete_selection(self):
        if not self._read_only and self._cursor.hasSelection():
            self._execute(self._cursor.removeSelectedText)

    def contextMenuEvent(self, event):
        """Open the standard menu at the event's global position."""
        menu = type(self).createStandardContextMenu(self, _class_method(type(self).viewport(self), "mapFrom")(self, event.pos()))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def _refresh(self):
        self._caret_on = type(self).hasFocus(self)
        if self._caret_on:
            type(self._blink).start(self._blink, 530)
            if not self._read_only and not self._ime_pending:
                self._ime_pending = True
                QTimer.singleShot(0, self._update_ime)
        else:
            type(self._blink).stop(self._blink)
        _class_method(type(self).viewport(self), "update")()

    def _update_ime(self):
        self._ime_pending = False
        if not self._destroying and type(self).hasFocus(self):
            _class_method(type(self._kestrel_app).inputMethod(), "update")(Qt.ImCursorRectangle)

    def _blink_caret(self):
        self._caret_on = not self._caret_on
        _class_method(type(self).viewport(self), "update")(type(self).cursorRect(self))

    def focusInEvent(self, event):
        """Activate the caret and focused border."""
        self._refresh()
        self._request_update()

    def focusOutEvent(self, event):
        """End composition and stop blink and drag scrolling."""
        type(self._blink).stop(self._blink)
        type(self._drag_timer).stop(self._drag_timer)
        self._drag_point = None
        self._preedit = ""
        self._editing_group = None
        self._caret_on = False
        self._request_update()

    def event(self, event):
        """Route text keys before tab navigation and shortcut dispatch."""
        if hasattr(self, "_cursor"):
            kind = event.type()
            if kind == QEvent.ShortcutOverride and self._claims_key(event):
                event.accept()
                return True
            if (kind == QEvent.KeyPress and event.key() == Qt.Key_Tab and not self._tab_focus
                    and not self._read_only and not event.modifiers()):
                _virtual(self, "keyPressEvent")(event)
                return event.isAccepted()
            if kind == QEvent.FontChange:
                self._doc.setDefaultFont(type(self).font(self))
            if kind == QEvent.PaletteChange:
                self._palette_link = type(self).palette(self).color(QPalette.Link).rgba()
                _class_method(type(self).viewport(self), "update")()
            if kind == QEvent.DynamicPropertyChange:
                self._request_update()
        return super().event(event)

    def _claims_key(self, event):
        key = event.key()
        if key == Qt.Key_Tab:
            return not self._read_only and not self._tab_focus and not event.modifiers()
        if self._read_only and printable(event):
            return False
        return bool(command(event) or printable(event) or key in (
            Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Return, Qt.Key_Enter,
            Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End, Qt.Key_Insert))

    def _move_key(self, operation, mark=False, steps=1):
        cursor = type(self).textCursor(self)
        if not mark and cursor.hasSelection() and operation in (cursor.Left, cursor.Right):
            block = cursor.block()
            geom = cursor._paragraph_geometry(block)
            reverse = geom.lines[geom.engine.lineForIndex(cursor.positionInBlock())].is_rtl
            low = (operation == cursor.Left) != reverse
            cursor.setPosition(cursor.selectionStart() if low else cursor.selectionEnd())
        else:
            cursor.movePosition(operation, cursor.KeepAnchor if mark else cursor.MoveAnchor, steps)
        type(self).setTextCursor(self, cursor)

    def _delete_to(self, operation):
        if not self._cursor.hasSelection() and operation in (self._cursor.PreviousCharacter, self._cursor.NextCharacter):
            if operation == self._cursor.PreviousCharacter:
                self._cursor.deletePreviousChar()
            else:
                self._cursor.deleteChar()
            return
        if not self._cursor.hasSelection():
            self._cursor.movePosition(operation, self._cursor.KeepAnchor)
        self._cursor.removeSelectedText()

    def _type(self, text):
        if self._overwrite and not self._cursor.hasSelection() and not self._cursor.atBlockEnd():
            cursor = self._cursor
            cursor.movePosition(cursor.NextCharacter, cursor.KeepAnchor)
        self._cursor.insertText(text)

    def keyPressEvent(self, event):
        """Handle editing, Unicode navigation, shortcuts and line scrolling."""
        key, mods = event.key(), event.modifiers()
        if self._interaction_explicit and not self._interaction_flags & (
                Qt.TextEditable | Qt.TextSelectableByKeyboard | Qt.LinksAccessibleByKeyboard):
            return super().keyPressEvent(event)
        shift = bool(mods & Qt.ShiftModifier)
        ctrl = bool(mods & Qt.ControlModifier)
        action = command(event)
        cursor = self._cursor
        if key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown):
            forward = key in (Qt.Key_Down, Qt.Key_PageDown)
            if ctrl and not shift and key in (Qt.Key_Up, Qt.Key_Down):
                self._editing_group = None
                self._set_top(type(self).verticalScrollBar(self).value() + (1 if forward else -1))
            else:
                steps = max(1, self._scroll_page - 1) if key in (Qt.Key_PageUp, Qt.Key_PageDown) else 1
                self._move_key(cursor.Down if forward else cursor.Up, shift, steps)
        elif key in (Qt.Key_Home, Qt.Key_End):
            self._move_key((cursor.End if ctrl else cursor.EndOfLine) if key == Qt.Key_End
                           else (cursor.Start if ctrl else cursor.StartOfLine), shift)
        elif key == Qt.Key_Insert and not mods and not self._read_only:
            type(self).setOverwriteMode(self, not self._overwrite)
        elif action:
            method, args = action
            moves = {
                "cursorForward": cursor.Right, "cursorBackward": cursor.Left,
                "cursorWordForward": cursor.WordRight, "cursorWordBackward": cursor.WordLeft,
                "home": cursor.StartOfLine, "end": cursor.EndOfLine,
            }
            deletions = {
                "_delete_word_backward": cursor.PreviousWord, "_delete_word_forward": cursor.NextWord,
                "_delete_to_end": cursor.EndOfLine,
            }
            if method in moves:
                self._move_key(moves[method], *args)
            elif method in ("copy", "selectAll", "deselect", "cut", "paste", "undo", "redo"):
                getattr(type(self), method)(self)
            elif not self._read_only:
                if method == "backspace":
                    self._execute(cursor.deletePreviousChar, group="backspace")
                elif method == "del_":
                    self._execute(cursor.deleteChar, group="delete")
                elif method == "_delete_line":
                    def delete_line():
                        cursor.select(cursor.BlockUnderCursor)
                        cursor.removeSelectedText()
                    self._execute(delete_line)
                elif method in deletions:
                    self._execute(self._delete_to, deletions[method])
        elif key in (Qt.Key_Return, Qt.Key_Enter) and not self._read_only:
            if shift and not ctrl:
                self._execute(cursor.insertText, "\u2028")
            else:
                self._execute(cursor.insertBlock)
        elif key == Qt.Key_Tab and not self._read_only and not self._tab_focus and not mods:
            self._execute(self._type, "\t", group="typing")
        elif printable(event) and not self._read_only:
            self._execute(self._type, event.text(), group="typing")
        else:
            event.ignore()
            return
        event.accept()

    def viewportEvent(self, event):
        """Route viewport mouse input and paint through the editor."""
        kind = event.type()
        if kind == QEvent.Paint:
            option = QStyleOption()
            option.initFrom(self)
            option.rect = _class_method(type(self).viewport(self), "rect")()
            context = None
            if isinstance(self, QPlainTextEdit) and type(self).getPaintContext is not QPlainTextEdit.getPaintContext:
                context = type(self).getPaintContext(self)
                option.palette = context.palette
                option._editor_paint_context = context
            with QPainter(type(self).viewport(self)) as painter:
                if context is not None and not context.clip.isEmpty():
                    painter.setClipRect(context.clip, Qt.IntersectClip)
                _virtual(type(self).style(self), "drawPrimitive")(TEXT_EDIT_CONTENTS, option, painter, self)
                if self._drop_cursor is not None:
                    caret = type(self).cursorRect(self, self._drop_cursor)
                    caret.setWidth(1)
                    option.rect = caret
                    type(self).style(self).drawPrimitive(DROP_CARET, option, painter, self)
            return True
        if kind == QEvent.MouseButtonPress:
            self._mouse_press(event)
        elif kind == QEvent.MouseButtonDblClick:
            self._mouse_double(event)
        elif kind == QEvent.MouseMove:
            self._mouse_move(event)
        elif kind == QEvent.MouseButtonRelease:
            self._mouse_release(event)
        elif kind == QEvent.Leave:
            self._pointer_moved("")
            return False
        else:
            return super().viewportEvent(event)
        return event.isAccepted()

    def _mouse_press(self, event):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        self._dragged = False
        self._press_point = event.pos()
        if self._interaction_explicit and not self._interaction_flags & (Qt.TextEditable | Qt.TextSelectableByMouse):
            event.setAccepted(bool(self._interaction_flags & Qt.LinksAccessibleByMouse))
            return
        point = event.pos()
        cursor = type(self).cursorForPosition(self, point)
        previous, self._double_click = self._double_click, None
        if (previous is not None and self._kestrel_app._clock() - previous[0] <= self._kestrel_app.doubleClickInterval() / 1000
                and (point - previous[1]).manhattanLength() <= self._kestrel_app._double_click_distance):
            cursor.select(cursor.BlockUnderCursor)
            self._dragged = True
        elif (not event.modifiers() & Qt.ShiftModifier and self._cursor.hasSelection()
              and self._cursor.selectionStart() <= cursor.position() < self._cursor.selectionEnd()):
            self._text_drag_press = point
            self._drag_point = point
            event.accept()
            return
        elif event.modifiers() & Qt.ShiftModifier:
            position = cursor.position()
            cursor = type(self).textCursor(self)
            cursor.setPosition(position, cursor.KeepAnchor)
        type(self).setTextCursor(self, cursor)
        self._drag_point = point
        event.accept()

    def _mouse_double(self, event):
        if event.button() != Qt.LeftButton or (self._interaction_explicit and
                not self._interaction_flags & (Qt.TextEditable | Qt.TextSelectableByMouse)):
            event.ignore()
            return
        cursor = type(self).cursorForPosition(self, event.pos())
        cursor.select(cursor.WordUnderCursor)
        type(self).setTextCursor(self, cursor)
        self._double_click = self._kestrel_app._clock(), event.pos()
        self._dragged = True
        self._drag_point = None
        event.accept()

    def _mouse_move(self, event):
        if event.buttons() & Qt.LeftButton and self._text_drag_press is not None:
            if (event.pos() - self._text_drag_press).manhattanLength() >= self._kestrel_app.startDragDistance():
                self._text_drag_press = self._drag_point = None
                self._drag_timer.stop()
                self._start_text_drag()
            event.accept()
        elif event.buttons() & Qt.LeftButton and self._drag_point is not None:
            self._drag_point = event.pos()
            self._dragged = True
            self._drag_scroll()
            if not _class_method(type(self).viewport(self), "rect")().contains(event.pos()):
                if not self._drag_timer.isActive():
                    self._drag_timer.start(40)
            else:
                type(self._drag_timer).stop(self._drag_timer)
            event.accept()
        else:
            self._pointer_moved(self._link_at(event.pos()))
            event.ignore()

    def _drag_scroll(self):
        point = self._drag_point
        if point is None:
            return
        view = _class_method(type(self).viewport(self), "rect")()
        if point.y() < 0 or point.y() > view.bottom():
            direction = -1 if point.y() < 0 else 1
            self._set_top(type(self).verticalScrollBar(self).value() + direction)
        if point.x() < 0 or point.x() > view.right():
            bar = type(self).horizontalScrollBar(self)
            bar.setValue(bar.value() + (-1 if point.x() < 0 else 1) * max(1, bar.singleStep()))
        point = QPoint(max(0, min(view.right(), point.x())), max(0, min(view.bottom(), point.y())))
        cursor = type(self).textCursor(self)
        cursor.setPosition(type(self).cursorForPosition(self, point).position(), cursor.KeepAnchor)
        self._cursor = cursor
        self._sync_cursor()
        self._refresh()

    def _mouse_release(self, event):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        type(self._drag_timer).stop(self._drag_timer)
        if self._text_drag_press is not None:
            self._text_drag_press = None
            type(self).setTextCursor(self, type(self).cursorForPosition(self, event.pos()))
        if self._drag_point is not None and not self._dragged and hasattr(self, "_press_point"):
            href = self._link_at(event.pos())
            if href and self._link_at(self._press_point) == href:
                self._activate_link(href)
        self._drag_point = None
        event.accept()

    def _start_text_drag(self):
        cursor = type(self).textCursor(self)
        document = self._doc
        fragment = cursor.selectedText()
        drag = QDrag(self)
        drag.setMimeData(type(self).createMimeDataFromSelection(self))
        actions = Qt.CopyAction if self._read_only else Qt.CopyAction | Qt.MoveAction
        try:
            result = drag.exec(actions, Qt.MoveAction)
            if (result == Qt.MoveAction and drag.target() not in (self, type(self).viewport(self)) and self._doc is document
                    and cursor.selectedText() == fragment and not self._read_only):
                type(self).setTextCursor(self, cursor)
                self._execute(self._cursor.removeSelectedText)
        finally:
            drag.deleteLater()

    def setAcceptDrops(self, enabled):
        """Set drag and drop acceptance on the editor and its viewport."""
        super().setAcceptDrops(enabled)
        _class_method(type(self).viewport(self), "setAcceptDrops")(enabled)

    def setupViewport(self, viewport):
        """Set drop acceptance on a replacement viewport."""
        super().setupViewport(viewport)
        viewport.setAcceptDrops(type(self).acceptDrops(self))

    def _drop_point(self, event):
        if getattr(event, "_receiver", None) is type(self).viewport(self):
            return event.pos()
        return _class_method(type(self).viewport(self), "mapFrom")(self, event.pos())

    def dragEnterEvent(self, event):
        """Accept MIME data supported by this writable editor."""
        _virtual(self, "dragMoveEvent")(event)

    def dragMoveEvent(self, event):
        """Place the drop caret at the hovered text position."""
        if self._read_only or not type(self).canInsertFromMimeData(self, event.mimeData()):
            _virtual(self, "dragLeaveEvent")(event)
            event.ignore()
            return
        self._drop_cursor = type(self).cursorForPosition(self, self._drop_point(event))
        _class_method(type(self).viewport(self), "update")()
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        """Clear the drop caret from the viewport."""
        self._drop_cursor = None
        _class_method(type(self).viewport(self), "update")()

    def dropEvent(self, event):
        """Insert data at the pointer, grouping a local move as one edit."""
        _virtual(self, "dragLeaveEvent")(event)
        mime = event.mimeData()
        if self._read_only or not type(self).canInsertFromMimeData(self, mime):
            event.ignore()
            return
        point = self._drop_point(event)
        position = type(self).cursorForPosition(self, point).position()
        cursor = type(self).textCursor(self)
        moving = event.source() is self and event.dropAction() == Qt.MoveAction and cursor.hasSelection()
        if moving and cursor.selectionStart() <= position <= cursor.selectionEnd():
            event.acceptProposedAction()
            return
        cursor.beginEditBlock()
        try:
            if moving:
                if position > cursor.selectionEnd():
                    position -= cursor.selectionEnd() - cursor.selectionStart()
                cursor.removeSelectedText()
            cursor.setPosition(position)
            type(self).setTextCursor(self, cursor)
            type(self).insertFromMimeData(self, mime)
        finally:
            cursor.endEditBlock()
        event.accept()

    def _link_at(self, point):
        return ""

    def _pointer_moved(self, href):
        pass

    def _activate_link(self, href):
        pass

    def inputMethodHints(self):
        """Return the input method hints passed to the platform."""
        return self._input_hints

    def setInputMethodHints(self, hints):
        """Set input method hints for this editor."""
        self._input_hints = Qt.InputMethodHint(hints)

    def inputMethodEvent(self, event):
        """Display inline preedit and apply an IME commit or replacement."""
        if self._read_only:
            event.ignore()
            return
        if event.commitString() or event.replacementLength():
            cursor = self._cursor
            if event.replacementStart() or event.replacementLength():
                end = self._doc.characterCount() - 1
                start = max(0, min(end, cursor.position() + event.replacementStart()))
                cursor.setPosition(start)
                cursor.setPosition(min(end, start + event.replacementLength()), cursor.KeepAnchor)
            self._execute(cursor.insertText, event.commitString(), group="typing")
        self._preedit = event.preeditString()
        self._preedit_pos = len(self._preedit)
        self._preedit_caret = True
        for attribute in event.attributes():
            if attribute.type == event.Cursor:
                self._preedit_pos = max(0, min(len(self._preedit), attribute.start))
                self._preedit_caret = bool(attribute.length)
        type(self).ensureCursorVisible(self)
        self._refresh()
        event.accept()

    def inputMethodQuery(self, query):
        """Return caret geometry and the current paragraph's IME context."""
        if query == Qt.ImCursorRectangle:
            cursor = type(self).cursorRect(self)
            bounds = _class_method(type(self).viewport(self), "rect")()
            point = QPoint(max(0, min(bounds.right(), cursor.x())),
                           max(0, min(bounds.bottom(), cursor.y())))
            return QRect(_class_method(type(self).viewport(self), "mapTo")(self, point),
                         QSize(1, min(cursor.height(), max(1, bounds.height() - point.y()))))
        cursor = self._cursor
        block = cursor.block()
        return {
            Qt.ImEnabled: not self._read_only, Qt.ImSurroundingText: block.text(),
            Qt.ImCursorPosition: cursor.positionInBlock(),
            Qt.ImAnchorPosition: max(0, min(block.length() - 1, cursor.anchor() - block.position())),
            Qt.ImAbsolutePosition: cursor.position(), Qt.ImCurrentSelection: cursor.selectedText(),
            Qt.ImHints: self._input_hints, Qt.ImFont: cursor.charFormat()._font(self._doc.defaultFont()),
        }.get(query)

    def paintEvent(self, event):
        """Paint the full-geometry input panel through the current style."""
        option = QStyleOption()
        option.initFrom(self)
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(TEXT_EDIT_PANEL, option, painter, self)

    def sizeHint(self):
        """Return a preferred size for a multiline editor."""
        return self._qss_size(QSize(256, 192), add=True)

    def minimumSizeHint(self):
        """Return a compact usable editor size."""
        return self._qss_size(QSize(48, max(CONTROL_HEIGHT, type(self).fontMetrics(self).height() + 10)), add=True)


class QPlainTextEdit(_TextEditor):
    """Edit plain text in a clipped, lazily laid out scroll-area viewport."""

    def anchorAt(self, pos):
        """Return the anchor under a point in viewport coordinates."""
        pos = QPoint(pos)
        cursor = type(self).cursorForPosition(self, pos)
        rect = type(self).cursorRect(self, cursor)
        if not rect.top() <= pos.y() <= rect.bottom():
            return ""
        if pos.x() < rect.left() and cursor.positionInBlock() > 0:
            cursor.movePosition(QTextCursor.PreviousCharacter)
        return cursor.charFormat().anchorHref()

    def appendHtml(self, html):
        """Append a paragraph parsed from supported HTML markup."""
        self._append(QTextDocumentFragment.fromHtml(html))

    def currentCharFormat(self):
        """Return the character format at the caret or selection."""
        return self._cursor.charFormat()

    def setCurrentCharFormat(self, format):
        """Replace the selected text or future insertion format."""
        self._execute(self._cursor.setCharFormat, format)

    def mergeCurrentCharFormat(self, modifier):
        """Merge character properties into the selection or insertion format."""
        self._execute(self._cursor.mergeCharFormat, modifier)

    def getPaintContext(self):
        """Return the document painting context for the visible editor."""
        layout = self._doc.documentLayout()
        caret = self._cursor.position() if type(self).hasFocus(self) and not type(self).isReadOnly(self) else -1
        context = layout.PaintContext(palette=type(self).palette(self), cursorPosition=caret,
                                      clip=_QRectF(_class_method(type(self).viewport(self), "rect")()))
        context.selections = list(self._extra)
        return context

    def loadResource(self, type, name):
        """Resolve a resource through this editor's document."""
        return self._doc.resource(type, name)
