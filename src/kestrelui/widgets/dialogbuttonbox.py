"""Platform-ordered dialog commands and role-specific signals."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core._signedflag import _SignedFlag
from kestrelui.core import Qt, Signal
from kestrelui.gui.keysequence import _platform

from .abstractbutton import QAbstractButton
from .layout import QBoxLayout
from .pushbutton import QPushButton
from .widget import QWidget


class QDialogButtonBox(QWidget):
    """Lay out standard or custom dialog buttons by their semantic roles."""

    class ButtonRole(IntEnum):
        """Semantic roles for deciding order and completion behavior."""
        InvalidRole = -1
        AcceptRole = 0
        RejectRole = 1
        DestructiveRole = 2
        ActionRole = 3
        HelpRole = 4
        YesRole = 5
        NoRole = 6
        ResetRole = 7
        ApplyRole = 8

    class StandardButton(_SignedFlag):
        """Flags identifying the standard buttons."""
        NoButton = 0
        Ok = 0x400
        Save = 0x800
        SaveAll = 0x1000
        Open = 0x2000
        Yes = 0x4000
        YesToAll = 0x8000
        No = 0x10000
        NoToAll = 0x20000
        Abort = 0x40000
        Retry = 0x80000
        Ignore = 0x100000
        Close = 0x200000
        Cancel = 0x400000
        Discard = 0x800000
        Help = 0x1000000
        Apply = 0x2000000
        Reset = 0x4000000
        RestoreDefaults = 0x8000000
        ButtonMask = -769
        Default = 256
        Escape = 512
        FirstButton = 1024
        FlagMask = 768
        LastButton = 134217728
        NoAll = 131072
        YesAll = 32768

    StandardButtons = StandardButton
    (InvalidRole, AcceptRole, RejectRole, DestructiveRole, ActionRole, HelpRole,
     YesRole, NoRole, ResetRole, ApplyRole) = ButtonRole
    locals().update(StandardButton.__members__)

    clicked = Signal(QAbstractButton)
    accepted = Signal()
    rejected = Signal()
    helpRequested = Signal()

    def __init__(self, *args, buttons=None, orientation=Qt.Horizontal, parent=None):
        for arg in args:
            if isinstance(arg, QWidget) or arg is None:
                parent = arg
            elif isinstance(arg, Qt.Orientation):
                orientation = arg
            elif buttons is None:
                buttons = arg
            else:
                orientation = arg
        super().__init__(parent)
        self._orientation = Qt.Orientation(orientation)
        self._center = False
        self._entries = {}
        self._layout_box = QBoxLayout(self._box_direction(), self)
        type(self._layout_box).setContentsMargins(self._layout_box, 0, 0, 0, 0)
        type(self._layout_box).setSpacing(self._layout_box, 8)
        type(self).setStandardButtons(self, self.NoButton if buttons is None else buttons)

    def _box_direction(self):
        return QBoxLayout.LeftToRight if self._orientation == Qt.Horizontal else QBoxLayout.TopToBottom

    def orientation(self):
        """Return the orientation of the button strip."""
        return self._orientation

    def setOrientation(self, orientation):
        """Choose horizontal or vertical button placement."""
        self._orientation = Qt.Orientation(orientation)
        self._layout_box.setDirection(self._box_direction())
        self._rebuild()

    def centerButtons(self):
        """Return whether the buttons are centered."""
        return self._center

    def setCenterButtons(self, enabled):
        """Choose between centered and trailing-aligned buttons."""
        self._center = bool(enabled)
        self._rebuild()

    def addButton(self, button, role=None):
        """Add a standard command or a labelled/custom button with a role."""
        standard = self.NoButton
        existing = isinstance(button, QAbstractButton)
        if role is None:
            standard = self.StandardButton(button)
            if standard not in _STANDARD:
                return None
            duplicate = type(self).button(self, standard)
            if duplicate is not None:
                return duplicate
            text, role = _STANDARD[standard]
            button = QPushButton(text, self)
        elif isinstance(button, str):
            button = QPushButton(button, self)
        role = self.ButtonRole(role)
        if role == self.InvalidRole:
            return None
        if button in self._entries:
            type(self).removeButton(self, button)

        def clicked(checked=False):
            self._click(button, role)

        self._entries[button] = role, standard, clicked
        _signal(button, "clicked").connect(clicked)
        type(button).setParent(button, self)
        type(button).show(button)
        self._rebuild()
        return None if existing else button

    def _click(self, button, role):
        _signal(self, "clicked").emit(button)
        if self._deleted:
            return
        if role in (self.AcceptRole, self.YesRole):
            _signal(self, "accepted").emit()
        elif role in (self.RejectRole, self.NoRole):
            _signal(self, "rejected").emit()
        elif role == self.HelpRole:
            _signal(self, "helpRequested").emit()

    def button(self, which):
        """Find the push button representing a standard command."""
        if which == self.NoButton:
            return None
        return next((button for button, entry in self._entries.items() if entry[1] == which), None)

    def buttons(self):
        """Return all associated buttons."""
        return list(self._entries)

    def buttonRole(self, button):
        """Return the role assigned to a button."""
        return self._entries.get(button, (self.InvalidRole,))[0]

    def standardButton(self, button):
        """Return a button's standard identity, if present."""
        return self._entries.get(button, (None, self.NoButton))[1]

    def standardButtons(self):
        """Return the flags identifying present standard buttons."""
        buttons = self.NoButton
        for _, standard, _ in self._entries.values():
            buttons |= standard
        return buttons

    def setStandardButtons(self, buttons):
        """Replace standard buttons, retaining separately added custom buttons."""
        buttons = self.StandardButton(buttons)
        for button in type(self).buttons(self):
            standard = type(self).standardButton(self, button)
            if standard and not standard & buttons:
                type(self).removeButton(self, button)
                button.deleteLater()
        for standard in _STANDARD:
            if standard & buttons and type(self).button(self, standard) is None:
                type(self).addButton(self, standard)

    def removeButton(self, button):
        """Detach a button without deleting it."""
        entry = self._entries.pop(button, None)
        if entry is not None:
            button.clicked.disconnect(entry[2])
            self._layout_box.removeWidget(button)
            button.hide()
            button.setParent(None)
            self._rebuild()

    def clear(self):
        """Remove and dispose of all buttons."""
        for button in type(self).buttons(self):
            type(self).removeButton(self, button)
            button.deleteLater()

    def _ordered(self):
        order = _role_order()
        return sorted(self._entries, key=lambda button: order.index(type(self).buttonRole(self, button)))

    def _rebuild(self):
        box = self._layout_box
        while _virtual(box, "count")():
            _virtual(box, "takeAt")(0)
        type(box).addStretch(box)
        for button in self._ordered():
            type(box).addWidget(box, button)
        if self._center:
            box.addStretch()

    def showEvent(self, event):
        """Provide a default accept button when the dialog has none."""
        from .dialog import QDialog
        window = type(self).window(self)
        if isinstance(window, QDialog) and window._main_default is None:
            default = next((button for button in self._ordered() if isinstance(button, QPushButton)
                            and type(self).buttonRole(self, button) == self.AcceptRole), None)
            if default is not None:
                default.setDefault(True)


