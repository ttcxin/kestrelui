"""Render stylesheet boxes and position their independent subcontrols."""

from functools import lru_cache
from math import ceil
import os

import skia

from kestrelui.core._dispatch import _class_method
from kestrelui.core import QDir as _QDir
from kestrelui.core import QPoint, QRect, QRectF, QResource, QSize, Qt
from kestrelui.gui import QPainterPath, QPen, QPixmap

from ..style import QStyle
from .computed import resolve_brush
from .values import SIDES

_PEN = {"dashed": Qt.DashLine, "dotted": Qt.DotLine,
        "dot-dash": Qt.DashDotLine, "dot-dot-dash": Qt.DashDotDotLine}


@lru_cache(maxsize=128)
def _load_pixmap(path, mounts):
    result = QPixmap(path)
    if result.isNull():
        raise FileNotFoundError(path)
    return result


def pixmap(path):
    """Load an image through the normal Qt resource or filesystem loader."""
    if not path:
        return QPixmap()
    if path.startswith(":"):
        mounts = tuple(QResource._mounts)
    else:
        mounts = ()
        path = os.path.abspath(_QDir._resolve_search_path(path))
    try:
        return _load_pixmap(path, mounts)
    except FileNotFoundError:
        return QPixmap()


def clear_images():
    """Invalidate decoded images when stylesheet sources change."""
    _load_pixmap.cache_clear()
    _load_svg.cache_clear()


def rounded_path(rect, radii):
    """Create a path with distinct elliptical radii at each corner."""
    path = QPainterPath()
    bounds = skia.Rect.MakeXYWH(rect.x(), rect.y(), rect.width(), rect.height())
    rounded = skia.RRect()
    rounded.setRectRadii(bounds, [skia.Point(x, y) for x, y in radii])
    path._path.addRRect(rounded)
    return path


def _inner_radii(radii, outer, inner):
    left, top = inner.x() - outer.x(), inner.y() - outer.y()
    right = outer.x() + outer.width() - inner.x() - inner.width()
    bottom = outer.y() + outer.height() - inner.y() - inner.height()
    return tuple((max(0, x - h), max(0, y - v)) for (x, y), (h, v) in
                 zip(radii, ((left, top), (right, top), (right, bottom), (left, bottom))))


def _points(rect):
    x, y, w, h = rect.getRect()
    return ((x, y), (x + w, y), (x + w, y + h), (x, y + h))


def _wedge(outer, inner, side):
    first, last = side, (side + 1) % 4
    points = _points(outer)
    end = _points(inner)
    path = QPainterPath()
    path.moveTo(*points[first])
    for point in (points[last], end[last], end[first]):
        path.lineTo(*point)
    path.closeSubpath()
    return path


def _interpolate(outer, inner, ratio):
    return QRectF(*(a + (b - a) * ratio for a, b in zip(outer.getRect(), inner.getRect())))


def _ring(outer, inner, radii):
    path = rounded_path(outer, radii)
    if not inner.isEmpty():
        path.addPath(rounded_path(inner, _inner_radii(radii, outer, inner)))
    return path


def _borders(painter, box, outer, inner, radii, palette):
    if not any(box.border):
        return
    ink = box.rule.get("color")
    base = (palette.brush(_class_method(box.widget, "foregroundRole")()) if ink is None
            else resolve_brush(ink, palette))
    styles = [box.rule.get(f"border-{side}-style", "none") for side in SIDES]
    brushes = [resolve_brush(value, palette) if (value := box.rule.get(f"border-{side}-color"))
               is not None else base for side in SIDES]
    whole = _ring(outer, inner, radii)
    if len(set(styles)) == 1 and styles[0] == "solid" and all(brush == brushes[0] for brush in brushes):
        painter.fillPath(whole, brushes[0])
        return
    for i, (width, style, brush) in enumerate(zip(box.border, styles, brushes)):
        if not width or style == "none":
            continue
        painter.save()
        painter.setClipPath(_wedge(outer, inner, i), Qt.IntersectClip)
        if style in _PEN:
            painter.setClipPath(whole, Qt.IntersectClip)
            center = _interpolate(outer, inner, .5)
            path = rounded_path(center, _inner_radii(radii, outer, center))
            painter.strokePath(path, QPen(brush, width, _PEN[style], Qt.FlatCap))
        elif style == "double" and width >= 3:
            first = _interpolate(outer, inner, 1 / 3)
            last = _interpolate(outer, inner, 2 / 3)
            painter.fillPath(_ring(outer, first, radii), brush)
            painter.fillPath(_ring(last, inner, _inner_radii(radii, outer, last)), brush)
        elif style in ("inset", "outset", "groove", "ridge"):
            ink = brush.color()
            dark = (i in (0, 3)) == (style in ("inset", "groove"))
            first, second = (ink.darker(150), ink.lighter(125)) if dark else (ink.lighter(125), ink.darker(150))
            if style in ("groove", "ridge"):
                middle = _interpolate(outer, inner, .5)
                painter.fillPath(_ring(outer, middle, radii), first)
                painter.fillPath(_ring(middle, inner, _inner_radii(radii, outer, middle)), second)
            else:
                painter.fillPath(whole, first)
        else:
            painter.fillPath(whole, brush)
        painter.restore()


