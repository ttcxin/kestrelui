"""Kestrel drawing and geometry for sliders, scroll bars, dials and progress."""

from dataclasses import replace
from math import ceil, cos, radians, sin

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QRectF, Qt
from kestrelui.gui import QColor, QPainter, QPainterPath, QPalette, QPen
from kestrelui.gui.tokens import tokenColor

from ..._ranges_track import axis_rect, track_handle
from ..base import QStyle
from ..option import QStyleOptionSlider
from . import (register_complex_control, register_control, register_focus_path, register_pixel_metric,
               register_sub_control)
from ._base import _constant, _dark_palette, focus_ring_path
from ._extras import PE_ColorSliderTrack


def _opacity(color, alpha):
    result = QColor(color)
    result.setAlphaF(color.alphaF() * alpha)
    return result


def _blend(first, last, progress):
    return QColor.fromRgbF(*(a + (b - a) * progress for a, b in zip(first.getRgbF(), last.getRgbF())))


def _rounded(painter, rect, radius, color):
    if not rect.isEmpty():
        painter.setPen(Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(rect), radius, radius)


def _accent(option):
    alpha = 1.0 if option.state & QStyle.State_Enabled else 0.45
    return _opacity(option.palette.color(QPalette.Highlight), alpha)


def _token(option, name):
    return tokenColor(name, _dark_palette(option.palette))


def _pill_segment(painter, rect, radius, color, segment, fill):
    _rounded(painter, rect, radius, color)
    if segment.isEmpty() or rect.isEmpty():
        return
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    painter.save()
    painter.setClipPath(path, Qt.IntersectClip)
    _rounded(painter, segment, radius, fill)
    painter.restore()


for _metric, _value in (
    (QStyle.PM_ScrollBarExtent, 12),
    (QStyle.PM_ScrollBarSliderMin, 24),
    (QStyle.PM_SliderLength, 18),
    (QStyle.PM_SliderThickness, 32),
    (QStyle.PM_SliderControlThickness, 18),
    (QStyle.PM_SliderTickmarkOffset, 4),
):
    register_pixel_metric(_metric)(_constant(_value))


@register_sub_control(QStyle.CC_Slider)
def _slider_part(style, option, part, widget):
    handle = track_handle(option, False)
    if part == QStyle.SC_SliderHandle:
        return handle
    if part == QStyle.SC_SliderGroove:
        rect = option.rect
        if option.orientation == Qt.Horizontal:
            if getattr(option, "colorTrack", None):
                return QRect(rect.x() + 9, handle.y() + 6, max(0, rect.width() - 18), 6)
            return QRect(rect.x() + 9, handle.y() + 7, max(0, rect.width() - 18), 4)
        return QRect(handle.x() + 7, rect.y() + 9, 4, max(0, rect.height() - 18))
    if part == QStyle.SC_SliderTickmarks:
        return QRect(option.rect)
    return QRect()


@register_focus_path(QStyle.CC_Slider)
def _slider_focus(style, option, widget):
    slider = QStyleOptionSlider()
    type(widget).initStyleOption(widget, slider)
    handle = _virtual(type(style).proxy(style), "subControlRect")(QStyle.CC_Slider, slider, QStyle.SC_SliderHandle, widget)
    return focus_ring_path(handle, min(handle.width(), handle.height()) / 2)


@register_sub_control(QStyle.CC_ScrollBar)
def _scroll_part(style, option, part, widget):
    if part == QStyle.SC_ScrollBarSlider:
        return track_handle(option, True)
    if part == QStyle.SC_ScrollBarGroove:
        return QRect(option.rect)
    if part in (QStyle.SC_ScrollBarAddPage, QStyle.SC_ScrollBarSubPage):
        rect, handle = option.rect, track_handle(option, True)
        after = (part == QStyle.SC_ScrollBarAddPage) ^ option.upsideDown
        if option.orientation == Qt.Horizontal:
            return (QRect(handle.right() + 1, rect.y(), rect.right() - handle.right(), rect.height())
                    if after else QRect(rect.x(), rect.y(), handle.x() - rect.x(), rect.height()))
        return (QRect(rect.x(), handle.bottom() + 1, rect.width(), rect.bottom() - handle.bottom())
                if after else QRect(rect.x(), rect.y(), rect.width(), handle.y() - rect.y()))
    return QRect()


