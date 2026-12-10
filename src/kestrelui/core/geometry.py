"""Mutable integer and floating-point geometry values."""

import math
from enum import IntEnum


def _round(value):
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


class _Components:
    __slots__ = ("_values",)
    _convert = int
    _default = ()

    def __init__(self, *values):
        if not values:
            self._values = self._default if self._convert is int else tuple(map(float, self._default))
            return
        if len(values) == 1 and getattr(values[0], "_family", None) is self._family:
            other = values[0]
            if self._convert is other._convert:
                # Mutators replace the tuple, so copies can share the values.
                self._values = other._values
                return
            values = other._values
        if len(values) != len(self._default):
            raise TypeError(f"invalid arguments for {type(self).__name__}")
        self._values = tuple(map(self._convert, values))

    @classmethod
    def _from_values(cls, values):
        result = cls.__new__(cls)
        result._values = values
        return result

    def _set(self, index, value):
        values = list(self._values)
        values[index] = self._convert(value)
        self._values = tuple(values)

    def __repr__(self):
        values = ", ".join(map(repr, self._values))
        return f"{type(self).__name__}({values})"

    def __eq__(self, other):
        if getattr(other, "_family", None) is not self._family:
            return NotImplemented
        return self._values == other._values

    def __bool__(self):
        return not self.isNull()

    def _assign(self, result):
        if type(result) is not type(self):
            return result
        self._values = result._values
        return self


class _Arithmetic(_Components):
    __slots__ = ()

    def _binary(self, other, operation):
        if getattr(other, "_family", None) is not self._family:
            return NotImplemented
        result_type = type(other) if other._convert is float else type(self)
        return result_type(*(operation(a, b) for a, b in zip(self._values, other._values)))

    def _scale(self, factor, divide=False):
        if not isinstance(factor, (int, float)):
            return NotImplemented
        values = (value / factor if divide else value * factor for value in self._values)
        convert = _round if self._convert is int else float
        return type(self)(*(convert(value) for value in values))

    def __add__(self, other):
        return self._binary(other, lambda a, b: a + b)

    def __sub__(self, other):
        return self._binary(other, lambda a, b: a - b)

    def __mul__(self, factor):
        return self._scale(factor)

    __rmul__ = __mul__

    def __truediv__(self, factor):
        return self._scale(factor, divide=True)

    def __neg__(self):
        return type(self)(*(-value for value in self._values))

    def __pos__(self):
        return type(self)(self)

    def __iadd__(self, other):
        return self._assign(self + other)

    def __isub__(self, other):
        return self._assign(self - other)

    def __imul__(self, factor):
        return self._assign(self * factor)

    def __itruediv__(self, factor):
        return self._assign(self / factor)


class _Point(_Arithmetic):
    __slots__ = ()
    _family = object()
    _default = (0, 0)

    def x(self):
        """Return the horizontal coordinate."""
        return self._values[0]

    def y(self):
        """Return the vertical coordinate."""
        return self._values[1]

    def setX(self, value):
        """Set the horizontal coordinate."""
        self._set(0, value)

    def setY(self, value):
        """Set the vertical coordinate."""
        self._set(1, value)

    def isNull(self):
        """Return whether both coordinates are zero."""
        return not any(self._values)

    def manhattanLength(self):
        """Return the sum of the absolute coordinates."""
        return abs(self.x()) + abs(self.y())

    def transposed(self):
        """Return a copy with the coordinates exchanged."""
        return type(self)(self.y(), self.x())

    @staticmethod
    def dotProduct(first, second):
        """Return the scalar product of two points."""
        return first.x() * second.x() + first.y() * second.y()


class QPoint(_Point):
    """An integer point or displacement."""

    __slots__ = ()


class QPointF(_Point):
    """A floating-point point or displacement."""

    __slots__ = ()
    _convert = float

    def toPoint(self):
        """Return the point rounded to integer coordinates."""
        return QPoint(*map(_round, self._values))


