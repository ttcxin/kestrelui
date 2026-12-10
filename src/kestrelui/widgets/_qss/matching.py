"""Gather selector inputs and match chains without reading widget state twice."""

from dataclasses import dataclass
from functools import lru_cache

from kestrelui.core import Qt


_GETTERS = {
    "enabled": "isEnabled", "visible": "isVisible", "hidden": "isHidden", "modal": "isModal",
    "focus": "hasFocus", "readOnly": "isReadOnly", "checked": "isChecked",
    "checkable": "isCheckable", "flat": "isFlat", "default": "isDefault",
    "autoDefault": "autoDefault", "editable": "isEditable", "down": "isDown",
    "windowModified": "isWindowModified", "plainText": "toPlainText", "html": "toHtml",
    "echoMode": "echoMode", "frame": "hasFrame", "maximized": "isMaximized",
    "minimized": "isMinimized", "fullScreen": "isFullScreen",
}


@lru_cache(maxsize=256)
def names(cls):
    """Return the exact class name and names visible to type selectors."""
    mro = tuple(base.__name__ for base in cls.__mro__ if base.__name__.startswith("Q") or
                not base.__module__.startswith("kestrelui."))
    exact = getattr(cls, "_qss_class_name", cls.__name__)
    return exact, frozenset((*mro, exact, *getattr(cls, "_qss_type_aliases", ())))


def get_property(widget, name):
    """Read a declared, dynamic or method-backed Qt property."""
    if name == "class":
        return names(type(widget))[0]
    cls = type(widget)
    try:
        value = cls.property(widget, name)
        if value is not None:
            return value
        getter = _GETTERS.get(name)
        if getter is None and name and not name.startswith("_"):
            setter = "set" + name[0].upper() + name[1:]
            if callable(getattr(cls, setter, None)) or name in widget._property_setter_aliases:
                getter = name if hasattr(cls, name) else "is" + name[0].upper() + name[1:]
        method = getattr(cls, getter, None) if getter else None
        return method(widget) if callable(method) else None
    except (AttributeError, TypeError, RuntimeError):
        # During early construction a method-backed property may be unset.
        return None


