"""Stylesheet geometry for toolbar, dock, and date popup chrome."""

from kiteui.core import QRect, QSize, Qt
from kiteui.gui import QFont, QFontMetrics, QPalette
from kiteui.gui.tokens import tokenColor

from ..._qss.computed import EMPTY, resolve_brush
from ..base import QStyle as S
from ._base import _dark_palette
from ._qss_parts import glyph, paint, place, rule


def toolbar_handle(option, widget):
    """Return the toolbar handle rectangle in visual coordinates."""
    part = rule(widget, "handle")
    if not part.values or not widget.isMovable():
        return QRect()
    horizontal = widget.orientation() == Qt.Horizontal
    default = QRect(option.rect.topLeft(), QSize(8, option.rect.height()) if horizontal
                    else QSize(option.rect.width(), 8))
    return place(widget, rule(widget), part, option.rect, default, Qt.AlignLeft | Qt.AlignTop)


def toolbar_draw(option, painter, widget):
    """Draw the toolbar's styled portions and native separator fallbacks."""
    parent = rule(widget)
    if not parent.box:
        painter.fillRect(option.rect, option.palette.brush(QPalette.Window))
    paint(painter, widget, rule(widget, "handle"), toolbar_handle(option, widget))
    part = rule(widget, "separator")
    color = tokenColor("divider", _dark_palette(option.palette))
    for rect in widget._separators:
        if paint(painter, widget, part, rect):
            continue
        if widget.orientation() == Qt.Horizontal:
            line = QRect(rect.center().x(), rect.center().y() - 9, 1, 20)
        else:
            line = QRect(rect.center().x() - 9, rect.center().y(), 20, 1)
        painter.fillRect(line, color)


def dock_buttons(option, widget):
    """Position the available title buttons within the title's chosen box."""
    title = rule(widget, "title")
    frame = option.rect
    features = widget.features()
    for name, flag, element, offset in (
            ("close-button", widget.DockWidgetClosable, S.SE_DockWidgetCloseButton, 4),
            ("float-button", widget.DockWidgetFloatable, S.SE_DockWidgetFloatButton, 30)):
        part = rule(widget, name)
        default = S.alignedRect(option.direction, Qt.AlignRight | Qt.AlignVCenter, QSize(24, 24),
                                frame.adjusted(offset, 0, -offset, 0))
        button = place(widget, title, part, frame, default, Qt.AlignRight | Qt.AlignVCenter)
        if widget.titleBarWidget() is not None or not features & flag or (offset == 30 and not part.values):
            button = QRect()
        yield element, button


def dock_title_rect(option, widget):
    """Return text bounds with both dock controls excluded."""
    part = rule(widget, "title")
    frame = option.rect
    area = part.metrics(widget).rects(frame)["content"] if part.box else frame.adjusted(8, 0, -8, 0)
    for _, button in dock_buttons(option, widget):
        if area.intersects(button):
            if button.center().x() > frame.center().x():
                area.setRight(button.left() - 4)
            else:
                area.setLeft(button.right() + 4)
    return area


def dock_draw(option, painter, widget):
    """Draw the dock title and elide it in its styled text rectangle."""
    part = rule(widget, "title")
    if not paint(painter, widget, part, option.rect):
        painter.fillRect(option.rect, option.palette.brush(QPalette.Window))
        if not option.rect.isEmpty():
            painter.fillRect(option.rect.left(), option.rect.bottom(), option.rect.width(), 1,
                             tokenColor("divider", _dark_palette(option.palette)))
    area = dock_title_rect(option, widget)
    font = widget.font()
    font.setWeight(QFont.DemiBold)
    if part.font:
        font = part.apply_font(font)
    painter.setFont(font)
    ink = part.get("color")
    painter.setPen(option.palette.color(QPalette.WindowText) if ink is None else resolve_brush(ink, option.palette).color())
    align = S.visualAlignment(option.direction, part.get("text-align", Qt.AlignLeft | Qt.AlignVCenter))
    title = QFontMetrics(font).elidedText(widget.windowTitle(), Qt.ElideRight, max(0, area.width()))
    painter.drawText(area, align | Qt.AlignVCenter, title)


def dock_button_draw(base, option, painter, widget):
    """Draw the button using its dock owner's rule and local button state."""
    owner = widget.parentWidget()
    name = getattr(widget, "_dock_qss_part", "")
    if not name or owner is None:
        return False
    part = rule(owner, name, {"hover": widget.underMouse(), "pressed": widget.isDown(),
                              "disabled": not widget.isEnabled(), "enabled": widget.isEnabled()})
    if not part.values:
        return False
    paint(painter, owner, part, option.rect)
    if part.get("image") is None:
        rect = part.metrics(owner).rects(option.rect)["content"] if part.box else option.rect
        target = S.alignedRect(option.direction, Qt.AlignCenter, QSize(16, 16).boundedTo(rect.size()), rect)
        glyph(base, painter, widget, EMPTY, target, widget._glyph, option.palette,
              option.palette.color(QPalette.PlaceholderText))
    return True


def date_popup_rect(option, widget):
    """Return the date popup button in an editor's local coordinates."""
    parent = rule(widget)
    local = {"on": getattr(widget, "_calendar_popup_window", None) is not None
             and widget._calendar_popup_window.isVisible()}
    local["open"], local["closed"] = local["on"], not local["on"]
    button = rule(widget, "drop-down", local)
    if not button.values:
        button = rule(widget, "down-button", local)
    frame = option.rect
    default = S.alignedRect(option.direction, Qt.AlignRight | Qt.AlignTop, QSize(24, frame.height()), frame)
    return button, place(widget, parent, button, frame, default, Qt.AlignRight | Qt.AlignTop, origin="padding")


def date_button_draw(base, option, painter, widget):
    """Paint the popup arrow from the date editor's rules."""
    owner = widget.parentWidget()
    button, _ = date_popup_rect(owner._style_option(), owner)
    arrow = rule(owner, "down-arrow", {"hover": widget.underMouse(), "pressed": widget.isDown(),
                                      "on": owner._calendar_popup_window is not None
                                      and owner._calendar_popup_window.isVisible()})
    if not (button.values or arrow.values):
        return False
    paint(painter, owner, button, option.rect)
    pocket = button.metrics(owner).rects(option.rect)["content"] if button.box else option.rect
    default = S.alignedRect(option.direction, Qt.AlignCenter, QSize(10, 10), pocket)
    target = place(owner, button, arrow, option.rect, default, Qt.AlignCenter, intrinsic=True)
    glyph(base, painter, owner, arrow, target, "chevron-down", option.palette,
          option.palette.color(QPalette.ButtonText))
    return True
