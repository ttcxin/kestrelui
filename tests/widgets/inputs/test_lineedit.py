"""Raw key, pointer and IME regressions for single-line editing."""

import pytest

from kestrelui.core import QCoreApplication, QPoint, Qt
from kestrelui.gui import QDoubleValidator, QIntValidator, QRegularExpression, QRegularExpressionValidator, QValidator
from kestrelui.gui.events import QInputMethodEvent
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QApplication, QLineEdit, QWidget
from kestrelui.widgets.style.kestrel._inputs import clear_rect


def show(app, edit):
    edit.resize(200, 32)
    edit.show()
    edit.setFocus()
    app.processEvents()
    return edit


def test_signal_order_and_programmatic_text(offscreen):
    edit = show(offscreen, QLineEdit())
    events = []
    edit.textEdited.connect(lambda text: events.append(("edited", text)))
    edit.textChanged.connect(lambda text: events.append(("changed", text)))
    edit.returnPressed.connect(lambda: events.append(("return",)))
    edit.editingFinished.connect(lambda: events.append(("finish",)))
    QTest.keyClicks(edit, "hello")
    assert edit.cursorPosition() == 5
    assert events == [(kind, "hello"[:i]) for i in range(1, 6) for kind in ("edited", "changed")]
    edit.setText("x")
    QTest.keyClick(edit, Qt.Key_Return)
    assert events[-3:] == [("changed", "x"), ("return",), ("finish",)]


@pytest.mark.parametrize("text", ["hello", "a b", "éa", "e\u0301x", "日本", "אבג", "🪁🧵", "אב b", "0", "123 "])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("reverse", [False, True])
def test_home_end_selection_clipboard(offscreen, text, direction, reverse):
    edit = show(offscreen, QLineEdit(text))
    edit.setLayoutDirection(direction)
    key, mark = (Qt.Key_End, Qt.Key_Home) if reverse else (Qt.Key_Home, Qt.Key_End)
    QTest.keyClick(edit, key)
    QTest.keyClick(edit, mark, Qt.ShiftModifier)
    assert (edit.selectedText(), edit.selectionStart(), edit.selectionEnd(), edit.selectionLength()) == (text, 0, len(text), len(text))
    QTest.keyClick(edit, Qt.Key_C, Qt.ControlModifier)
    QTest.keyClick(edit, Qt.Key_End)
    QTest.keyClick(edit, Qt.Key_V, Qt.ControlModifier)
    assert QApplication.clipboard().text() == text
    assert edit.text() == text * 2


@pytest.mark.parametrize("limit", [0, 1, 2, 3, 4, 7, 11, 19])
@pytest.mark.parametrize("text", ["abcd", "1234567890", "A B C D E"])
def test_maximum_rejects_excess_keys(offscreen, limit, text):
    edit = show(offscreen, QLineEdit())
    edit.setMaxLength(limit)
    rejected = QSignalSpy(edit.inputRejected)
    QTest.keyClicks(edit, text)
    assert edit.text() == text[:limit]
    assert len(rejected) == max(0, len(text) - limit)


@pytest.mark.parametrize("key,modifier", [(Qt.Key_Y, Qt.ControlModifier), (Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier)])
@pytest.mark.parametrize("original,shortened", [("foo bar", "foo "), ("123 456", "123 "), ("abc", ""), ("a café", "a "), ("a 日本", "a 日")])
def test_word_delete_and_redo(offscreen, key, modifier, original, shortened):
    edit = show(offscreen, QLineEdit(original))
    QTest.keyClick(edit, Qt.Key_Backspace, Qt.ControlModifier)
    assert edit.text() == shortened
    QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
    assert edit.text() == original
    QTest.keyClick(edit, key, modifier)
    assert edit.text() == shortened


@pytest.mark.parametrize("break_key", [Qt.Key_Left, Qt.Key_Home, Qt.Key_A])
@pytest.mark.parametrize("prefix", ["hello", "World", "a b c", "1234"])
def test_typing_group_breaks_at_navigation(offscreen, break_key, prefix):
    edit = show(offscreen, QLineEdit())
    QTest.keyClicks(edit, prefix)
    assert edit.isUndoAvailable()
    QTest.keyClick(edit, break_key, Qt.ControlModifier if break_key == Qt.Key_A else Qt.NoModifier)
    QTest.keyClicks(edit, "42")
    QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
    assert edit.text() == prefix
    QTest.keyClick(edit, Qt.Key_Z, Qt.ControlModifier)
    assert edit.text() == ""
    assert edit.isRedoAvailable()


