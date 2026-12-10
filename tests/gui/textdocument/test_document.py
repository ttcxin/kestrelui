"""Document positions, edit transactions and Unicode cursor behavior."""

import pytest

from kestrelui.gui import (
    QColor, QFont, QRegularExpression, QSyntaxHighlighter, QTextBlockFormat, QTextBlockUserData,
    QTextCharFormat, QTextCursor, QTextDocument, QTextDocumentFragment, QTextOption,
)
from kestrelui.test import QSignalSpy


_BUFFERS = (
    "", "one", "a\nbb\nccc", "\n\n", "a\n", "\na", "é\r\nhello\r漢", "a\u2029z",
    "אבג\nالعربية\n中文", "👩🏽‍💻\nx\n👨‍👦", "e\u0301\n🏳️‍🌈", "a\u2028b\n  x  ",
)
_INSERTIONS = ("", "X", "中文", "e\u0301", "👩🏽‍💻", "\n", "X\n", "\nY", "B\nC\nD", "\tQ", "\u2029G")


def _raw(text):
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")


@pytest.mark.parametrize("value", _BUFFERS)
@pytest.mark.parametrize("insert", _INSERTIONS)
@pytest.mark.parametrize("where", ("start", "middle", "end"))
def test_insert_roundtrip_and_exact_change(value, insert, where):
    document = QTextDocument(value)
    cursor = QTextCursor(document)
    base = _raw(value)
    pos = {"start": 0, "middle": len(base) // 2, "end": len(base)}[where]
    cursor.setPosition(pos)
    tracked = QTextCursor(cursor)
    changes = QSignalSpy(document.contentsChange)
    cursor.insertText(insert)
    expected = base[:pos] + _raw(insert) + base[pos:]
    assert document.toPlainText() == expected.replace("\u2028", "\n")
    assert document.characterCount() == len(expected) + 1
    assert document.blockCount() == expected.count("\n") + 1
    assert cursor.position() == tracked.position() == pos + len(_raw(insert))
    assert changes == ([[pos, 0, len(_raw(insert))]] if insert else [])
    assert document.isModified() == bool(insert)
    document.undo(cursor)
    assert cursor.position() == pos
    assert document.toPlainText() == base.replace("\u2028", "\n")
    assert not document.isModified()
    document.redo(cursor)
    assert document.isModified() == bool(insert)
    assert document.toPlainText() == expected.replace("\u2028", "\n")


@pytest.mark.parametrize("value", _BUFFERS)
def test_block_handle_positions_and_fragments(value):
    document = QTextDocument(value)
    expected = _raw(value).split("\n")
    block = document.begin()
    offset = 0
    for i, text in enumerate(expected):
        assert block.isValid()
        assert block == document.findBlockByNumber(i)
        assert block.text() == text
        assert block.position() == offset
        assert block.length() == len(text) + 1
        for pos in range(offset, offset + block.length()):
            assert document.findBlock(pos) == block
        assert "".join(fragment.text() for fragment in block) == text
        assert block.next().previous() == block or block == document.lastBlock()
        state = QTextBlockUserData()
        block.setUserData(state)
        block.setUserState(i)
        assert block.userState() == i and block.userData() is state
        offset += block.length()
        block = block.next()
    assert block == document.end()
    assert offset == document.characterCount()
    assert not document.findBlock(offset).isValid()


@pytest.mark.parametrize("cluster", ("e\u0301", "\U0001f469\U0001f3fd\u200d\U0001f4bb", "🇳🇴", "क्ष", "각", "漢"))
@pytest.mark.parametrize("forward", (True, False))
def test_grapheme_motion_then_delete(cluster, forward):
    document = QTextDocument("X" + cluster + "Y")
    cursor = QTextCursor(document)
    cursor.setPosition(1 if forward else 1 + len(cluster))
    assert cursor.movePosition(cursor.NextCharacter if forward else cursor.PreviousCharacter)
    assert cursor.position() == (len(cluster) + 1 if forward else 1)
    (cursor.deletePreviousChar if forward else cursor.deleteChar)()
    assert document.toPlainText() == "XY"


@pytest.mark.parametrize(("expression", "flags", "origin", "span"), (
    ("cat", 0, 0, (0, 3)),
    ("cat", QTextDocument.FindCaseSensitively, 0, (8, 11)),
    ("cat", QTextDocument.FindWholeWords, 3, (4, 7)),
    ("cat", QTextDocument.FindBackward, 15, (12, 15)),
    ("cat", QTextDocument.FindBackward | QTextDocument.FindWholeWords, 12, (8, 11)),
    (QRegularExpression(r"c[a-z]t"), 0, 0, (0, 3)),
    (QRegularExpression(r"c[a-z]t"), QTextDocument.FindCaseSensitively, 0, (8, 11)),
    (QRegularExpression(r"^cat"), 0, 0, (0, 3)),
    (QRegularExpression(r"^cat"), 0, 3, (12, 15)),
    ("cat\ncat", 0, 0, None),
    ("dog", 0, 0, None),
    ("", 0, 0, None),
    (QRegularExpression("["), 0, 0, None),
))
def test_search_options(expression, flags, origin, span):
    document = QTextDocument("Cat Cat cat\ncat")
    cursor = document.find(expression, origin, flags)
    if span is None:
        assert cursor.isNull()
    else:
        assert (cursor.selectionStart(), cursor.selectionEnd()) == span


def test_nested_edit_and_join_previous_commands():
    document = QTextDocument("a\nbb\nccc")
    cursor = QTextCursor(document)
    cursor.setPosition(4)
    assert cursor.block().text() == "bb"
    cursor.select(cursor.BlockUnderCursor)
    cursor.removeSelectedText()
    assert document.toPlainText() == "a\nccc"
    document.undo(cursor)
    cursor.setPosition(2)
    changes = QSignalSpy(document.contentsChange)
    commands = QSignalSpy(document.undoCommandAdded)
    cursor.beginEditBlock()
    cursor.insertText("x")
    cursor.beginEditBlock()
    cursor.insertText("y")
    cursor.endEditBlock()
    cursor.insertText("z")
    cursor.endEditBlock()
    assert changes == [[2, 0, 3]]
    assert commands == [[]]
    cursor.joinPreviousEditBlock()
    cursor.insertText("!")
    cursor.endEditBlock()
    assert changes[-1] == [5, 0, 1]
    assert commands == [[]]
    document.undo(cursor)
    assert document.toPlainText() == "a\nbb\nccc"
    assert not document.isUndoAvailable()
    document.redo(cursor)
    assert document.toPlainText() == "a\nxyz!bb\nccc"


def test_format_merge_and_fragment_insertion():
    document = QTextDocument()
    document.setHtml("<p><b>A</b> <i>B</i></p><p>C</p>")
    cursor = QTextCursor(document)
    cursor.setPosition(0)
    cursor.setPosition(3, cursor.KeepAnchor)
    red = QTextCharFormat()
    red.setForeground(QColor("red"))
    cursor.mergeCharFormat(red)
    a, space, b = tuple(document.begin())
    assert a.charFormat().fontWeight() == QFont.Bold
    assert b.charFormat().fontItalic()
    assert all(part.charFormat().foreground().color() == QColor("red") for part in (a, space, b))
    document.undo()
    assert not next(iter(document.begin())).charFormat().hasProperty(red.ForegroundBrush)
    fragment = QTextDocumentFragment(cursor)
    other = QTextDocument(">")
    out = QTextCursor(other)
    out.movePosition(out.End)
    out.insertFragment(fragment)
    assert other.toPlainText() == ">A B"
    assert [part.text() for part in other.begin()] == [">", "A", " ", "B"]


def test_line_options_visibility_and_block_format():
    document = QTextDocument("One two three four five six seven\n\nFinal")
    document.setTextWidth(90)
    assert document.documentMargin() == 4
    assert document.lineCount() > document.blockCount()
    assert document.findBlockByLineNumber(1) == document.begin()
    second = document.findBlockByNumber(1)
    second.setVisible(False)
    assert document.findBlockByLineNumber(document.begin().lineCount()) == document.lastBlock()
    fmt = QTextBlockFormat()
    fmt.setIndent(2)
    fmt.setTopMargin(5)
    fmt.setBottomMargin(3)
    fmt.setLineHeight(120, fmt.ProportionalHeight)
    cursor = QTextCursor(second)
    cursor.setBlockFormat(fmt)
    assert cursor.blockFormat().lineHeight() == 120
    assert cursor.blockFormat().indent() == 2
    assert cursor.blockFormat().topMargin() == 5
    options = document.defaultTextOption()
    options.setWrapMode(QTextOption.NoWrap)
    document.setDefaultTextOption(options)
    assert document.lineCount() == 2


def test_block_limit_discards_only_oldest_handles():
    document = QTextDocument("old\nmid\nnew")
    old = document.firstBlock()
    mid = old.next()
    new = document.lastBlock()
    document.setMaximumBlockCount(2)
    assert not old.isValid()
    assert mid.isValid() and mid.blockNumber() == 0
    assert new.isValid() and new.blockNumber() == 1
    cursor = QTextCursor(new)
    cursor.movePosition(cursor.End)
    cursor.insertText("\nlatest")
    assert document.toPlainText() == "new\nlatest"
    assert not document.isUndoRedoEnabled()
    assert cursor.atEnd()


class _StateHighlighter(QSyntaxHighlighter):
    def __init__(self, doc):
        super().__init__(doc)
        self.calls = []
        self.rehighlight()

    def highlightBlock(self, text):
        self.calls.append(self.currentBlock().blockNumber())
        state = max(self.previousBlockState(), 0)
        if "|" in text:
            state ^= text.count("|") % 2
        self.setCurrentBlockState(state)
        self.setFormat(0, len(text), QColor("blue"))


def test_highlighter_propagates_until_outgoing_state_converges():
    document = QTextDocument("|begin\ninside\nmore\nend|\nregular\nnext")
    highlighter = _StateHighlighter(document)
    assert highlighter.calls == list(range(6))
    highlighter.calls.clear()
    cursor = QTextCursor(document.findBlockByNumber(1))
    cursor.insertText("ordinary ")
    assert highlighter.calls == [1]
    highlighter.calls.clear()
    cursor.setPosition(document.findBlockByNumber(1).position())
    cursor.insertText("|")
    assert highlighter.calls == [1, 2, 3, 4, 5]
    assert [document.findBlockByNumber(i).userState() for i in range(6)] == [1, 0, 0, 1, 1, 1]
    assert next(iter(document.begin())).charFormat().propertyCount() == 0


def test_highlighter_reprocesses_following_block_when_deleted_boundary_changed():
    document = QTextDocument("|begin\ninside\nend|\nplain\nlast")
    highlighter = _StateHighlighter(document)
    highlighter.calls.clear()
    cursor = QTextCursor(document.findBlockByNumber(1))
    cursor.movePosition(cursor.EndOfBlock)
    cursor.setPosition(document.findBlockByNumber(3).position(), cursor.KeepAnchor)
    cursor.removeSelectedText()
    assert document.toPlainText() == "|begin\ninsideplain\nlast"
    assert highlighter.calls == [1, 2]
    assert document.lastBlock().userState() == 1


def test_block_layout_contains_syntax_highlighter_ranges():
    from kestrelui.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextDocument

    class Keywords(QSyntaxHighlighter):
        def highlightBlock(self, text):
            if text.startswith("task "):
                self.setFormat(0, 4, QColor("#386a96"))

    document = QTextDocument("notes\ntask review")
    highlighter = Keywords(document)
    highlighter.rehighlight()
    assert document.firstBlock().layout().formats() == []
    ranges = document.lastBlock().layout().formats()
    entry, = ranges
    assert (entry.start, entry.length) == (0, 4)
    assert entry.format.foreground().color() == QColor("#386a96")
    entry.format = QTextCharFormat()
    assert document.lastBlock().layout().formats()[0].format.foreground().color() == QColor("#386a96")
