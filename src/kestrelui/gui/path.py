"""Painter paths, boolean geometry and stroke outlines."""

import math
from dataclasses import dataclass
from enum import IntEnum
from struct import Struct

import skia

from kestrelui._lazy import exports as _exports
from kestrelui.core import QPointF, QRectF, Qt

from ._geometry import _POINTS, _fill_type, _from_rect, _rect, _rounded, _sk_rect, _xy
from .polygon import QPolygonF


_MOVE, _LINE, _QUAD, _CONIC, _CUBIC, _CLOSE, _DONE = skia.Path.Verb.__members__.values()
_CAPS = {Qt.FlatCap: skia.Paint.kButt_Cap, Qt.SquareCap: skia.Paint.kSquare_Cap,
         Qt.RoundCap: skia.Paint.kRound_Cap}
_JOINS = {Qt.MiterJoin: skia.Paint.kMiter_Join, Qt.SvgMiterJoin: skia.Paint.kMiter_Join,
          Qt.BevelJoin: skia.Paint.kBevel_Join, Qt.RoundJoin: skia.Paint.kRound_Join}
_DASHES = {Qt.DashLine: (4, 2), Qt.DotLine: (1, 2), Qt.DashDotLine: (4, 2, 1, 2),
           Qt.DashDotDotLine: (4, 2, 1, 2, 1, 2)}


def _stroke_paint(width, cap, join, miter, dashes, offset, *, miter_in_widths=True):
    paint = skia.Paint(Style=skia.Paint.kStroke_Style, StrokeWidth=width,
                       StrokeCap=_CAPS[cap], StrokeJoin=_JOINS[join],
                       StrokeMiter=miter * (2 if miter_in_widths else 1))
    if dashes:
        unit = width or 1.
        paint.setPathEffect(skia.DashPathEffect.Make([d * unit for d in dashes], offset * unit))
    return paint


def _mix(a, b, t):
    return a + (b - a) * t


def _bezier(points, t):
    while len(points) > 1:
        points = [_mix(a, b, t) for a, b in zip(points, points[1:])]
    return points[0]


def _flatten(points, tolerance=.15, depth=0):
    chord = (points[-1] - points[0]).manhattanLength()
    polygon = sum((b-a).manhattanLength() for a, b in zip(points, points[1:]))
    vector = points[-1] - points[0]
    extent = math.hypot(vector.x(), vector.y())
    if extent:
        deviation = max((abs(vector.x() * (p.y() - points[0].y())
                             - vector.y() * (p.x() - points[0].x())) / extent
                         for p in points[1:-1]), default=0)
    else:
        deviation = polygon
    if depth == 16 or len(points) == 2 or (polygon - chord <= tolerance and deviation <= tolerance):
        yield points[-1]
        return
    levels = [points]
    while len(levels[-1]) > 1:
        levels.append([_mix(a, b, .5) for a, b in zip(levels[-1], levels[-1][1:])])
    yield from _flatten([level[0] for level in levels], tolerance, depth+1)
    yield from _flatten([level[-1] for level in reversed(levels)], tolerance, depth+1)


def _contours(path):
    iterator = skia.Path.RawIter(path)
    while True:
        verb, points = iterator.next()
        if verb == _DONE:
            return
        if verb == _CONIC:
            quads = skia.Path.ConvertConicToQuads(*points, iterator.conicWeight(), 2)
            for i in range(0, len(quads)-1, 2):
                yield _QUAD, [QPointF(p.x(), p.y()) for p in quads[i:i+3]]
        else:
            yield verb, [QPointF(p.x(), p.y()) for p in points]


def _edges(polygon, close=False):
    points = list(polygon)
    if close and points[0] != points[-1]:
        points.append(points[0])
    return list(zip(points, points[1:]))


