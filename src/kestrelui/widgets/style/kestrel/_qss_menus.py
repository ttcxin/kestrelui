"""Menu row state, box measurements, and auxiliary controls."""

from kestrelui.core import QRect, QSize
from ._qss_parts import dimensions, rule


def action_states(widget, action, *, bar=False):
    """Resolve action-local state for a menu or menu bar."""
    checked, enabled = type(action).isChecked(action), type(action).isEnabled(action)
    selected = action is type(widget).activeAction(widget)
    pressed = selected and widget._open_menu is not None if bar else action is widget._pressed
    group = type(action).actionGroup(action)
    exclusive = type(action).isCheckable(action) and group is not None and group.isExclusive()
    return {"selected": selected, "hover": selected, "pressed": pressed,
            "enabled": enabled, "disabled": not enabled, "checked": checked, "unchecked": not checked,
            "on": checked, "off": not checked, "exclusive": exclusive,
            "non-exclusive": type(action).isCheckable(action) and not exclusive}


def menu_row(widget, action, *, bar=False, sizing=False):
    """Resolve a row without interactive states when measuring the menu."""
    overrides = action_states(widget, action, bar=bar)
    if sizing:
        overrides.update(selected=False, hover=False, pressed=False)
    name = "separator" if type(action).isSeparator(action) and not type(action).text(action) and not bar else "item"
    return rule(widget, name, overrides)


def scroll_height(widget):
    """Return the styled scroller height with a native-size default."""
    return dimensions(widget, rule(widget, "scroller"), QSize(0, 18)).height()


def scroll_rects(widget):
    """Return the two fixed scroller strips when menu rows overflow."""
    if not widget._scrollable_strips():
        return QRect(), QRect()
    top, right, bottom, left = widget._menu_insets()
    width = max(0, type(widget).width(widget) - left - right)
    height = min(scroll_height(widget), max(0, type(widget).height(widget) - top - bottom) // 3)
    return QRect(left, top, width, height), QRect(left, type(widget).height(widget) - bottom - height, width, height)


def tear_rect(widget):
    """Return the tear-off strip in menu-local coordinates."""
    part = rule(widget, "tearoff")
    if not part.values or not widget.isTearOffEnabled():
        return QRect()
    top, right, _, left = widget._menu_insets()
    width = max(0, type(widget).width(widget) - left - right)
    height = dimensions(widget, part, QSize(width, 12)).height()
    return QRect(left, top + scroll_rects(widget)[0].height(), width, height)