class _Size(_Arithmetic):
    __slots__ = ()
    _family = object()
    _default = (-1, -1)

    def width(self):
        """Return the width."""
        return self._values[0]

    def height(self):
        """Return the height."""
        return self._values[1]

    def setWidth(self, value):
        """Set the width."""
        self._set(0, value)

    def setHeight(self, value):
        """Set the height."""
        self._set(1, value)

    def isNull(self):
        """Return whether both dimensions are zero."""
        return not any(self._values)

    def isEmpty(self):
        """Return whether either dimension is nonpositive."""
        return min(self._values) <= 0

    def isValid(self):
        """Return whether both dimensions are nonnegative."""
        return min(self._values) >= 0

    def expandedTo(self, other):
        """Return the component-wise maximum of two sizes."""
        return self._binary(other, max)

    def boundedTo(self, other):
        """Return the component-wise minimum of two sizes."""
        return self._binary(other, min)

    def transpose(self):
        """Exchange width and height in place."""
        self._values = self._values[::-1]

    def transposed(self):
        """Return a copy with the dimensions exchanged."""
        return type(self)(*self._values[::-1])

    def scaled(self, *args):
        """Return a copy fitted to a target size with the given aspect mode."""
        from .qt import Qt

        if len(args) == 2:
            target, mode = args
            target = type(self)(target)
        else:
            w, h, mode = args
            target = type(self)(w, h)
        if mode == Qt.IgnoreAspectRatio or 0 in self._values:
            return target
        width, height = self._values
        target_width, target_height = target._values
        width_limited = target_width * height <= target_height * width
        if width_limited == (mode == Qt.KeepAspectRatio):
            return type(self)(target_width, target_width * height / width)
        return type(self)(target_height * width / height, target_height)

    def scale(self, *args):
        """Fit this size to a target size in place."""
        self._values = self.scaled(*args)._values


class QSize(_Size):
    """An integer width and height."""

    __slots__ = ()


class QSizeF(_Size):
    """A floating-point width and height."""

    __slots__ = ()
    _convert = float

    def toSize(self):
        """Return the size rounded to integer dimensions."""
        return QSize(*map(_round, self._values))


class _Margins(_Arithmetic):
    __slots__ = ()
    _family = object()
    _default = (0, 0, 0, 0)

    def left(self):
        """Return the left margin."""
        return self._values[0]

    def top(self):
        """Return the top margin."""
        return self._values[1]

    def right(self):
        """Return the right margin."""
        return self._values[2]

    def bottom(self):
        """Return the bottom margin."""
        return self._values[3]

    def setLeft(self, value):
        """Set the left margin."""
        self._set(0, value)

    def setTop(self, value):
        """Set the top margin."""
        self._set(1, value)

    def setRight(self, value):
        """Set the right margin."""
        self._set(2, value)

    def setBottom(self, value):
        """Set the bottom margin."""
        self._set(3, value)

    def isNull(self):
        """Return whether all margins are zero."""
        return not any(self._values)

    def __add__(self, other):
        if isinstance(other, (int, float)):
            return type(self)(*(value + other for value in self._values))
        return super().__add__(other)

    __radd__ = __add__

    def __sub__(self, other):
        if isinstance(other, (int, float)):
            return type(self)(*(value - other for value in self._values))
        return super().__sub__(other)


class QMargins(_Margins):
    """Integer margins on the four sides of a rectangle."""

    __slots__ = ()


class QMarginsF(_Margins):
    """Floating-point margins on the four sides of a rectangle."""

    __slots__ = ()
    _convert = float

    def toMargins(self):
        """Return the margins rounded to integers."""
        return QMargins(*map(_round, self._values))


