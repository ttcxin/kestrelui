"""Editable rich text graphics item using the shared document and cursor."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QCoreApplication, QPointF, QRectF, Qt, Signal
from kestrelui.gui import QColor, QFont, QKeySequence, QPalette, QTextCursor, QTextDocument

from .effects import _paint_with_opacity
from .item import QGraphicsItem, QGraphicsObject


class QGraphicsTextItem(QGraphicsObject):
    """Display a QTextDocument and optionally edit or follow its links in place."""

    Type = 8
    linkActivated = Signal(str)
    linkHovered = Signal(str)

    def __init__(self, text="", parent=None):
        if isinstance(text, QGraphicsItem) or text is None:
            parent, text = text, ""
        super().__init__(parent)
        self._document = QTextDocument(str(text), self)
        self._cursor = QTextCursor(self._document)
        self._text_flags = Qt.NoTextInteraction
        self._color = QColor(Qt.black)
        self._hovered_link = self._pressed_link = ""
        self._open_links = False
        self._mouse_selecting = False
        _signal(self._document, "contentsChanged").connect(self._content_changed)

    def _content_changed(self):
        type(self).prepareGeometryChange(self)

    def document(self):
        """Return the QTextDocument rendered by this item."""
        return self._document

    def setDocument(self, document):
        """Use a different document as the item's contents."""
        if document is self._document:
            return
        self._document.contentsChanged.disconnect(self._content_changed)
        type(self).prepareGeometryChange(self)
        self._document = QTextDocument(parent=self) if document is None else document
        self._cursor = QTextCursor(self._document)
        self._document.contentsChanged.connect(self._content_changed)

    def setPlainText(self, text):
        """Replace the document with plain text."""
        self._document.setPlainText(text)

    def toPlainText(self):
        """Return the text without formatting."""
        return self._document.toPlainText()

    def setHtml(self, html):
        """Replace the document with supported HTML rich text."""
        self._document.setHtml(html)

    def toHtml(self):
        """Return the rich text as HTML."""
        return self._document.toHtml()

    def font(self):
        """Return the document's default font."""
        return self._document.defaultFont()

    def setFont(self, font):
        """Change the default document font."""
        type(self).prepareGeometryChange(self)
        self._document.setDefaultFont(QFont(font))

    def textWidth(self):
        """Return the width constraint, or minus one for natural width."""
        return self._document.textWidth()

    def setTextWidth(self, width):
        """Set the document's wrapping width."""
        type(self).prepareGeometryChange(self)
        self._document.setTextWidth(width)

    def adjustSize(self):
        """Use the document's natural, unconstrained size."""
        type(self).setTextWidth(self, -1)

    def defaultTextColor(self):
        """Return the fallback color for runs without explicit formatting."""
        return QColor(self._color)

    def setDefaultTextColor(self, color):
        """Set the fallback color for document text."""
        self._color = QColor(color)
        type(self).update(self)

    def textInteractionFlags(self):
        """Return the enabled editing, selection, and hyperlink interactions."""
        return self._text_flags

    def setTextInteractionFlags(self, flags):
        """Enable the requested text interactions and associated focus."""
        self._text_flags = Qt.TextInteractionFlags(flags)
        type(self).setFlag(self, self.ItemIsFocusable, bool(flags))
        type(self).setFlag(self, self.ItemAcceptsInputMethod, bool(flags & Qt.TextEditable))
        type(self).setAcceptHoverEvents(self, bool(flags & Qt.LinksAccessibleByMouse))

    def textCursor(self):
        """Return a copy of the current cursor and selection."""
        return QTextCursor(self._cursor)

    def setTextCursor(self, cursor):
        """Replace the cursor with one from this item's document."""
        if cursor.document() is self._document:
            self._cursor = QTextCursor(cursor)
            type(self).update(self)

    def openExternalLinks(self):
        """Return whether activated links open through the desktop service."""
        return self._open_links

    def setOpenExternalLinks(self, enabled):
        """Choose desktop link opening instead of linkActivated emissions."""
        self._open_links = bool(enabled)

    def boundingRect(self):
        """Return the current document bounds including its margins."""
        return QRectF(QPointF(), type(self._document).size(self._document))

    def _rows(self, link_color=None):
        document = self._document
        layout = type(document).documentLayout(document)
        y = x = type(document).documentMargin(document)
        for record in document._records:
            if record.visible:
                geometry = layout._geometry(record, layout._width(), link_color=link_color)
                yield record, geometry, x, y
                y += geometry.height

    def _position_at(self, point):
        document = self._document
        position = 0
        for record, geometry, x, y in self._rows():
            offset = geometry.engine.hitTest(point.x() - x - geometry.left, point.y() - y - geometry.top)
            position = document._positions.start(record.number) + offset
            if point.y() < y + geometry.height:
                break
        return position

    def _link_at(self, point):
        for record, geometry, x, y in self._rows():
            if not y <= point.y() < y + geometry.height:
                continue
            px, py = point.x() - x - geometry.left, point.y() - y - geometry.top
            for run in record.data.runs:
                href = run.format.anchorHref()
                if href and any(left <= px < left + width and top <= py < top + height
                                for left, top, width, height in geometry.engine.selectionRects(run.start, run.end)):
                    return href
            break
        return ""

    def paint(self, painter, option, widget=None):
        """Render rich text, the current selection, and an editing caret."""
        _paint_with_opacity(painter, lambda target: self._paint_document(target, option))

    def _paint_document(self, painter, option):
        cursor = self._cursor
        caret = type(self).hasFocus(self) and self._text_flags & Qt.TextEditable
        palette = option.palette
        link_color = palette.color(QPalette.Link).rgba()
        ink = self._color.rgba()
        selection = palette.color(QPalette.Highlight)
        selection.setAlphaF(.28)
        for record, geometry, x, y in self._rows(link_color):
            start = self._document._positions.start(record.number)
            left = cursor.selectionStart() - start
            right = cursor.selectionEnd() - start
            overlays = ()
            if left < right and left < len(record.data.text) and right > 0:
                overlays = [(QRectF(x + geometry.left + l, y + geometry.top + t, w, h), selection)
                            for l, t, w, h in geometry.engine.selectionRects(max(0, left), right)]
            geometry.draw(painter, x, y, ink, overlays=overlays)
            if caret and record.number == cursor.blockNumber():
                l, t, _, h = geometry.engine.cursorRect(cursor.positionInBlock())
                painter.fillRect(QRectF(x + geometry.left + l, y + geometry.top + t, 1, h), self._color)
        if type(self).isSelected(self):
            from ..style.kestrel._graphics import draw_selection
            draw_selection(painter, option, _virtual(self, "boundingRect")())

    def mousePressEvent(self, event):
        """Place the cursor or remember a link for activation on release."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        if self._text_flags & Qt.LinksAccessibleByMouse:
            self._pressed_link = self._link_at(event.pos())
        self._mouse_selecting = bool(self._text_flags & Qt.TextSelectableByMouse)
        if self._mouse_selecting:
            mode = QTextCursor.KeepAnchor if event.modifiers() & Qt.ShiftModifier else QTextCursor.MoveAnchor
            self._cursor.setPosition(self._position_at(event.pos()), mode)
            type(self).update(self)
        elif not self._pressed_link:
            return super().mousePressEvent(event)
        event.accept()

    def mouseMoveEvent(self, event):
        """Extend the editing selection as the mouse moves."""
        if self._mouse_selecting:
            self._cursor.setPosition(self._position_at(event.pos()), QTextCursor.KeepAnchor)
            type(self).update(self)
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """Finish selecting text and activate a clicked hyperlink."""
        if self._pressed_link and self._pressed_link == self._link_at(event.pos()):
            self._activate_link(self._pressed_link)
        self._pressed_link = ""
        self._mouse_selecting = False
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Select the word under the cursor during editing."""
        _virtual(self, "mousePressEvent")(event)
        if self._mouse_selecting:
            self._cursor.select(QTextCursor.WordUnderCursor)
            type(self).update(self)

    def _activate_link(self, link):
        if self._open_links:
            from kestrelui.core import QUrl
            from kestrelui.gui import QDesktopServices
            QDesktopServices.openUrl(QUrl(link))
        else:
            _signal(self, "linkActivated").emit(link)

    def _set_hover_link(self, link):
        if self._hovered_link != link:
            self._hovered_link = link
            _signal(self, "linkHovered").emit(link)

    def hoverEnterEvent(self, event):
        """Report the hyperlink under the entering pointer."""
        _virtual(self, "hoverMoveEvent")(event)

    def hoverMoveEvent(self, event):
        """Emit linkHovered when crossing a hyperlink boundary."""
        self._set_hover_link(self._link_at(event.pos()))

    def hoverLeaveEvent(self, event):
        """Clear the hovered hyperlink."""
        self._set_hover_link("")


    def tabChangesFocus(self):
        """Return whether Tab moves focus instead of inserting a tab."""
        return getattr(self, "_tab_changes_focus", False)

    def setTabChangesFocus(self, enabled):
        """Choose how the editable text item handles Tab."""
        self._tab_changes_focus = bool(enabled)

    def inputMethodQuery(self, query):
        """Report the text cursor and document context for an input method."""
        cursor = self._cursor
        if query == Qt.ImSurroundingText:
            return cursor.block().text()
        if query == Qt.ImCursorPosition:
            return cursor.positionInBlock()
        if query == Qt.ImAnchorPosition:
            return cursor.anchor() - cursor.block().position()
        if query == Qt.ImCurrentSelection:
            return cursor.selectedText()
        if query == Qt.ImCursorRectangle:
            for record, geometry, x, y in self._rows():
                if record.number == cursor.blockNumber():
                    l, t, w, h = geometry.engine.cursorRect(cursor.positionInBlock())
                    return QRectF(x + geometry.left + l, y + geometry.top + t, max(w, 1), h)
        return super().inputMethodQuery(query)

    def inputMethodEvent(self, event):
        """Insert committed input-method text at the document cursor."""
        if self._text_flags & Qt.TextEditable and event.commitString():
            if event.replacementLength():
                position = self._cursor.position() + event.replacementStart()
                self._cursor.setPosition(max(0, position))
                self._cursor.setPosition(max(0, position + event.replacementLength()), QTextCursor.KeepAnchor)
            self._cursor.insertText(event.commitString())
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        """Handle editing, keyboard selection, and cursor navigation."""
        cursor = self._cursor
        flags, key = self._text_flags, event.key()
        editable = bool(flags & Qt.TextEditable)
        selectable = bool(flags & Qt.TextSelectableByKeyboard)
        control = bool(event.modifiers() & Qt.ControlModifier)
        mode = QTextCursor.KeepAnchor if selectable and event.modifiers() & Qt.ShiftModifier else QTextCursor.MoveAnchor
        navigation = {
            Qt.Key_Left: QTextCursor.PreviousWord if control else QTextCursor.Left,
            Qt.Key_Right: QTextCursor.NextWord if control else QTextCursor.Right,
            Qt.Key_Up: QTextCursor.Up, Qt.Key_Down: QTextCursor.Down,
            Qt.Key_Home: QTextCursor.Start if control else QTextCursor.StartOfLine,
            Qt.Key_End: QTextCursor.End if control else QTextCursor.EndOfLine,
        }
        app = QCoreApplication.instance()
        if key in navigation and (editable or selectable):
            cursor.movePosition(navigation[key], mode)
        elif selectable and event.matches(QKeySequence.SelectAll):
            cursor.select(QTextCursor.Document)
        elif (editable or selectable) and app is not None and event.matches(QKeySequence.Copy):
            if cursor.hasSelection():
                app.clipboard().setText(cursor.selection().toPlainText())
        elif flags & Qt.LinksAccessibleByKeyboard and key in (Qt.Key_Return, Qt.Key_Enter) and cursor.charFormat().anchorHref():
            self._activate_link(cursor.charFormat().anchorHref())
        elif not editable:
            return super().keyPressEvent(event)
        elif event.matches(QKeySequence.Undo):
            self._document.undo(cursor)
        elif event.matches(QKeySequence.Redo):
            self._document.redo(cursor)
        elif app is not None and event.matches(QKeySequence.Paste):
            cursor.insertText(app.clipboard().text())
        elif app is not None and event.matches(QKeySequence.Cut):
            if cursor.hasSelection():
                app.clipboard().setText(cursor.selection().toPlainText())
                cursor.removeSelectedText()
        elif key == Qt.Key_Backspace:
            cursor.deletePreviousChar()
        elif key == Qt.Key_Delete:
            cursor.deleteChar()
        elif key == Qt.Key_Tab and not type(self).tabChangesFocus(self) and not control:
            cursor.insertText("\t")
        elif key in (Qt.Key_Return, Qt.Key_Enter):
            cursor.insertBlock()
        elif not control and event.text() and event.text().isprintable():
            cursor.insertText(event.text())
        else:
            return super().keyPressEvent(event)
        event.accept()
        type(self).update(self)
