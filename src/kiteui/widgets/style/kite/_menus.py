"""Kite menu panels, command rows, and menu bar items."""

from kiteui.core import QRect, QRectF, Qt
from kiteui.gui import QFontMetrics, QIcon, QPalette, QPen
from kiteui.gui.tokens import tokenColor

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
    hover = _transition(widget, ("menu-hover", action), action is widget.activeAction(), 120)
    press = _transition(widget, ("menu-press", action), pressed, 120)
    if not hover and not press:
        return None
    dark = _dark_palette(palette)
    color = tokenColor("hover", dark)
    color.setAlphaF(hover)
    return _blend(color, tokenColor("pressed", dark), press)


def discard_item_feedback(widget, action):
    """Release animations belonging to a removed menu action."""
    transitions = getattr(widget, "_kite_button_transitions", {})
    for name in ("menu-hover", "menu-press"):
        transition = transitions.pop((name, action), None)
        if transition is not None and not isinstance(transition, float):
            transition.stop()
            transition.deleteLater()


def _text(style, option, painter, widget, rect, text, role, group):
    flags = mnemonic_flags(style, option, widget, text)
    font = painter.font()
    text = elided_mnemonic(text, font, QFontMetrics(font), Qt.ElideRight, max(0, rect.width()), flags)
    alignment = QStyle.visualAlignment(option.direction, Qt.AlignLeft | Qt.AlignVCenter)
    painter.setPen(option.palette.color(group, role))
    painter.drawText(rect, int(alignment) | int(flags) | int(Qt.TextSingleLine), text)


@register_primitive(MENU_PANEL)
def _panel(style, option, painter, widget):
    palette = option.palette
    dark = _dark_palette(palette)
    painter.setRenderHint(painter.Antialiasing)
    painter.setPen(QPen(palette.color(QPalette.Mid), 1))
    painter.setBrush(palette.color(QPalette.Base))
    painter.drawRoundedRect(QRectF(option.rect).adjusted(.5, .5, -.5, -.5), 8, 8)
    painter.setClipRect(option.rect.adjusted(4, 4, -4, -4))
    for action, rect, font, shortcut in widget._visible_rows():
        if action.isSeparator() and not action.text():
            painter.fillRect(QRect(rect.x() + 8, rect.center().y(), max(0, rect.width() - 16), 1),
                             tokenColor("divider", dark))
            continue
        fill = item_feedback(widget, action, palette, pressed=action is widget._pressed)
        if fill is not None:
            rounded(painter, rect, 4, fill)
        group = palette.currentColorGroup() if action.isEnabled() else QPalette.Disabled
        painter.setFont(font)
        gutter = QRect(rect.x() + 12, rect.y() + (rect.height() - 16) // 2, 16, 16)
        gutter = QStyle.visualRect(option.direction, rect, gutter)
        icon = action.icon()
        has_icon = action.isIconVisibleInMenu() and not icon.isNull()
        if action.isChecked():
            style.drawGlyph("check", painter, gutter.adjusted(1, 1, -1, -1), palette,
                            palette.color(group, QPalette.Highlight))
        elif has_icon:
            mode = QIcon.Normal if action.isEnabled() else QIcon.Disabled
            painter.drawPixmap(gutter, icon.pixmap(gutter.size(), mode=mode,
                                                           devicePixelRatio=widget.devicePixelRatio()))
        reserve = 12
        if action.menu() is not None:
            glyph = QRect(rect.right() - 21, rect.y() + (rect.height() - 10) // 2, 10, 10)
            glyph = QStyle.visualRect(option.direction, rect, glyph)
            style.drawGlyph("chevron-left" if option.direction == Qt.RightToLeft else "chevron-right",
                            painter, glyph, palette, palette.color(group, QPalette.PlaceholderText))
            reserve += 16
        if shortcut:
            width = QFontMetrics(font).horizontalAdvance(shortcut) + 1
            shortcut_rect = QRect(rect.right() - reserve - width + 1, rect.y(), width, rect.height())
            shortcut_rect = QStyle.visualRect(option.direction, rect, shortcut_rect)
            painter.setPen(palette.color(group, QPalette.PlaceholderText))
            painter.drawText(shortcut_rect, int(Qt.AlignVCenter | Qt.AlignHCenter) | int(Qt.TextSingleLine), shortcut)
            reserve += width + 16
        text_rect = rect.adjusted(12 if action.isSeparator() and not has_icon else 32, 0, -reserve, 0)
        if text_rect.width() > 0:
            _text(style, option, painter, widget, QStyle.visualRect(option.direction, rect, text_rect),
                  action.text(), QPalette.Text, group)


@register_control(QStyle.CE_MenuBarEmptyArea)
def _bar(style, option, painter, widget):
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
    if fill is not None:
        rounded(painter, rect, 6, fill)
    content = rect.adjusted(10, 0, -10, 0)
    icon = action.icon()
    if not icon.isNull():
        target = QRect(content.x(), content.y() + (content.height() - 16) // 2, 16, 16)
        mode = QIcon.Normal if action.isEnabled() else QIcon.Disabled
        painter.drawPixmap(QStyle.visualRect(option.direction, rect, target),
                           icon.pixmap(target.size(), mode=mode, devicePixelRatio=widget.devicePixelRatio()))
        content.adjust(20, 0, 0, 0)
    _text(style, option, painter, widget, QStyle.visualRect(option.direction, rect, content),
          action.text(), QPalette.WindowText, group)
