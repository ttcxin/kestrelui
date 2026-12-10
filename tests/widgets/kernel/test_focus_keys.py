import pytest

from kestrelui.core import QEvent, QRect, QTimer, Qt, delete
from kestrelui.gui.events import QInputMethodEvent
from kestrelui.platform.base import KeyEvent
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QWidget


class Editor(QWidget):
    def __init__(self, parent=None, *, policy=Qt.StrongFocus, ime=False):
        super().__init__(parent)
        self.setFocusPolicy(policy)
        self.setAttribute(Qt.WA_InputMethodEnabled, ime)
        self.keys = []
        self.ime = []
        self.focus_events = []
        self.cursor_rectangle = QRect(3, 4, 2, 12)

    def keyPressEvent(self, event):
        self.keys.append((event.key(), event.text()))

    def focusInEvent(self, event):
        self.focus_events.append((event.type(), event.reason()))
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.focus_events.append((event.type(), event.reason()))
        super().focusOutEvent(event)

    def inputMethodEvent(self, event):
        self.ime.append(event)

    def inputMethodQuery(self, query):
        if query == Qt.ImCursorRectangle:
            return self.cursor_rectangle
        return super().inputMethodQuery(query)


def _window_with_editors():
    window = QWidget()
    window.resize(240, 180)
    editors = [Editor(window) for _ in range(4)]
    for index, editor in enumerate(editors):
        editor.setGeometry(index * 50, 0, 40, 30)
    return window, editors


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("state", ["default", "hide", "disable", "nofocus", "taborder"])
@pytest.mark.parametrize("role", [Qt.StrongFocus, Qt.TabFocus, Qt.WheelFocus])
def test_tab_traversal(offscreen, reverse, state, role):
    window, (first, second, third, fourth) = _window_with_editors()
    first.setFocusPolicy(role)
    if state == "hide":
        second.hide()
    elif state == "disable":
        second.setEnabled(False)
    elif state == "nofocus":
        second.setFocusPolicy(Qt.NoFocus)
    elif state == "taborder":
        QWidget.setTabOrder(first, third)
    window.show()
    offscreen.processEvents()
    assert first.hasFocus()
    spy = QSignalSpy(offscreen.focusChanged)
    key = Qt.Key_Backtab if reverse else Qt.Key_Tab
    expected = fourth if reverse else second if state == "default" else third
    QTest.keyClick(window, key)
    assert spy == [[first, expected]]
    reason = Qt.BacktabFocusReason if reverse else Qt.TabFocusReason
    assert first.focus_events[-1] == (QEvent.FocusOut, reason)
    assert expected.focus_events[-1] == (QEvent.FocusIn, reason)


@pytest.mark.parametrize("change", ["disable", "hide", "delete", "hide_parent", "disable_parent"])
def test_focus_replacement(offscreen, change):
    window, (first, second, third, _) = _window_with_editors()
    container = QWidget(window)
    first.setParent(container)
    window.show()
    offscreen.processEvents()
    first.setFocus()
    spy = QSignalSpy(offscreen.focusChanged)
    if change == "disable":
        first.setDisabled(True)
    elif change == "hide":
        first.hide()
    elif change == "delete":
        delete(first)
    elif change == "hide_parent":
        container.hide()
    else:
        container.setEnabled(False)
    assert spy == [[first, second]]
    assert second.focus_events[-1] == (QEvent.FocusIn, Qt.OtherFocusReason)


@pytest.mark.parametrize("policy", [Qt.ClickFocus, Qt.StrongFocus, Qt.WheelFocus, Qt.TabFocus, Qt.NoFocus])
def test_click_focus_reason(offscreen, policy):
    window, (first, second, *_rest) = _window_with_editors()
    second.setFocusPolicy(policy)
    window.show()
    offscreen.processEvents()
    spy = QSignalSpy(offscreen.focusChanged)
    QTest.mouseClick(second)
    if policy & Qt.ClickFocus:
        assert spy == [[first, second]]
        assert second.focus_events[-1] == (QEvent.FocusIn, Qt.MouseFocusReason)
    else:
        assert not spy
        assert first.hasFocus()


def test_focus_proxy_tab_chain_and_reparent(offscreen):
    window, (first, second, third, fourth) = _window_with_editors()
    second.setFocusProxy(fourth)
    QWidget.setTabOrder(third, second)
    assert third.nextInFocusChain() is second
    assert second.nextInFocusChain() is fourth
    window.show()
    offscreen.processEvents()
    QTest.keyClick(first, Qt.Key_Tab)
    assert third.hasFocus()
    QTest.keyClick(third, Qt.Key_Tab)
    assert second.hasFocus() and fourth.hasFocus()
    other = QWidget()
    second.setParent(other)
    assert second.focusProxy() is fourth
    assert other.nextInFocusChain() is second
    assert second.previousInFocusChain() is other


@pytest.mark.parametrize("ime", [False, True])
@pytest.mark.parametrize(("text", "expected"), [("aB你", "aB"), ("A!#", "A!#"), ("0z~", "0z~"),
                                                (" x+\"", " x+\"")])
