"""Map accessible model roles and state flags to AT-SPI2 identifiers."""

from ._atspi_protocol import ROLES, STATES


_ROLE_NAMES = {
    "Application": "application", "Window": "frame", "Dialog": "dialog", "AlertMessage": "alert",
    "TitleBar": "title bar", "Client": "panel", "Pane": "panel", "Grouping": "panel",
    "Graphic": "image", "Canvas": "canvas", "StaticText": "label", "Link": "link",
    "EditableText": "text", "PushButton": "push button", "CheckBox": "check box",
    "RadioButton": "radio button", "ButtonMenu": "push button menu", "ComboBox": "combo box",
    "List": "list", "ListItem": "list item", "Tree": "tree", "TreeItem": "tree item",
    "Table": "table", "Cell": "table cell", "ColumnHeader": "table column header",
    "RowHeader": "table row header", "PageTab": "page tab", "PageTabList": "page tab list",
    "PopupMenu": "popup menu", "MenuItem": "menu item", "MenuBar": "menu bar",
    "Separator": "separator", "ToolTip": "tool tip", "ToolBar": "tool bar",
    "StatusBar": "status bar", "Splitter": "split pane", "Grip": "split pane",
    "SpinBox": "spin button", "Slider": "slider", "ScrollBar": "scroll bar",
    "ProgressBar": "progress bar", "Dial": "dial", "Document": "document frame",
    "Paragraph": "paragraph", "Chart": "chart", "Terminal": "terminal",
    "ColorChooser": "color chooser", "LayeredPane": "layered pane",
}

STATE_NAMES = {
    "disabled": ("enabled", "sensitive"), "invisible": ("visible", "showing"), "offscreen": ("showing",),
    "checked": ("checked",), "checkable": ("checkable",), "checkStateMixed": ("indeterminate",),
    "active": ("active",), "editable": ("editable",), "expandable": ("expandable",),
    "expanded": ("expanded",), "collapsed": ("collapsed",), "focusable": ("focusable",),
    "focused": ("focused",), "pressed": ("pressed",), "selected": ("selected",),
    "selectable": ("selectable",), "multiSelectable": ("multiselectable",), "readOnly": ("read only",),
    "hasPopup": ("has popup",), "modal": ("modal",), "defaultButton": ("is default",),
    "busy": ("busy",), "sizeable": ("resizable",), "movable": ("movable",),
    "traversed": ("visited",), "selectableText": ("selectable text",), "invalid": ("defunct",),
    "supportsAutoCompletion": ("supports autocompletion",),
}


def role_name(node):
    """Return the desktop role name, including common state-dependent roles."""
    role, state = node.role().name, node.state()
    if role == "EditableText" and state.passwordEdit:
        return "password text"
    if role == "MenuItem" and state.checkable:
        return "check menu item"
    if role == "MenuItem" and state.hasPopup:
        return "menu"
    if role == "PushButton" and state.checkable:
        return "toggle button"
    return _ROLE_NAMES.get(role, "unknown")


def role_number(node):
    """Return the numeric AT-SPI2 role."""
    return ROLES.get(role_name(node), ROLES["unknown"])


def state_values(node):
    """Return all current AT-SPI2 states by wire name."""
    state = node.state()
    values = {wire: state[flag] for flag, names in STATE_NAMES.items() for wire in names}
    values.update(enabled=not state.disabled, sensitive=not state.disabled,
                  visible=not state.invisible, showing=not (state.invisible or state.offscreen))
    if node.textInterface() is not None:
        values["multi line" if state.multiLine else "single line"] = True
    return values


def state_words(node):
    """Pack the states into the two 32-bit words used by AT-SPI2."""
    bits = 0
    for name, enabled in state_values(node).items():
        if enabled and name in STATES:
            bits |= 1 << STATES[name]
    return [bits & 0xffffffff, bits >> 32]
