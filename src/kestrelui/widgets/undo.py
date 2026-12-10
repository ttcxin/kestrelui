"""Command history, shared actions and a selectable undo history."""

from contextlib import contextmanager

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QAbstractListModel, QModelIndex, QObject, Qt, pyqtSignal
from kestrelui.gui import QIcon

from .action import QAction
from .listview import QListView


class QUndoCommand:
    """A reversible operation, optionally owned by a parent command."""

    def __init__(self, text="", parent=None):
        if isinstance(text, QUndoCommand):
            text, parent = "", text
        self._children = []
        self._obsolete = False
        type(self).setText(self, text)
        if parent is not None:
            parent._children.append(self)

    def text(self):
        """Return the label displayed in the history."""
        return self._text

    def actionText(self):
        """Return the label used in undo and redo actions."""
        return self._action_text

    def setText(self, text):
        """Set the history label and an optional newline-separated action label."""
        self._text, separator, action = str(text).partition("\n")
        self._action_text = action if separator else self._text

    def redo(self):
        """Apply this operation or redo its children in insertion order."""
        for command in self._children:
            command.redo()

    def undo(self):
        """Reverse this operation or undo its children in reverse order."""
        for command in reversed(self._children):
            command.undo()

    def id(self):
        """Return the merge identifier, or -1 to disable merging."""
        return -1

    def mergeWith(self, other):
        """Absorb an already-applied operation when possible."""
        return False

    def isObsolete(self):
        """Return whether the stack should discard this operation."""
        return self._obsolete

    def setObsolete(self, obsolete):
        """Mark this operation for removal when the stack processes it."""
        self._obsolete = bool(obsolete)

    def childCount(self):
        """Return the number of child operations."""
        return len(self._children)

    def child(self, index):
        """Return a child operation by position, or None."""
        return self._children[index] if 0 <= index < len(self._children) else None


class _UndoActions(QObject):
    indexChanged = pyqtSignal(int)
    cleanChanged = pyqtSignal(bool)
    canUndoChanged = pyqtSignal(bool)
    canRedoChanged = pyqtSignal(bool)
    undoTextChanged = pyqtSignal(str)
    redoTextChanged = pyqtSignal(str)

    def createUndoAction(self, parent, prefix=""):
        """Create an action that follows the next undo operation."""
        return self._action(parent, prefix, "Undo", self.undo, self.canUndo,
                            self.undoText, _signal(self, "canUndoChanged"), _signal(self, "undoTextChanged"))

    def createRedoAction(self, parent, prefix=""):
        """Create an action that follows the next redo operation."""
        return self._action(parent, prefix, "Redo", self.redo, self.canRedo,
                            self.redoText, _signal(self, "canRedoChanged"), _signal(self, "redoTextChanged"))

    def _action(self, parent, prefix, default, trigger, enabled, description, enabled_signal, text_signal):
        action = QAction(parent)

        def update(text):
            if "%1" in prefix:
                label = prefix.replace("%1", text).strip()
            else:
                label = " ".join(filter(None, (prefix or default, text)))
            action.setText(label)

        action.triggered.connect(lambda _checked=False: trigger())
        text_link = text_signal.connect(update)
        enabled_signal.connect(action.setEnabled)

        def release(*_):
            if text_link:
                text_signal.disconnect(text_link)

        action.destroyed.connect(release)
        action.setEnabled(enabled())
        update(description())
        return action


