"""Stylesheet geometry and layers for linear ranges and progress bars."""

from kiteui.core import QRect, QSize, Qt
from kiteui.gui import QPalette

from ..._ranges_track import axis_rect
from ..base import QStyle as S
from ..option import QStyleOptionSlider
from . import _ranges
from ._qss_parts import dimensions, glyph, paint, place, rule, states

_SLIDER_PAGES = ((S.SC_SliderSubPage, "sub-page"), (S.SC_SliderAddPage, "add-page"))
_SLIDER_PARTS = ("groove", "handle", "add-page", "sub-page")
_SCROLL_LINES = ((S.SC_ScrollBarSubLine, "sub-line"), (S.SC_ScrollBarAddLine, "add-line"))
_SCROLL_PAGES = ((S.SC_ScrollBarSubPage, "sub-page"), (S.SC_ScrollBarAddPage, "add-page"))
_SCROLL_NAMES = dict((*_SCROLL_LINES, *_SCROLL_PAGES, (S.SC_ScrollBarSlider, "handle")))
_SCROLL_PARTS = (*_SCROLL_NAMES.values(), "up-arrow", "down-arrow", "left-arrow", "right-arrow")


def slider_active(widget):
    """Test whether a slider has stylesheet parts."""
    return any(rule(widget, name).values for name in _SLIDER_PARTS)


def scroll_active(widget):
    """Test whether a scrollbar should use classic stylesheet chrome."""
    parent = rule(widget)
    return (parent.box or parent.get("width") is not None or parent.get("height") is not None
            or any(rule(widget, part).values for part in _SCROLL_PARTS))


def _axis(rect, horizontal):
    return ((rect.x(), rect.y(), rect.width(), rect.height()) if horizontal
            else (rect.y(), rect.x(), rect.height(), rect.width()))


def _local_state(option, sub):
    result = states(option)
    result["hover"] &= bool(option.activeSubControls & sub)
    result["pressed"] &= getattr(option, "pressedSubControl", option.activeSubControls) == sub
    return result