@pytest.mark.parametrize("mode,display", [(QLineEdit.Normal, "abc"), (QLineEdit.Password, "•••"),
                                         (QLineEdit.NoEcho, ""), (QLineEdit.PasswordEchoOnEdit, "•••")])
@pytest.mark.parametrize("read_only", [False, True])
def test_echo_and_read_only_clipboard(offscreen, mode, display, read_only):
    edit = show(offscreen, QLineEdit("abc"))
    edit.setEchoMode(mode)
    edit.setReadOnly(read_only)
    assert edit.displayText() == display
    edit.selectAll()
    QApplication.clipboard().setText("previous")
    QTest.keyClick(edit, Qt.Key_C, Qt.ControlModifier)
    assert QApplication.clipboard().text() == ("abc" if mode == QLineEdit.Normal else "previous")
    if read_only:
        QTest.keyClicks(edit, "d")
        assert edit.text() == "abc"
        assert edit.inputMethodQuery(Qt.ImEnabled) is False


@pytest.mark.parametrize("code,valid,invalid", [
    ("9", "0", "A"), ("0", "2", "Z"), ("A", "b", "7"), ("a", "c", "8"),
    ("N", "5", "."), ("n", "a", "?"), ("X", "&", "\t"), ("x", "z", "\n"),
    ("H", "f", "g"), ("h", "2", "z"), ("B", "1", "2"), ("b", "0", "3"),
    ("D", "9", "0"), ("d", "3", "A"), ("#", "-", "Z"),
])
@pytest.mark.parametrize("literal", [".", "/", "\\9"])
@pytest.mark.parametrize("uppercase", [False, True])
def test_mask_character_classes(offscreen, code, valid, invalid, literal, uppercase):
    edit = show(offscreen, QLineEdit())
    edit.setInputMask((">" if uppercase else "<") + code + literal + ";_")
    expected_literal = literal[-1]
    assert edit.displayText() == "_" + expected_literal
    edit.setText(invalid)
    assert edit.displayText() == "_" + expected_literal
    edit.setText(valid)
    expected = valid.upper() if uppercase else valid.lower()
    assert edit.text() == expected + expected_literal
    assert edit.displayText() == edit.text()
    assert edit.hasAcceptableInput()


def test_ip_mask_through_keys(offscreen):
    edit = show(offscreen, QLineEdit())
    edit.setInputMask("000.000.000.000;_")
    assert edit.displayText() == "___.___.___.___"
    assert edit.hasAcceptableInput()
    QTest.keyClicks(edit, "192168001001")
    assert edit.text() == edit.displayText() == "192.168.001.001"
    QTest.keyClick(edit, Qt.Key_Backspace)
    assert edit.displayText() == "192.168.001.00_"
    edit.undo()
    assert edit.hasAcceptableInput()


@pytest.mark.parametrize("validator,text,expect", [
    (lambda: QIntValidator(0, 100), "x4", "4"),
    (lambda: QDoubleValidator(0, 10, 2), "1.234", "1.23"),
    (lambda: QRegularExpressionValidator(QRegularExpression("[A-Z]{2}")), "AbB", "AB"),
])
def test_validator_accepts_intermediate_then_valid(offscreen, validator, text, expect):
    edit = show(offscreen, QLineEdit())
    edit.setValidator(validator())
    finished = QSignalSpy(edit.returnPressed)
    rejected = QSignalSpy(edit.inputRejected)
    QTest.keyClick(edit, Qt.Key_Return)
    assert not finished
    QTest.keyClicks(edit, text)
    assert edit.text() == expect
    assert len(rejected) == 1
    assert edit.hasAcceptableInput()


def test_validator_fixup_before_finish(offscreen):
    class Trim(QValidator):
        def validate(self, text, pos):
            return (self.Acceptable if text == "ok" else self.Intermediate), text, pos

        def fixup(self, text):
            return text.strip()

    edit = show(offscreen, QLineEdit(" ok "))
    edit.setValidator(Trim())
    pressed = QSignalSpy(edit.returnPressed)
    QTest.keyClick(edit, Qt.Key_Return)
    assert edit.text() == "ok"
    assert pressed == [[]]


