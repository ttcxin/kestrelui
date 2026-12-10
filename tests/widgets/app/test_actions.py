"""Action metadata, association events, group transitions, and shortcuts."""

import itertools

import pytest

from kestrelui.core import QEvent, QObject, Qt, delete
from kestrelui.gui import QFont, QKeySequence
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QAction, QActionGroup, QMainWindow, QMenu, QWidget


_PROPERTIES = (
    ("text", "&Start", "A && B"),
    ("iconText", "Short", "Other"),
    ("toolTip", "Information", "Another tip"),
    ("statusTip", "Status", "Done"),
    ("whatsThis", "Help", "More"),
    ("shortcutContext", Qt.WidgetShortcut, Qt.WidgetWithChildrenShortcut),
    ("data", {"doc": 2}, ["a", "b"]),
    ("priority", QAction.HighPriority, QAction.LowPriority),
    ("menuRole", QAction.AboutRole, QAction.QuitRole),
    ("autoRepeat", False, True),
    ("iconVisibleInMenu", False, True),
    ("shortcutVisibleInContextMenu", False, True),
    ("checkable", True, False),
    ("separator", True, False),
    ("enabled", False, True),
    ("visible", False, True),
    ("font", QFont("monospace", 12), QFont("serif", 9)),
)
_BOOLEAN_GETTERS = {"iconVisibleInMenu", "shortcutVisibleInContextMenu", "checkable",
                    "separator", "enabled", "visible"}


@pytest.mark.parametrize("name,first,second", _PROPERTIES, ids=[prop[0] for prop in _PROPERTIES])
@pytest.mark.parametrize("parented,associated", list(itertools.product((False, True), repeat=2)))
def test_action_property_change(app, name, first, second, parented, associated):
    host = QWidget()
    action = QAction("Initial", host if parented else None)
    if associated:
        host.addAction(action)
    spy = QSignalSpy(action.changed)
    setter = getattr(action, "set" + name[0].upper() + name[1:])
    getter = getattr(action, "is" + name[0].upper() + name[1:] if name in _BOOLEAN_GETTERS else name)
    setter(first)
    assert getter() == first
    setter(first)
    assert len(spy) == 1
    setter(second)
    assert getter() == second
    assert len(spy) == 2
    assert action.associatedWidgets() == ([host] if associated else [])
    assert action.parent() is (host if parented else None)


@pytest.mark.parametrize("ctx", [Qt.WidgetShortcut, Qt.WidgetWithChildrenShortcut,
                                Qt.WindowShortcut, Qt.ApplicationShortcut])
@pytest.mark.parametrize("focus", ["owner", "child", "sibling", "other"])
@pytest.mark.parametrize("available", ["enabled", "disabled", "hidden", "removed"])
def test_action_shortcut_context(app, ctx, focus, available):
    window = QWidget()
    owner = QWidget(window)
    child = QWidget(owner)
    sibling = QWidget(window)
    other = QWidget()
    for widget in (owner, child, sibling, other):
        widget.setFocusPolicy(Qt.StrongFocus)
    action = QAction()
    action.setShortcuts(["Ctrl+Alt+K", "Ctrl+Alt+J"])
    action.setShortcutContext(ctx)
    owner.addAction(action)
    spy = QSignalSpy(action.triggered)
    window.show()
    other.show()
    app.processEvents()
    target = {"owner": owner, "child": child, "sibling": sibling, "other": other}[focus]
    app.setActiveWindow(target)
    target.setFocus()
    if available == "disabled":
        action.setEnabled(False)
    elif available == "hidden":
        action.setVisible(False)
    elif available == "removed":
        owner.removeAction(action)
    QTest.keyClick(target, Qt.Key_K, Qt.ControlModifier | Qt.AltModifier)
    QTest.keyClick(target, Qt.Key_J, Qt.ControlModifier | Qt.AltModifier)
    applicable = (ctx == Qt.ApplicationShortcut or focus == "owner"
                  or ctx == Qt.WindowShortcut and focus != "other"
                  or ctx == Qt.WidgetWithChildrenShortcut and focus == "child")
    assert spy == ([[False], [False]] if available == "enabled" and applicable else [])


