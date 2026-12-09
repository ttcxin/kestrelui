"""Integer and floating-point polygon values."""

from array import array
from collections.abc import MutableSequence

from kiteui.core import QPoint, QPointF, QRect, QRectF
from kiteui.core.geometry import _round


class _Polygon(MutableSequence):
    __slots__ = ("_points",)
    _point = QPoint
    _rect = QRect

    def __init__(self, values=(), closed=False):
        if isinstance(values, (QRect, QRectF)):
            x, y, w, h = values.getRect()
            values = [(x, y), (x+w, y), (x+w, y+h), (x, y+h)]
            if closed:
                values.append((x, y))
        elif isinstance(values, int):
            values = [self._point()] * values
        elif values:
            values = list(values)
            if values and isinstance(values[0], (int, float)):
                if len(values) % 2:
                    raise ValueError("polygon needs complete coordinate pairs")
                values = zip(values[::2], values[1::2])
        self._points = self._storage(self._convert(value) for value in values)

    def _convert(self, value):
        return self._point(value) if isinstance(value, (QPoint, QPointF)) else self._point(*value)

    _storage = staticmethod(list)

    def __len__(self):
        return len(self._points)

    def __getitem__(self, index):
        value = self._points[index]
        return type(self)(value) if isinstance(index, slice) else self._point(value)

    def __setitem__(self, index, value):
        self._points[index] = self._storage(map(self._convert, value)) if isinstance(index, slice) else self._convert(value)

    def __delitem__(self, index):
        del self._points[index]

    def __iter__(self):
        return (self._point(value) for value in self._points)

    def __add__(self, other):
        if not isinstance(other, (_Polygon, list, tuple)):
            return NotImplemented
        result = type(self)(self)
        result.extend(other)
        return result

    def __eq__(self, other):
        if isinstance(other, (_Polygon, list)):
            return list(self) == list(other)
        return NotImplemented

    def insert(self, index, value):
        """Insert a copy of a point."""
        self._points.insert(index, self._convert(value))

    def extend(self, values):
        """Append copies of points from an iterable."""
        self[len(self):] = values

    def fill(self, point, size=-1):
        """Set all vertices to point, optionally changing the vertex count."""
        self[:] = [point] * (len(self) if size < 0 else size)
        return self

    def resize(self, size):
        """Trim the polygon or append origin points to reach size."""
        if size < 0:
            raise ValueError("negative polygon size")
        if size < len(self):
            del self[size:]
        elif size > len(self):
            self.extend([self._point()] * (size - len(self)))

    def at(self, index):
        """Return a copy of the indexed point."""
        return self[index]

    def count(self, *args):
        """Return the number of points, or occurrences of a specific point."""
        return super().count(*args) if args else len(self)

    size = count

    def isEmpty(self):
        """Return whether the polygon has no points."""
        return not self

    def isClosed(self):
        """Return whether the first and last points coincide."""
        return bool(self) and self[0] == self[-1]

    def point(self, index):
        """Return the coordinates of the indexed point."""
        point = self[index]
        return point.x(), point.y()

    def setPoint(self, index, *point):
        """Replace a point using a point object or two coordinates."""
        self[index] = point[0] if len(point) == 1 else self._point(*point)

    def translate(self, dx, dy=None):
        """Move every point by a displacement."""
        self[:] = self.translated(dx, dy)

    def translated(self, dx, dy=None):
        """Return a translated copy of the polygon."""
        offset = self._point(dx) if dy is None else self._point(dx, dy)
        return type(self)(p + offset for p in self)

    def boundingRect(self):
        """Return the smallest rectangle enclosing the polygon's points."""
        if not self:
            return self._rect()
        xs, ys = zip(*((p.x(), p.y()) for p in self))
        result = self._rect()
        result.setCoords(min(xs), min(ys), max(xs), max(ys))
        return result

    def _as_path(self):
        from .path import QPainterPath

        path = QPainterPath()
        path.addPolygon(self)
        return path

    def containsPoint(self, point, fillRule):
        """Test whether the filled polygon contains a point."""
        path = self._as_path()
        path.setFillRule(fillRule)
        return path.contains(point)

    def _combine(self, other, method):
        path = getattr(self._as_path(), method)(other._as_path())
        polygon = path.toFillPolygon()
        return polygon if isinstance(self, QPolygonF) else polygon.toPolygon()

    def united(self, other):
        """Return a polygon filling the union of both polygons."""
        return self._combine(other, "united")

    def intersected(self, other):
        """Return a polygon filling the common area."""
        return self._combine(other, "intersected")

    def subtracted(self, other):
        """Return this polygon with the other polygon's area removed."""
        return self._combine(other, "subtracted")

    def intersects(self, other):
        """Return whether the polygons share area."""
        return self._as_path().intersects(other._as_path())


class QPolygon(_Polygon):
    """An ordered collection of integer points."""

    __slots__ = ()

    def toPolygonF(self):
        """Return the polygon with floating-point coordinates."""
        return QPolygonF(self)


class QPolygonF(_Polygon):
    """An ordered collection of floating-point points."""

    __slots__ = ()
    _point = QPointF
    _rect = QRectF

    @staticmethod
    def _storage(points):
        return array("d", (component for point in points for component in (point.x(), point.y())))

    def __len__(self):
        return len(self._points) // 2

    def __iter__(self):
        pairs = iter(self._points)
        return (QPointF(x, y) for x, y in zip(pairs, pairs))

    def __getitem__(self, index):
        if isinstance(index, slice):
            return type(self)(self[i] for i in range(*index.indices(len(self))))
        start = self._offset(index)
        return QPointF(self._points[start], self._points[start + 1])

    def _offset(self, index):
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError("polygon index out of range")
        return 2 * index

    def __setitem__(self, index, value):
        if not isinstance(index, slice):
            start = self._offset(index)
            self._points[start:start + 2] = self._storage((self._convert(value),))
            return
        start, end, step = index.indices(len(self))
        if step != 1:
            points = list(self)
            points[index] = list(value)
            self._points = self._storage(map(self._convert, points))
            return
        points = self._storage(map(self._convert, value))
        end = max(start, end)
        if len(points) == 2 * (end - start):
            self._points[2 * start:2 * end] = points
        else:
            self._points = self._points[:2 * start] + points + self._points[2 * end:]

    def __delitem__(self, index):
        points = list(self)
        del points[index]
        self._points = self._storage(points)

    def insert(self, index, value):
        """Insert a copy, keeping existing buffer views alive across the resize."""
        self[index:index] = (value,)

    def data(self):
        """Return a writable buffer of consecutive x and y doubles."""
        from kiteui._pointer import voidptr

        return voidptr(self._points) if self else None

    def toPolygon(self):
        """Return the polygon with coordinates rounded to integers."""
        return QPolygon(QPoint(_round(p.x()), _round(p.y())) for p in self)