@pytest.mark.parametrize("text,position,word", [("foo bar", 5, "bar"), ("à la carte", 7, "carte"), ("hello world", 2, "hello")])
def test_double_and_triple_click(offscreen, text, position, word):
    edit = show(offscreen, QLineEdit(text))
    edit.setCursorPosition(position)
    x = edit.inputMethodQuery(Qt.ImCursorRectangle).x()
    point = QPoint(x, edit.height() // 2)
    QTest.mouseDClick(edit, pos=point)
    assert edit.selectedText() == word
    QTest.mouseClick(edit, pos=point)
    assert edit.selectedText() == text


def test_clear_button_signal_order(offscreen):
    edit = show(offscreen, QLineEdit("abc"))
    edit.setClearButtonEnabled(True)
    events = []
    edit.textChanged.connect(lambda text: events.append(("change", text)))
    edit.textEdited.connect(lambda text: events.append(("edit", text)))
    QTest.mouseClick(edit, pos=clear_rect(edit).center())
    assert edit.text() == ""
    assert events == [("change", ""), ("edit", "")]


@pytest.mark.parametrize("initial,caret,preedit,commit", [
    ("ab", 1, "ni", "你"), ("", 0, "ka", "か"), ("🪁", 1, "bo", "波"),
    ("yes", 0, "ja", "や"), ("אבג", 2, "la", "ל"),
])
def test_ime_preedit_is_inline_and_commit_is_edit(offscreen, initial, caret, preedit, commit):
    edit = show(offscreen, QLineEdit(initial))
    edit.setCursorPosition(caret)
    changed = QSignalSpy(edit.textChanged)
    before = edit.grab().toImage()
    QTest.inputMethod(edit, preedit=preedit)
    assert edit.text() == initial and not changed
    assert edit.grab().toImage() != before
    assert edit.rect().contains(edit.inputMethodQuery(Qt.ImCursorRectangle))
    QTest.inputMethod(edit, commit=commit)
    target = initial[:caret] + commit + initial[caret:]
    assert edit.text() == target
    assert edit.inputMethodQuery(Qt.ImSurroundingText) == target
    assert changed == [[target]]


def test_ime_replacement_range_event_delivery(offscreen):
    edit = show(offscreen, QLineEdit("awrongz"))
    edit.setCursorPosition(6)
    event = QInputMethodEvent()
    event.setCommitString("right", -5, 5)
    QCoreApplication.sendEvent(edit, event)
    assert edit.text() == "arightz"


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("text", ["a" * 200, "שלום " * 40, "aאbב" * 60])
def test_horizontal_caret_visibility(offscreen, direction, text):
    edit = show(offscreen, QLineEdit(text))
    edit.resize(120, 32)
    edit.setLayoutDirection(direction)
    for key in (Qt.Key_End, Qt.Key_Home):
        QTest.keyClick(edit, key)
        assert edit.contentsRect().contains(edit.inputMethodQuery(Qt.ImCursorRectangle))


def test_blink_timer_only_while_focused(offscreen):
    root = QWidget()
    edit = QLineEdit(root)
    other = QLineEdit(root)
    other.move(0, 50)
    root.show()
    edit.setFocus()
    offscreen.processEvents()
    assert edit._blink.isActive() and edit._blink.interval() == 530
    other.setFocus()
    assert not edit._blink.isActive()


def test_affinity_enums_and_gui_validator_exports(offscreen):
    edit = QLineEdit()
    assert edit.cursorMoveStyle() == Qt.LogicalMoveStyle
    edit.setCursorMoveStyle(Qt.VisualMoveStyle)
    assert edit.cursorMoveStyle() == Qt.VisualMoveStyle
    edit.setInputMethodHints(Qt.ImhPreferNumbers | Qt.ImhNoPredictiveText)
    edit.setEchoMode(edit.Password)
    assert edit.inputMethodQuery(Qt.ImHints) & Qt.ImhHiddenText
    assert issubclass(QIntValidator, QValidator)
    assert issubclass(QDoubleValidator, QValidator)
    assert issubclass(QRegularExpressionValidator, QValidator)


def test_required_mask_slot(offscreen):
    edit = show(offscreen, QLineEdit())
    edit.setInputMask("9;_")
    assert not edit.hasAcceptableInput()
    QTest.keyClicks(edit, "0")
    assert edit.hasAcceptableInput()


@pytest.mark.parametrize("mode", [Qt.LogicalMoveStyle, Qt.VisualMoveStyle])
def test_rtl_keyboard_moves_caret_in_arrow_direction(offscreen, mode):
    edit = show(offscreen, QLineEdit("אבגד"))
    edit.setCursorMoveStyle(mode)
    edit.setCursorPosition(2)
    before = edit.inputMethodQuery(Qt.ImCursorRectangle).x()
    QTest.keyClick(edit, Qt.Key_Left)
    assert edit.inputMethodQuery(Qt.ImCursorRectangle).x() < before
    QTest.keyClick(edit, Qt.Key_Right)
    assert edit.cursorPosition() == 2


def test_mask_escaped_delimiter_and_unicode_digits(offscreen):
    edit = show(offscreen, QLineEdit())
    edit.setInputMask(r"9\;9;_")
    assert edit.displayText() == "_;_"
    QTest.inputMethod(edit, commit="١٢")
    assert edit.text() == "١;٢"
    assert edit.hasAcceptableInput()


def test_drag_grows_selection_beyond_visible_text(offscreen):
    root = QWidget()
    root.resize(240, 90)
    edit = QLineEdit("0123456789" * 10, root)
    edit.setGeometry(10, 12, 100, 32)
    root.show()
    edit.setFocus()
    offscreen.processEvents()
    QTest.keyClick(edit, Qt.Key_Home)
    QTest.mousePress(edit, pos=QPoint(10, 16))
    QTest.mouseMove(root, pos=QPoint(112, 28))
    selection_before = edit.selectionLength()
    assert 0 < selection_before < 100
    QTest.qWait(85)
    assert edit.selectionLength() > selection_before
    QTest.mouseRelease(root, pos=QPoint(112, 28))
    assert not edit._drag_timer.isActive()


def test_focus_loss_finishes_edited_text_once(offscreen):
    root = QWidget()
    edit = QLineEdit(root)
    other = QLineEdit(root)
    other.move(0, 50)
    root.show()
    edit.setFocus()
    offscreen.processEvents()
    emitted = QSignalSpy(edit.editingFinished)
    QTest.keyClicks(edit, "text")
    QTest.mouseClick(other)
    assert emitted == [[]]
    QTest.mouseClick(edit)
    QTest.mouseClick(other)
    assert emitted == [[]]


@pytest.mark.parametrize("ceiling,pending,valid", [(12, "19", "8"), (100, "150", "75")])
def test_integer_intermediate_text_stays_editable(offscreen, ceiling, pending, valid):
    edit = show(offscreen, QLineEdit())
    edit.setValidator(QIntValidator(1, ceiling, edit))
    rejected = QSignalSpy(edit.inputRejected)
    submitted = QSignalSpy(edit.returnPressed)
    QTest.keyClicks(edit, pending)
    assert edit.text() == pending and not edit.hasAcceptableInput()
    QTest.keyClick(edit, Qt.Key_Return)
    assert not rejected and not submitted
    edit.selectAll()
    QTest.keyClicks(edit, valid)
    QTest.keyClick(edit, Qt.Key_Return)
    assert edit.text() == valid and edit.hasAcceptableInput()
    assert len(submitted) == 1


@pytest.mark.parametrize("key,sequence", [(Qt.Key_Return, "Return"), (Qt.Key_Enter, "Enter")])
@pytest.mark.parametrize("modifier,modifier_name", [
    (Qt.ControlModifier, "Ctrl"), (Qt.AltModifier, "Alt"), (Qt.MetaModifier, "Meta"),
])
def test_modified_return_reaches_window_shortcut(offscreen, key, sequence, modifier, modifier_name):
    from kestrelui.QtWidgets import QAction

    edit = show(offscreen, QLineEdit("ready"))
    action = QAction("Submit draft", edit)
    action.setShortcut(f"{modifier_name}+{sequence}")
    edit.addAction(action)
    shortcut = QSignalSpy(action.triggered)
    submitted = QSignalSpy(edit.returnPressed)
    QTest.keyClick(edit, key, modifier)
    assert len(shortcut) == 1 and not submitted
    QTest.keyClick(edit, key)
    assert len(submitted) == 1


def test_compat_qttest_keys_reach_open_completion_popup(offscreen):
    from kestrelui.QtTest import QTest as CompatibilityQTest
    from kestrelui.QtWidgets import QCompleter

    edit = show(offscreen, QLineEdit())
    completion = QCompleter(["North Depot", "West Terminal"], edit)
    edit.setCompleter(completion)
    CompatibilityQTest.keyClicks(edit, "West")
    assert completion.popup().isVisible()
    CompatibilityQTest.keyClick(edit, Qt.Key_Down)
    CompatibilityQTest.keyClick(edit, Qt.Key_Return)
    assert edit.text() == "West Terminal"