def _ticks(style, option, painter, groove, handle):
    horizontal = option.orientation == Qt.Horizontal
    span = groove.width() if horizontal else groove.height()
    count = option.maximum - option.minimum
    step = option.tickInterval
    if not step:
        step = option.singleStep
        if not step or step * span < 4 * count:
            step = max(1, option.pageStep)
    # Suppress subpixel duplicates on very large ranges.
    step = max(step, ceil(count / max(1, span)))
    offsets = range(0, count, step)
    start = groove.x() if horizontal else groove.y()
    near = (handle.y() if horizontal else handle.x()) - 5
    far = (handle.bottom() if horizontal else handle.right()) + 2
    color = option.palette.color(QPalette.Dark)
    for values in (offsets, (count,)):
        for value in values:
            pos = start + style.sliderPositionFromValue(0, count, value, span, option.upsideDown)
            if option.tickPosition & 1:
                painter.fillRect(axis_rect(horizontal, pos, near, 1, 4), color)
            if option.tickPosition & 2:
                painter.fillRect(axis_rect(horizontal, pos, far, 1, 4), color)


@register_complex_control(QStyle.CC_Slider)
def _slider(style, option, painter, widget):
    groove = _slider_part(style, option, QStyle.SC_SliderGroove, widget)
    handle = _slider_part(style, option, QStyle.SC_SliderHandle, widget)
    horizontal = option.orientation == Qt.Horizontal
    center = handle.x() + handle.width() / 2 if horizontal else handle.y() + handle.height() / 2
    start, cross = (groove.x(), groove.y()) if horizontal else (groove.y(), groove.x())
    length = groove.width() if horizontal else groove.height()
    accent = _accent(option)
    segment = (axis_rect(horizontal, int(center), cross, max(0, start + length - int(center)), 4)
               if option.upsideDown else axis_rect(horizontal, start, cross, max(0, int(center) - start), 4))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    if option.subControls & QStyle.SC_SliderGroove:
        if getattr(option, "colorTrack", None):
            track = QStyleOptionSlider(option)
            track.rect = groove
            _virtual(type(style).proxy(style), "drawPrimitive")(PE_ColorSliderTrack, track, painter, widget)
        else:
            _pill_segment(painter, groove, 2, _token(option, "surface-sunken"), segment, accent)
    if option.subControls & QStyle.SC_SliderTickmarks:
        _ticks(style, option, painter, groove, handle)
    if option.subControls & QStyle.SC_SliderHandle:
        slider_knob(style, option, painter, widget, handle)
    painter.restore()


def slider_knob(style, option, painter, widget, handle):
    """Draw the Kestrel handle within its supplied geometry."""
    if handle.isEmpty():
        return
    rect = QRectF(handle)
    accent = _accent(option)
    press = style.pressProgress(widget)
    if option.state & QStyle.State_Sunken:
        _rounded(painter, rect.adjusted(-4, -4, 4, 4), 13, _opacity(accent, 0.20 * press))
    shadow = _token(option, "shadow")
    for blur, alpha in ((2, 0.12), (1, 0.19), (0, 0.35)):
        _rounded(painter, rect.adjusted(-blur, 1 - blur, blur, 1 + blur), 9 + blur,
                 _opacity(shadow, alpha))
    hovered = style.hoverProgress(widget) if option.activeSubControls & QStyle.SC_SliderHandle else 0
    border = _blend(option.palette.color(QPalette.Dark), accent, hovered)
    painter.setPen(QPen(border, 1))
    painter.setBrush(option.palette.color(QPalette.Base))
    painter.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))


@register_complex_control(QStyle.CC_ScrollBar)
def _scrollbar(style, option, painter, widget):
    hover = style.hoverProgress(widget)
    drag = style.pressProgress(widget) if option.state & QStyle.State_Sunken else 0.0
    active = bool(option.state & (QStyle.State_MouseOver | QStyle.State_Sunken))
    handle = QRectF(track_handle(option, True))
    width = 8 if active else 6
    if option.orientation == Qt.Horizontal:
        thumb = QRectF(handle.x(), handle.y() + (handle.height() - width) / 2, handle.width(), width)
    else:
        thumb = QRectF(handle.x() + (handle.width() - width) / 2, handle.y(), width, handle.height())
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    if hover and option.subControls & QStyle.SC_ScrollBarGroove:
        _rounded(painter, option.rect, 6, _opacity(_token(option, "surface-sunken"), hover))
    if option.subControls & QStyle.SC_ScrollBarSlider:
        opacity = 0.28 + 0.12 * hover
        opacity += (0.52 - opacity) * drag
        _rounded(painter, thumb, width / 2, _opacity(option.palette.color(QPalette.Text), opacity))
    painter.restore()


