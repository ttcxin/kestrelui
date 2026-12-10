"""Stylesheet geometry for indicators, combo boxes, and spin editors."""

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QSize, Qt
from kestrelui.gui import QPalette

from ..base import QStyle as S
from ..option import QStyleOptionButton
from . import _buttons, _combo, _inputs
from ._qss_parts import glyph, has_parts, paint, place, rule, states, trim_trailing

_CHOICES = {
    S.SE_CheckBoxIndicator: False, S.SE_RadioButtonIndicator: True,
    S.SE_CheckBoxContents: False, S.SE_RadioButtonContents: True,
    S.SE_CheckBoxClickRect: False, S.SE_RadioButtonClickRect: True,
    S.SE_CheckBoxFocusRect: False, S.SE_RadioButtonFocusRect: True,
}
_INDICATORS = (S.SE_CheckBoxIndicator, S.SE_RadioButtonIndicator)
_HITS = (S.SE_CheckBoxClickRect, S.SE_RadioButtonClickRect)
_FOCUS = (S.SE_CheckBoxFocusRect, S.SE_RadioButtonFocusRect)
_COMBO = ("drop-down", "down-arrow")
_SPIN = ((S.SC_SpinBoxUp, "up", 1), (S.SC_SpinBoxDown, "down", 2))
_SPIN_PARTS = tuple(f"{name}-{tail}" for _, name, _ in _SPIN for tail in ("button", "arrow"))


def choice_geometry(base, option, widget, radio):
    """Return the indicator, its label area, and natural styled size."""
    frame = option.rect
    parent = rule(widget)
    area = parent.metrics(widget).rects(frame)["content"] if parent.box else frame
    indicator = rule(widget, "indicator", states(option))
    element = S.SE_RadioButtonIndicator if radio else S.SE_CheckBoxIndicator
    probe = QStyleOptionButton(option)
    probe.rect = area
    default = _virtual(base, "subElementRect")(element, probe, widget)
    slot = place(widget, parent, indicator, frame, default, Qt.AlignLeft | Qt.AlignVCenter,
                 intrinsic=True)
    gap = parent.metrics(widget).length("spacing", 8) if parent.get("spacing") is not None else 8
    contents = QRect(area)
    if option.direction == Qt.RightToLeft:
        contents.setRight(slot.left() - gap - 1)
    else:
        contents.setLeft(slot.right() + gap + 1)
    label = _buttons._content_size(option, option.text, _buttons._icon_size(option), False)
    natural = QSize(max(24, slot.width() + (gap + label.width() if label.width() else 0)),
                    max(32, label.height(), slot.height()))
    return indicator, slot, contents, parent.metrics(widget).size(natural, add=parent.box)


def choice_active(widget):
    """Check whether choice control geometry is styled."""
    parent = rule(widget)
    return parent.box or parent.get("spacing") is not None or has_parts(widget, ("indicator",))


def choice_element(base, element, option, widget):
    """Supply styled check and radio geometry through the style API."""
    if element not in _CHOICES or not choice_active(widget):
        return None
    indicator, slot, contents, size = choice_geometry(base, option, widget, _CHOICES[element])
    if element in _INDICATORS or element in _FOCUS:
        return indicator.metrics(widget).rects(slot)["border"] if indicator.box else slot
    if element in _HITS:
        frame = option.rect
        hit = S.visualRect(option.direction, frame,
                           QRect(frame.x(), frame.y(), min(frame.width(), size.width()), frame.height()))
        return hit.united(slot).intersected(frame)
    return contents


def choice_draw(base, element, option, painter, widget):
    """Draw the selected indicator rule and reuse Kestrel's label painter."""
    if not choice_active(widget):
        return False
    radio = element == S.CE_RadioButton
    part, slot, contents, _ = choice_geometry(base, option, widget, radio)
    if not paint(painter, widget, part, slot):
        probe = QStyleOptionButton(option)
        probe.rect = slot
        _buttons._draw_choice_indicator(base, probe, painter, widget, radio=radio)
    _buttons._draw_content(base, option, painter, widget, contents, option.palette.color(QPalette.WindowText),
                           option.text, _buttons._icon_size(option), leading=True)
    return True


def combo_active(widget):
    """Return whether combo frame or parts are styled."""
    return rule(widget).box or has_parts(widget, _COMBO)


def combo_parts(base, option, widget):
    """Resolve the drop-down and its independently positioned arrow."""
    parent = rule(widget)
    native = _virtual(base, "subControlRect")(S.CC_ComboBox, option, S.SC_ComboBoxArrow, widget)
    current = {"on": option.popupOpen, "off": not option.popupOpen,
               "open": option.popupOpen, "closed": not option.popupOpen}
    drop, arrow = (rule(widget, part, current) for part in _COMBO)
    slot = place(widget, parent, drop, option.rect, native, Qt.AlignRight | Qt.AlignTop, origin="padding")
    pocket = drop.metrics(widget).rects(slot)["content"] if drop.box else slot
    default = S.alignedRect(option.direction, Qt.AlignCenter, QSize(10, 10), pocket)
    target = place(widget, drop, arrow, slot, default, Qt.AlignCenter, intrinsic=True)
    return parent, drop, slot, arrow, target


