"""Stylesheet geometry for toolbar, dock, and date popup chrome."""

from kestrelui.core import QRect, QSize, Qt
from kestrelui.gui import QFont, QFontMetrics, QPalette
from kestrelui.gui.tokens import tokenColor

from ..._qss.computed import Computed, EMPTY, resolve_brush
from ..._qss.render import draw_box, draw_image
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
    features = type(widget).features(widget)
    custom = type(widget).titleBarWidget(widget) is not None
    align = Qt.AlignRight | Qt.AlignVCenter
    title_box = title.metrics(widget)
    spacing = max(0, title_box.length("spacing", 2))
    placed = QRect()
    for name, flag, element in (
            ("close-button", widget.DockWidgetClosable, S.SE_DockWidgetCloseButton),
            ("float-button", widget.DockWidgetFloatable, S.SE_DockWidgetFloatButton)):
        part = rule(widget, name)
        if custom or not features & flag or (name == "float-button" and not part.values
                                            and not dock_icon(widget, name)):
            yield element, QRect()
            continue
        edge = part.metrics(widget)
        owner_size = rule(widget).metrics(widget).length("icon-size", 0)
        size = edge.length("icon-size", owner_size) or (24 if not part.values else 16)
        default = S.alignedRect(option.direction, align, QSize(size, size),
                                title_box.rects(frame)["content"] if title.values
                                else frame.adjusted(4, 0, -4, 0))
        explicit_size = part.get("icon-size") is not None or owner_size > 0
        button = place(widget, title, part, frame, default, align, intrinsic=not explicit_size)
        if button.intersects(placed):
            # Keep the close button anchored and pack the float button inward.
            left, right = QRect(button), QRect(button)
            left.moveRight(placed.left() - spacing - 1)
            right.moveLeft(placed.right() + spacing + 1)
            if placed.center().x() < frame.center().x():
                left, right = right, left
            button = left if frame.contains(left) or not frame.contains(right) else right
        button = button.intersected(frame)
        yield element, button
        placed = button


def dock_icon(widget, part):
    """Return the standard title-bar art used when a button has no image."""
    name = "titlebar-close-icon" if part == "close-button" else "titlebar-normal-icon"
    return rule(widget).get(name)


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
    font = type(widget).font(widget)
    font.setWeight(QFont.DemiBold)
    if part.font:
        font = part.apply_font(font)
    painter.setFont(font)
    ink = part.get("color")
    painter.setPen(option.palette.color(QPalette.WindowText) if ink is None else resolve_brush(ink, option.palette).color())
    align = S.visualAlignment(option.direction, part.get("text-align", Qt.AlignLeft | Qt.AlignVCenter))
    title = QFontMetrics(font).elidedText(type(widget).windowTitle(widget), Qt.ElideRight, max(0, area.width()))
    painter.drawText(area, align | Qt.AlignVCenter, title)


def dock_button_draw(base, option, painter, widget):
    """Draw the button using its dock owner's rule and local button state."""
    owner = type(widget).parentWidget(widget)
    name = getattr(widget, "_dock_qss_part", "")
    if not name or owner is None:
        return False
    part = rule(owner, name, {"hover": type(widget).underMouse(widget), "pressed": type(widget).isDown(widget),
                              "disabled": not type(widget).isEnabled(widget), "enabled": type(widget).isEnabled(widget)})
    source = dock_icon(owner, name)
    if not part.values and not source:
        return False
    metrics = part.metrics(owner)
    rect = metrics.rects(option.rect)["content"]
    if part.box:
        draw_box(painter, owner, part, option.rect)
    icon_size = metrics.length("icon-size", rule(owner).metrics(owner).length("icon-size"))
    if icon_size > 0:
        align = part.get("image-position", Qt.AlignCenter)
        rect = S.alignedRect(option.direction, align, QSize(icon_size, icon_size).boundedTo(rect.size()), rect)
    if "image" in part.values:
        draw_image(painter, part, rect, fit=True)
    elif source:
        draw_image(painter, Computed({"image": source}), rect, fit=True)
    else:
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
    owner = type(widget).parentWidget(widget)
    button, _ = date_popup_rect(owner._style_option(), owner)
    arrow = rule(owner, "down-arrow", {"hover": type(widget).underMouse(widget), "pressed": widget.isDown(),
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
