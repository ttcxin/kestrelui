"""Shared stylesheet subcontrol placement and painting."""

from kestrelui.core import QRect, QSize, Qt

from ..._qss.computed import EMPTY, resolve_brush
from ..._qss.render import draw_box, draw_image, part_rect, pixmap
from ..base import QStyle


def rule(widget, name="", states=None):
    """Resolve a rule against a widget and optional local state overrides."""
    return widget._qss_rule(name, states) if widget is not None else EMPTY


def has_parts(widget, parts):
    """Test whether the active sheet can style any of the named parts."""
    context = widget._qss_context if widget is not None else None
    return context is not None and not context.suspended and any(p in context.plan.groups for p in parts)


def states(option):
    """Extract states belonging to the option rather than its owning widget."""
    state = option.state
    on = bool(state & QStyle.State_On)
    partial = bool(state & QStyle.State_NoChange)
    enabled = bool(state & QStyle.State_Enabled)
    return {
        "hover": bool(state & QStyle.State_MouseOver),
        "pressed": bool(state & QStyle.State_Sunken),
        "selected": bool(state & QStyle.State_Selected),
        "focus": bool(state & QStyle.State_HasFocus),
        "active": bool(state & QStyle.State_Active),
        "enabled": enabled, "disabled": not enabled,
        "checked": on, "unchecked": not (on or partial), "indeterminate": partial,
        "on": on, "off": not (on or partial),
    }


def dimensions(widget, part, fallback, *, intrinsic=False):
    """Return the part's outer size, including its box insets."""
    if not part.values:
        return fallback
    box = part.metrics(widget)
    source = part.get("image")
    image = pixmap(source) if intrinsic and source and not source.lower().endswith(".svg") else None
    if image is not None and not image.isNull():
        dpr = image.devicePixelRatio()
        fallback = QSize(round(image.width() / dpr), round(image.height() / dpr))
    top, right, bottom, left = box.insets
    width = box.length("width", fallback.width()) + left + right
    height = box.length("height", fallback.height()) + top + bottom
    return box.size(QSize(max(0, width), max(0, height)))


def place(widget, parent, part, frame, fallback, align, *, origin="content", intrinsic=False):
    """Place a part with QSS dimensions inside a widget or another part."""
    if not part.values:
        return fallback
    size = dimensions(widget, part, fallback.size(), intrinsic=intrinsic)
    return part_rect(widget, parent, part, fallback, origin=origin, position=align,
                     frame=frame, size=size, align_default=True)


def paint(painter, widget, part, rect):
    """Paint declared art and report whether it replaces the native drawing."""
    if part.box:
        draw_box(painter, widget, part, rect)
    if part.get("image"):
        draw_image(painter, part, part.metrics(widget).rects(rect)["content"], fit=True)
    return part.box or "image" in part.values


def glyph(style, painter, widget, part, rect, name, palette, default_ink):
    """Paint an image or a Kestrel glyph, retaining independent box styling."""
    paint(painter, widget, part, rect)
    if "image" not in part.values and hasattr(style, "drawGlyph"):
        content = part.metrics(widget).rects(rect)["content"] if part.box else rect
        ink = part.get("color")
        style.drawGlyph(name, painter, content, palette,
                        default_ink if ink is None else resolve_brush(ink, palette).color())


def trim_trailing(rect, overlay, direction):
    """Keep the leading text area clear of a trailing subcontrol."""
    result = QRect(rect)
    if rect.intersects(overlay):
        leading = overlay.left() - rect.left()
        trailing = rect.right() - overlay.right()
        if trailing > leading or (trailing == leading and direction == Qt.RightToLeft):
            result.setLeft(overlay.right() + 1)
        else:
            result.setRight(overlay.left() - 1)
    return result
