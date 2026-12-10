"""Shared action, status, and popup helpers for application widgets."""

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import Qt
from kestrelui.gui import QIcon
from kestrelui.gui.events import QStatusTipEvent


def status_tip(widget, text):
    """Deliver a status tip to the first accepting ancestor."""
    while widget is not None and not widget._deleted:
        event = QStatusTipEvent(text)
        event.ignore()
        type(widget._kestrel_app).sendEvent(widget, event)
        if event.isAccepted():
            break
        widget = type(widget).parentWidget(widget)


def mnemonic(text):
    """Extract the first mnemonic, ignoring escaped ampersands."""
    while "&" in text:
        _, _, text = text.partition("&")
        if not text:
            break
        if text[0] != "&":
            return text[0].casefold()
        text = text[1:]
    return ""


def action_args(owner, args):
    """Construct a convenience action and connect its optional receiver."""
    from .action import QAction

    if not args:
        raise TypeError("expected an action or text")
    if isinstance(args[0], QAction):
        if len(args) != 1:
            raise TypeError("expected a single action")
        return args[0]
    count = 2 if isinstance(args[0], QIcon) else 1
    action = QAction(*args[:count], owner)
    for arg in args[count:]:
        if callable(arg):
            _signal(action, "triggered").connect(arg)
        else:
            action.setShortcut(arg)
    return action


def view_action(widget, title):
    """Build a checkable action that follows a widget's explicit visibility."""
    from .action import QAction

    action = QAction(title, widget)
    type(action).setCheckable(action, True)
    type(action).setChecked(action, not type(widget).isHidden(widget))
    _signal(action, "triggered").connect(_virtual(widget, "setVisible"))
    return action


def oriented(orientation, length, breadth):
    """Convert along/across dimensions to width and height."""
    return (length, breadth) if orientation == Qt.Horizontal else (breadth, length)
