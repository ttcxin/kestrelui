"""Kestrel menu panels, command rows, and menu bar items."""

from kestrelui.core import QRect, QRectF, QSize, Qt
from kestrelui.gui import QFontMetrics, QIcon, QPalette, QPen
from kestrelui.gui.tokens import tokenColor

from ..base import QStyle
from . import register_control, register_primitive, register_style_hint
from . import _base
from ._base import _dark_palette, elided_mnemonic, mnemonic_flags
from ._buttons import _blend, _transition

MENU_PANEL = QStyle.PE_PanelMenu


@register_style_hint(QStyle.SH_UnderlineShortcut)
def _underline(style, option, widget, return_data):
    from ...application import QApplication

    app = QApplication.instance()
    if app is None or _base._platform() == "mac":
        return False
    widget = widget or getattr(option, "styleObject", None)
    if widget is not None:
        app._mnemonic_widgets.add(widget)
    return app._alt_down or bool(widget and getattr(widget, "_menu_keyboard_mode", False))


def rounded(painter, rect, radius, color):
    """Fill a rounded rectangle without an outline."""
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawRoundedRect(rect, radius, radius)


def item_feedback(widget, action, palette, *, pressed=False):
    """Return the animated hover and press fill for a menu item."""
    hover = _transition(widget, ("menu-hover", action), action is type(widget).activeAction(widget), 120)
    press = _transition(widget, ("menu-press", action), pressed, 120)
    if not hover and not press:
        return None
    dark = _dark_palette(palette)
    color = tokenColor("hover", dark)
    color.setAlphaF(hover)
    return _blend(color, tokenColor("pressed", dark), press)


def discard_item_feedback(widget, action):
    """Release animations belonging to a removed menu action."""
    transitions = getattr(widget, "_kestrel_button_transitions", {})
    for name in ("menu-hover", "menu-press"):
        transition = transitions.pop((name, action), None)
        if transition is not None and not isinstance(transition, float):
            transition.stop()
            transition.deleteLater()


def _text(style, option, painter, widget, rect, text, role, group, part=None):
    flags = mnemonic_flags(style, option, widget, text)
    font = painter.font()
    text = elided_mnemonic(text, font, QFontMetrics(font), Qt.ElideRight, max(0, rect.width()), flags)
    alignment = QStyle.visualAlignment(option.direction, Qt.AlignLeft | Qt.AlignVCenter)
    ink = part.get("color") if part is not None else None
    if ink is not None:
        from ..._qss.computed import resolve_brush

        painter.setPen(resolve_brush(ink, option.palette).color())
    else:
        painter.setPen(option.palette.color(group, role))
    painter.drawText(rect, int(alignment) | int(flags) | int(Qt.TextSingleLine), text)