def _tiles(destination, source, mode):
    if mode == "stretch":
        yield 0., destination, source
        return
    count = max(1, round(destination / source)) if mode == "round" else ceil(destination / source)
    span = destination / count if mode == "round" else source
    for index in range(count):
        length = min(span, destination - index * span)
        yield index * span, length, source * length / span


def _draw_patch(painter, image, target, source, horizontal, vertical):
    if target.isEmpty() or source.isEmpty():
        return
    if horizontal == vertical == "stretch":
        painter.drawPixmap(target, image, source)
        return
    for y, height, src_height in _tiles(target.height(), source.height(), vertical):
        for x, width, src_width in _tiles(target.width(), source.width(), horizontal):
            painter.drawPixmap(QRectF(target.x() + x, target.y() + y, width, height), image,
                               QRectF(source.x(), source.y(), src_width, src_height))


def _cuts(total, leading, trailing):
    leading = min(total, leading)
    return 0, leading, max(leading, total - trailing), total


def _nine_slice(painter, target, box, spec):
    source = pixmap(spec.source)
    if source.isNull():
        return False
    top, right, bottom, left = spec.slices or box.border
    dx = _cuts(target.width(), box.border[3], box.border[1])
    dy = _cuts(target.height(), box.border[0], box.border[2])
    sx = _cuts(source.width(), left, right)
    sy = _cuts(source.height(), top, bottom)
    for row in range(3):
        for col in range(3):
            area = QRectF(target.x() + dx[col], target.y() + dy[row],
                          dx[col + 1] - dx[col], dy[row + 1] - dy[row])
            patch = QRectF(sx[col], sy[row], sx[col + 1] - sx[col], sy[row + 1] - sy[row])
            _draw_patch(painter, source, area, patch, spec.horizontal if col == 1 else "stretch",
                        spec.vertical if row == 1 else "stretch")
    return True


def _background_image(painter, widget, rule, origin, clip):
    image = pixmap(rule.get("background-image"))
    if image.isNull() or origin.isEmpty():
        return
    ratio = image.devicePixelRatio()
    size = QSize(round(image.width() / ratio), round(image.height() / ratio))
    if size.isEmpty():
        return
    position = rule.get("background-position", Qt.AlignTop | Qt.AlignLeft | Qt.AlignAbsolute)
    anchor = QStyle.alignedRect(Qt.LeftToRight, position, size, origin)
    if rule.get("background-attachment", "scroll") == "scroll" and hasattr(widget, "viewport"):
        anchor.translate(-widget.horizontalScrollBar().value(), -widget.verticalScrollBar().value())
    repeat = rule.get("background-repeat", "repeat")
    x, y = anchor.x(), anchor.y()
    w, h = size.width(), size.height()
    if repeat in ("repeat", "repeat-x"):
        x = clip.x() - (clip.x() - x) % w
        columns = range(x, clip.right() + 1, w)
    else:
        columns = (x,)
    if repeat in ("repeat", "repeat-y"):
        y = clip.y() - (clip.y() - y) % h
        rows = range(y, clip.bottom() + 1, h)
    else:
        rows = (y,)
    for row in rows:
        for column in columns:
            painter.drawPixmap(QPoint(column, row), image)