class _Rect(_Components):
    __slots__ = ()
    _family = object()
    _default = (0, 0, 0, 0)
    _edge = 1
    _point = QPoint
    _size = QSize

    def __init__(self, *args):
        if len(args) == 2:
            first, second = args
            if isinstance(second, _Point):
                args = (first.x(), first.y(), second.x() - first.x() + self._edge,
                        second.y() - first.y() + self._edge)
            else:
                args = (first.x(), first.y(), second.width(), second.height())
        super().__init__(*args)

    def x(self):
        """Return the left coordinate."""
        return self._values[0]

    left = x

    def y(self):
        """Return the top coordinate."""
        return self._values[1]

    top = y

    def width(self):
        """Return the horizontal extent."""
        return self._values[2]

    def height(self):
        """Return the vertical extent."""
        return self._values[3]

    def right(self):
        """Return the right coordinate using this rectangle's edge convention."""
        return self.x() + self.width() - self._edge

    def bottom(self):
        """Return the bottom coordinate using this rectangle's edge convention."""
        return self.y() + self.height() - self._edge

    def getRect(self):
        """Return x, y, width, and height."""
        return self._values

    def getCoords(self):
        """Return left, top, right, and bottom."""
        return self.left(), self.top(), self.right(), self.bottom()

    def setRect(self, x, y, width, height):
        """Set the origin and dimensions."""
        self._values = tuple(map(self._convert, (x, y, width, height)))

    def setCoords(self, left, top, right, bottom):
        """Set the four edges."""
        self.setRect(left, top, right - left + self._edge, bottom - top + self._edge)

    def setLeft(self, value):
        """Set the left edge while keeping the right edge fixed."""
        self.setCoords(value, self.top(), self.right(), self.bottom())

    setX = setLeft

    def setTop(self, value):
        """Set the top edge while keeping the bottom edge fixed."""
        self.setCoords(self.left(), value, self.right(), self.bottom())

    setY = setTop

    def setRight(self, value):
        """Set the right edge while keeping the left edge fixed."""
        self.setCoords(self.left(), self.top(), value, self.bottom())

    def setBottom(self, value):
        """Set the bottom edge while keeping the top edge fixed."""
        self.setCoords(self.left(), self.top(), self.right(), value)

    def setWidth(self, value):
        """Set the width while keeping the left edge fixed."""
        self._set(2, value)

    def setHeight(self, value):
        """Set the height while keeping the top edge fixed."""
        self._set(3, value)

    def setSize(self, size):
        """Set the rectangle's dimensions."""
        self.setRect(self.x(), self.y(), size.width(), size.height())

    def size(self):
        """Return a copy of the rectangle's size."""
        return self._size(self.width(), self.height())

    def topLeft(self):
        """Return a new point at the upper left corner."""
        return self._point(self.left(), self.top())

    def topRight(self):
        """Return a new point at the upper right corner."""
        return self._point(self.right(), self.top())

    def bottomLeft(self):
        """Return a new point at the lower left corner."""
        return self._point(self.left(), self.bottom())

    def bottomRight(self):
        """Return a new point at the lower right corner."""
        return self._point(self.right(), self.bottom())

    def setTopLeft(self, point):
        """Set the upper left corner, preserving the opposite corner."""
        self.setCoords(point.x(), point.y(), self.right(), self.bottom())

    def setTopRight(self, point):
        """Set the upper right corner, preserving the opposite corner."""
        self.setCoords(self.left(), point.y(), point.x(), self.bottom())

    def setBottomLeft(self, point):
        """Set the lower left corner, preserving the opposite corner."""
        self.setCoords(point.x(), self.top(), self.right(), point.y())

    def setBottomRight(self, point):
        """Set the lower right corner, preserving the opposite corner."""
        self.setCoords(self.left(), self.top(), point.x(), point.y())

    def center(self):
        """Return a new point at the center."""
        left, top, right, bottom = self.getCoords()
        if self._edge:
            def midpoint(a, b):
                total = a + b
                return -(abs(total) // 2) if total < 0 else total // 2

            return self._point(midpoint(left, right), midpoint(top, bottom))
        return self._point((left + right) / 2, (top + bottom) / 2)

    def isNull(self):
        """Return whether both dimensions are zero."""
        return self.width() == self.height() == 0

    def isEmpty(self):
        """Return whether either dimension is nonpositive."""
        return self.width() <= 0 or self.height() <= 0

    def isValid(self):
        """Return whether both dimensions are positive."""
        return not self.isEmpty()

    def normalized(self):
        """Return a copy with negative extents corrected by exchanging edges."""
        if self.width() >= 0 and self.height() >= 0:
            return type(self)(self)
        l, t, r, b = self.getCoords()
        if self.width() < 0:
            l, r = r, l
        if self.height() < 0:
            t, b = b, t
        result = type(self)()
        result.setCoords(l, t, r, b)
        return result

    def translated(self, dx, dy=None):
        """Return a copy moved by a displacement."""
        if dy is None:
            dx, dy = dx.x(), dx.y()
        return type(self)(self.x() + dx, self.y() + dy, self.width(), self.height())

    def translate(self, dx, dy=None):
        """Move by a displacement."""
        self._values = self.translated(dx, dy)._values

    def adjusted(self, left, top, right, bottom):
        """Return a copy with the edges offset independently."""
        result = type(self)(self)
        result.adjust(left, top, right, bottom)
        return result

    def adjust(self, left, top, right, bottom):
        """Offset each edge independently in place."""
        self.setCoords(self.left() + left, self.top() + top,
                       self.right() + right, self.bottom() + bottom)

    def moveTo(self, x, y=None):
        """Move the upper left corner while preserving the dimensions."""
        if y is None:
            x, y = x.x(), x.y()
        self.setRect(x, y, self.width(), self.height())

    moveTopLeft = moveTo

    def moveLeft(self, value):
        """Move the rectangle to the given left coordinate."""
        self.moveTo(value, self.top())

    def moveTop(self, value):
        """Move the rectangle to the given top coordinate."""
        self.moveTo(self.left(), value)

    def moveRight(self, value):
        """Move the rectangle to the given right coordinate."""
        self.translate(value - self.right(), 0)

    def moveBottom(self, value):
        """Move the rectangle to the given bottom coordinate."""
        self.translate(0, value - self.bottom())

    def moveCenter(self, point):
        """Move the rectangle's center to a point."""
        self.translate(point - self.center())

    def moveBottomLeft(self, point):
        """Move the lower left corner to a point."""
        self.translate(point - self.bottomLeft())

    def moveBottomRight(self, point):
        """Move the lower right corner to a point."""
        self.translate(point - self.bottomRight())

    def moveTopRight(self, point):
        """Move the upper right corner to a point."""
        self.translate(point - self.topRight())

    def contains(self, *args, proper=False):
        """Test containment of a point, coordinate pair, or rectangle."""
        first, *rest = args
        bounds = self.normalized()
        if bounds.isEmpty():
            return False
        l, t, r, b = bounds.getCoords()
        if isinstance(first, _Rect):
            other = first.normalized()
            if other.isEmpty():
                return False
            x, y, right, bottom = other.getCoords()
            strict = rest[0] if rest else proper
            if strict:
                return l < x and t < y and right < r and bottom < b
            return l <= x and t <= y and right <= r and bottom <= b
        if isinstance(first, _Point):
            x, y = first._values
        else:
            x, y = first, rest.pop(0)
        strict = rest[0] if rest else proper
        if strict:
            return l < x < r and t < y < b
        if self._edge:
            return l <= x <= r and t <= y <= b
        return l <= x < r and t <= y < b

    def intersected(self, other):
        """Return the area common to both rectangles."""
        if type(self) is QRect and type(other) is QRect:
            x, y, width, height = self._values
            ox, oy, ow, oh = other._values
            if width >= 0 and height >= 0 and ow >= 0 and oh >= 0:
                left, top = max(x, ox), max(y, oy)
                right, bottom = min(x + width, ox + ow), min(y + height, oy + oh)
                return QRect._from_values((left, top, right - left, bottom - top)) if (
                    right > left and bottom > top
                ) else QRect()
        result_type = QRectF if self._convert is float or other._convert is float else QRect
        first, second = result_type(self).normalized(), result_type(other).normalized()
        result = result_type()
        if first.isEmpty() or second.isEmpty():
            return result
        fl, ft, fr, fb = first.getCoords()
        sl, st, sr, sb = second.getCoords()
        if result_type is QRectF:
            if fl <= sl and ft <= st and sr <= fr and sb <= fb:
                return second
            if sl <= fl and st <= ft and fr <= sr and fb <= sb:
                return first
        result.setCoords(max(fl, sl), max(ft, st), min(fr, sr), min(fb, sb))
        return result if result.isValid() else result_type()

    def intersects(self, other):
        """Return whether the rectangles have a nonempty intersection."""
        if type(self) is QRect and type(other) is QRect:
            x, y, width, height = self._values
            ox, oy, ow, oh = other._values
            if min(width, height, ow, oh) >= 0:
                return (width > 0 and height > 0 and ow > 0 and oh > 0
                        and x < ox + ow and ox < x + width and y < oy + oh and oy < y + height)
        return self.intersected(other).isValid()

    def united(self, other):
        """Return the bounding rectangle of both inputs."""
        if type(self) is QRect and type(other) is QRect:
            x, y, width, height = self._values
            ox, oy, ow, oh = other._values
            if width > 0 and height > 0 and ow > 0 and oh > 0:
                left, top = min(x, ox), min(y, oy)
                return QRect._from_values((left, top, max(x + width, ox + ow) - left,
                                           max(y + height, oy + oh) - top))
        result_type = QRectF if self._convert is float or other._convert is float else QRect
        first, second = result_type(self).normalized(), result_type(other).normalized()
        if first.isNull():
            return second
        if second.isNull():
            return first
        result = result_type()
        result.setCoords(min(first.left(), second.left()), min(first.top(), second.top()),
                         max(first.right(), second.right()), max(first.bottom(), second.bottom()))
        return result

    __and__ = intersected
    __or__ = united

    def __iand__(self, other):
        return self._assign(self.intersected(other))

    def __ior__(self, other):
        return self._assign(self.united(other))

    def marginsAdded(self, margins):
        """Return a rectangle extended by the given margins."""
        return self.adjusted(-margins.left(), -margins.top(), margins.right(), margins.bottom())

    def marginsRemoved(self, margins):
        """Return a rectangle inset by the given margins."""
        return self.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())

    __add__ = marginsAdded
    __sub__ = marginsRemoved

    def __iadd__(self, margins):
        return self._assign(self.marginsAdded(margins))

    def __isub__(self, margins):
        return self._assign(self.marginsRemoved(margins))

    def transposed(self):
        """Return a copy with width and height exchanged."""
        return type(self)(self.x(), self.y(), self.height(), self.width())