def combo_rect(base, option, sub, widget):
    """Expose a styled arrow while reserving the full drop-down for the editor."""
    if sub not in (S.SC_ComboBoxArrow, S.SC_ComboBoxEditField):
        return base.subControlRect(S.CC_ComboBox, option, sub, widget)
    parent, _, slot, arrow, target = combo_parts(base, option, widget)
    if sub == S.SC_ComboBoxArrow:
        if not arrow.values:
            return slot
        return arrow.metrics(widget).rects(target)["border"] if arrow.box else target
    content = parent.metrics(widget).rects(option.rect)["content"] if parent.box else option.rect
    return trim_trailing(content, slot, option.direction)


def combo_draw(base, option, painter, widget):
    """Paint the independent drop-down button and arrow, plus the value."""
    parent, drop, slot, arrow, target = combo_parts(base, option, widget)
    if option.frame and not parent.box:
        _inputs.panel(base, option, painter, widget, combo=True)
    paint(painter, widget, drop, slot)
    ink_role = QPalette.Text if option.editable else QPalette.ButtonText
    glyph(base, painter, widget, arrow, target, "chevron-down", option.palette, option.palette.color(ink_role))
    content = parent.metrics(widget).rects(option.rect)["content"] if parent.box else option.rect
    field = trim_trailing(content, slot, option.direction)
    padding = 0 if parent.box else _inputs.INPUT_PADDING
    if not option.editable:
        text = S.visualRect(option.direction, field, field.adjusted(padding, 0, -2, 0))
        _combo._item(painter, widget, text, option.currentText, option.currentIcon,
                     option.iconSize, option.palette, ink_role)
    elif not option.currentIcon.isNull():
        target = QRect(field.x() + padding, field.y(), option.iconSize.width(), field.height())
        _combo._item(painter, widget, S.visualRect(option.direction, field, target), "",
                     option.currentIcon, option.iconSize, option.palette, ink_role)


def spin_active(widget):
    """Return whether the spin frame or one of its step parts is styled."""
    return rule(widget).box or has_parts(widget, _SPIN_PARTS)


def spin_states(option, sub, flag):
    """Return step-local hover, press, enabled and limit states."""
    enabled = bool(option.state & S.State_Enabled and not option.state & S.State_ReadOnly)
    available = bool(option.stepEnabled & flag)
    return {"hover": bool(option.state & S.State_MouseOver and option.activeSubControls & sub),
            "pressed": getattr(option, "pressedSubControl", None) == sub,
            "off": not available, "on": available, "disabled": not (enabled and available),
            "enabled": enabled and available}


def spin_slots(base, option, widget):
    """Compute both step button hit rectangles and their cascade values."""
    parent = rule(widget)
    for sub, name, flag in _SPIN:
        default = _virtual(base, "subControlRect")(S.CC_SpinBox, option, sub, widget)
        state = spin_states(option, sub, flag)
        button = rule(widget, name + "-button", state)
        align = Qt.AlignRight | (Qt.AlignTop if sub == S.SC_SpinBoxUp else Qt.AlignBottom)
        slot = place(widget, parent, button, option.rect, default, align, origin="border")
        yield sub, name, state, button, slot if not default.isEmpty() else default


def spin_rect(base, option, sub, widget):
    """Reserve the step zones without applying right padding twice."""
    if sub not in (S.SC_SpinBoxEditField, S.SC_SpinBoxUp, S.SC_SpinBoxDown):
        return base.subControlRect(S.CC_SpinBox, option, sub, widget)
    parent = rule(widget)
    field = parent.metrics(widget).rects(option.rect)["content"] if parent.box else option.rect
    for control, _, _, _, slot in spin_slots(base, option, widget):
        if sub == control:
            return slot
        field = trim_trailing(field, slot, option.direction)
    return field


def spin_draw(base, option, painter, widget):
    """Draw independent spin button surfaces and directional glyphs."""
    if option.frame and not rule(widget).box:
        _inputs.panel(base, option, painter, widget)
    for _, name, state, button, slot in spin_slots(base, option, widget):
        if slot.isEmpty():
            continue
        arrow = rule(widget, name + "-arrow", state)
        _inputs.spin_button(base, option, painter, widget, slot, name, state["enabled"],
                            state["hover"], state["pressed"], surface=not paint(painter, widget, button, slot),
                            draw_arrow=False)
        pocket = button.metrics(widget).rects(slot)["content"] if button.box else slot
        size = _inputs.SPIN_GLYPH_SIZE
        default = S.alignedRect(option.direction, Qt.AlignCenter, QSize(size, size), pocket)
        target = place(widget, button, arrow, slot, default, Qt.AlignCenter, intrinsic=True)
        role = QPalette.Text if state["hover"] else QPalette.PlaceholderText
        ink = option.palette.color(QPalette.Normal if state["enabled"] else QPalette.Disabled, role)
        glyph(base, painter, widget, arrow, target, "spin-" + name, option.palette, ink)
