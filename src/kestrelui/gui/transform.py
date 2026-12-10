"""Double-precision projective transformations."""

import math
from enum import IntEnum

import skia

from kestrelui.core import QLine, QLineF, QPoint, QPointF, QRect, QRectF, Qt
from kestrelui.core.geometry import _round


_IDENTITY = (1., 0., 0., 0., 1., 0., 0., 0., 1.)


class QTransform:
    """A mutable 3×3 matrix for row-vector coordinates."""

    __slots__ = ("_matrix",)

    class TransformationType(IntEnum):
        """Classify the most general operation in the matrix."""

        TxNone, TxTranslate, TxScale, TxRotate, TxShear, TxProject = (0, 1, 2, 4, 8, 16)

    TxNone, TxTranslate, TxScale, TxRotate, TxShear, TxProject = TransformationType

    def __init__(self, *values):
        if not values:
            self._matrix = _IDENTITY
        elif len(values) == 1 and isinstance(values[0], QTransform):
            self._matrix = values[0]._matrix
        elif len(values) == 6:
            a, b, d, e, g, h = values
            self.setMatrix(a, b, 0, d, e, 0, g, h, 1)
        elif len(values) == 9:
            self.setMatrix(*values)
        else:
            raise TypeError("expected a transform or six or nine matrix entries")

    def setMatrix(self, m11, m12, m13, m21, m22, m23, m31, m32, m33):
        """Replace all nine matrix entries."""
        self._matrix = tuple(map(float, (m11, m12, m13, m21, m22, m23, m31, m32, m33)))

    def reset(self):
        """Reset this matrix to the identity."""
        self._matrix = _IDENTITY

    def isIdentity(self):
        """Return whether this is the identity matrix."""
        return self.type() == self.TxNone

    def isAffine(self):
        """Return whether the matrix has no perspective component."""
        return self.type() != self.TxProject

    def isTranslating(self):
        """Return whether this transform is a translation or a more general transform."""
        return self.type() >= self.TxTranslate

    def isScaling(self):
        """Return whether this transform is a scale or a more general transform."""
        return self.type() >= self.TxScale

    def isRotating(self):
        """Return whether this transform includes rotation, shear or perspective."""
        return self.type() >= self.TxRotate

    def transposed(self):
        """Return a matrix with rows and columns exchanged."""
        return QTransform(*(self._matrix[row + col] for col in range(3) for row in (0, 3, 6)))

    @staticmethod
    def squareToQuad(square, result):
        """Write the transform from the unit square to four ordered corners."""
        if len(square) != 4:
            return False
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = (
            (point.x(), point.y()) for point in square
        )
        dx1, dx2, dx3 = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
        dy1, dy2, dy3 = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
        g = h = 0.
        if dx3 or dy3:
            determinant = dx1 * dy2 - dx2 * dy1
            if not determinant:
                return False
            g = (dx3 * dy2 - dx2 * dy3) / determinant
            h = (dx1 * dy3 - dx3 * dy1) / determinant
        result.setMatrix(x1 - x0 + g * x1, y1 - y0 + g * y1, g,
                         x3 - x0 + h * x3, y3 - y0 + h * y3, h, x0, y0, 1.)
        return True

    @staticmethod
    def quadToSquare(quad, result):
        """Write the transform from four ordered corners to the unit square."""
        forward = QTransform()
        if not QTransform.squareToQuad(quad, forward):
            return False
        inverse, valid = forward.inverted()
        result._matrix = inverse._matrix
        return valid

    @staticmethod
    def quadToQuad(one, two, result):
        """Write the projective mapping between two sets of four corners."""
        source, target = QTransform(), QTransform()
        if not QTransform.quadToSquare(one, source) or not QTransform.squareToQuad(two, target):
            return False
        result._matrix = (source * target)._matrix
        return True

    def type(self):
        """Classify the matrix by its most general transformation."""
        if self._matrix is _IDENTITY:
            return self.TxNone
        a, b, c, d, e, f, g, h, i = self._matrix
        close = lambda x, y=0.: math.isclose(x, y, abs_tol=1e-12)
        if not (close(c) and close(f) and close(i, 1)):
            return self.TxProject
        if not (close(b) and close(d)):
            return self.TxRotate if close(a * d + b * e) else self.TxShear
        if not (close(a, 1) and close(e, 1)):
            return self.TxScale
        return self.TxNone if close(g) and close(h) else self.TxTranslate

    def determinant(self):
        """Return the determinant of the matrix."""
        a, b, c, d, e, f, g, h, i = self._matrix
        return a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)

    def isInvertible(self):
        """Return whether the matrix has an inverse."""
        return abs(self.determinant()) > 1e-12

    def adjoint(self):
        """Return the adjugate of this matrix."""
        a, b, c, d, e, f, g, h, i = self._matrix
        adjugate = (e*i-f*h, c*h-b*i, b*f-c*e,
                    f*g-d*i, a*i-c*g, c*d-a*f,
                    d*h-e*g, b*g-a*h, a*e-b*d)
        return QTransform(*adjugate)

    def inverted(self):
        """Return the inverse and a success flag."""
        det = self.determinant()
        if abs(det) <= 1e-12:
            return QTransform(), False
        return QTransform(*(value / det for value in self.adjoint()._matrix)), True

    def __mul__(self, other):
        if isinstance(other, (int, float)):
            return QTransform(*(value * other for value in self._matrix))
        if not isinstance(other, QTransform):
            return NotImplemented
        left, right = self._matrix, other._matrix
        return QTransform(*(sum(left[row + n] * right[3*n + col] for n in range(3))
                            for row in (0, 3, 6) for col in range(3)))

    def __imul__(self, other):
        self._matrix = (self * other)._matrix
        return self

    def __eq__(self, other):
        if not isinstance(other, QTransform):
            return NotImplemented
        return self._matrix == other._matrix

    def _prepend(self, transform):
        self._matrix = (transform * self)._matrix
        return self

    @staticmethod
    def fromTranslate(dx, dy):
        """Create a translation matrix."""
        return QTransform(1, 0, 0, 1, dx, dy)

    @staticmethod
    def fromScale(sx, sy):
        """Create a matrix with the given axis scale factors."""
        return QTransform(sx, 0, 0, sy, 0, 0)

    def translate(self, dx, dy):
        """Prepend a translation and return this matrix."""
        return self._prepend(self.fromTranslate(dx, dy))

    def scale(self, sx, sy):
        """Prepend a scaling and return this matrix."""
        return self._prepend(self.fromScale(sx, sy))

    def shear(self, sh, sv):
        """Prepend a shear and return this matrix."""
        return self._prepend(QTransform(1, sv, sh, 1, 0, 0))

    def rotate(self, degrees, axis=Qt.ZAxis):
        """Prepend a rotation about an axis and return this matrix."""
        return self.rotateRadians(math.radians(degrees), axis)

    def rotateRadians(self, radians, axis=Qt.ZAxis):
        """Prepend a rotation specified in radians."""
        c, s = math.cos(radians), math.sin(radians)
        c = 0. if abs(c) < 1e-15 else c
        s = 0. if abs(s) < 1e-15 else s
        if axis == Qt.ZAxis:
            rotation = QTransform(c, s, -s, c, 0, 0)
        elif axis == Qt.XAxis:
            rotation = QTransform(1, 0, 0, 0, c, -s / 1024, 0, 0, 1)
        elif axis == Qt.YAxis:
            rotation = QTransform(c, 0, -s / 1024, 0, 1, 0, 0, 0, 1)
        else:
            raise ValueError("invalid rotation axis")
        return self._prepend(rotation)

    def _xy(self, x, y):
        a, b, c, d, e, f, g, h, i = self._matrix
        w = c*x + f*y + i
        if not w:
            w = 1e-12
        return (a*x + d*y + g) / w, (b*x + e*y + h) / w

    def map(self, value, y=None):
        """Map coordinates, a geometry value, a polygon, or a path."""
        from .path import QPainterPath
        from .polygon import QPolygon, QPolygonF
        from .region import QRegion

        if y is not None:
            result = self._xy(value, y)
            return tuple(map(_round, result)) if isinstance(value, int) and isinstance(y, int) else result
        if isinstance(value, QPoint):
            return QPoint(*map(_round, self._xy(value.x(), value.y())))
        if isinstance(value, QPointF):
            return QPointF(*self._xy(value.x(), value.y()))
        if isinstance(value, (QLine, QLineF)):
            return type(value)(self.map(value.p1()), self.map(value.p2()))
        if isinstance(value, (QRect, QRectF)):
            return self.mapRect(value)
        if isinstance(value, (QPolygon, QPolygonF)):
            return type(value)(self.map(point) for point in value)
        if isinstance(value, QPainterPath):
            return value._transformed(self)
        if isinstance(value, QRegion):
            path = QPainterPath()
            path.addRegion(value)
            return QRegion._from_path(self.map(path)._path)
        raise TypeError(f"cannot map {type(value).__name__}")

    def _corners(self, rect):
        x, y, w, h = rect.getRect()
        return [self._xy(px, py) for px, py in ((x, y), (x+w, y), (x+w, y+h), (x, y+h))]

    def mapRect(self, rect):
        """Return the axis-aligned bounds of a mapped rectangle."""
        xs, ys = zip(*self._corners(rect))
        if isinstance(rect, QRect):
            return QRect(_round(min(xs)), _round(min(ys)),
                         _round(max(xs) - min(xs)), _round(max(ys) - min(ys)))
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def mapToPolygon(self, rect):
        """Return the four mapped corners as an integer polygon."""
        from .polygon import QPolygon

        return QPolygon(QPoint(_round(x), _round(y)) for x, y in self._corners(rect))

    def _skia(self):
        a, b, c, d, e, f, g, h, i = self._matrix
        return skia.Matrix.MakeAll(a, d, g, b, e, h, c, f, i)

    def m11(self):
        """Return matrix entry 1, 1."""
        return self._matrix[0]

    def m12(self):
        """Return matrix entry 1, 2."""
        return self._matrix[1]

    def m13(self):
        """Return matrix entry 1, 3."""
        return self._matrix[2]

    def m21(self):
        """Return matrix entry 2, 1."""
        return self._matrix[3]

    def m22(self):
        """Return matrix entry 2, 2."""
        return self._matrix[4]

    def m23(self):
        """Return matrix entry 2, 3."""
        return self._matrix[5]

    def m31(self):
        """Return matrix entry 3, 1."""
        return self._matrix[6]

    def m32(self):
        """Return matrix entry 3, 2."""
        return self._matrix[7]

    def m33(self):
        """Return matrix entry 3, 3."""
        return self._matrix[8]

    dx = m31
    dy = m32