class QRect(_Rect):
    """An axis-aligned integer rectangle with inclusive right and bottom edges."""

    __slots__ = ()

    def toRectF(self):
        """Return this rectangle with floating-point coordinates."""
        return QRectF(self)


class QRectF(_Rect):
    """An axis-aligned floating-point rectangle with half-open point bounds."""

    __slots__ = ()
    _convert = float
    _edge = 0
    _point = QPointF
    _size = QSizeF

    def toRect(self):
        """Return this rectangle rounded to integer coordinates and extents."""
        return QRect(*map(_round, self._values))

    def toAlignedRect(self):
        """Return the smallest integer rectangle covering the floating bounds."""
        bounds = self.normalized()
        x, y = math.floor(bounds.x()), math.floor(bounds.y())
        return QRect(x, y, math.ceil(bounds.right()) - x, math.ceil(bounds.bottom()) - y)


class _Line(_Components):
    __slots__ = ()
    _family = object()
    _default = (0, 0, 0, 0)
    _point = QPoint

    def __init__(self, *args):
        if len(args) == 2:
            args = (*args[0]._values, *args[1]._values)
        super().__init__(*args)

    def x1(self):
        """Return the first endpoint's horizontal coordinate."""
        return self._values[0]

    def y1(self):
        """Return the first endpoint's vertical coordinate."""
        return self._values[1]

    def x2(self):
        """Return the second endpoint's horizontal coordinate."""
        return self._values[2]

    def y2(self):
        """Return the second endpoint's vertical coordinate."""
        return self._values[3]

    def p1(self):
        """Return a copy of the first endpoint."""
        return self._point(self.x1(), self.y1())

    def p2(self):
        """Return a copy of the second endpoint."""
        return self._point(self.x2(), self.y2())

    def dx(self):
        """Return the horizontal displacement."""
        return self.x2() - self.x1()

    def dy(self):
        """Return the vertical displacement."""
        return self.y2() - self.y1()

    def isNull(self):
        """Return whether both endpoints are equal."""
        return self._values[:2] == self._values[2:]

    def center(self):
        """Return a new point halfway between the endpoints."""
        return self._point((self.x1() + self.x2()) / 2, (self.y1() + self.y2()) / 2)

    def setLine(self, x1, y1, x2, y2):
        """Replace both endpoints using coordinates."""
        self._values = tuple(map(self._convert, (x1, y1, x2, y2)))

    def setPoints(self, first, second):
        """Replace both endpoints with copies of the given points."""
        self.setLine(*first._values, *second._values)

    def setP1(self, first):
        """Replace the first endpoint."""
        self.setPoints(first, self.p2())

    def setP2(self, second):
        """Replace the second endpoint."""
        self.setPoints(self.p1(), second)

    def translated(self, dx, dy=None):
        """Return a copy moved by a displacement."""
        if dy is None:
            dx, dy = dx._values
        return type(self)(self.x1() + dx, self.y1() + dy, self.x2() + dx, self.y2() + dy)

    def translate(self, dx, dy=None):
        """Move both endpoints by a displacement."""
        self._values = self.translated(dx, dy)._values