@pytest.mark.parametrize("policy", [QActionGroup.None_, QActionGroup.Exclusive, QActionGroup.ExclusiveOptional])
@pytest.mark.parametrize("operations", list(itertools.product("ab", repeat=4)))
def test_group_toggle_transactions(app, policy, operations):
    group = QActionGroup()
    group.setExclusionPolicy(policy)
    actions = {key: group.addAction(key) for key in "ab"}
    expected = {"a": False, "b": False}
    history = QSignalSpy(group.triggered)
    for action in actions.values():
        assert action.actionGroup() is group
        action.setCheckable(True)
    for letter in operations:
        actions[letter].trigger()
        if policy == group.None_:
            expected[letter] = not expected[letter]
        elif policy == group.ExclusiveOptional and expected[letter]:
            expected[letter] = False
        else:
            expected = {key: key == letter for key in "ab"}
        assert {key: action.isChecked() for key, action in actions.items()} == expected
        assert group.checkedAction() is next((actions[key] for key, checked in expected.items() if checked), None)
    assert history == [[actions[key]] for key in operations]


@pytest.mark.parametrize("visible,enabled", list(itertools.product((False, True), repeat=2)))
@pytest.mark.parametrize("group_visible,group_enabled", list(itertools.product((False, True), repeat=2)))
def test_group_preserves_local_availability(app, visible, enabled, group_visible, group_enabled):
    group = QActionGroup()
    action = QAction(group)
    action.setVisible(visible)
    action.setEnabled(enabled)
    group.setVisible(group_visible)
    group.setEnabled(group_enabled)
    assert action.isVisible() == (visible and group_visible)
    assert action.isEnabled() == (visible and enabled and group_visible and group_enabled)
    group.setVisible(True)
    group.setEnabled(True)
    assert action.isVisible() == visible
    assert action.isEnabled() == (visible and enabled)
    group.removeAction(action)
    assert action.actionGroup() is None
    assert group.actions() == []


def test_action_event_lifecycle(app):
    class Host(QWidget):
        def __init__(self):
            super().__init__()
            self.events = []

        def actionEvent(self, event):
            self.events.append((event.type(), event.action(), event.before()))

    host = Host()
    first = QAction("One")
    second = QAction("Two")
    host.addAction(second)
    host.insertAction(second, first)
    first.setData(8)
    assert host.actions() == [first, second]
    assert set(first.associatedWidgets()) == {host}
    host.removeAction(second)
    delete(first)
    assert not host.actions()
    assert host.events == [(QEvent.ActionAdded, second, None), (QEvent.ActionAdded, first, second),
                           (QEvent.ActionChanged, first, None), (QEvent.ActionRemoved, second, None),
                           (QEvent.ActionRemoved, first, None)]


def test_duplicate_presentations_register_one_shortcut(app):
    window = QMainWindow()
    bar = window.addToolBar("Tool Bar")
    menu = window.menuBar().addMenu("&File")
    nested = menu.addMenu("&Recent")
    action = nested.addAction("Saved")
    action.setShortcut("Ctrl+S")
    bar.addAction(action)
    window.addAction(action)
    window.show()
    app.processEvents()
    spy = QSignalSpy(action.triggered)
    QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
    assert spy == [[False]]
    assert len(action._registrations) == 1


def test_action_text_fallbacks(app):
    action = QAction("&Open && Close…")
    assert action.iconText() == "Open & Close"
    assert action.toolTip() == action.iconText()
    action.setIconText("Open / Close")
    assert action.toolTip() == "Open / Close"
    action.setToolTip("Open a document")
    assert action.toolTip() == "Open a document"


def test_shortcut_change_and_chords(app):
    window = QWidget()
    action = QAction(QObject())
    window.addAction(action)
    action.setShortcut(QKeySequence("Ctrl+K, Ctrl+C"))
    spy = QSignalSpy(action.triggered)
    window.show()
    app.processEvents()
    QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
    assert spy == []
    QTest.keyClick(window, Qt.Key_C, Qt.ControlModifier)
    assert spy == [[False]]
    action.setShortcut("Alt+F")
    QTest.keyClick(window, Qt.Key_K, Qt.ControlModifier)
    QTest.keyClick(window, Qt.Key_C, Qt.ControlModifier)
    assert spy == [[False]]
    QTest.keyClick(window, Qt.Key_F, Qt.AltModifier)
    assert len(spy) == 2
