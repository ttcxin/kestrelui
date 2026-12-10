"""Functional checks for command history and group actions."""

from itertools import product

import pytest

from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtWidgets import QUndoCommand, QUndoGroup, QUndoStack, QUndoView, QWidget
from kestrelui.test import QSignalSpy, QTest, offscreen


class Append(QUndoCommand):
    def __init__(self, target, text, merge_id=-1, parent=None):
        super().__init__("Append " + text + "\nType", parent)
        self.target = target
        self.value = text
        self.merge_id = merge_id

    def redo(self):
        self.target.extend(self.value)

    def undo(self):
        del self.target[-len(self.value):]

    def id(self):
        return self.merge_id

    def mergeWith(self, other):
        self.value += other.value
        self.setText("Append " + self.value + "\nType")
        return True


@pytest.mark.parametrize("operations", tuple(product("pur", repeat=4)))
def test_history_sequences(operations):
    target, recorded = [], []
    index = 0
    stack = QUndoStack()
    for i, operation in enumerate(operations):
        if operation == "p":
            stack.push(Append(target, str(i)))
            recorded[index:] = [str(i)]
            index += 1
        elif operation == "u":
            stack.undo()
            index = max(0, index - 1)
        else:
            stack.redo()
            index = min(index + 1, len(recorded))
        assert target == recorded[:index]
        assert stack.index() == index
        assert stack.count() == len(recorded)
        assert stack.canUndo() == (index > 0)
        assert stack.canRedo() == (index < len(recorded))
        assert stack.undoText() == ("Type" if index else "")
        assert stack.redoText() == ("Type" if index < len(recorded) else "")


@pytest.mark.parametrize("limit", [0, 1, 2, 3, 5, 8])
@pytest.mark.parametrize("count", [0, 1, 2, 5, 10])
def test_limits(limit, count):
    target = []
    stack = QUndoStack()
    stack.setUndoLimit(limit)
    for n in range(count):
        stack.push(Append(target, str(n)))
    kept = min(limit or count, count)
    assert stack.undoLimit() == limit
    assert stack.count() == kept
    assert stack.cleanIndex() == (0 if kept == count else -1)
    stack.setIndex(0)
    assert len(target) == count - kept
    stack.setIndex(count)
    assert len(target) == count


@pytest.mark.parametrize("saved", range(5))
@pytest.mark.parametrize("undo_count", range(5))
def test_branch_after_marking_clean(saved, undo_count):
    target = []
    stack = QUndoStack()
    for n in range(4):
        if n == saved:
            stack.setClean()
        stack.push(Append(target, str(n)))
    if saved == 4:
        stack.setClean()
    signals = QSignalSpy(stack.cleanChanged)
    stack.setIndex(4 - undo_count)
    assert stack.isClean() == (saved == 4 - undo_count)
    clean_before_push = stack.isClean()
    stack.push(Append(target, "z"))
    assert not stack.canRedo()
    assert stack.cleanIndex() == (saved if saved <= 4 - undo_count else -1)
    assert not stack.isClean()
    if clean_before_push:
        assert signals[-1] == [False]


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("depth", [1, 2, 3, 4, 5])
def test_macros(nested, depth):
    stack = QUndoStack()
    indexes = QSignalSpy(stack.indexChanged)
    target = []
    stack.beginMacro("Typing")
    for level in range(depth):
        if nested:
            stack.beginMacro(f"Line {level}")
        stack.push(Append(target, str(level)))
        assert not stack.canUndo() and not stack.canRedo()
        if nested:
            stack.endMacro()
    stack.endMacro()
    assert indexes == [[1]]
    assert stack.count() == 1
    assert stack.undoText() == "Typing"
    assert stack.command(0).childCount() == depth
    stack.undo()
    assert target == []
    stack.redo()
    assert target == list(map(str, range(depth)))


@pytest.mark.parametrize("first,second,clean", tuple(product((1, 2), (1, 2), (False, True))))
def test_merge_ids_and_clean_boundary(first, second, clean):
    target = []
    stack = QUndoStack()
    stack.push(Append(target, "a", first))
    if clean:
        stack.setClean()
    stack.push(Append(target, "b", second))
    merged = first == second and not clean
    assert stack.count() == (1 if merged else 2)
    assert stack.text(0) == ("Append ab" if merged else "Append a")
    stack.undo()
    assert target == ([] if merged else ["a"])


def test_obsolete_and_clear():
    target = []
    stack = QUndoStack()
    command = Append(target, "a")
    command.setObsolete(True)
    stack.push(command)
    assert target == [] and stack.count() == 0
    stack.push(Append(target, "b"))
    stack.resetClean()
    assert not stack.isClean()
    stack.clear()
    assert target == ["b"] and stack.index() == 0 and stack.isClean()


@pytest.mark.parametrize("prefix,expected", [("", "Undo Type"), ("Reverse", "Reverse Type"), ("Undo %1", "Undo Type")])
def test_group_actions_follow_active_stack(prefix, expected):
    with offscreen():
        host = QWidget()
        group = QUndoGroup(host)
        first, second = QUndoStack(group), QUndoStack(group)
        target = []
        first.push(Append(target, "a"))
        action = group.createUndoAction(host, prefix)
        redo = group.createRedoAction(host)
        spy = QSignalSpy(group.activeStackChanged)
        first.setActive()
        assert action.text() == expected and action.isEnabled()
        action.trigger()
        assert not action.isEnabled()
        assert redo.text() == "Redo Type" and redo.isEnabled()
        second.setActive()
        assert not redo.isEnabled() and not action.isEnabled()
        group.removeStack(second)
        assert spy == [[first], [second], [None]]


@pytest.mark.parametrize("row", range(5))
def test_click_history_position(row):
    with offscreen() as app:
        target = []
        stack = QUndoStack()
        for n in range(4):
            stack.push(Append(target, str(n)))
        view = QUndoView(stack)
        view.setEmptyLabel("Initial document")
        assert view.model().index(0, 0).data() == "Initial document"
        view.resize(260, 180)
        view.show()
        app.processEvents()
        point = view.visualRect(view.model().index(row, 0)).center()
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=QPoint(point))
        assert stack.index() == row
        assert view.currentIndex().row() == row
        assert target == list(map(str, range(row)))


def test_view_actions_and_group_follow_destruction():
    from kestrelui.core import delete

    with offscreen():
        host = QWidget()
        group = QUndoGroup(host)
        stack = QUndoStack()
        group.addStack(stack)
        stack.setActive()
        view = QUndoView(group, host)
        action = group.createUndoAction(host)
        stack.push(QUndoCommand("Open"))
        assert action.isEnabled()
        delete(stack)
        assert view.stack() is None and not action.isEnabled()
        replacement = QUndoStack()
        group.addStack(replacement)
        replacement.setActive()
        delete(group)
        assert view.group() is None and replacement.isActive()
        delete(action)