class QLine(_Line):
    """A line segment between two integer points."""

    __slots__ = ()


class QLineF(_Line):
    """A line segment between two floating-point points."""

    __slots__ = ()
    _convert = float
    _point = QPointF

    class IntersectionType(IntEnum):
        """Classify intersections of two line segments."""

        NoIntersection = 0
        BoundedIntersection = 1
        UnboundedIntersection = 2

    IntersectType = IntersectionType
    NoIntersection = IntersectionType.NoIntersection
    UnboundedIntersection = IntersectionType.UnboundedIntersection
    BoundedIntersection = IntersectionType.BoundedIntersection

    def length(self):
        """Return the Euclidean length."""
        return math.hypot(self.dx(), self.dy())

    def angle(self):
        """Return the counterclockwise angle from the positive x axis in degrees."""
        return math.degrees(math.atan2(-self.dy(), self.dx())) % 360

    def angleTo(self, other):
        """Return the counterclockwise rotation to the other line in degrees."""
        return (other.angle() - self.angle()) % 360 if self and other else 0.0

    def setAngle(self, angle):
        """Rotate about the first point while preserving length."""
        self.setP2(self.p1() + self.fromPolar(self.length(), angle).p2())

    def setLength(self, length):
        """Change the length while preserving the starting point and direction."""
        if self:
            self.setP2(self.pointAt(length / self.length()))

    def pointAt(self, fraction):
        """Return a point along the line at the given length fraction."""
        return QPointF(self.x1() + self.dx() * fraction, self.y1() + self.dy() * fraction)

    def unitVector(self):
        """Return a line with the same starting point and unit length."""
        result = QLineF(self)
        result.setLength(1)
        return result

    def normalVector(self):
        """Return a perpendicular line of the same length and origin."""
        return QLineF(self.x1(), self.y1(), self.x1() + self.dy(), self.y1() - self.dx())

    @staticmethod
    def fromPolar(length, angle):
        """Make a line from the origin given a length and angle in degrees."""
        radians = math.radians(angle)
        return QLineF(0, 0, length * math.cos(radians), -length * math.sin(radians))

    def intersects(self, other):
        """Return the intersection classification and point."""
        dx, dy = self.dx(), self.dy()
        u, v = other.dx(), other.dy()
        determinant = dx * v - dy * u
        if not determinant:
            return self.NoIntersection, QPointF()
        x, y = other.x1() - self.x1(), other.y1() - self.y1()
        s, t = (x * v - y * u) / determinant, (x * dy - y * dx) / determinant
        kind = self.BoundedIntersection if 0 <= s <= 1 and 0 <= t <= 1 else self.UnboundedIntersection
        return kind, self.pointAt(s)

    intersect = intersects

    def toLine(self):
        """Return a line with both endpoints rounded to integer points."""
        return QLine(*map(_round, self._values))
