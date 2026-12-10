"""Rich text editing and formatting on top of the paragraph viewport."""

from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core._signedflag import _SignedFlag
from kestrelui.core import QEvent, Qt, Signal
from kestrelui.gui import QColor, QFont, QTextCharFormat, QTextCursor, QTextDocumentFragment

from .plaintextedit import _TextEditor
from .widget import QWidget


class QTextEdit(_TextEditor):
    """Edit HTML, Markdown and plain paragraphs using shared cursor semantics."""

    class LineWrapMode(IntEnum):
        """Set the editor's available line width."""

        NoWrap, WidgetWidth, FixedPixelWidth, FixedColumnWidth = range(4)

    NoWrap, WidgetWidth, FixedPixelWidth, FixedColumnWidth = LineWrapMode

    class AutoFormattingFlag(_SignedFlag):
        """Flags reserved for automatic format transformations."""

        AutoNone = 0
        AutoBulletList = 1
        AutoAll = -1

    AutoFormatting = AutoFormattingFlag
    AutoNone = AutoFormattingFlag.AutoNone
    AutoBulletList = AutoFormattingFlag.AutoBulletList
    AutoAll = AutoFormattingFlag.AutoAll

    class ExtraSelection:
        """A cursor and display format for an additional highlighted range."""

        def __init__(self, cursor=None, format=None):
            self.cursor = QTextCursor(cursor)
            self.format = QTextCharFormat(format)

    currentCharFormatChanged = Signal(QTextCharFormat)
    _plain_layout = False

    def __init__(self, text="", parent=None):
        if text is None or isinstance(text, QWidget):
            parent, text = text, ""
        self._last_char_format = QTextCharFormat()
        self._accept_rich = True
        self._auto_format = self.AutoNone
        super().__init__(parent=parent)
        if text:
            type(self).setHtml(self, text)

    def event(self, event):
        """Handle Tab and Backtab inside an editable table."""
        kind = event.type()
        if (kind in (QEvent.ShortcutOverride, QEvent.KeyPress) and hasattr(self, "_cursor")
                and event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and not self._tab_focus and not self._read_only
                and not event.modifiers() & ~Qt.ShiftModifier):
            table = self._cursor.currentTable()
            if table is not None:
                if kind == QEvent.KeyPress:
                    cursor = self._cursor
                    backward = event.key() == Qt.Key_Backtab or event.modifiers() & Qt.ShiftModifier
                    if not cursor.movePosition(cursor.PreviousCell if backward else cursor.NextCell) and not backward:
                        row = table.rows()
                        cursor.beginEditBlock()
                        try:
                            table.appendRows(1)
                            cursor.setPosition(table.cellAt(row, 0).firstPosition())
                        finally:
                            cursor.endEditBlock()
                    type(self).setTextCursor(self, cursor)
                event.accept()
                return True
        return super().event(event)

    def setHtml(self, html):
        """Replace all text with a parsed HTML document."""
        self._preedit = ""
        self._doc.setHtml(html)
        self._reset_view()

    def toHtml(self):
        """Return the document's HTML serialization."""
        return self._doc.toHtml()

    def setMarkdown(self, markdown, features=None):
        """Replace all text with a parsed Markdown document."""
        self._preedit = ""
        self._doc.setMarkdown(markdown, features)
        self._reset_view()

    def toMarkdown(self, features=None):
        """Return the document's Markdown serialization."""
        return self._doc.toMarkdown(features)

    def setText(self, text):
        """Replace content with HTML or plain text according to its syntax."""
        if Qt.mightBeRichText(text):
            type(self).setHtml(self, text)
        else:
            type(self).setPlainText(self, text)

    def append(self, text):
        """Append a paragraph, detecting rich text when markup is present."""
        fragment = (QTextDocumentFragment.fromHtml(text) if Qt.mightBeRichText(text)
                    else QTextDocumentFragment.fromPlainText(text))
        self._append(fragment)

    def insertHtml(self, html):
        """Insert the supported HTML subset at the current cursor."""
        self._execute(self._cursor.insertHtml, html)

    def acceptRichText(self):
        """Return whether pasted HTML retains formatting."""
        return self._accept_rich

    def setAcceptRichText(self, accept):
        """Choose whether HTML MIME data is accepted during paste."""
        self._accept_rich = bool(accept)

    def createMimeDataFromSelection(self):
        """Create a clipboard payload with plain text and HTML."""
        mime = super().createMimeDataFromSelection()
        if self._cursor.hasSelection():
            mime.setHtml(self._cursor.selection().toHtml())
        return mime

    def copy(self):
        """Copy the selection to the clipboard with its rich formatting."""
        if not self._cursor.hasSelection():
            return
        mime = _virtual(self, "createMimeDataFromSelection")()
        self._kestrel_app.clipboard().setMimeData(mime)

    def canInsertFromMimeData(self, source):
        """Return whether the payload contains an accepted representation."""
        return bool(super().canInsertFromMimeData(source) or self._accept_rich and source.hasHtml())

    def insertFromMimeData(self, source):
        """Insert accepted HTML or fall back to the plain-text representation."""
        if self._accept_rich and getattr(source, "hasHtml", lambda: False)():
            type(self).insertHtml(self, source.html())
        else:
            super().insertFromMimeData(source)

    def currentCharFormat(self):
        """Return the selection or typing format at the caret."""
        return self._cursor.charFormat()

    def _sync_format(self):
        fmt = type(self).currentCharFormat(self)
        if fmt != self._last_char_format:
            self._last_char_format = QTextCharFormat(fmt)
            _signal(self, "currentCharFormatChanged").emit(fmt)

    def setCurrentCharFormat(self, format):
        """Replace the selection's character format or future insertion format."""
        self._execute(self._cursor.setCharFormat, format)

    def mergeCurrentCharFormat(self, modifier):
        """Merge properties into the selection or future insertion format."""
        self._execute(self._cursor.mergeCharFormat, modifier)

    def _set_font_property(self, setter, value):
        fmt = QTextCharFormat()
        getattr(fmt, setter)(value)
        type(self).mergeCurrentCharFormat(self, fmt)

    def setFontWeight(self, weight):
        """Change the font weight of the current format."""
        self._set_font_property("setFontWeight", weight)

    def fontWeight(self):
        """Return the font weight of the current format."""
        return type(self).currentCharFormat(self).fontWeight()

    def setFontItalic(self, italic):
        """Change the italic flag of the current format."""
        self._set_font_property("setFontItalic", italic)

    def fontItalic(self):
        """Return whether the current format is italic."""
        return type(self).currentCharFormat(self).fontItalic()

    def setFontUnderline(self, underline):
        """Change the underline flag of the current format."""
        self._set_font_property("setFontUnderline", underline)

    def fontUnderline(self):
        """Return whether the current format is underlined."""
        return type(self).currentCharFormat(self).fontUnderline()

    def setFontPointSize(self, size):
        """Change the font size in points."""
        if size > 0:
            self._set_font_property("setFontPointSize", size)

    def fontPointSize(self):
        """Return the explicit font size in points."""
        return type(self).currentCharFormat(self).fontPointSize()

    def setFontFamily(self, family):
        """Change the current font family."""
        self._set_font_property("setFontFamily", family)

    def fontFamily(self):
        """Return the current font family."""
        return type(self).currentCharFormat(self).fontFamily() or self._doc.defaultFont().family()

    def currentFont(self):
        """Return the resolved font at the caret."""
        return type(self).currentCharFormat(self)._font(self._doc.defaultFont())

    def setCurrentFont(self, font):
        """Change the current format to use the supplied font properties."""
        self._set_font_property("setFont", QFont(font))

    def setTextColor(self, color):
        """Change the current foreground color."""
        self._set_font_property("setForeground", QColor(color))

    def textColor(self):
        """Return the current foreground color."""
        from kestrelui.gui import QPalette

        fmt = type(self).currentCharFormat(self)
        return fmt.foreground().color() if fmt.hasProperty(fmt.ForegroundBrush) else type(self).palette(self).color(QPalette.Text)

    def setTextBackgroundColor(self, color):
        """Change the current character background color."""
        self._set_font_property("setBackground", QColor(color))

    def textBackgroundColor(self):
        """Return the current character background color."""
        return type(self).currentCharFormat(self).background().color()

    def setAlignment(self, alignment):
        """Set the alignment on the selected paragraphs."""
        from kestrelui.gui import QTextBlockFormat

        fmt = QTextBlockFormat()
        fmt.setAlignment(alignment)
        self._execute(self._cursor.mergeBlockFormat, fmt)

    def alignment(self):
        """Return the current paragraph alignment."""
        return self._cursor.blockFormat().alignment()

    def setLineWrapColumnOrWidth(self, value):
        """Set the width used by fixed pixel or fixed column wrapping."""
        width = max(0, int(value))
        if width != self._fixed_width:
            self._fixed_width = width
            self._layout_changed()

    def lineWrapColumnOrWidth(self):
        """Return the configured fixed width or column count."""
        return self._fixed_width

    def setAutoFormatting(self, flags):
        """Store the automatic-formatting flags."""
        self._auto_format = self.AutoFormatting(flags)

    def autoFormatting(self):
        """Return the stored automatic-formatting flags."""
        return self._auto_format


    def scrollToAnchor(self, name):
        """Scroll to the first fragment carrying the named anchor."""
        block = self._doc.begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if name in fragment.charFormat().anchorNames():
                    cursor = QTextCursor(self._doc)
                    cursor.setPosition(fragment.position())
                    rect = type(self).cursorRect(self, cursor)
                    bar = type(self).verticalScrollBar(self)
                    bar.setValue(bar.value() + rect.top())
                    return
                iterator += 1
            block = block.next()

    def anchorAt(self, pos):
        """Return the hyperlink at a viewport position."""
        return self._link_at(pos)

    def _link_at(self, point):
        x = point.x() - self._horizontal_pad() + _class_method(type(self).horizontalScrollBar(self), "value")()
        for record, geometry, y in self._visible_rows():
            if not y <= point.y() < y + geometry.height:
                continue
            for run in record.data.runs:
                href = run.format.anchorHref() if run.format.isAnchor() else ""
                if href and any(
                    left <= x - geometry.left < left + width
                    and top <= point.y() - y - geometry.top < top + height
                    for left, top, width, height in geometry.engine.selectionRects(run.start, run.end)
                ):
                    return href
        return ""

    def loadResource(self, type, name):
        """Look up a registered or document-provided resource."""
        return self._doc.resource(type, name)