_B = QDialogButtonBox
_STANDARD = {
    _B.Ok: ("OK", _B.AcceptRole), _B.Open: ("Open", _B.AcceptRole),
    _B.Save: ("Save", _B.AcceptRole), _B.SaveAll: ("Save All", _B.AcceptRole),
    _B.Cancel: ("Cancel", _B.RejectRole), _B.Close: ("Close", _B.RejectRole),
    _B.Discard: ("Discard", _B.DestructiveRole), _B.Apply: ("Apply", _B.ApplyRole),
    _B.Reset: ("Reset", _B.ResetRole), _B.RestoreDefaults: ("Restore Defaults", _B.ResetRole),
    _B.Help: ("Help", _B.HelpRole), _B.Yes: ("Yes", _B.YesRole), _B.YesToAll: ("Yes to All", _B.YesRole),
    _B.No: ("No", _B.NoRole), _B.NoToAll: ("No to All", _B.NoRole),
    _B.Abort: ("Abort", _B.RejectRole), _B.Retry: ("Retry", _B.AcceptRole),
    _B.Ignore: ("Ignore", _B.AcceptRole),
}


def _role_order():
    prefix = (_B.HelpRole, _B.ResetRole, _B.ApplyRole, _B.ActionRole)
    if _platform() == "mac":
        return (*prefix, _B.DestructiveRole, _B.NoRole, _B.RejectRole, _B.YesRole, _B.AcceptRole)
    return (*prefix, _B.AcceptRole, _B.YesRole, _B.NoRole, _B.DestructiveRole, _B.RejectRole)