class QUndoStack(_UndoActions):
    """Maintain a linear history with command merging and nested macros."""

    _historyChanged = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._commands = []
        self._index = self._clean = self._limit = 0
        self._macros = []
        self._group = None
        if isinstance(parent, QUndoGroup):
            parent.addStack(self)

    @contextmanager
    def _change(self, history=False):
        previous = self._state()
        yield
        self._notify(previous)
        if history:
            self._historyChanged.emit()

    def _state(self):
        return self._index, type(self).canUndo(self), type(self).undoText(self), type(self).canRedo(self), type(self).redoText(self), type(self).isClean(self)

    def _notify(self, previous):
        signals = (_signal(self, "indexChanged"), _signal(self, "canUndoChanged"), _signal(self, "undoTextChanged"),
                   _signal(self, "canRedoChanged"), _signal(self, "redoTextChanged"), _signal(self, "cleanChanged"))
        current = self._state()
        index_changed = previous[0] != current[0]
        for position, (signal, old, value) in enumerate(zip(signals, previous, current)):
            if old != value or (index_changed and 0 < position < 5):
                signal.emit(value)

    def _truncate(self):
        del self._commands[self._index:]
        if self._clean > self._index:
            self._clean = -1

    def _trim(self):
        extra = len(self._commands) - self._limit
        if self._limit and extra > 0:
            del self._commands[:extra]
            self._index -= extra
            self._clean = self._clean - extra if self._clean >= extra else -1

    def _drop(self, index):
        del self._commands[index]
        if self._clean > index:
            self._clean = -1

    def push(self, command):
        """Redo and record a command, discarding the previous redo branch."""
        with self._change(history=True):
            if not command.isObsolete():
                command.redo()
            if self._macros:
                commands = self._macros[-1]._children
                can_merge = bool(commands)
            else:
                self._truncate()
                commands = self._commands
                can_merge = bool(commands) and self._index != self._clean
            last = commands[-1] if can_merge else None
            if last is not None and last.id() != -1 and last.id() == command.id() and last.mergeWith(command):
                if last.isObsolete():
                    commands.pop()
                    if not self._macros:
                        self._index -= 1
                elif not self._macros:
                    _signal(self, "indexChanged").emit(self._index)
            elif not command.isObsolete():
                commands.append(command)
                if not self._macros:
                    self._index += 1
                    self._trim()

    def undo(self):
        """Undo the command just before the current index."""
        if type(self).canUndo(self):
            type(self).setIndex(self, self._index - 1)

    def redo(self):
        """Redo the command at the current index."""
        if type(self).canRedo(self):
            type(self).setIndex(self, self._index + 1)

    def canUndo(self):
        """Return whether an applied command can be undone."""
        return not self._macros and self._index > 0

    def canRedo(self):
        """Return whether a recorded command can be reapplied."""
        return not self._macros and self._index < len(self._commands)

    def undoText(self):
        """Return the next undo action's label."""
        return self._commands[self._index - 1].actionText() if type(self).canUndo(self) else ""

    def redoText(self):
        """Return the next redo action's label."""
        return self._commands[self._index].actionText() if type(self).canRedo(self) else ""

    def index(self):
        """Return the number of applied top-level commands."""
        return self._index

    def setIndex(self, index):
        """Undo or redo operations to reach a history position."""
        if self._macros:
            return
        target = max(0, min(int(index), len(self._commands)))
        if target == self._index:
            return
        with self._change(history=True):
            while self._index > target:
                self._index -= 1
                command = self._commands[self._index]
                if not command.isObsolete():
                    command.undo()
                if command.isObsolete():
                    self._drop(self._index)
            while self._index < target:
                command = self._commands[self._index]
                if not command.isObsolete():
                    command.redo()
                if command.isObsolete():
                    self._drop(self._index)
                    target -= 1
                else:
                    self._index += 1

    def count(self):
        """Return the number of recorded top-level commands."""
        return len(self._commands)

    def command(self, index):
        """Return the command at an index, or None."""
        return self._commands[index] if 0 <= index < type(self).count(self) else None

    def text(self, index):
        """Return the history label of a command."""
        command = type(self).command(self, index)
        return command.text() if command is not None else ""

    def cleanIndex(self):
        """Return the saved history position, or -1 if it is unreachable."""
        return self._clean

    def setClean(self):
        """Mark the current position as saved."""
        if not self._macros:
            with self._change(history=True):
                self._clean = self._index

    def isClean(self):
        """Return whether the current position is the saved position."""
        return not self._macros and self._clean == self._index

    def resetClean(self):
        """Forget the saved position."""
        with self._change(history=True):
            self._clean = -1

    def undoLimit(self):
        """Return the maximum history length, or zero for unlimited history."""
        return self._limit

    def setUndoLimit(self, limit):
        """Set a history limit while the stack is empty."""
        if not self._commands:
            self._limit = max(0, int(limit))

    def beginMacro(self, text):
        """Collect subsequent commands into one undoable operation."""
        with self._change(history=True):
            parent = self._macros[-1] if self._macros else None
            command = QUndoCommand(text, parent)
            if parent is None:
                self._truncate()
                self._commands.append(command)
            self._macros.append(command)

    def endMacro(self):
        """Finish collecting commands for the innermost macro."""
        if self._macros:
            with self._change(history=True):
                self._macros.pop()
                if not self._macros:
                    self._index += 1
                    self._trim()

    def clear(self):
        """Discard the history and leave the edited state intact."""
        with self._change(history=True):
            self._commands.clear()
            self._macros.clear()
            self._index = self._clean = 0

    def isActive(self):
        """Return whether this stack receives its group's undo and redo."""
        return self._group is None or self._group.activeStack() is self

    def setActive(self, active=True):
        """Activate this stack in its group, or deactivate it."""
        if self._group is not None and (active or type(self).isActive(self)):
            self._group.setActiveStack(self if active else None)


