"""Floating-point vector types and window-coordinate projection."""

from math import hypot, isclose
from numbers import Real

import numpy as np

from kestrelui.core import QPoint, QPointF
from kestrelui.core.geometry import _round


class _Vector:
    __slots__ = ("_values",)
    _dimension = 0

    def __init__(self, *args):
        if args and isinstance(args[0], (_Vector, QPoint, QPointF)):
            first, *tail = args
            values = list(first._values if isinstance(first, _Vector) else (first.x(), first.y()))
            args = (*values[:self._dimension], *tail)
        if len(args) > self._dimension:
            raise TypeError("too many vector coordinates")
        self._values = [float(value) for value in args] + [0.] * (self._dimension - len(args))

    def x(self):
        """Return the x coordinate."""
        return self._values[0]

    def setX(self, value):
        """Set the x coordinate."""
        self._values[0] = float(value)

    def y(self):
        """Return the y coordinate."""
        return self._values[1]

    def setY(self, value):
        """Set the y coordinate."""
        self._values[1] = float(value)

    def isNull(self):
        """Return whether every coordinate equals zero."""
        return not any(self._values)

    def length(self):
        """Return the Euclidean length."""
        return hypot(*self._values)

    def lengthSquared(self):
        """Return the squared Euclidean length."""
        return self.dotProduct(self, self)

    def normalized(self):
        """Return a unit vector in the same direction, or zero for a null vector."""
        length = self.length()
        return self / length if length else type(self)()

    def normalize(self):
        """Normalize this vector in place."""
        self._values = self.normalized()._values

    @staticmethod
    def dotProduct(first, second):
        """Return the scalar product of two vectors."""
        return sum(a * b for a, b in zip(first._values, second._values, strict=True))

    def toPoint(self):
        """Round the first two coordinates to an integer point."""
        return QPoint(_round(self.x()), _round(self.y()))

    def toPointF(self):
        """Return the first two coordinates as a floating-point point."""
        return QPointF(self.x(), self.y())

    def __getitem__(self, index):
        return self._values[index]

    def __setitem__(self, index, value):
        self._values[index] = float(value)

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(map(str, self._values))})"

    def _operate(self, other, operation):
        if isinstance(other, Real):
            return type(self)(*(operation(a, other) for a in self._values))
        if type(other) is type(self):
            return type(self)(*(operation(a, b) for a, b in zip(self._values, other._values)))
        return NotImplemented

    def __add__(self, other):
        return self._operate(other, float.__add__) if type(other) is type(self) else NotImplemented

    def __sub__(self, other):
        return self._operate(other, float.__sub__) if type(other) is type(self) else NotImplemented

    def __mul__(self, other):
        return self._operate(other, lambda a, b: a * b)

    def __rmul__(self, other):
        return self * other if isinstance(other, Real) else NotImplemented

    def __truediv__(self, other):
        return self._operate(other, lambda a, b: a / b)

    def __neg__(self):
        return type(self)(*(-value for value in self._values))

    def _assign(self, value):
        if value is NotImplemented:
            return NotImplemented
        self._values = value._values
        return self

    def __iadd__(self, other):
        return self._assign(self.__add__(other))

    def __isub__(self, other):
        return self._assign(self.__sub__(other))

    def __imul__(self, other):
        return self._assign(self.__mul__(other))

    def __itruediv__(self, other):
        return self._assign(self.__truediv__(other))

    def __eq__(self, other):
        return type(self) is type(other) and all(
            isclose(a, b, rel_tol=1e-6, abs_tol=1e-7) for a, b in zip(self._values, other._values))


class _PlanarDistances:
    __slots__ = ()

    def distanceToPoint(self, point):
        """Return the Euclidean distance to another point."""
        return (self - point).length()

    def distanceToLine(self, point, direction):
        """Return the distance to the infinite line through point."""
        unit = direction.normalized()
        delta = self - point
        return (delta - unit * self.dotProduct(delta, unit)).length()


class QVector2D(_PlanarDistances, _Vector):
    """A two-component floating-point vector."""

    __slots__ = ()
    _dimension = 2

    def toVector3D(self):
        """Add a zero z coordinate."""
        return QVector3D(self)

    def toVector4D(self):
        """Add zero z and w coordinates."""
        return QVector4D(self)


class QVector3D(_PlanarDistances, _Vector):
    """A three-component vector for spatial geometry."""

    __slots__ = ()
    _dimension = 3

    def z(self):
        """Return the z coordinate."""
        return self._values[2]

    def setZ(self, value):
        """Set the z coordinate."""
        self._values[2] = float(value)

    def toVector2D(self):
        """Return x and y, dropping z."""
        return QVector2D(self)

    def toVector4D(self):
        """Add a zero w coordinate."""
        return QVector4D(self)

    @staticmethod
    def crossProduct(first, second):
        """Return the cross product of two three-dimensional vectors."""
        ax, ay, az = first._values
        bx, by, bz = second._values
        return QVector3D(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)

    @staticmethod
    def normal(first, second, third=None):
        """Return the unit normal of two vectors or three points."""
        if third is not None:
            first, second = second - first, third - first
        return QVector3D.crossProduct(first, second).normalized()

    def distanceToPlane(self, first, second, third=None):
        """Return the signed distance to a plane described by a normal or three points."""
        normal = second if third is None else self.normal(first, second, third)
        return self.dotProduct(self - first, normal)

    def project(self, modelView, projection, viewport):
        """Map a position to bottom-origin viewport coordinates and a depth from 0 to 1."""
        point = projection._values @ modelView._values @ np.array((*self._values, 1.))
        point = point[:3] / (point[3] or 1.) * .5 + .5
        return QVector3D(viewport.x() + point[0] * viewport.width(),
                         viewport.y() + point[1] * viewport.height(), point[2])

    def unproject(self, modelView, projection, viewport):
        """Map a bottom-origin viewport position back into object coordinates."""
        if viewport.isEmpty():
            return QVector3D()
        inverse, _ = (projection * modelView).inverted()
        unit = ((self.x() - viewport.x()) / viewport.width(),
                (self.y() - viewport.y()) / viewport.height(), self.z())
        return inverse.map(QVector3D(*(2 * value - 1 for value in unit)))


class QVector4D(_Vector):
    """A four-component vector that can represent homogeneous coordinates."""

    __slots__ = ()
    _dimension = 4

    def z(self):
        """Return the z coordinate."""
        return self._values[2]

    def setZ(self, value):
        """Set the z coordinate."""
        self._values[2] = float(value)

    def w(self):
        """Return the w coordinate."""
        return self._values[3]

    def setW(self, value):
        """Set the w coordinate."""
        self._values[3] = float(value)

    def toVector2D(self):
        """Return x and y."""
        return QVector2D(self)

    def toVector3D(self):
        """Return x, y and z."""
        return QVector3D(self)

    def toVector2DAffine(self):
        """Divide the first two coordinates by w, returning zero when w is zero."""
        return self.toVector2D() / self.w() if self.w() else QVector2D()

    def toVector3DAffine(self):
        """Divide the first three coordinates by w, returning zero when w is zero."""
        return self.toVector3D() / self.w() if self.w() else QVector3D()