def _string(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if hasattr(value, "toString"):
        return str(value.toString())
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    if isinstance(value, (list, tuple)):
        return " ".join(map(_string, value))
    return str(value) if value is not None else None


def _call(widget, name, default=False):
    try:
        return getattr(type(widget), name)(widget)
    except (AttributeError, TypeError):
        return default


def _checked(widget):
    return _call(widget, "isChecked") and not _indeterminate(widget)


def _indeterminate(widget):
    return _call(widget, "checkState") == Qt.PartiallyChecked


def _chosen(widget):
    return _call(widget, "isCheckable") or hasattr(type(widget), "isChecked")


def _unchecked(widget):
    return _chosen(widget) and not _checked(widget) and not _indeterminate(widget)


def _tab_position(widget):
    _, types = names(type(widget))
    if "QTabWidget" in types:
        return ("top", "bottom", "left", "right")[_call(widget, "tabPosition", 0)]
    if "QTabBar" in types:
        return ("top", "bottom", "left", "right")[int(_call(widget, "shape", 0)) % 4]
    return None


def _open(widget):
    if hasattr(type(widget), "showPopup"):
        return bool(getattr(widget, "_popup", None) and type(widget._popup).isVisible(widget._popup))
    menu = _call(widget, "menu", None)
    return type(menu).isVisible(menu) if menu else type(widget).isVisible(widget)


def _exclusive(widget):
    group = _call(widget, "group", None)
    return group.exclusive() if group else _call(widget, "autoExclusive")


_STATE = {
    "hover": lambda w: w.underMouse(),
    "pressed": lambda w: _call(w, "isDown") or bool(getattr(w, "_pressed", False))
    or getattr(w, "_anchor", None) is not None and names(type(w))[0] == "QSplitterHandle",
    "checked": _checked, "unchecked": _unchecked,
    "indeterminate": _indeterminate, "on": lambda w: _open(w) if hasattr(w, "showPopup") else _checked(w), "off": lambda w: not _open(w) if hasattr(w, "showPopup") else _unchecked(w),
    "disabled": lambda w: not w.isEnabled(), "enabled": lambda w: w.isEnabled(),
    "focus": lambda w: w.hasFocus(), "default": lambda w: _call(w, "isDefault"),
    "flat": lambda w: _call(w, "isFlat"), "open": _open, "closed": lambda w: not _open(w),
    "read-only": lambda w: _call(w, "isReadOnly"),
    "editable": lambda w: _call(w, "isEditable", hasattr(w, "isReadOnly") and not _call(w, "isReadOnly")),
    "horizontal": lambda w: _call(w, "orientation") == Qt.Horizontal,
    "vertical": lambda w: _call(w, "orientation") == Qt.Vertical,
    "selected": lambda w: _call(w, "isSelected"),
    "active": lambda w: w.isActiveWindow(), "window": lambda w: w.isWindow(),
    "no-frame": lambda w: not _call(w, "hasFrame", bool(_call(w, "frameWidth", 1))),
    "exclusive": _exclusive, "non-exclusive": lambda w: _chosen(w) and not _exclusive(w),
    "minimized": lambda w: w.isMinimized(), "maximized": lambda w: w.isMaximized(),
    "edit-focus": lambda w: _call(w, "hasEditFocus"),
    "closable": lambda w: bool(_call(w, "features", 0) & getattr(w, "DockWidgetClosable", 0)),
    "floatable": lambda w: bool(_call(w, "features", 0) & getattr(w, "DockWidgetFloatable", 0)),
    "movable": lambda w: bool(_call(w, "features", 0) & getattr(w, "DockWidgetMovable", 0)) or _call(w, "isMovable"),
    "top": lambda w: _tab_position(w) == "top",
    "bottom": lambda w: _tab_position(w) == "bottom",
    "left": lambda w: _tab_position(w) == "left",
    "right": lambda w: _tab_position(w) == "right",
}
_CONTEXT_STATES = frozenset(("first", "last", "middle", "only-one", "previous-selected",
                             "next-selected", "has-children", "has-siblings", "adjoins-item",
                             "alternate"))
STATE_BITS = {name: 1 << i for i, name in enumerate((*_STATE, *sorted(_CONTEXT_STATES)))}


def state_mask(widget, states, overrides=None):
    """Build the mask of relevant widget and supplied subcontrol states."""
    mask = 0
    for name in states:
        if overrides is not None and name in overrides:
            active = overrides[name]
        else:
            getter = _STATE.get(name)
            active = getter(widget) if getter else False
        if active:
            mask |= STATE_BITS.get(name, 0)
    return mask


@dataclass(frozen=True, slots=True)
class Subject:
    """A hashable snapshot of one widget for selector matching."""

    cls: type
    object_name: str
    properties: tuple
    states: int


def subject(widget, properties, states, has_ids, overrides=None):
    """Capture the exact selector inputs used in the cascade cache."""
    return Subject(type(widget), widget.objectName() if has_ids else "",
                   tuple((name, _string(get_property(widget, name))) for name in properties),
                   state_mask(widget, states, overrides))


def _attribute(actual, op, expected):
    if actual is None:
        return False
    if not op:
        return True
    if op == "=":
        return actual == expected
    if op == "~=":
        return expected in actual.split()
    return actual == expected or actual.startswith(expected + "-")


def _matches(part, current, ignore_states):
    exact, types = names(current.cls)
    if (part.type_name and part.type_name not in types
            or any(name != exact for name in part.classes)
            or any(name != current.object_name for name in part.ids)):
        return False
    if part.attributes:
        properties = dict(current.properties)
        if not all(_attribute(properties.get(name), op, value) for name, op, value in part.attributes):
            return False
    return ignore_states or all(
        name in STATE_BITS and bool(current.states & STATE_BITS[name]) != negate
        for name, negate in part.states
    )


def matches(selector, chain, *, ignore_states=False):
    """Match a selector against leaf-first subjects, backtracking at descendant edges."""
    def visit(index, depth):
        if not _matches(selector.compounds[index], chain[depth], ignore_states):
            return False
        if index == 0:
            return True
        end = len(chain) if selector.combinators[index - 1] == " " else min(depth + 2, len(chain))
        return any(visit(index - 1, parent) for parent in range(depth + 1, end))

    return bool(chain) and visit(len(selector.compounds) - 1, 0)