def slider_parts(base, option, widget):
    """Compute the groove, handle margin slot and actual handle hit rectangle."""
    frame = option.rect
    horizontal = option.orientation == Qt.Horizontal
    default = base.subControlRect(S.CC_Slider, option, S.SC_SliderGroove, widget)
    groove = rule(widget, "groove")
    if groove.values:
        _, _, _, breadth = _axis(default, horizontal)
        top, right, bottom, left = groove.metrics(widget).insets
        fallback = (QSize(max(0, frame.width() - left - right), breadth) if horizontal else
                    QSize(breadth, max(0, frame.height() - top - bottom)))
        default = QRect(frame.topLeft(), fallback)
        track = place(widget, rule(widget), groove, frame, default, Qt.AlignCenter)
    else:
        track = default
    motion = groove.metrics(widget).rects(track)["border"] if groove.box else track
    start, cross, length, breadth = _axis(motion, horizontal)
    handle = rule(widget, "handle", _local_state(option, S.SC_SliderHandle))
    native = base.subControlRect(S.CC_Slider, option, S.SC_SliderHandle, widget)
    if not (groove.values or handle.values):
        return groove, track, handle, native, native
    if not groove.values:
        start, _, length, _ = _axis(frame, horizontal)
    # A handle with negative cross-axis margins grows around the groove.
    cross_default = _axis(native, horizontal)[3]
    if groove.values and any(handle.metrics(widget).margin):
        top, right, bottom, left = handle.metrics(widget).insets
        cross_default = breadth - (top + bottom if horizontal else left + right)
    size = dimensions(widget, handle, QSize(18, cross_default) if horizontal else QSize(cross_default, 18),
                      intrinsic=True)
    main, across = (size.width(), size.height()) if horizontal else (size.height(), size.width())
    main = min(main, length)
    offset = S.sliderPositionFromValue(option.minimum, option.maximum, option.sliderPosition,
                                       max(0, length - main), option.upsideDown)
    outer = axis_rect(horizontal, start + offset, cross + (breadth - across) // 2, main, across)
    if handle.values:
        box = handle.metrics(widget)
        outer.translate(box.length("left") - box.length("right"), box.length("top") - box.length("bottom"))
    actual = handle.metrics(widget).rects(outer)["border"] if handle.box else outer
    return groove, track, handle, outer, actual


def _split(track, handle, horizontal, after):
    start, cross, length, breadth = _axis(track, horizontal)
    pos, _, extent, _ = _axis(handle, horizontal)
    edge = min(start + length, max(start, pos + (extent if after else 0)))
    return axis_rect(horizontal, edge if after else start, cross,
                     start + length - edge if after else edge - start, breadth)


def _slider_pages(option, widget, groove, track, handle):
    content = groove.metrics(widget).rects(track)["content"] if groove.box else track
    horizontal = option.orientation == Qt.Horizontal
    for sub, name in _SLIDER_PAGES:
        after = (sub == S.SC_SliderAddPage) ^ option.upsideDown
        yield sub, rule(widget, name), _split(content, handle, horizontal, after)


def part_boundary(widget, part, slot):
    """Return a part's border box, excluding its margins."""
    return part.metrics(widget).rects(slot)["border"] if part is not None and part.box else slot


def slider_rects(base, option, widget):
    """Return the styled groove, handle and page boundaries."""
    groove, track, _, _, handle = slider_parts(base, option, widget)
    rects = {S.SC_SliderHandle: handle, S.SC_SliderGroove: part_boundary(widget, groove, track)}
    for sub, part, slot in _slider_pages(option, widget, groove, track, handle):
        rects[sub] = part_boundary(widget, part, slot)
    return rects


def slider_rect(base, option, sub, widget):
    """Return styled slider public subcontrol geometry."""
    if sub == S.SC_SliderTickmarks:
        return base.subControlRect(S.CC_Slider, option, sub, widget)
    return slider_rects(base, option, widget).get(sub, QRect())


def slider_draw(base, option, painter, widget):
    """Paint the styled track and slider handle with independent fallbacks."""
    groove, track, handle, outer, actual = slider_parts(base, option, widget)
    painter.save()
    painter.setRenderHint(painter.Antialiasing)
    if option.subControls & S.SC_SliderGroove:
        if not paint(painter, widget, groove, track):
            _ranges._rounded(painter, track, 2, _ranges._token(option, "surface-sunken"))
        for sub, part, page in _slider_pages(option, widget, groove, track, actual):
            if not paint(painter, widget, part, page) and sub == S.SC_SliderSubPage and not groove.box:
                _ranges._rounded(painter, page, 2, _ranges._accent(option))
    if option.subControls & S.SC_SliderTickmarks:
        native_track = base.subControlRect(S.CC_Slider, option, S.SC_SliderGroove, widget)
        native_handle = base.subControlRect(S.CC_Slider, option, S.SC_SliderHandle, widget)
        _ranges._ticks(base, option, painter, native_track, native_handle)
    if option.subControls & S.SC_SliderHandle and not paint(painter, widget, handle, outer):
        _ranges.slider_knob(base, option, painter, widget, actual)
    painter.restore()


def scroll_parts(base, option, widget):
    """Compute the line buttons, track, handle and pages for a fixed scrollbar."""
    parent = rule(widget)
    frame = option.rect
    content = parent.metrics(widget).rects(frame)["content"] if parent.box else frame
    horizontal = option.orientation == Qt.Horizontal
    start, cross, length, breadth = _axis(content, horizontal)
    slots = {}
    lo, hi = start, start + length
    for sub, name in _SCROLL_LINES:
        line = rule(widget, name, _local_state(option, sub))
        if not line.values:
            continue
        after = (sub == S.SC_ScrollBarAddLine) ^ option.upsideDown
        default = QRect(content.topLeft(), QSize(breadth, breadth))
        # The default follows value direction. Explicit placements are visual.
        align = ((Qt.AlignRight if after else Qt.AlignLeft) | Qt.AlignVCenter if horizontal
                 else (Qt.AlignBottom if after else Qt.AlignTop) | Qt.AlignHCenter)
        if horizontal and option.direction == Qt.RightToLeft:
            align = align ^ Qt.AlignLeft ^ Qt.AlignRight
        slot = place(widget, parent, line, frame, default, align)
        slots[sub] = line, slot
        pos, _, span, _ = _axis(slot, horizontal)
        if pos + span / 2 >= start + length / 2:
            hi = min(hi, pos)
        else:
            lo = max(lo, pos + span)
    track = axis_rect(horizontal, lo, cross, max(0, hi - lo), breadth)
    slots[S.SC_ScrollBarGroove] = None, track
    handle = rule(widget, "handle", _local_state(option, S.SC_ScrollBarSlider))
    probe = QStyleOptionSlider(option)
    probe.rect = track
    native = base.subControlRect(S.CC_ScrollBar, probe, S.SC_ScrollBarSlider, widget)
    _, _, default_length, _ = _axis(native, horizontal)
    min_length = max(default_length, handle.metrics(widget).length("min-width" if horizontal else "min-height"))
    fallback = QSize(min_length, breadth) if horizontal else QSize(breadth, min_length)
    size = dimensions(widget, handle, fallback, intrinsic=True)
    span, across = (size.width(), size.height()) if horizontal else (size.height(), size.width())
    span = min(span, max(0, hi - lo))
    offset = S.sliderPositionFromValue(option.minimum, option.maximum, option.sliderPosition,
                                       max(0, hi - lo - span), option.upsideDown)
    slot = axis_rect(horizontal, lo + offset, cross + (breadth - across) // 2, span, across)
    slots[S.SC_ScrollBarSlider] = handle, slot
    boundary = part_boundary(widget, handle, slot)
    for sub, name in _SCROLL_PAGES:
        after = (sub == S.SC_ScrollBarAddPage) ^ option.upsideDown
        slots[sub] = rule(widget, name, _local_state(option, sub)), _split(track, boundary, horizontal, after)
    return slots


def scroll_rect(base, option, sub, widget):
    """Return a scrollbar part's painted and interactive boundary."""
    part, slot = scroll_parts(base, option, widget).get(sub, (None, QRect()))
    return part_boundary(widget, part, slot)


def scroll_draw(base, option, painter, widget):
    """Draw the classic bar at its configured extent."""
    slots = scroll_parts(base, option, widget)
    track = slots[S.SC_ScrollBarGroove][1]
    if option.subControls & S.SC_ScrollBarGroove and not rule(widget).box:
        _ranges._rounded(painter, track, 4, _ranges._token(option, "surface-sunken"))
    for sub, name in (*_SCROLL_PAGES, (S.SC_ScrollBarSlider, "handle"), *_SCROLL_LINES):
        if sub not in slots or not option.subControls & sub:
            continue
        part, slot = slots[sub]
        styled = paint(painter, widget, part, slot)
        if name == "handle" and not styled:
            _ranges._rounded(painter, slot, 4, option.palette.color(QPalette.Mid))
        if name.endswith("-line"):
            horizontal = option.orientation == Qt.Horizontal
            after = (sub == S.SC_ScrollBarAddLine) ^ option.upsideDown
            direction = ("right" if after else "left") if horizontal else ("down" if after else "up")
            arrow = rule(widget, direction + "-arrow", _local_state(option, sub))
            pocket = part.metrics(widget).rects(slot)["content"] if part.box else slot
            default = S.alignedRect(option.direction, Qt.AlignCenter, QSize(10, 10), pocket)
            target = place(widget, part, arrow, slot, default, Qt.AlignCenter, intrinsic=True)
            glyph(base, painter, widget, arrow, target, "chevron-" + direction, option.palette,
                  option.palette.color(QPalette.ButtonText))


def progress_active(widget):
    """Test whether the progress bar is drawn through the stylesheet."""
    parent = rule(widget)
    return parent.box or parent.get("text-align") is not None or bool(rule(widget, "chunk").values)


def progress_rect(option, widget):
    """Return the progress groove and text area in widget coordinates."""
    parent = rule(widget)
    return parent.metrics(widget).rects(option.rect)["content"] if parent.box else QRect(option.rect)


def progress_draw(base, option, painter, widget):
    """Draw aligned text and progress chunks clipped at the current value."""
    parent = rule(widget)
    part = rule(widget, "chunk")
    rect = progress_rect(option, widget)
    vertical = option.orientation == Qt.Vertical
    start, cross, length, breadth = _axis(rect, not vertical)
    if not parent.box:
        _ranges._rounded(painter, rect, 3, _ranges._token(option, "surface-sunken"))
    span = option.maximum - option.minimum
    busy = option.minimum == option.maximum == 0
    if busy:
        fill = round(length * .3)
        offset = round((length - fill) * getattr(option, "busyPhase", 0.0))
    else:
        fraction = (option.progress - option.minimum) / span if span else 1.0
        fill = 0 if getattr(option, "reset", False) else round(length * max(0, min(1, fraction)))
        offset = 0
    reverse = option.invertedAppearance ^ (vertical or option.direction == Qt.RightToLeft)
    if fill:
        fill_start = start + (length - fill - offset if reverse else offset)
        area = axis_rect(not vertical, fill_start, cross, fill, breadth)
        if not part.values:
            _ranges._rounded(painter, area, 3, _ranges._accent(option))
        else:
            metrics = part.metrics(widget)
            axis = "height" if vertical else "width"
            before, after = (metrics.insets[0], metrics.insets[2]) if vertical else (metrics.insets[3], metrics.insets[1])
            step = max(1, metrics.length(axis, max(0, fill - before - after)) + before + after)
            painter.save()
            painter.setClipRect(area, Qt.IntersectClip)
            for delta in range(0, fill, step):
                pos = fill_start + (fill - step - delta if reverse else delta)
                slot = axis_rect(not vertical, pos, cross, step, breadth)
                if not paint(painter, widget, part, slot):
                    _ranges._rounded(painter, metrics.rects(slot)["border"], 3, _ranges._accent(option))
            painter.restore()
    if option.textVisible and option.text:
        painter.save()
        if vertical:
            painter.translate(rect.x() if option.bottomToTop else rect.right() + 1,
                              rect.bottom() + 1 if option.bottomToTop else rect.y())
            painter.rotate(-90 if option.bottomToTop else 90)
            rect = QRect(0, 0, length, breadth)
        painter.setPen(option.palette.color(QPalette.WindowText))
        align = parent.get("text-align", option.textAlignment)
        painter.drawText(rect, align | Qt.AlignVCenter, option.text)
        painter.restore()
