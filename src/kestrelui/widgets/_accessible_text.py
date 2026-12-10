"""Accessible editor operations backed by the existing text layout and cursor."""

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QRect, QRectF
from kestrelui.gui.accessible import QAccessible as A, QAccessibleEditableTextInterface, QAccessibleTextInterface

from ._accessible import QAccessibleWidget, _buddy_labels, _label_text, _screen_rect
from .lineedit import QLineEdit


class _TextWidget(QAccessibleWidget, QAccessibleTextInterface, QAccessibleEditableTextInterface):
    def _plain_text(self):
        w = self.widget()
        if not isinstance(w, QLineEdit):
            return w.toPlainText()
        if w.echoMode() == w.NoEcho:
            return ""
        return w.text() if w.echoMode() == w.Normal else w._password_character() * len(w.text())

    def text(self, kind, endOffset=None):
        if endOffset is not None:
            return self._plain_text()[max(0, kind): None if endOffset < 0 else endOffset]
        if kind == A.Value:
            return self._plain_text()
        if kind == A.Name and isinstance(self.widget(), QLineEdit) and self.widget().echoMode() != QLineEdit.Normal:
            w = self.widget()
            labels = _buddy_labels(w)
            return w.accessibleName() or (_label_text(labels[0]) if labels else "") or w.toolTip()
        return super().text(kind)

    def interface_cast(self, kind):
        if kind == A.EditableTextInterface and self.widget().isReadOnly():
            return None
        return super().interface_cast(kind)

    def state(self):
        state = super().state()
        w = self.widget()
        if w is not None:
            state.multiLine = not isinstance(w, QLineEdit)
            state.passwordEdit = not state.multiLine and w.echoMode() != w.Normal
            state.selectableText = True
        return state

    def setText(self, kind, text):
        if kind == A.Value:
            self.replaceText(0, self.characterCount(), text)
        else:
            super().setText(kind, text)

    def characterCount(self):
        w = self.widget()
        if isinstance(w, QLineEdit):
            return len(w.text()) if w.echoMode() != w.NoEcho else 0
        return w.document().characterCount() - 1

    def cursorPosition(self):
        w = self.widget()
        if isinstance(w, QLineEdit):
            return min(w.cursorPosition(), self.characterCount())
        return w.textCursor().position()

    def setCursorPosition(self, position):
        w = self.widget()
        position = max(0, min(self.characterCount(), position))
        if isinstance(w, QLineEdit):
            w.setCursorPosition(position)
        else:
            cursor = w.textCursor()
            cursor.setPosition(position)
            w.setTextCursor(cursor)

    def selectionCount(self):
        return int(self.selection(0) != (-1, -1))

    def selection(self, selectionIndex):
        if selectionIndex != 0:
            return -1, -1
        w = self.widget()
        if isinstance(w, QLineEdit):
            return (w.selectionStart(), w.selectionEnd()) if self.characterCount() and w.hasSelectedText() else (-1, -1)
        cursor = w.textCursor()
        return (cursor.selectionStart(), cursor.selectionEnd()) if cursor.hasSelection() else (-1, -1)

    def setSelection(self, selectionIndex, startOffset, endOffset):
        length = self.characterCount()
        if selectionIndex != 0 or not (0 <= startOffset <= length and 0 <= endOffset <= length):
            return
        w = self.widget()
        if isinstance(w, QLineEdit):
            w.setSelection(startOffset, endOffset - startOffset)
        else:
            cursor = w.textCursor()
            cursor.setPosition(startOffset)
            cursor.setPosition(endOffset, cursor.KeepAnchor)
            w.setTextCursor(cursor)

    def removeSelection(self, selectionIndex):
        if selectionIndex == 0:
            self.setCursorPosition(self.cursorPosition())

    def replaceText(self, startOffset, endOffset, text):
        w = self.widget()
        limit = len(w.text()) if isinstance(w, QLineEdit) else self.characterCount()
        if w.isReadOnly() or not w.isEnabled() or not 0 <= startOffset <= endOffset <= limit:
            return
        if isinstance(w, QLineEdit):
            w.setSelection(startOffset, endOffset - startOffset)
            if text:
                w.insert(text)
            elif endOffset > startOffset:
                w.del_()
        else:
            cursor = w.textCursor()
            cursor.setPosition(startOffset)
            cursor.setPosition(endOffset, cursor.KeepAnchor)
            cursor.insertText(text)
            w.setTextCursor(cursor)

    def _line_ranges(self, text):
        w = self.widget()
        if isinstance(w, QLineEdit):
            yield 0, len(text)
        else:
            block = w.document().firstBlock()
            while block.isValid():
                base = block.position()
                geom = w._paragraph_geometry(block._record)
                for i, line in enumerate(geom.lines):
                    end = geom.lines[i + 1].start if i + 1 < len(geom.lines) else block.length() - 1
                    if i + 1 == len(geom.lines) and base + end < len(text):
                        end += 1
                    yield base + line.start, base + end
                block = block.next()

    def attributes(self, offset):
        if not 0 <= offset < self.characterCount():
            return "", -1, -1
        w = self.widget()
        font = w.font()
        start, end = 0, self.characterCount()
        foreground = None
        if not isinstance(w, QLineEdit):
            block = w.document().findBlock(offset)
            start, end = block.position(), min(end, block.position() + block.length())
            for fragment in block.begin():
                first, last = fragment.position(), fragment.position() + fragment.length()
                if first <= offset < last:
                    fmt = fragment.charFormat()
                    font = fmt.font().resolve(font)
                    foreground = fmt.foreground().color() if fmt.hasProperty(fmt.ForegroundBrush) else None
                    start, end = first, last
                    break
            else:
                start = max(start, end - 1)
        attrs = {
            "font-family": font.family(), "font-size": f"{font.pointSizeF():g}pt",
            "font-weight": "bold" if font.bold() else "normal",
            "font-style": "italic" if font.italic() else "normal",
            "text-underline-style": "solid" if font.underline() else "none",
        }
        if foreground is not None:
            attrs["color"] = foreground.name()
        return "".join(f"{name}:{value};" for name, value in attrs.items()), start, end

    def characterRect(self, offset):
        count = self.characterCount()
        if not 0 <= offset <= count:
            return QRect()
        w = self.widget()
        if isinstance(w, QLineEdit):
            layout, _, x, y, _, _ = w._placement()
            rects = layout.selectionRects(offset, offset + 1)
            rx, ry, width, height = rects[0] if rects else layout.cursorRect(offset)
            return _screen_rect(w, QRectF(x + rx, y + ry, max(1, width), height).toAlignedRect())
        cursor = w.textCursor()
        cursor.setPosition(offset)
        rect = w.cursorRect(cursor)
        if offset < count:
            geom, local, _ = w._cursor_line(cursor)
            rects = geom.engine.selectionRects(local, local + 1)
            if rects:
                x, _, width, _ = rects[0]
                rect.moveLeft(round(rect.x() + x - cursor._line_x(geom, local, geom.engine.lineForIndex(local))))
                rect.setWidth(max(1, round(width)))
        return _screen_rect(w.viewport(), rect)

    def offsetAtPoint(self, point):
        w = self.widget()
        if isinstance(w, QLineEdit):
            return min(w._hit(w.mapFromGlobal(point)), self.characterCount())
        return w.cursorForPosition(_class_method(w.viewport(), "mapFromGlobal")(point)).position()

    def scrollToSubstring(self, startIndex, endIndex):
        self.setCursorPosition(startIndex)
