"""Shared availability and exclusion for related actions."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, Signal

from .action import QAction


class QActionGroup(QObject):
    """Coordinate enabled state, visibility, and checked actions."""

    class ExclusionPolicy(IntEnum):
        """Determine how many actions may remain checked."""
        None_ = 0
        Exclusive = 1
        ExclusiveOptional = 2

    None_, Exclusive, ExclusiveOptional = ExclusionPolicy
    triggered = Signal(QAction)
    hovered = Signal(QAction)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions = {}
        self._policy = self.Exclusive
        self._enabled = self._visible = True

    def addAction(self, *args):
        """Associate an action or create one from text and an optional icon."""
        if len(args) == 1 and isinstance(args[0], QAction):
            action = args[0]
        else:
            return QAction(*args, self)
        if action in self._actions:
            return action
        if action.actionGroup() is not None:
            action.actionGroup().removeAction(action)
        action._group = self

        def trigger(checked=False):
            _signal(self, "triggered").emit(action)

        def hover():
            _signal(self, "hovered").emit(action)

        self._actions[action] = (trigger, hover)
        action.triggered.connect(trigger)
        action.hovered.connect(hover)
        if action.isChecked():
            self._select(action)
        action._notify()
        return action

    def removeAction(self, action):
        """Remove the group's association with an action."""
        connections = self._actions.pop(action, None)
        if connections is not None:
            action.triggered.disconnect(connections[0])
            action.hovered.disconnect(connections[1])
            action._group = None
            action._notify()

    def actions(self):
        """Return the actions in group order."""
        return list(self._actions)

    def checkedAction(self):
        """Return a checked action, or None if none is checked."""
        return next((action for action in self._actions if action.isChecked()), None)

    def _select(self, action):
        if self._policy != self.None_:
            for other in type(self).actions(self):
                if other is not action and other.isChecked():
                    other.setChecked(False)

    def exclusionPolicy(self):
        """Return the check-state policy."""
        return self._policy

    def setExclusionPolicy(self, policy):
        """Choose the check-state policy."""
        self._policy = self.ExclusionPolicy(policy)
        self._select(type(self).checkedAction(self))

    def isExclusive(self):
        """Return whether the group enforces exclusive selection."""
        return self._policy != self.None_

    def setExclusive(self, exclusive):
        """Choose ordinary exclusive or independent selection."""
        type(self).setExclusionPolicy(self, self.Exclusive if exclusive else self.None_)

    def isEnabled(self):
        """Return whether the group permits activation."""
        return self._enabled

    def setEnabled(self, enabled):
        """Set the group's enabled state."""
        self._set_state("_enabled", enabled)

    def setDisabled(self, disabled):
        """Disable or enable the group."""
        type(self).setEnabled(self, not disabled)

    def isVisible(self):
        """Return whether the group permits presentation."""
        return self._visible

    def setVisible(self, visible):
        """Set the group's visibility."""
        self._set_state("_visible", visible)

    def _set_state(self, attribute, value):
        before = [(action, action.isVisible(), action.isEnabled()) for action in self._actions]
        setattr(self, attribute, bool(value))
        for action, visible, enabled in before:
            if (visible, enabled) != (action.isVisible(), action.isEnabled()):
                action._notify()

    def _destroy(self):
        for action in type(self).actions(self):
            type(self).removeAction(self, action)
        super()._destroy()
