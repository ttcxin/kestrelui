"""Reusable commands shared by widgets, menus, and tool bars."""

from enum import IntEnum
from weakref import WeakKeyDictionary

from kestrelui.core._dispatch import _signal
from kestrelui.core import QEvent, QObject, Qt, Signal
from kestrelui.core.object import _method_property
from kestrelui.gui import QFont, QIcon, QKeySequence
from kestrelui.gui.events import QActionEvent

from ._app_support import status_tip
from .shortcut import QShortcut


class _ActionShortcut(QObject):
    """One registration per sequence, independent of presentation count."""

    def __init__(self, action, key):
        super().__init__(action)
        self._key = key
        self._id = next(QShortcut._ids)
        self._kestrel_app = action._kestrel_app
        self._kestrel_app._shortcuts[self] = None

    def id(self):
        return self._id

    def isEnabled(self):
        return type(self).parent(self).isEnabled()

    def autoRepeat(self):
        return type(self).parent(self).autoRepeat()

    def context(self):
        return type(self).parent(self).shortcutContext()

    def _shortcut_widgets(self):
        action = type(self).parent(self)
        for widget in action.associatedWidgets():
            # A hidden menu still presents its commands through a visible
            # menu bar, tool button, or another containing menu.
            yield from widget._action_shortcut_hosts()

    def event(self, event):
        if event.type() == QEvent.Shortcut:
            if not event.isAmbiguous():
                type(self).parent(self).trigger()
            return True
        return super().event(event)

    def _destroy(self):
        self._kestrel_app._shortcuts.pop(self, None)
        super()._destroy()


def _field(name, convert, description, *, copy=False):
    """Define a stored QAction property with change notification."""
    def get(self):
        value = getattr(self, "_" + name)
        return convert(value) if copy else value

    def set_(self, value):
        self._set(name, convert(value))

    get.__name__ = name
    get.__doc__ = f"Return {description}."
    set_.__name__ = "set" + name[0].upper() + name[1:]
    set_.__doc__ = f"Set {description}."
    return get, set_


def _plain(text):
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&").replace("...", "").replace("…", "")


