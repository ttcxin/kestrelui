"""Role-based colour palettes for application styles."""

from enum import IntEnum

from kestrelui.core import Qt

from .brush import QBrush
from .color import QColor
from .tokens import tokenColor


class _ColorRole(IntEnum):
    """Identify the UI role that a brush fills."""

    WindowText = Foreground = 0
    Button = 1
    Light = 2
    Midlight = 3
    Dark = 4
    Mid = 5
    Text = 6
    BrightText = 7
    ButtonText = 8
    Base = 9
    Window = Background = 10
    Shadow = 11
    Highlight = 12
    HighlightedText = 13
    Link = 14
    LinkVisited = 15
    AlternateBase = 16
    NoRole = 17
    ToolTipBase = 18
    ToolTipText = 19
    PlaceholderText = 20
    NColorRoles = 21


class _ColorGroup(IntEnum):
    """Identify the interaction group for a set of role brushes."""

    Active = Normal = 0
    Disabled = 1
    Inactive = 2
    NColorGroups = 3
    Current = 4
    All = 5


_GROUPS = (_ColorGroup.Active, _ColorGroup.Disabled, _ColorGroup.Inactive)
_ROLES = tuple(role for role in _ColorRole if role not in (_ColorRole.NoRole, _ColorRole.NColorRoles))
_ROLE_MASK = sum(1 << role for role in _ROLES)
_FIELDS = ("WindowText", "Button", "Light", "Dark", "Mid", "Text", "BrightText", "Base", "Window")
_ROLE_TOKENS = {
    "Window": "window", "WindowText": "text", "Base": "surface", "AlternateBase": "window",
    "Text": "text", "Button": "surface", "ButtonText": "text", "Highlight": "accent",
    "HighlightedText": "on-accent", "PlaceholderText": "text-secondary", "Link": "accent",
    "ToolTipBase": "tooltip-bg", "ToolTipText": "tooltip-text", "Mid": "border",
    "Dark": "border-strong", "Light": "surface", "Midlight": "divider", "Shadow": "shadow",
    "BrightText": "on-accent", "LinkVisited": "accent-pressed",
}
_TEXT_ROLES = {"WindowText", "Text", "BrightText", "ButtonText", "HighlightedText", "Link",
               "LinkVisited", "ToolTipText", "PlaceholderText"}


def _theme_brushes(dark):
    return {(group, role): QBrush(tokenColor(
        "text-disabled" if group == _ColorGroup.Disabled and role.name in _TEXT_ROLES
        else _ROLE_TOKENS[role.name], dark))
        for group in _GROUPS for role in _ROLES}


_DEFAULT = _theme_brushes(False)


