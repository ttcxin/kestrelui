import pytest

from kestrelui.core import QEvent, QPoint, Qt, delete
from kestrelui.platform.base import KeyEvent, WindowEvent, WindowEventKind
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QApplication, QShortcut, QWidget


class Receiver(QWidget):
    def __init__(self, parent=None, flags=Qt.Widget):
        super().__init__(parent, flags)
        self.setFocusPolicy(Qt.StrongFocus)
        self.keys = []
        self.presses = []
        self.focus = []
        self.transitions = []
        self.override = False

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride and self.override:
            event.accept()
            return True
        if event.type() in (QEvent.WindowActivate, QEvent.WindowDeactivate):
            self.transitions.append(event.type())
        return super().event(event)

    def keyPressEvent(self, event):
        self.keys.append(event.key())

    def mousePressEvent(self, event):
        self.presses.append(event.pos())

    def focusInEvent(self, event):
        self.focus.append((event.type(), event.reason()))

    def focusOutEvent(self, event):
        self.focus.append((event.type(), event.reason()))


@pytest.mark.parametrize(("context", "visible", "related", "fires"), [
    (Qt.WindowShortcut, True, True, True),
    (Qt.WindowShortcut, True, False, False),
    (Qt.WindowShortcut, False, True, False),
    (Qt.ApplicationShortcut, True, False, True),
    (Qt.ApplicationShortcut, False, False, True),
    (Qt.WidgetShortcut, True, True, False),
    (Qt.WidgetShortcut, True, False, False),
    (Qt.WidgetWithChildrenShortcut, True, True, True),
    (Qt.WidgetWithChildrenShortcut, True, False, False),
])
def test_shortcut_contexts(offscreen, context, visible, related, fires):
    window = QWidget()
    parent = QWidget(window)
    target = Receiver(parent)
    target.setGeometry(0, 0, 30, 20)
    alternate = Receiver()
    alternate.show()
    if not visible:
        parent.hide()
    window.show()
    if not related:
        alternate.activateWindow()
    shortcut = QShortcut("Ctrl+K", parent, context=context)
    spy = QSignalSpy(shortcut.activated)
    current = target if related else alternate
    QTest.keyClick(current, Qt.Key_K, Qt.ControlModifier)
    assert bool(spy) == fires


@pytest.mark.parametrize("pause", [0.0, 1.49, 1.51, 2.0])
@pytest.mark.parametrize("intervening", ["none", "modifier", "unmatched"])
def test_shortcut_chord(offscreen, pause, intervening):
    clock = [10.0]
    offscreen._clock = lambda: clock[0]
    root = Receiver()
    root.show()
    shortcut = QShortcut("Ctrl+K, Ctrl+C", root)
    spy = QSignalSpy(shortcut.activated)
    QTest.keyClick(root, Qt.Key_K, Qt.ControlModifier)
    assert root.keys == []
    assert spy == []
    clock[0] += pause
    if intervening == "unmatched":
        QTest.keyClick(root, Qt.Key_X)
    elif intervening == "modifier":
        QTest.keyClick(root, Qt.Key_Control)
    QTest.keyClick(root, Qt.Key_C, Qt.ControlModifier)
    matches = pause < 1.5 and intervening != "unmatched"
    assert (spy == [[]]) == matches
    assert (Qt.Key_C in root.keys) is not matches


@pytest.mark.parametrize("count", [2, 3, 4])
def test_ambiguous_shortcuts_rotate(offscreen, count):
    root = Receiver()
    root.show()
    shortcuts = [QShortcut("Ctrl+P", root) for _ in range(count)]
    spies = [QSignalSpy(shortcut.activatedAmbiguously) for shortcut in shortcuts]
    normal = [QSignalSpy(shortcut.activated) for shortcut in shortcuts]
    for index in range(count):
        QTest.keyClick(root, Qt.Key_P, Qt.ControlModifier)
        assert [len(spy) for spy in spies] == [int(position <= index) for position in range(count)]
    assert not any(normal)
    assert not root.keys


