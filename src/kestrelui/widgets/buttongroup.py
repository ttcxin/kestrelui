"""Exclusive and independent groups of abstract buttons."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, Signal

from ._buttons_properties import _ButtonProperties
from .abstractbutton import QAbstractButton


class QButtonGroup(_ButtonProperties, QObject):
    """Manage a set of buttons and report interactions by object and ID."""

    _property_readers = {"exclusive": None}

    buttonClicked = Signal([QAbstractButton], [int])
    buttonPressed = Signal([QAbstractButton], [int])
    buttonReleased = Signal([QAbstractButton], [int])
    buttonToggled = Signal([QAbstractButton, bool], [int, bool])
    idClicked = Signal(int)
    idPressed = Signal(int)
    idReleased = Signal(int)
    idToggled = Signal(int, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = {}
        self._exclusive = True
        self._checked_button = None

    def addButton(self, button, id=-1):
        """Associate a button, assigning a negative ID when omitted."""
        if not isinstance(button, QAbstractButton):
            raise TypeError("button must be a QAbstractButton")
        if type(button).group(button) is not None:
            button.group().removeButton(button)
        identifier = int(id)
        if identifier == -1:
            identifier = min(-1, *self._buttons.values()) - 1 if self._buttons else -2
        self._buttons[button] = identifier
        button._group = self
        if type(button).isChecked(button):
            self._record_checked(button)
            if self._exclusive:
                for other in type(self).buttons(self):
                    if other is not button and other.isChecked():
                        other._set_checked(False, call_hook=True, force=True)

    def removeButton(self, button):
        """Detach a button without changing its state or parent."""
        if button in self._buttons:
            del self._buttons[button]
            button._group = None
            if self._checked_button is button:
                self._find_checked()

    def buttons(self):
        """Return the buttons in insertion order."""
        return list(self._buttons)

    def button(self, id):
        """Return the button for an identifier, or None."""
        return next((button for button, identifier in self._buttons.items() if identifier == id), None)

    def id(self, button):
        """Return a button's identifier, or -1 for a nonmember."""
        return self._buttons.get(button, -1)

    def setId(self, button, id):
        """Change an existing member's identifier. The value -1 is reserved."""
        if button in self._buttons and id != -1:
            self._buttons[button] = int(id)

    def checkedButton(self):
        """Return the current checked button, if there is one."""
        return self._checked_button

    def checkedId(self):
        """Return the current checked button's identifier, or -1."""
        return type(self).id(self, self._checked_button)

    def exclusive(self):
        """Return whether subsequent selections are exclusive."""
        return self._exclusive

    def setExclusive(self, exclusive):
        """Set whether subsequent selections are exclusive."""
        self._exclusive = bool(exclusive)

    def _find_checked(self):
        self._checked_button = next((button for button in self._buttons if type(button).isChecked(button)), None)

    def _record_checked(self, button):
        if type(button).isChecked(button):
            self._checked_button = button
        elif self._checked_button is button:
            self._find_checked()

    def _emit_button_signal(self, name, button, *args):
        suffix = name.capitalize()
        identifier = type(self).id(self, button)
        if name != "toggled":
            args = ()
        _signal(self, "id" + suffix).emit(identifier, *args)
        if not self._deleted and not button._deleted:
            signal = _signal(self, "button" + suffix)
            overload = (int, bool) if name == "toggled" else int
            signal[overload].emit(identifier, *args)
            if not self._deleted and not button._deleted:
                signal.emit(button, *args)

    def _destroy(self):
        for button in type(self).buttons(self):
            type(self).removeButton(self, button)
        super()._destroy()