class QPalette:
    """A value palette with active, inactive and disabled role brushes."""

    __slots__ = ("_brushes", "_current", "_explicit")

    ColorGroup = _ColorGroup
    ColorRole = _ColorRole

    def __init__(self, *args):
        self._brushes = _DEFAULT
        self._current = self.Active
        self._explicit = 0
        if not args:
            return
        if len(args) == 1 and isinstance(args[0], QPalette):
            other = args[0]
            self._brushes, self._current, self._explicit = other._brushes, other._current, other._explicit
        elif len(args) == 9:
            self.setColorGroup(self.All, *args)
        elif len(args) in (1, 2):
            button = QColor(args[0])
            window = QColor(args[-1])
            text = QColor(Qt.white if window.value() < 128 else Qt.black)
            base = QColor(Qt.black if window.value() < 128 else Qt.white)
            self.setColorGroup(self.All, text, button, button.lighter(150), button.darker(150),
                               button.darker(125), text, Qt.white, base, window)
            self.setColor(self.Disabled, self.WindowText, text.darker(150) if text.value() else Qt.darkGray)
            self.setColor(self.Disabled, self.ButtonText, self.color(self.Disabled, self.WindowText))
            self.setColor(self.Disabled, self.Text, self.color(self.Disabled, self.WindowText))
        else:
            raise TypeError("expected a palette, one or two colours, or nine brushes")

    def currentColorGroup(self):
        """Return the group used for role-only lookups."""
        return self._current

    def setCurrentColorGroup(self, group):
        """Select the group used for role-only lookups."""
        if group in _GROUPS:
            self._current = self.ColorGroup(group)

    def _group(self, group):
        return self._current if group == self.Current else self.ColorGroup(group)

    def _role_brush(self, args):
        group, role = (self._current, args[0]) if len(args) == 1 else args
        return self._brushes.get((self._group(group), self.ColorRole(role)))

    def brush(self, *args):
        """Return a copy of the brush for a role and optional group."""
        return QBrush(self._role_brush(args))

    def color(self, *args):
        """Return the colour for a role and optional group."""
        brush = self._role_brush(args)
        return brush.color() if brush is not None else QColor(Qt.black)

    def setBrush(self, *args):
        """Set a role brush for one group or for all groups."""
        group, role, brush = (self.All, *args) if len(args) == 2 else args
        group, role = self._group(group), self.ColorRole(role)
        if role not in _ROLES:
            return
        groups = _GROUPS if group == self.All else (group,)
        self._brushes = self._brushes | {(g, role): QBrush(brush) for g in groups if g in _GROUPS}
        self._explicit |= 1 << role

    def _with_role_brushes(self, roles):
        result = QPalette(self)
        result._brushes = self._brushes.copy()
        for role, brush in roles:
            for group in _GROUPS:
                result._brushes[group, role] = brush
            result._explicit |= 1 << role
        return result

    def setColor(self, *args):
        """Set a solid role colour for one group or for all groups."""
        self.setBrush(*args[:-1], QBrush(QColor(args[-1])))

    def setColorGroup(self, group, *brushes):
        """Set the nine basic brushes of a colour group."""
        if len(brushes) != len(_FIELDS):
            raise TypeError("expected nine colour-group brushes")
        for role, brush in zip(_FIELDS, brushes):
            self.setBrush(group, self.ColorRole[role], brush)

    def isBrushSet(self, group, role):
        """Return whether the role is marked as explicitly assigned."""
        return self._group(group) in _GROUPS and bool(self._explicit & (1 << self.ColorRole(role)))

    def resolve(self, other=None):
        """Return the role mask, set a mask, or overlay this palette on another."""
        if other is None:
            return self._explicit
        if isinstance(other, int):
            self._explicit = other
            return None
        result = QPalette(self)
        if not self._explicit:
            result._brushes = other._brushes
        elif self._brushes is not other._brushes:
            result._brushes = {key: self._brushes[key] if self._explicit & (1 << key[1]) else brush
                               for key, brush in other._brushes.items()}
        result._explicit |= other._explicit
        return result

    def isCopyOf(self, other):
        """Return whether this palette shares its brush data with another."""
        return isinstance(other, QPalette) and self._brushes is other._brushes

    def isEqual(self, first, second):
        """Return whether the two groups have equal brushes for every role."""
        return all(self.brush(first, role) == self.brush(second, role) for role in _ROLES)

    def __eq__(self, other):
        if not isinstance(other, QPalette):
            return NotImplemented
        return self._brushes == other._brushes

    def windowText(self):
        """Return the WindowText brush for the current group."""
        return self.brush(self.WindowText)

    def button(self):
        """Return the Button brush for the current group."""
        return self.brush(self.Button)

    def light(self):
        """Return the Light brush for the current group."""
        return self.brush(self.Light)

    def midlight(self):
        """Return the Midlight brush for the current group."""
        return self.brush(self.Midlight)

    def dark(self):
        """Return the Dark brush for the current group."""
        return self.brush(self.Dark)

    def mid(self):
        """Return the Mid brush for the current group."""
        return self.brush(self.Mid)

    def text(self):
        """Return the Text brush for the current group."""
        return self.brush(self.Text)

    def brightText(self):
        """Return the BrightText brush for the current group."""
        return self.brush(self.BrightText)

    def buttonText(self):
        """Return the ButtonText brush for the current group."""
        return self.brush(self.ButtonText)

    def base(self):
        """Return the Base brush for the current group."""
        return self.brush(self.Base)

    def window(self):
        """Return the Window brush for the current group."""
        return self.brush(self.Window)

    def shadow(self):
        """Return the Shadow brush for the current group."""
        return self.brush(self.Shadow)

    def highlight(self):
        """Return the Highlight brush for the current group."""
        return self.brush(self.Highlight)

    def highlightedText(self):
        """Return the HighlightedText brush for the current group."""
        return self.brush(self.HighlightedText)

    def link(self):
        """Return the Link brush for the current group."""
        return self.brush(self.Link)

    def linkVisited(self):
        """Return the LinkVisited brush for the current group."""
        return self.brush(self.LinkVisited)

    def alternateBase(self):
        """Return the AlternateBase brush for the current group."""
        return self.brush(self.AlternateBase)

    def toolTipBase(self):
        """Return the ToolTipBase brush for the current group."""
        return self.brush(self.ToolTipBase)

    def toolTipText(self):
        """Return the ToolTipText brush for the current group."""
        return self.brush(self.ToolTipText)

    def placeholderText(self):
        """Return the PlaceholderText brush for the current group."""
        return self.brush(self.PlaceholderText)


for _enum in (_ColorGroup, _ColorRole):
    for _name, _value in _enum.__members__.items():
        setattr(QPalette, _name, _value)


def _dark_palette(palette):
    return palette.color(QPalette.Window).lightness() < 128


def kestrelLightPalette():
    """Return a palette populated with the Kestrel light theme."""
    palette = QPalette()
    palette._explicit = _ROLE_MASK
    return palette


def kestrelDarkPalette():
    """Return a palette populated with the Kestrel dark theme."""
    palette = QPalette()
    palette._brushes = _theme_brushes(True)
    palette._explicit = _ROLE_MASK
    return palette