def _edges_intersect(a, b, c, d):
    if (max(a.x(), b.x()) < min(c.x(), d.x()) or max(c.x(), d.x()) < min(a.x(), b.x())
            or max(a.y(), b.y()) < min(c.y(), d.y()) or max(c.y(), d.y()) < min(a.y(), b.y())):
        return False

    def side(p, q, r):
        return (q.x()-p.x())*(r.y()-p.y()) - (q.y()-p.y())*(r.x()-p.x())

    return side(a, b, c)*side(a, b, d) <= 0 and side(c, d, a)*side(c, d, b) <= 0


def _arc_direction(angle):
    angle %= 360
    if angle % 90 == 0:
        return ((1, 0), (0, -1), (-1, 0), (0, 1))[int(angle // 90)]
    radians = math.radians(angle)
    return math.cos(radians), -math.sin(radians)


class QPainterPath:
    """A collection of open and closed contours with a configurable fill rule."""

    __slots__ = ("_path", "_after_close", "_measure", "_reserved", "__dict__")

    class ElementType(IntEnum):
        """Identify the role of a point in a path."""

        MoveToElement, LineToElement, CurveToElement, CurveToDataElement = range(4)

    MoveToElement, LineToElement, CurveToElement, CurveToDataElement = ElementType

    @dataclass(slots=True)
    class Element:
        """A path point and its role in a drawing command."""

        x: float
        y: float
        type: "QPainterPath.ElementType"

        def isMoveTo(self):
            """Return whether the point starts a contour."""
            return self.type == QPainterPath.MoveToElement

        def isLineTo(self):
            """Return whether the point ends a line."""
            return self.type == QPainterPath.LineToElement

        def isCurveTo(self):
            """Return whether the point is the first control point of a curve."""
            return self.type == QPainterPath.CurveToElement

    def __init__(self, start=None):
        self._after_close = False
        self._measure = None
        self._reserved = 0
        if isinstance(start, QPainterPath):
            self._reserved = start._reserved
            self._path = skia.Path(start._path)
            self._after_close = start._after_close
        else:
            self._path = skia.Path()
            self.setFillRule(Qt.OddEvenFill)
            if start is not None:
                self.moveTo(start)

    @classmethod
    def _from_path(cls, path):
        result = cls()
        result._path = path
        result._after_close = path.isLastContourClosed()
        return result

    def _prepare_segment(self):
        self._measure = None
        if self._after_close:
            self.moveTo(0, 0)

    def moveTo(self, *args):
        """Start a new contour at a point or coordinate pair."""
        self._measure = None
        self._after_close = False
        self._path.moveTo(*_xy(args))

    def lineTo(self, *args):
        """Append a straight segment from the current point."""
        point = skia.Point(*_xy(args))
        current = self.currentPosition() if not self._after_close else QPointF()
        if (point.x(), point.y()) != (current.x(), current.y()):
            self._prepare_segment()
            self._path.lineTo(point)

    def cubicTo(self, *args):
        """Append a cubic Bézier segment with two control points."""
        self._prepare_segment()
        points = tuple(c for p in args for c in (p.x(), p.y())) if len(args) == 3 else args
        self._path.cubicTo(*points)

    def quadTo(self, *args):
        """Append a quadratic Bézier segment with one control point."""
        points = tuple(c for p in args for c in (p.x(), p.y())) if len(args) == 2 else args
        control, end = QPointF(*points[:2]), QPointF(*points[2:])
        start = self.currentPosition() if not self._after_close else QPointF()
        self.cubicTo(_mix(start, control, 2/3), _mix(end, control, 2/3), end)

    def closeSubpath(self):
        """Close the current contour with a straight segment."""
        self._measure = None
        self._path.close()
        self._after_close = not self.isEmpty()

    def __rrshift__(self, stream):
        """Replace this path with a Qt 5 path read from a QDataStream."""
        from kestrelui.core import QDataStream

        if not isinstance(stream, QDataStream):
            return NotImplemented
        count = stream.readInt32()
        if stream.status() != stream.Ok:
            return stream
        if count < 0:
            stream.setStatus(stream.ReadCorruptData)
            return stream
        path = QPainterPath()
        if count:
            header = "<" if stream.byteOrder() == stream.LittleEndian else ">"
            width = "f" if stream.floatingPointPrecision() == stream.SinglePrecision else "d"
            record = Struct(header + "i" + width * 2)
            payload = stream.readRawData(count * record.size)
            if len(payload) != count * record.size:
                stream.setStatus(stream.ReadPastEnd)
                return stream
            contour_start, rule = stream.readInt32(), stream.readInt32()
            if stream.status() != stream.Ok:
                return stream
            if not 0 <= contour_start < count or rule not in (Qt.OddEvenFill, Qt.WindingFill):
                stream.setStatus(stream.ReadCorruptData)
                return stream
            path.setFillRule(rule)
            if not path._read_elements(record.iter_unpack(payload)):
                stream.setStatus(stream.ReadCorruptData)
                return stream
        self._path = path._path
        self._measure = None
        self._after_close = False
        return stream

    def _read_elements(self, elements):
        for kind, x, y in elements:
            if kind == self.MoveToElement:
                self._path.moveTo(x, y)
            elif kind == self.LineToElement:
                self._path.lineTo(x, y)
            elif kind == self.CurveToElement:
                first, second = next(elements, None), next(elements, None)
                if first is None or second is None or first[0] != self.CurveToDataElement or second[0] != first[0]:
                    return False
                self._path.cubicTo(x, y, *first[1:], *second[1:])
            else:
                return False
        return True

    def currentPosition(self):
        """Return the last point, or the start of a closed contour."""
        if self._after_close:
            for verb, points in reversed(list(_contours(self._path))):
                if verb == _MOVE:
                    return points[0]
        point = skia.Point(0, 0)
        self._path.getLastPt(point)
        return QPointF(point.x(), point.y())

    @staticmethod
    def _arc_point(rect, angle):
        center = rect.center()
        x, y = _arc_direction(angle)
        return QPointF(center.x() + rect.width()/2 * x, center.y() + rect.height()/2 * y)

    def arcMoveTo(self, *args):
        """Start a new contour at an angle on an ellipse."""
        rect, angle = _rect(args[:-1]), args[-1]
        self.moveTo(self._arc_point(QRectF(rect), angle))

    def arcTo(self, *args):
        """Connect to an ellipse and append an arc in degrees."""
        rect = QRectF(_rect(args[:-2]))
        angle, sweep = args[-2:]
        sweep = max(-360, min(360, sweep))
        if rect.isEmpty():
            return
        start = self._arc_point(rect, angle)
        self.lineTo(start)
        count = math.ceil(abs(sweep) / 90)
        if not count:
            return
        step = sweep / count
        factor = 4/3 * math.tan(math.radians(step)/4)
        rx, ry = rect.width()/2, rect.height()/2
        for i in range(count):
            theta = angle + i * step
            first = self._arc_point(rect, theta)
            last = self._arc_point(rect, theta + step)
            x0, y0 = _arc_direction(theta)
            x1, y1 = _arc_direction(theta + step)
            d0, d1 = QPointF(rx*y0, -ry*x0), QPointF(rx*y1, -ry*x1)
            self.cubicTo(first + d0*factor, last - d1*factor, last)

    def addRect(self, *args):
        """Append a closed rectangular contour."""
        self._measure = None
        self._path.addRect(_sk_rect(_rect(args)))
        self._after_close = True

    def addRoundedRect(self, *args, mode=Qt.AbsoluteSize):
        """Append a closed rectangle with rounded corners."""
        if len(args) in (4, 7):
            args, mode = args[:-1], args[-1]
        rect, rx, ry = QRectF(_rect(args[:-2])).normalized(), *args[-2:]
        rx, ry = _rounded(rect, rx, ry, mode)
        if rect.isEmpty():
            return
        if not rx or not ry:
            self.addRect(rect)
            return
        x, y, w, h = rect.getRect()
        self.moveTo(x + rx, y)
        for corner, angle in (
                (QRectF(x+w-2*rx, y, 2*rx, 2*ry), 90),
                (QRectF(x+w-2*rx, y+h-2*ry, 2*rx, 2*ry), 0),
                (QRectF(x, y+h-2*ry, 2*rx, 2*ry), -90),
                (QRectF(x, y, 2*rx, 2*ry), -180)):
            self.arcTo(corner, angle, -90)
        self.closeSubpath()

    def addEllipse(self, *args):
        """Append a closed ellipse from bounds or center and radii."""
        if len(args) == 3:
            center, rx, ry = args
            rect = QRectF(center.x()-rx, center.y()-ry, 2*rx, 2*ry)
        else:
            rect = QRectF(_rect(args))
        if rect.isEmpty():
            return
        self.arcMoveTo(rect, 0)
        self.arcTo(rect, 0, -360)
        self.closeSubpath()

    def addPolygon(self, polygon):
        """Append the polygon as an open contour."""
        points = [skia.Point(point.x(), point.y()) for point in polygon]
        if points:
            self._measure = None
            self._path.addPoly(points, False)
            self._after_close = False

    def addText(self, *args):
        """Append the shaped glyph outlines with their baseline at the given point."""
        from .text import FontResolver, TextLayout

        if len(args) == 3:
            point, font, text = args
            x, y = point.x(), point.y()
        elif len(args) == 4:
            x, y, font, text = args
        else:
            raise TypeError("addText expects a point or x and y followed by a font and text")
        spec = font._spec()
        layout = TextLayout(str(text), spec)
        layout.layout()
        lines = layout._data.lines
        if not lines:
            return
        baseline = lines[0].info.baseline
        resolver = FontResolver()
        for line in lines:
            line_y = y + line.info.baseline - baseline
            for run in line.runs:
                shape = run.shape
                if shape is None:
                    continue
                face = resolver.skiaFont(spec, shape.typeface)
                for glyph, (dx, dy) in zip(shape.glyphs, shape.positions):
                    outline = face.getPath(glyph)
                    if outline is not None:
                        self._path.addPath(outline, x + run.x + dx, line_y + dy)
        self._measure = None
        self._after_close = self._path.isLastContourClosed()

    def addPath(self, path):
        """Append an independent copy of the other path's contours."""
        if not path.isEmpty():
            self._measure = None
            self._path.addPath(path._path)
            self._after_close = path._after_close

    def connectPath(self, path):
        """Append a path and connect the two paths with a line."""
        if not path.isEmpty():
            self._measure = None
            self._path.addPath(path._path, skia.Path.kExtend_AddPathMode)
            self._after_close = path._after_close

    def addRegion(self, region):
        """Append the region's outline."""
        self.addPath(self._from_path(region._boundary()))

    def boundingRect(self):
        """Return tight bounds around the path and its curves."""
        return _from_rect(self._path.computeTightBounds())

    def controlPointRect(self):
        """Return bounds enclosing the path and every control point."""
        return _from_rect(self._path.getBounds())

    def fillRule(self):
        """Return the fill rule used for this path."""
        return Qt.WindingFill if self._path.getFillType() == skia.PathFillType.kWinding else Qt.OddEvenFill

    def setFillRule(self, rule):
        """Set the rule used to determine the path's filled area."""
        self._path.setFillType(_fill_type(rule))

    def _as_path(self, value):
        if isinstance(value, QPainterPath):
            return value
        path = QPainterPath()
        path.addRect(value)
        return path

    def contains(self, value):
        """Test whether a point, rectangle or filled path lies inside this path."""
        if isinstance(value, _POINTS):
            return self._path.contains(value.x(), value.y())
        other = self._as_path(value)
        if self.isEmpty() or other.isEmpty() or not other.subtracted(self).isEmpty():
            return False
        if isinstance(value, QPainterPath):
            own_edges = [edge for poly in self._polygons() for edge in _edges(poly, close=True)]
            for poly in other._polygons():
                edges = _edges(poly, close=True)
                if not self.contains(poly[0]) or any(_edges_intersect(*a, *b) for a in own_edges for b in edges):
                    return False
        return True

    def intersects(self, other):
        """Test whether a rectangle or path meets this path or its fill."""
        other = self._as_path(other)
        if self.isEmpty() or other.isEmpty():
            return False
        if not self.intersected(other).isEmpty():
            return True
        first, second = list(self._polygons()), list(other._polygons())
        if any(other.contains(poly[0]) for poly in first) or any(self.contains(poly[0]) for poly in second):
            return True
        first_edges = [edge for poly in first for edge in _edges(poly)]
        second_edges = [edge for poly in second for edge in _edges(poly)]
        return any(_edges_intersect(*a, *b) for a in first_edges for b in second_edges)

    def _combine(self, other, op):
        return self._from_path(skia.Op(self._path, other._path, op))

    def united(self, other):
        """Return the union of the two filled paths."""
        return self._combine(other, skia.PathOp.kUnion_PathOp)

    def intersected(self, other):
        """Return the shared filled area."""
        return self._combine(other, skia.PathOp.kIntersect_PathOp)

    def subtracted(self, other):
        """Return the area remaining after subtracting the other path."""
        return self._combine(other, skia.PathOp.kDifference_PathOp)

    __or__ = __add__ = united
    __and__ = intersected
    __sub__ = subtracted

    def simplified(self):
        """Return an equivalent fill with overlapping contours resolved."""
        return self._from_path(skia.Simplify(self._path))

    def toReversed(self):
        """Return a copy with each contour traced in reverse."""
        path = skia.Path()
        path.setFillType(self._path.getFillType())
        path.reverseAddPath(self._path)
        return QPainterPath._from_path(path)

    def _transformed(self, transform):
        result = QPainterPath(self)
        result._path.transform(transform._skia())
        return result

    def translate(self, *args):
        """Move all path coordinates by a displacement."""
        self._measure = None
        self._path.offset(*_xy(args))

    def translated(self, *args):
        """Return a translated copy of the path."""
        result = QPainterPath(self)
        result.translate(*args)
        return result

    def _polygons(self, transform=None):
        path = self._transformed(transform)._path if transform is not None else self._path
        polygon = []
        for verb, points in _contours(path):
            if verb == _MOVE:
                if len(polygon) > 1:
                    yield QPolygonF(polygon)
                polygon = points
            elif verb == _CLOSE:
                if polygon and polygon[-1] != polygon[0]:
                    polygon.append(polygon[0])
            else:
                polygon.extend(_flatten(points))
        if len(polygon) > 1:
            yield QPolygonF(polygon)

    def toSubpathPolygons(self, transform=None):
        """Return one flattened polygon per contour."""
        return list(self._polygons(transform))

    @staticmethod
    def _rewind(polygons):
        merged = QPolygonF()
        for polygon in polygons:
            merged.extend(polygon)
            if polygon[-1] != polygon[0]:
                merged.append(polygon[0])
            if merged[-1] != merged[0]:
                merged.append(merged[0])
        return merged

    def toFillPolygon(self, transform=None):
        """Flatten the fill to one polygon, linking disconnected contours."""
        return self._rewind(self._polygons(transform))

    def toFillPolygons(self, transform=None):
        """Flatten overlapping contours together and keep disjoint groups separate."""
        groups = []
        for polygon in self._polygons(transform):
            bounds = polygon.boundingRect()
            intersecting = [i for i, (rect, _) in enumerate(groups) if rect.intersects(bounds)]
            polygons = [polygon]
            for index in reversed(intersecting):
                rect, paths = groups.pop(index)
                bounds = bounds.united(rect)
                polygons.extend(paths)
            groups.append((bounds, polygons))
        return [self._rewind(polygons) for _, polygons in groups]

    def _elements(self):
        start = current = QPointF()
        elements = []
        for verb, points in _contours(self._path):
            if verb == _MOVE:
                start = current = points[0]
                element = self.Element(current.x(), current.y(), self.MoveToElement)
                if elements and elements[-1].isMoveTo():
                    elements[-1] = element
                else:
                    elements.append(element)
            elif verb in (_LINE, _CLOSE):
                point = start if verb == _CLOSE else points[-1]
                if point != current:
                    elements.append(self.Element(point.x(), point.y(), self.LineToElement))
                current = point
            else:
                if verb == _QUAD:
                    a, b, c = points
                    points = (a, _mix(a, b, 2/3), _mix(c, b, 2/3), c)
                current = points[-1]
                for i, point in enumerate(points[1:]):
                    kind = self.CurveToElement if i == 0 else self.CurveToDataElement
                    elements.append(self.Element(point.x(), point.y(), kind))
        return elements

    def reserve(self, size):
        """Reserve point storage without adding a drawable segment."""
        size = int(size)
        if size <= self.capacity():
            return
        self._path.incReserve(size - self._path.countPoints())
        self._reserved = size
        if not self._path.countPoints():
            self.moveTo(0, 0)

    def capacity(self):
        """Return the point capacity requested or already in use."""
        return max(self._reserved, self._path.countPoints())

    def clear(self):
        """Remove segments while keeping the fill rule and point capacity."""
        self._reserved = self.capacity()
        fill_type = self._path.getFillType()
        self._path.rewind()
        self._path.setFillType(fill_type)
        self._after_close = False
        self._measure = None
        if self._reserved:
            self.moveTo(0, 0)

    def elementCount(self):
        """Return the number of move, line and Bézier elements."""
        return len(self._elements())

    def elementAt(self, index):
        """Return a copy of the indexed element."""
        return self._elements()[index]

    def setElementPositionAt(self, index, x, y):
        """Move a path element while retaining its element type and fill rule."""
        elements = self._elements()
        if not 0 <= index < len(elements):
            return
        elements[index] = self.Element(x, y, elements[index].type)
        replacement = QPainterPath()
        replacement.setFillRule(self.fillRule())
        replacement._read_elements((element.type, element.x, element.y) for element in elements)
        self._path = replacement._path
        self._measure = None

    def swap(self, other):
        """Exchange the geometry, fill rule and reserved storage of both paths."""
        for name in QPainterPath.__slots__[:-1]:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def isEmpty(self):
        """Return whether the path has no drawing segments."""
        return not self._path.getSegmentMasks()

    def _segments(self):
        if self._measure is None:
            segments = []
            start = current = QPointF()
            for verb, points in _contours(self._path):
                if verb == _MOVE:
                    start = current = points[0]
                    continue
                if verb == _CLOSE:
                    points = [current, start]
                current = points[-1]
                flat = [points[0], *_flatten(points, .01)]
                length = sum(math.hypot(b.x()-a.x(), b.y()-a.y()) for a, b in zip(flat, flat[1:]))
                if length:
                    segments.append((length, points))
            self._measure = (sum(length for length, _ in segments), segments)
        return self._measure

    def length(self):
        """Return the total length of the path's drawing segments."""
        return self._segments()[0]

    def percentAtLength(self, length):
        """Return the path parameter at the given distance from its start."""
        total, segments = self._segments()
        if length <= 0 or not total:
            return 0.
        if length >= total:
            return 1.
        before = 0.
        for extent, points in segments:
            if length <= before + extent:
                if len(points) == 2:
                    return length / total
                lo, hi = 0., 1.
                for _ in range(21):
                    mid = (lo + hi) / 2
                    level, prefix = points, [points[0]]
                    while len(level) > 1:
                        level = [_mix(a, b, mid) for a, b in zip(level, level[1:])]
                        prefix.append(level[0])
                    flat = [prefix[0], *_flatten(prefix, .01)]
                    distance = sum(math.hypot(b.x() - a.x(), b.y() - a.y())
                                   for a, b in zip(flat, flat[1:]))
                    if before + distance < length:
                        lo = mid
                    else:
                        hi = mid
                return (before + extent * (lo + hi) / 2) / total
            before += extent
        return 1.

    def _at_percent(self, percent):
        total, segments = self._segments()
        if not segments:
            return [self.currentPosition()], 0.
        position = min(1., max(0., percent)) * total
        for length, points in segments:
            if position <= length:
                return points, position / length
            position -= length
        return segments[-1][1], 1.

    def pointAtPercent(self, percent):
        """Evaluate the path at a fractional position along its segments."""
        points, t = self._at_percent(percent)
        return _bezier(points, t)

    def angleAtPercent(self, percent):
        """Return the tangent angle in counterclockwise degrees."""
        points, t = self._at_percent(percent)
        tangents = [b-a for a, b in zip(points, points[1:])]
        if not tangents:
            return 0.
        tangent = _bezier(tangents, t)
        return math.degrees(math.atan2(-tangent.y(), tangent.x())) % 360

    def slopeAtPercent(self, percent):
        """Return the tangent's change in y per unit change in x."""
        if not 0 <= percent <= 1:
            return 0.
        points, t = self._at_percent(percent)
        tangents = [b - a for a, b in zip(points, points[1:])]
        if not tangents:
            return 0.
        tangent = _bezier(tangents, t)
        return tangent.y() / tangent.x() if tangent.x() else math.copysign(math.inf, tangent.y())

    def __eq__(self, other):
        if not isinstance(other, QPainterPath):
            return NotImplemented
        return self._path == other._path


class QPainterPathStroker:
    """Create a fillable outline from a path and stroke parameters."""

    __slots__ = ("_width", "_cap", "_join", "_miter", "_dashes", "_offset", "_threshold")

    def __init__(self, pen=None):
        self._width = (pen.widthF() or 1.) if pen else 1.
        self._cap = pen.capStyle() if pen else Qt.SquareCap
        self._join = pen.joinStyle() if pen else Qt.BevelJoin
        self._miter = pen.miterLimit() if pen else 2.
        self._dashes = tuple(pen.dashPattern()) if pen else ()
        self._offset = pen.dashOffset() if pen else 0.
        self._threshold = .25

    def createStroke(self, path):
        """Return the fillable region covered by a stroke along the path."""
        result = skia.Path()
        paint = _stroke_paint(self._width, self._cap, self._join, self._miter,
                              self._dashes, self._offset)
        paint.getFillPath(path._path, result, None, .25 / self._threshold)
        result.setFillType(skia.PathFillType.kWinding)
        return QPainterPath._from_path(result)

    def setDashPattern(self, pattern):
        """Set a predefined or custom pattern in units of stroke width."""
        values = _DASHES.get(pattern, ()) if isinstance(pattern, Qt.PenStyle) else tuple(pattern)
        if len(values) % 2:
            values *= 2
        if all(math.isfinite(value) and value > 0 for value in values):
            self._dashes = values

    def dashPattern(self):
        """Return a copy of the stroke's dash intervals."""
        return list(self._dashes)

    def width(self):
        """Return the stroke width."""
        return self._width

    def setWidth(self, value):
        """Set the stroke width."""
        if value > 0:
            self._width = value

    def capStyle(self):
        """Return the cap style."""
        return self._cap

    def setCapStyle(self, value):
        """Set the cap style."""
        if value in _CAPS:
            self._cap = value

    def joinStyle(self):
        """Return the join style."""
        return self._join

    def setJoinStyle(self, value):
        """Set the join style."""
        if value in _JOINS:
            self._join = value

    def miterLimit(self):
        """Return the miter limit."""
        return self._miter

    def setMiterLimit(self, value):
        """Set the miter limit."""
        if value >= 0:
            self._miter = value

    def dashOffset(self):
        """Return the dash phase."""
        return self._offset

    def setDashOffset(self, value):
        """Set the dash phase."""
        if math.isfinite(value):
            self._offset = value

    def curveThreshold(self):
        """Return the curve tolerance."""
        return self._threshold

    def setCurveThreshold(self, value):
        """Set the curve tolerance."""
        if value > 0:
            self._threshold = value


__getattr__, __dir__ = _exports(
    globals(), {"kestrelui.core.datastream": ("QDataStream",)}, wildcard=True,
)