@register_primitive(MENU_PANEL)
def _panel(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    styled = widget._qss_context is not None
    if styled:
        from ._qss_menus import action_states, menu_row, scroll_rects, tear_rect
        from ._qss_parts import glyph, paint, place, rule

    painter.setRenderHint(painter.Antialiasing)
    if not styled or not rule(widget).box:
        painter.setPen(QPen(palette.color(QPalette.Mid), 1))
        painter.setBrush(palette.color(QPalette.Base))
        painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), 8, 8)
    if styled:
        for name, rect in zip(("chevron-up", "chevron-down"), scroll_rects(widget)):
            if not rect.isEmpty():
                part = rule(widget, "scroller")
                paint(painter, widget, part, rect)
                style.drawGlyph(name, painter, QStyle.alignedRect(option.direction, Qt.AlignCenter,
                                QSize(10, 10), rect), palette, palette.color(QPalette.Text))
        tear = tear_rect(widget)
        if not tear.isEmpty() and not paint(painter, widget, rule(widget, "tearoff"), tear):
            painter.fillRect(QRect(tear.x() + 5, tear.center().y(), max(0, tear.width() - 10), 1),
                             tokenColor("divider", dark))
    painter.setClipRect(widget._rows_clip(), Qt.IntersectClip)
    for action, rect, font, shortcut in widget._visible_rows():
        customized = getattr(option, "_menu_style_options", {}).get(action)
        if customized is not None:
            rect, font = customized.rect, customized.font
        part = menu_row(widget, action) if styled else None
        boxed = part is not None and paint(painter, widget, part, rect)
        if type(action).isSeparator(action) and not type(action).text(action):
            if not boxed:
                painter.fillRect(QRect(rect.x() + 8, rect.center().y(), max(0, rect.width() - 16), 1),
                                 tokenColor("divider", dark))
            continue
        fill = item_feedback(widget, action, palette, pressed=action is widget._pressed)
        if fill is not None and not boxed:
            rounded(painter, rect, 4, fill)
        frame = rect
        if part is not None:
            if part.box:
                rect = part.metrics(widget).rects(rect)["content"]
            if part.font:
                font = part.apply_font(widget._font_for(action))
        group = palette.currentColorGroup() if type(action).isEnabled(action) else QPalette.Disabled
        painter.setFont(font)
        inset = 0 if boxed else 12
        gutter = QRect(rect.x() + inset, rect.y() + (rect.height() - 16) // 2, 16, 16)
        gutter = QStyle.visualRect(option.direction, rect, gutter)
        icon = customized.icon if customized is not None else type(action).icon(action)
        has_icon = type(action).isIconVisibleInMenu(action) and not icon.isNull()
        indicator_painted = False
        icon_painted = False
        if styled:
            local = action_states(widget, action)
            indicator = rule(widget, "indicator", local)
            menu_icon = rule(widget, "icon", local)
            if type(action).isCheckable(action) and indicator.values:
                target = place(widget, part, indicator, frame, gutter, Qt.AlignLeft | Qt.AlignVCenter, intrinsic=True)
                indicator_painted = paint(painter, widget, indicator, target)
            elif menu_icon.values:
                gutter = place(widget, part, menu_icon, frame, gutter, Qt.AlignLeft | Qt.AlignVCenter, intrinsic=True)
                icon_painted = paint(painter, widget, menu_icon, gutter)
        if type(action).isChecked(action) and not indicator_painted:
            style.drawGlyph("check", painter, gutter.adjusted(1, 1, -1, -1), palette,
                            palette.color(group, QPalette.Highlight))
        elif has_icon and not (indicator_painted or icon_painted):
            mode = QIcon.Normal if action.isEnabled() else QIcon.Disabled
            painter.drawPixmap(gutter, icon.pixmap(gutter.size(), mode=mode,
                                                           devicePixelRatio=type(widget).devicePixelRatio(widget)))
        reserve = 0 if boxed else 12
        if type(action).menu(action) is not None:
            slot = QRect(rect.right() - reserve - 9, rect.y() + (rect.height() - 10) // 2, 10, 10)
            slot = QStyle.visualRect(option.direction, rect, slot)
            name = "chevron-left" if option.direction == Qt.RightToLeft else "chevron-right"
            arrow = rule(widget, "right-arrow", local) if styled else None
            if arrow is not None and arrow.values:
                slot = place(widget, part, arrow, frame, slot, Qt.AlignRight | Qt.AlignVCenter, intrinsic=True)
                glyph(style, painter, widget, arrow, slot, name, palette, palette.color(group, QPalette.PlaceholderText))
            else:
                style.drawGlyph(name, painter, slot, palette, palette.color(group, QPalette.PlaceholderText))
            reserve += 16
        if shortcut:
            width = QFontMetrics(font).horizontalAdvance(shortcut) + 1
            shortcut_rect = QRect(rect.right() - reserve - width + 1, rect.y(), width, rect.height())
            shortcut_rect = QStyle.visualRect(option.direction, rect, shortcut_rect)
            painter.setPen(palette.color(group, QPalette.PlaceholderText))
            painter.drawText(shortcut_rect, int(Qt.AlignVCenter | Qt.AlignHCenter) | int(Qt.TextSingleLine), shortcut)
            reserve += width + 16
        leading = inset if type(action).isSeparator(action) and not has_icon else inset + max(20, gutter.width() + 4)
        text_rect = rect.adjusted(leading, 0, -reserve, 0)
        if text_rect.width() > 0:
            _text(style, option, painter, widget, QStyle.visualRect(option.direction, rect, text_rect),
                  type(action).text(action), QPalette.Text, group, part)


@register_control(QStyle.CE_MenuBarEmptyArea)
def _bar(style, option, painter, widget):
    if not widget._qss_rule().box:
        painter.fillRect(option.rect, option.palette.brush(QPalette.Window))


@register_control(QStyle.CE_MenuBarItem)
def _bar_item(style, option, painter, widget):
    action = option.action
    palette = option.palette
    group = palette.currentColorGroup() if action.isEnabled() else QPalette.Disabled
    rect = option.rect.adjusted(0, 4, 0, -4)
    painter.setRenderHint(painter.Antialiasing)
    fill = item_feedback(widget, action, palette,
                         pressed=action is widget.activeAction() and widget._open_menu is not None)
    part = None
    if widget._qss_context is not None:
        from ._qss_menus import menu_row
        from ._qss_parts import paint

        part = menu_row(widget, action, bar=True)
        paint(painter, widget, part, option.rect)
    if fill is not None and not (part is not None and part.box):
        rounded(painter, rect, 6, fill)
    content = (part.metrics(widget).rects(option.rect)["content"] if part is not None and part.box
               else rect.adjusted(10, 0, -10, 0))
    icon = action.icon()
    if not icon.isNull():
        target = QRect(content.x(), content.y() + (content.height() - 16) // 2, 16, 16)
        mode = QIcon.Normal if action.isEnabled() else QIcon.Disabled
        painter.drawPixmap(QStyle.visualRect(option.direction, rect, target),
                           icon.pixmap(target.size(), mode=mode, devicePixelRatio=type(widget).devicePixelRatio(widget)))
        content.adjust(20, 0, 0, 0)
    _text(style, option, painter, widget, QStyle.visualRect(option.direction, rect, content),
          action.text(), QPalette.WindowText, group, part)
