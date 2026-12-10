"""Cover the Qt behaviors needed by rich consoles without optional packages."""

import pytest

from kestrelui.core import QObject, QSize, Qt, Signal
from kestrelui.gui import QColor, QFont, QKeySequence, QSyntaxHighlighter, QTextCursor, QTextDocument
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QAction, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QTextEdit, QWidget


def test_qobject_supports_combined_metaclasses():
    class SettingsType(type):
        pass

    class Settings(metaclass=SettingsType):
        pass

    class ObjectSettingsType(type(QObject), SettingsType):
        pass

    class ObjectSettings(QObject, Settings, metaclass=ObjectSettingsType):
        ready = Signal(str)

    settings = ObjectSettings()
    seen = []
    settings.ready.connect(seen.append)
    settings.ready.emit("ready")
    assert seen == ["ready"]


def test_widget_internals_handle_parent_and_font_descriptors():
    class Panel(QWidget):
        parent = property(lambda self: "settings parent")
        font = property(lambda self: "settings font")

    with offscreen():
        window = QWidget()
        panel = Panel(window)
        editor = QLineEdit(panel)
        panel.setFont(QFont("Sans Serif", 17))
        assert editor.parentWidget() is panel and panel.parentWidget() is window
        assert panel.fontInfo().pointSize() == 17
        window.show()
        assert not panel.grab().isNull()


def test_action_constructor_wires_properties_and_signals():
    with offscreen():
        seen = []
        action = QAction("Open", shortcut=QKeySequence.Open, shortcutContext=Qt.WidgetShortcut,
                         statusTip="Open a file", triggered=seen.append)
        assert action.shortcut() == QKeySequence(QKeySequence.Open)
        assert action.shortcutContext() == Qt.WidgetShortcut
        assert action.statusTip() == "Open a file"
        action.trigger()
        assert seen == [False]


def test_owned_popup_retains_focus_proxy_and_receives_keys():
    with offscreen() as app:
        window = QWidget()
        editor = QLineEdit(window)
        popup = QListWidget(window)
        popup.setWindowFlags(Qt.Popup)
        popup.setFocusPolicy(Qt.NoFocus)
        popup.setFocusProxy(editor)
        popup.addItems(["first", "second"])
        popup.setCurrentRow(0)
        window.show()
        editor.setFocus()
        popup.show()
        app.processEvents()
        assert popup.focusProxy() is editor
        assert app.focusWidget() is editor and editor.focusPolicy() == Qt.StrongFocus
        QTest.keyClick(popup, Qt.Key_Down)
        assert popup.currentRow() == 1
        popup.hide()
        assert editor.hasFocus()


def test_list_column_hint_measures_delegate_items():
    with offscreen():
        view = QListWidget()
        view.addItem("First")
        item = QListWidgetItem("Second", view)
        item.setData(Qt.SizeHintRole, QSize(140, 40))
        assert view.sizeHintForColumn(0) == 140
        assert view.sizeHintForColumn(1) == -1


@pytest.mark.parametrize("editor_type", [QPlainTextEdit, QTextEdit])
def test_editor_caret_motion_and_width(editor_type):
    with offscreen():
        editor = editor_type()
        editor.setPlainText("abc\ndef")
        editor.moveCursor(QTextCursor.End)
        editor.moveCursor(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
        assert editor.textCursor().selectedText() == "def"
        editor.setCursorWidth(4)
        assert editor.cursorWidth() == editor.cursorRect().width() == 4
        editor.setCursorWidth(0)
        assert editor.cursorRect().width() == 0


def test_editor_types_and_replaceable_document_size_observer():
    with offscreen():
        editor = QTextEdit()
        assert not isinstance(editor, QPlainTextEdit)
        size_changed = editor.document().documentLayout().documentSizeChanged
        size_changed.disconnect()
        sizes = []
        size_changed.connect(sizes.append)
        editor.setPlainText("one\ntwo\nthree")
        assert sizes and sizes[-1].height() > 0
        editor.setDocument(QTextDocument("new document", editor))
        editor.document().documentLayout().documentSizeChanged.disconnect()
        assert editor.toPlainText() == "new document"


def test_document_html_defaults_and_character_lookup():
    doc = QTextDocument()
    sheet = ".prompt { color: red } span.prompt { font-weight: bold }"
    doc.setDefaultStyleSheet(sheet)
    assert doc.defaultStyleSheet() == sheet
    doc.setHtml('<span class="prompt">In</span>')
    cursor = QTextCursor(doc)
    cursor.movePosition(cursor.End)
    cursor.insertBlock()
    cursor.insertHtml('<span class="prompt" style="color: blue">Out</span>')
    assert doc.toPlainText() == "In\nOut"
    assert doc.characterAt(0) == "I"
    assert doc.characterAt(2) == doc.characterAt(6) == "\u2029"
    assert doc.characterAt(-1) == doc.characterAt(7) == "\0"
    first = doc.begin().begin().fragment().charFormat()
    second = doc.lastBlock().begin().fragment().charFormat()
    assert first.foreground().color() == QColor("red")
    assert second.foreground().color() == QColor("blue")
    assert first.fontWeight() == second.fontWeight() == QFont.Bold


def test_highlighter_preserves_subclass_format_cache():
    class Highlighter(QSyntaxHighlighter):
        def __init__(self, document):
            super().__init__(document)
            self._formats = {"literal": QColor("blue")}

        def highlightBlock(self, text):
            self.setFormat(0, len(text), self._formats["literal"])
            assert self.format(0).foreground().color() == QColor("blue")

    document = QTextDocument("value")
    highlighter = Highlighter(document)
    highlighter.rehighlight()
    assert highlighter._formats == {"literal": QColor("blue")}