@register_control(QStyle.CE_ProgressBar)
def _progress(style, option, painter, widget):
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    vertical = option.orientation == Qt.Vertical
    rect = option.rect
    x, y = rect.x(), rect.y()
    length, breadth = (rect.height(), rect.width()) if vertical else (rect.width(), rect.height())
    if vertical:
        if option.bottomToTop:
            painter.translate(x, y + length)
            painter.rotate(-90)
        else:
            painter.translate(x + breadth, y)
            painter.rotate(90)
        x = y = 0
    label_width = 0
    if option.textVisible and option.text:
        font = painter.font()
        spec = font._spec()
        font._cached_spec = replace(spec, features=tuple(dict(spec.features, tnum=1).items()))
        painter.setFont(font)
        metrics = painter.fontMetrics()
        label_width = min(length, max(metrics.horizontalAdvance("100%"), metrics.horizontalAdvance(option.text)) + 8)
    track_length = max(0, length - label_width)
    rtl = not vertical and option.direction == Qt.RightToLeft
    reverse = option.invertedAppearance ^ rtl ^ (vertical and not option.bottomToTop)
    track_x = x + label_width if rtl else x
    track = QRectF(track_x, y + (breadth - 6) // 2, track_length, 6)
    span = option.maximum - option.minimum
    if option.minimum == option.maximum == 0:
        width = track_length * 0.30
        offset = (track_length - width) * getattr(option, "busyPhase", 0.0)
    else:
        fraction = (option.progress - option.minimum) / span if span else 1.0
        width = 0 if getattr(option, "reset", option.progress < option.minimum) else track_length * fraction
        offset = 0
    chunk_x = track_x + (track_length - width - offset if reverse else offset)
    _pill_segment(painter, track, 3, _token(option, "surface-sunken"),
                  QRectF(chunk_x, track.y(), width, 6), _accent(option))
    if label_width:
        label_x = x if rtl else x + track_length + 8
        label = QRect(label_x, y, max(0, label_width - 8), breadth)
        painter.setPen(option.palette.color(QPalette.PlaceholderText))
        painter.drawText(label, option.textAlignment, option.text)
    painter.restore()


def _dial_geometry(option):
    rect = QRectF(option.rect)
    radius = max(0, min(rect.width(), rect.height()) / 2 - 14)
    x, y = rect.x() + rect.width() / 2, rect.y() + rect.height() / 2
    start, sweep = (270, 360) if option.dialWrapping else (240, 300)
    span = option.maximum - option.minimum + int(option.dialWrapping)
    progress = (option.sliderPosition - option.minimum) / max(1, span)
    if option.upsideDown:
        start -= sweep
        sweep = -sweep
    return x, y, radius, start, sweep, span, progress


def _dial_knob(x, y, radius, start, sweep, progress):
    angle = radians(start - sweep * progress)
    return QRectF(x + radius * cos(angle) - 4, y - radius * sin(angle) - 4, 8, 8)


@register_focus_path(QStyle.CC_Dial)
def _dial_focus(style, option, widget):
    dial = QStyleOptionSlider()
    type(widget).initStyleOption(widget, dial)
    x, y, radius, start, sweep, _, progress = _dial_geometry(dial)
    if radius:
        return focus_ring_path(_dial_knob(x, y, radius, start, sweep, progress), 4)
    return QPainterPath()


@register_complex_control(QStyle.CC_Dial)
def _dial(style, option, painter, widget):
    x, y, radius, start, sweep, span, progress = _dial_geometry(option)
    if not radius:
        return
    ring = QRectF(x - radius, y - radius, 2 * radius, 2 * radius)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(_token(option, "surface-sunken"), 4, Qt.SolidLine, Qt.RoundCap))
    painter.drawArc(ring, start * 16, -sweep * 16)
    accent = _accent(option)
    if progress:
        painter.setPen(QPen(accent, 4, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(ring, start * 16, round(-sweep * progress * 16))
    if option.tickPosition:
        count = option.maximum - option.minimum
        step = max(1, option.tickInterval, ceil(count / max(1, radius * 3)))
        for offset in range(0, count + 1, step):
            angle = radians(start - sweep * offset / max(1, span))
            painter.fillRect(QRectF(x + (radius + 8) * cos(angle), y - (radius + 8) * sin(angle), 1, 2),
                             option.palette.color(QPalette.Dark))
    knob = _dial_knob(x, y, radius, start, sweep, progress)
    if option.state & QStyle.State_Sunken:
        _rounded(painter, knob.adjusted(-4, -4, 4, 4), 8,
                 _opacity(accent, 0.2 * style.pressProgress(widget)))
    _rounded(painter, knob, 4, accent)
    painter.restore()