@pytest.mark.parametrize("autorepeat", [False, True])
@pytest.mark.parametrize("override", [False, True])
def test_shortcut_override_and_repeat(offscreen, autorepeat, override):
    root = Receiver()
    root.show()
    root.override = override
    shortcut = QShortcut("Ctrl+K", root)
    shortcut.setAutoRepeat(autorepeat)
    spy = QSignalSpy(shortcut.activated)
    offscreen._platform.inject(KeyEvent(root.winId(), Qt.Key_K, 0, True, True, Qt.ControlModifier))
    offscreen.processEvents()
    assert bool(spy) == (autorepeat and not override)
    assert bool(root.keys) != bool(spy)
    delete(shortcut)
    QTest.keyClick(root, Qt.Key_K, Qt.ControlModifier)
    assert root.keys[-1] == Qt.Key_K


@pytest.mark.parametrize("levels", [1, 2, 3])
@pytest.mark.parametrize("button", [Qt.LeftButton, Qt.RightButton, Qt.MiddleButton])
def test_outside_popup_consumed_and_restores_focus(offscreen, levels, button):
    root = Receiver()
    root.setGeometry(0, 0, 200, 200)
    root.show()
    offscreen.processEvents()
    popup_owner = root
    popups = []
    for index in range(levels):
        popup = Receiver(popup_owner, Qt.Popup)
        popup.setGeometry(10 + index, 10 + index, 30, 40)
        popup.show()
        popup_owner = popup
        popups.append(popup)
    assert QApplication.activePopupWidget() is popups[-1]
    assert QApplication.activeWindow() is root
    assert root.focus[-1] == (QEvent.FocusOut, Qt.PopupFocusReason)
    QTest.keyClick(root, Qt.Key_Escape)
    assert popups[-1].keys == [Qt.Key_Escape]
    assert popups[-1].isVisible()
    QTest.mouseClick(root, button, pos=QPoint(180, 150))
    assert root.presses == []
    assert all(not popup.isVisible() for popup in popups)
    assert QApplication.activePopupWidget() is None
    assert root.focus[-1] == (QEvent.FocusIn, Qt.PopupFocusReason)
    assert root.transitions == [QEvent.WindowActivate]


def test_click_in_popup_uses_its_coordinates(offscreen):
    root = Receiver()
    root.setGeometry(100, 120, 300, 300)
    root.show()
    offscreen.processEvents()
    popup = Receiver(root, Qt.Popup)
    popup.setGeometry(140, 160, 80, 80)
    popup.show()
    QTest.mouseClick(root, pos=QPoint(50, 51))
    assert popup.presses == [QPoint(10, 11)]
    assert not root.presses


@pytest.mark.parametrize("modality", [Qt.WindowModal, Qt.ApplicationModal])
@pytest.mark.parametrize("origin", ["owner", "sibling", "descendant", "modal"])
def test_modal_input(offscreen, modality, origin):
    owner = Receiver()
    owner.setGeometry(0, 0, 100, 100)
    unrelated = Receiver()
    unrelated.setGeometry(120, 0, 100, 100)
    for window in (unrelated, owner):
        window.show()
    offscreen.processEvents()
    dialog = Receiver(owner, Qt.Dialog)
    dialog.setGeometry(220, 0, 100, 100)
    dialog.setWindowModality(modality)
    dialog.show()
    child_window = Receiver(dialog, Qt.Tool)
    child_window.setGeometry(350, 0, 100, 100)
    child_window.show()
    offscreen.processEvents()
    target = {"owner": owner, "sibling": unrelated, "descendant": child_window, "modal": dialog}[origin]
    QTest.mouseClick(target)
    allowed = origin in ("modal", "descendant") or origin == "sibling" and modality == Qt.WindowModal
    assert bool(target.presses) == allowed
    total = sum(len(window.keys) for window in (owner, unrelated, dialog, child_window))
    QTest.keyClick(target, Qt.Key_A)
    assert sum(len(window.keys) for window in (owner, unrelated, dialog, child_window)) == total + int(allowed)
    if not allowed:
        offscreen._platform.inject(WindowEvent(target.winId(), WindowEventKind.CLOSE_REQUESTED))
        offscreen.processEvents()
        assert target.isVisible()
    assert QApplication.activeModalWidget() is dialog
    dialog.hide()
    assert QApplication.activeModalWidget() is None
    QTest.mouseClick(owner)
    assert bool(owner.presses)


def test_popup_before_first_native_batch(offscreen):
    window = Receiver()
    window.show()
    popup = Receiver(window, Qt.Popup)
    popup.show()
    offscreen.processEvents()
    assert offscreen.activeWindow() is window
    assert popup.hasFocus()
    popup.hide()
    assert window.hasFocus()