class QUndoGroup(_UndoActions):
    """Forward history queries and actions to the active stack."""

    activeStackChanged = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stacks = []
        self._active = None
        self._destroy_hooks = {}

    def _destroy(self):
        if not self._destroying:
            type(self).blockSignals(self, True)
            for stack in list(self._stacks):
                type(self).removeStack(self, stack)
        super()._destroy()

    def addStack(self, stack):
        """Register a stack, transferring it from its previous group."""
        if stack._group is self:
            return
        if stack._group is not None:
            stack._group.removeStack(stack)
        self._stacks.append(stack)
        stack._group = self
        callback = lambda *_: type(self).removeStack(self, stack)
        self._destroy_hooks[stack] = callback
        stack.destroyed.connect(callback)

    def removeStack(self, stack):
        """Unregister a stack and deactivate it if necessary."""
        if stack in self._stacks:
            if stack is self._active:
                type(self).setActiveStack(self, None)
            self._stacks.remove(stack)
            stack.destroyed.disconnect(self._destroy_hooks.pop(stack))
            stack._group = None

    def stacks(self):
        """Return the registered stacks."""
        return list(self._stacks)

    def activeStack(self):
        """Return the stack receiving undo and redo."""
        return self._active

    def setActiveStack(self, stack):
        """Activate a registered stack, or pass None to clear activation."""
        if stack is self._active or (stack is not None and stack not in self._stacks):
            return
        names = ("indexChanged", "canUndoChanged", "undoTextChanged",
                 "canRedoChanged", "redoTextChanged", "cleanChanged")
        old, self._active = self._active, stack
        for name, value in zip(names, stack._state() if stack is not None else (0, False, "", False, "", True)):
            signal = _signal(self, name)
            if old is not None:
                getattr(old, name).disconnect(signal)
            if stack is not None:
                getattr(stack, name).connect(signal)
            signal.emit(value)
        _signal(self, "activeStackChanged").emit(stack)

    def undo(self):
        """Undo on the active stack."""
        if self._active is not None:
            self._active.undo()

    def redo(self):
        """Redo on the active stack."""
        if self._active is not None:
            self._active.redo()

    def canUndo(self):
        """Return whether the active stack can undo."""
        return self._active is not None and self._active.canUndo()

    def canRedo(self):
        """Return whether the active stack can redo."""
        return self._active is not None and self._active.canRedo()

    def undoText(self):
        """Return the active stack's next undo label."""
        return self._active.undoText() if self._active is not None else ""

    def redoText(self):
        """Return the active stack's next redo label."""
        return self._active.redoText() if self._active is not None else ""

    def isClean(self):
        """Return whether the active stack is clean."""
        return self._active is None or self._active.isClean()


class _History(QAbstractListModel):
    def rowCount(self, parent=QModelIndex()):
        stack = _class_method(_virtual(self, "parent")(), "stack")()
        return stack.count() + 1 if stack is not None and not parent.isValid() else 0

    def data(self, index, role=Qt.DisplayRole):
        view = _virtual(self, "parent")()
        stack = view.stack()
        if not index.isValid() or stack is None:
            return None
        row = index.row()
        if role == Qt.DisplayRole:
            return stack.text(row - 1) if row else view.emptyLabel()
        if role == Qt.DecorationRole and row == stack.cleanIndex():
            return view.cleanIcon()
        return None


class QUndoView(QListView):
    """Show the positions of a stack or the active stack of a group."""

    def __init__(self, stack=None, parent=None):
        if stack is not None and not isinstance(stack, (QUndoStack, QUndoGroup)):
            stack, parent = None, stack
        super().__init__(parent)
        self._stack = self._group = None
        self._empty_label = "<empty>"
        self._clean_icon = QIcon()
        _virtual(self, "setModel")(_History(self))
        _signal(self, "clicked").connect(self._jump)
        _signal(self, "activated").connect(self._jump)
        if isinstance(stack, QUndoGroup):
            type(self).setGroup(self, stack)
        else:
            type(self).setStack(self, stack)

    def _jump(self, index):
        if self._stack is not None and index.isValid():
            self._stack.setIndex(index.row())

    def _refresh(self):
        _class_method(type(self).model(self), "beginResetModel")()
        _class_method(type(self).model(self), "endResetModel")()
        if self._stack is not None:
            type(self).setCurrentIndex(self, _virtual(type(self).model(self), "index")(self._stack.index(), 0))

    def _observe(self, stack):
        if self._stack is not None:
            self._stack._historyChanged.disconnect(self._refresh)
            self._stack.destroyed.disconnect(self._stack_destroyed)
        self._stack = stack
        if stack is not None:
            stack._historyChanged.connect(self._refresh)
            stack.destroyed.connect(self._stack_destroyed)
        self._refresh()

    def _stack_destroyed(self, stack):
        if self._stack is stack:
            self._observe(None)

    def _group_destroyed(self, group):
        if self._group is group:
            type(self).setGroup(self, None)

    def stack(self):
        """Return the currently displayed stack."""
        return self._stack

    def setStack(self, stack):
        """Display a stack directly and stop following any group."""
        if self._group is not None:
            self._group.activeStackChanged.disconnect(self._observe)
            self._group.destroyed.disconnect(self._group_destroyed)
            self._group = None
        self._observe(stack)

    def group(self):
        """Return the group being followed."""
        return self._group

    def setGroup(self, group):
        """Follow a group's active stack."""
        type(self).setStack(self, None)
        self._group = group
        if group is not None:
            group.activeStackChanged.connect(self._observe)
            group.destroyed.connect(self._group_destroyed)
            self._observe(group.activeStack())

    def emptyLabel(self):
        """Return the label shown before the first command."""
        return self._empty_label

    def setEmptyLabel(self, label):
        """Set the label shown before the first command."""
        self._empty_label = str(label)
        self._refresh()

    def cleanIcon(self):
        """Return the icon marking the clean position."""
        return QIcon(self._clean_icon)

    def setCleanIcon(self, icon):
        """Set the icon marking the clean position."""
        self._clean_icon = QIcon(icon)
        self._refresh()