def draw_box(painter, widget, rule, rect, palette=None):
    """Paint the background, border and optional nine-slice image."""
    if rect.isEmpty():
        return
    background = rule.get("background-color")
    if background is not None and not rule.insets and not rule.get("background-image") and not any(
            name.endswith("-radius") for name in rule.values):
        from .values import Gradient, PaletteColor

        if not isinstance(background, (Gradient, PaletteColor)):
            painter.fillRect(rect, background)
            return
    palette = widget._qss_base_palette() if palette is None else palette
    box = rule.metrics(widget)
    rects = box.rects(rect)
    border, padding = rects["border"], rects["padding"]
    if border.isEmpty():
        return
    radii = box.radii()
    painter.save()
    try:
        painter.setRenderHint(painter.Antialiasing)
        background = rule.get("background-color")
        if background is not None or rule.get("background-image"):
            clip = rects[rule.get("background-clip", "border")]
            origin = rects[rule.get("background-origin", "padding")]
            if not clip.isEmpty():
                painter.save()
                if any(x and y for x, y in radii):
                    painter.setClipPath(rounded_path(clip, _inner_radii(radii, border, clip)), Qt.IntersectClip)
                else:
                    painter.setClipRect(clip, Qt.IntersectClip)
                if background is not None:
                    painter.fillRect(clip, resolve_brush(background, palette))
                _background_image(painter, widget, rule, origin, clip)
                painter.restore()
        spec = rule.get("border-image")
        if spec:
            painter.save()
            if any(x and y for x, y in radii):
                painter.setClipPath(rounded_path(border, radii), Qt.IntersectClip)
            painter.setRenderHint(painter.Antialiasing, False)
            painted = _nine_slice(painter, border, box, spec)
            painter.restore()
            if painted:
                return
        _borders(painter, box, border, padding, radii, palette)
    finally:
        painter.restore()


@lru_cache(maxsize=64)
def _load_svg(path, mounts):
    from kestrelui.gui.svg import QSvgRenderer

    renderer = QSvgRenderer(path)
    if not renderer.isValid():
        # A themed asset may still be loading or being written. Cache only valid art.
        raise ValueError(path)
    return renderer


def draw_image(painter, rule, rect, *, fit=False):
    """Paint one raster or SVG image inside its subcontrol content rectangle."""
    path = rule.get("image")
    if not path or rect.isEmpty():
        return False
    alignment = rule.get("image-position", Qt.AlignCenter)
    if path.lower().endswith(".svg"):
        resource = path.startswith(":")
        resolved = path if resource else os.path.abspath(_QDir._resolve_search_path(path))
        try:
            renderer = _load_svg(resolved, tuple(QResource._mounts) if resource else ())
        except ValueError:
            return False
        size = renderer.defaultSize().scaled(rect.size(), Qt.KeepAspectRatio)
        target = QStyle.alignedRect(Qt.LeftToRight, alignment, size, rect)
        renderer.render(painter, QRectF(target))
        return True
    image = pixmap(path)
    if image.isNull():
        return False
    ratio = image.devicePixelRatio()
    size = QSize(round(image.width() / ratio), round(image.height() / ratio)).boundedTo(rect.size())
    if fit:
        size = QSize(rect.width() if rule.get("width") is not None else size.width(),
                     rect.height() if rule.get("height") is not None else size.height())
    target = QStyle.alignedRect(Qt.LeftToRight, alignment, size, rect)
    painter.drawPixmap(target, image)
    return True


def part_rect(widget, parent_rule, rule, default, *, origin, position,
              frame=None, size=None, align_default=False):
    """Place a subcontrol inside its selected box using its dimensions and offsets."""
    box = rule.metrics(widget)
    frame = type(widget).rect(widget) if frame is None else frame
    region = parent_rule.metrics(widget).rects(frame)[rule.get("subcontrol-origin", origin)]
    if size is None:
        size = QSize(box.length("width", default.width()), box.length("height", default.height()))
    absolute = rule.get("position") == "absolute"
    if align_default or rule.get("subcontrol-position") is not None or rule.get("subcontrol-origin") is not None or absolute:
        placement = rule.get("subcontrol-position", position)
        rect = QStyle.alignedRect(type(widget).layoutDirection(widget), placement, size, region)
        if absolute:
            if rule.get("left") is not None:
                rect.moveLeft(region.left() + box.length("left"))
            elif rule.get("right") is not None:
                rect.moveRight(region.right() - box.length("right"))
            if rule.get("top") is not None:
                rect.moveTop(region.top() + box.length("top"))
            elif rule.get("bottom") is not None:
                rect.moveBottom(region.bottom() - box.length("bottom"))
        else:
            rect.translate(box.length("left") - box.length("right"), box.length("top") - box.length("bottom"))
    else:
        rect = QRect(default.topLeft(), size)
        rect.translate(box.length("left") - box.length("right"), box.length("top") - box.length("bottom"))
    return rect