def test_keyclicks_text(offscreen, ime, text, expected):
    window = QWidget()
    editor = Editor(window, ime=ime)
    window.show()
    QTest.keyClicks(editor, text)
    assert "".join(text for _, text in editor.keys) == expected
    assert "".join(event.commitString() for event in editor.ime) == ("你" if ime and "你" in text else "")
    assert offscreen.inputMethod().isVisible() == ime


@pytest.mark.parametrize(("key", "modifiers", "text"), [
    (Qt.Key_A, Qt.NoModifier, "a"), (Qt.Key_A, Qt.ShiftModifier, "A"),
    (Qt.Key_A, Qt.ControlModifier, "\x01"), (Qt.Key_Z, Qt.ControlModifier, "\x1a"),
    (Qt.Key_7, Qt.ShiftModifier, "&"), (Qt.Key_Semicolon, Qt.ShiftModifier, ":"),
    (Qt.Key_BracketLeft, Qt.ShiftModifier, "{"), (Qt.Key_Return, Qt.NoModifier, "\r"),
    (Qt.Key_Escape, Qt.NoModifier, "\x1b"), (Qt.Key_Backspace, Qt.NoModifier, "\x08"),
    (Qt.Key_F1, Qt.NoModifier, ""), (Qt.Key_3, Qt.ControlModifier, ""),
])
def test_native_key_text(offscreen, key, modifiers, text):
    window = Editor()
    window.show()
    offscreen._platform.inject(KeyEvent(window.winId(), key, 12, True, False, modifiers))
    offscreen.processEvents()
    assert window.keys == [(key, text)]


def test_caps_lock(offscreen):
    editor = Editor()
    editor.show()
    QTest.keyClick(editor, Qt.Key_CapsLock)
    QTest.keyClick(editor, Qt.Key_A)
    QTest.keyClick(editor, Qt.Key_A, Qt.ShiftModifier)
    assert editor.keys[-2:] == [(Qt.Key_A, "A"), (Qt.Key_A, "a")]


def test_ime_preedit_and_cursor_rect(offscreen):
    window = QWidget()
    outer = QWidget(window)
    outer.move(10, 20)
    editor = Editor(outer, ime=True)
    editor.move(30, 40)
    window.show()
    QTest.inputMethod(editor, "日本語", "日", cursor=2)
    preedit, commit = editor.ime
    assert preedit.preeditString() == "日本語"
    cursor, fmt = preedit.attributes()
    assert (cursor.type, cursor.start, cursor.length) == (QInputMethodEvent.Cursor, 2, 1)
    assert (fmt.type, fmt.length) == (QInputMethodEvent.TextFormat, 3)
    assert fmt.value.underline()
    assert commit.commitString() == "日"
    assert offscreen._platform.textInputRect == (window.winId(), 43, 64, 2, 12)
    editor.cursor_rectangle.translate(7, 9)
    offscreen.inputMethod().update(Qt.ImCursorRectangle)
    assert offscreen._platform.textInputRect == (window.winId(), 50, 73, 2, 12)
    editor.setAttribute(Qt.WA_InputMethodEnabled, False)
    assert not offscreen._platform.textInputActive


def test_inactive_window_remembers_focus(offscreen):
    a = Editor()
    b, (first, second, _third, _fourth) = _window_with_editors()
    b.show()
    a.show()
    offscreen.processEvents()
    second.setFocus()
    assert not second.focus_events
    assert a.hasFocus()
    b.activateWindow()
    assert QTest.qWaitForWindowActive(b)
    assert b.focusWidget() is second
    assert second.focus_events == [(QEvent.FocusIn, Qt.ActiveWindowFocusReason)]


def test_signal_spy_wait(offscreen):
    widget = QWidget()
    signal = widget.windowTitleChanged
    spy = QSignalSpy(signal)
    assert not spy.wait(0)
    QTimer.singleShot(1, lambda: widget.setWindowTitle("Ready"))
    assert spy.wait(100)
    assert spy == [["Ready"]]
    assert spy.signal() is signal


def test_warn_and_ignore():
    QTest.ignoreMessage(1, b"expected")
    QTest.qWarn("expected")
    with pytest.warns(UserWarning, match="unexpected"):
        QTest.qWarn("unexpected")


def test_query_modifiers_reads_platform_before_dispatch(offscreen):
    window = Editor()
    window.show()
    offscreen._platform.inject(KeyEvent(window.winId(), Qt.Key_A, 12, True, False, Qt.ShiftModifier))
    assert offscreen.keyboardModifiers() == Qt.NoModifier
    assert offscreen.queryKeyboardModifiers() == Qt.ShiftModifier
    offscreen.processEvents()
    assert offscreen.keyboardModifiers() == Qt.ShiftModifier


def test_reparent_subtree_preserves_creation_order(offscreen):
    old, new = QWidget(), QWidget()
    subtree = QWidget(old)
    first = Editor(subtree)
    second = Editor(subtree)
    third = Editor(first)
    subtree.setParent(new)
    assert subtree.nextInFocusChain() is first
    assert first.nextInFocusChain() is second
    assert second.nextInFocusChain() is third
    assert third.nextInFocusChain() is new