class QAction(QObject):
    """A command with shared state, optional shortcuts, and presentation metadata."""

    class Priority(IntEnum):
        """Priority used when presenting actions."""
        LowPriority = 0
        NormalPriority = 128
        HighPriority = 256

    class MenuRole(IntEnum):
        """Menu placement hints retained for compatibility."""
        NoRole = 0
        TextHeuristicRole = 1
        ApplicationSpecificRole = 2
        AboutQtRole = 3
        AboutRole = 4
        PreferencesRole = 5
        QuitRole = 6

    class ActionEvent(IntEnum):
        """Kinds of explicit activation."""
        Trigger = 0
        Hover = 1

    LowPriority, NormalPriority, HighPriority = Priority
    (NoRole, TextHeuristicRole, ApplicationSpecificRole, AboutQtRole, AboutRole,
     PreferencesRole, QuitRole) = MenuRole
    Trigger, Hover = ActionEvent

    triggered = Signal(bool)
    toggled = Signal(bool)
    changed = Signal()
    hovered = Signal()
    _property_readers = dict.fromkeys(("text", "iconText", "toolTip", "statusTip", "whatsThis",
                                      "shortcut", "shortcutContext", "data", "priority", "menuRole",
                                      "autoRepeat", "font"))
    _property_readers.update(checkable="isCheckable", checked="isChecked", enabled="isEnabled",
                             visible="isVisible", separator="isSeparator",
                             iconVisibleInMenu="isIconVisibleInMenu",
                             shortcutVisibleInContextMenu="isShortcutVisibleInContextMenu")

    def __init__(self, *args, parent=None, **properties):
        from .actiongroup import QActionGroup

        icon = args[0] if args and isinstance(args[0], QIcon) else QIcon()
        if args and isinstance(args[0], QIcon):
            args = args[1:]
        text = args[0] if args and isinstance(args[0], str) else ""
        if args and isinstance(args[0], str):
            args = args[1:]
        if len(args) > 1:
            raise TypeError("expected optional icon, text, and parent")
        super().__init__(args[0] if args else parent)
        self._text, self._icon = text, icon
        self._iconText = self._toolTip = ""
        self._statusTip = self._whatsThis = ""
        self._shortcutContext = Qt.WindowShortcut
        self._sequences = []
        self._registrations = []
        self._kestrel_app = None
        self._widgets = WeakKeyDictionary()
        self._graphics_widgets = WeakKeyDictionary()
        self._checkable = self._checked = self._separator = False
        self._enabled = self._visible = self._autoRepeat = True
        self._iconVisibleInMenu = self._shortcutVisibleInContextMenu = True
        self._data = self._menu = self._group = None
        self._priority, self._menuRole = self.NormalPriority, self.TextHeuristicRole
        self._font = QFont()
        if isinstance(type(self).parent(self), QActionGroup):
            type(self).parent(self).addAction(self)
        for name, value in properties.items():
            if isinstance(getattr(type(self), name, None), Signal):
                _signal(self, name).connect(value)
                continue
            _, setter = _method_property(self, name)
            if setter is None:
                raise TypeError(f"Unknown QAction property or signal: {name}")
            setter(value)

    text, setText = _field("text", str, "the action label")
    icon, setIcon = _field("icon", QIcon, "the action icon", copy=True)
    statusTip, setStatusTip = _field("statusTip", str, "the status-bar help")
    whatsThis, setWhatsThis = _field("whatsThis", str, "the contextual help")
    shortcutContext, setShortcutContext = _field("shortcutContext", Qt.ShortcutContext, "the shortcut scope")
    data, setData = _field("data", lambda value: value, "the application data")
    priority, setPriority = _field("priority", Priority, "the presentation priority")
    menuRole, setMenuRole = _field("menuRole", MenuRole, "the menu placement hint")
    autoRepeat, setAutoRepeat = _field("autoRepeat", bool, "whether shortcut auto-repeat is enabled")
    isIconVisibleInMenu, setIconVisibleInMenu = _field("iconVisibleInMenu", bool, "whether menus show the icon")
    isShortcutVisibleInContextMenu, setShortcutVisibleInContextMenu = _field(
        "shortcutVisibleInContextMenu", bool, "whether context menus show the shortcut")
    font, setFont = _field("font", QFont, "the action font", copy=True)
    isSeparator, setSeparator = _field("separator", bool, "whether the action is a separator")
    menu, setMenu = _field("menu", lambda value: value, "the associated menu")

    def _set(self, name, value, *, force=False):
        field = "_" + name
        if force or getattr(self, field) != value:
            setattr(self, field, value)
            self._notify()

    def _notify(self):
        for widget in type(self).associatedWidgets(self):
            widget._send(QActionEvent(QEvent.ActionChanged, self))
        _signal(self, "changed").emit()

    def iconText(self):
        """Return icon text, deriving it from the label when empty."""
        return self._iconText or _plain(self._text)

    def setIconText(self, text):
        """Set the short label for icon presentations."""
        self._set("iconText", str(text))

    def toolTip(self):
        """Return the explicit tooltip or the short label."""
        return self._toolTip or type(self).iconText(self)

    def setToolTip(self, text):
        """Set the tooltip text."""
        self._set("toolTip", str(text))

    def shortcut(self):
        """Return the first shortcut, or an empty sequence."""
        return QKeySequence(self._sequences[0]) if self._sequences else QKeySequence()

    def shortcuts(self):
        """Return all shortcut sequences."""
        return [QKeySequence(key) for key in self._sequences]

    def setShortcut(self, shortcut):
        """Replace the shortcut list with a single sequence."""
        key = QKeySequence(shortcut)
        type(self).setShortcuts(self, [key] if not key.isEmpty() else [])

    def setShortcuts(self, shortcuts):
        """Replace the shortcut list with sequences or a standard binding."""
        if isinstance(shortcuts, QKeySequence.StandardKey):
            shortcuts = QKeySequence.keyBindings(shortcuts)
        keys = []
        for sequence in shortcuts:
            key = QKeySequence(sequence)
            if not key.isEmpty() and key not in keys:
                keys.append(key)
        if keys != self._sequences:
            self._sequences = keys
            self._register()
            self._notify()

    def _register(self):
        for registration in self._registrations:
            registration._destroy()
        self._registrations.clear()
        if self._kestrel_app is not None:
            self._kestrel_app._cancel_shortcut_sequence()
            if self._widgets:
                self._registrations = [_ActionShortcut(self, key) for key in self._sequences]

    def _associate(self, widget):
        first = not self._widgets
        self._widgets[widget] = None
        if first:
            self._kestrel_app = widget._kestrel_app
            self._register()

    def _dissociate(self, widget):
        self._widgets.pop(widget, None)
        if not self._widgets:
            self._register()
            self._kestrel_app = None


    def associatedGraphicsWidgets(self):
        """Return the graphics widgets presenting this action."""
        return [widget for widget in self._graphics_widgets if not widget._deleted]

    def parentWidget(self):
        """Return the owning QWidget when the action has one."""
        from .widget import QWidget

        parent = QObject.parent(self)
        return parent if isinstance(parent, QWidget) else None

    def associatedWidgets(self):
        """Return widgets currently presenting the action."""
        return [widget for widget in self._widgets if not widget._deleted]

    def isEnabled(self):
        """Return whether this visible action and its group allow activation."""
        return self._enabled and type(self).isVisible(self) and (self._group is None or self._group.isEnabled())

    def setEnabled(self, enabled):
        """Set the action's own enabled state."""
        old = type(self).isEnabled(self)
        self._enabled = bool(enabled)
        if old != type(self).isEnabled(self):
            self._notify()

    def setDisabled(self, disabled):
        """Disable or enable the action."""
        type(self).setEnabled(self, not disabled)

    def isVisible(self):
        """Return whether this action and its group permit presentation."""
        return self._visible and (self._group is None or self._group.isVisible())

    def setVisible(self, visible):
        """Set the action's own visibility."""
        old = type(self).isVisible(self)
        self._visible = bool(visible)
        if old != type(self).isVisible(self):
            self._notify()

    def isCheckable(self):
        """Return whether the action supports a checked state."""
        return self._checkable

    def setCheckable(self, checkable):
        """Allow or disallow a checked state."""
        self._set("checkable", bool(checkable))

    def isChecked(self):
        """Return whether the action is checkable and checked."""
        return self._checkable and self._checked

    def setChecked(self, checked):
        """Change the check state without triggering the action."""
        checked = bool(checked)
        if self._checkable and self._checked != checked:
            self._checked = checked
            if self._group is not None and checked:
                self._group._select(self)
            self._notify()
            _signal(self, "toggled").emit(checked)

    def toggle(self):
        """Invert the check state."""
        type(self).setChecked(self, not type(self).isChecked(self))

    def actionGroup(self):
        """Return the group controlling the action, if any."""
        return self._group

    def setActionGroup(self, group):
        """Move the action to a different group or clear its membership."""
        if group is not None:
            group.addAction(self)
        elif self._group is not None:
            self._group.removeAction(self)

    def trigger(self):
        """Activate an enabled action and update its check state."""
        type(self).activate(self, self.Trigger)

    def hover(self):
        """Emit the action's hover notification."""
        type(self).activate(self, self.Hover)

    def activate(self, event):
        """Process an explicit trigger or hover activation."""
        if not type(self).isEnabled(self) or self._separator:
            return
        if event == self.Hover:
            _signal(self, "hovered").emit()
        elif event == self.Trigger:
            group = self._group
            if self._checkable and not (type(self).isChecked(self) and group is not None
                                         and group.exclusionPolicy() == group.Exclusive):
                type(self).toggle(self)
            _signal(self, "triggered").emit(type(self).isChecked(self))

    def showStatusText(self, widget=None):
        """Send the action status tip to the supplied or owning widget."""
        from .widget import QWidget
        widget = type(self).parent(self) if widget is None else widget
        if isinstance(widget, QWidget):
            status_tip(widget, type(self).statusTip(self))
            return True
        return False

    def _destroy(self):
        if not self._deleted:
            for widget in (*type(self).associatedWidgets(self), *type(self).associatedGraphicsWidgets(self)):
                widget.removeAction(self)
            if self._group is not None:
                self._group.removeAction(self)
        super()._destroy()
