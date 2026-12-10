"""Square and rectangular matrices for coordinate transforms."""

from math import radians, tan
from numbers import Real

import numpy as np

from kestrelui.core import QPoint, QPointF, QRect, QRectF
from kestrelui.core.geometry import _round

from .transform import QTransform
from .vectors import QVector3D, QVector4D


class _Matrix:
    __slots__ = ("_values",)
    _columns = _rows = 0

    def __init__(self, *args):
        if not args:
            self.setToIdentity()
        elif len(args) == 1 and isinstance(args[0], _Matrix):
            self._values = args[0]._values.copy().reshape(self._rows, self._columns)
        else:
            values = args[0] if len(args) == 1 else args
            self._values = np.array(values, dtype=float).reshape(self._rows, self._columns)

    def setToIdentity(self):
        """Set the diagonal to one and other entries to zero."""
        self._values = np.eye(self._rows, self._columns)

    def isIdentity(self):
        """Return whether the entries form an identity matrix."""
        return np.array_equal(self._values, np.eye(self._rows, self._columns))

    def fill(self, value):
        """Set every entry to the supplied value."""
        self._values.fill(value)

    def data(self):
        """Return the entries in column-major order."""
        return self._values.ravel(order="F").tolist()

    def constData(self):
        """Return a snapshot of the column-major entries."""
        return self.data()

    def copyDataTo(self):
        """Return the entries in row-major order."""
        return self._values.ravel().tolist()

    def transposed(self):
        """Return a new matrix with rows and columns exchanged."""
        return _TYPES[self._rows, self._columns](self._values.T)

    def __getitem__(self, index):
        row, column = index
        return float(self._values[row, column])

    def __setitem__(self, index, value):
        row, column = index
        self._values[row, column] = value

    def __add__(self, other):
        if type(self) is type(other):
            return type(self)(self._values + other._values)
        return NotImplemented

    def __sub__(self, other):
        if type(self) is type(other):
            return type(self)(self._values - other._values)
        return NotImplemented

    def __mul__(self, other):
        if isinstance(other, Real):
            return type(self)(self._values * other)
        if isinstance(other, _Matrix) and self._columns == other._rows:
            return _TYPES[other._columns, self._rows](self._values @ other._values)
        return NotImplemented

    def __rmul__(self, other):
        return self * other if isinstance(other, Real) else NotImplemented

    def __truediv__(self, other):
        if isinstance(other, Real):
            return self * (1. / other)
        return NotImplemented

    def __neg__(self):
        return type(self)(-self._values)

    def _assign(self, result):
        if type(result) is type(self):
            self._values = result._values
            return self
        return result

    def __iadd__(self, other):
        return self._assign(self.__add__(other))

    def __isub__(self, other):
        return self._assign(self.__sub__(other))

    def __imul__(self, other):
        return self._assign(self.__mul__(other))

    def __itruediv__(self, other):
        return self._assign(self.__truediv__(other))

    def __eq__(self, other):
        return type(self) is type(other) and np.array_equal(self._values, other._values)

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(map(str, self.copyDataTo()))})"


class QMatrix2x2(_Matrix):
    """Floating-point matrix with two columns and two rows."""

    _columns, _rows = 2, 2


class QMatrix2x3(_Matrix):
    """Floating-point matrix with two columns and three rows."""

    _columns, _rows = 2, 3


class QMatrix2x4(_Matrix):
    """Floating-point matrix with two columns and four rows."""

    _columns, _rows = 2, 4


class QMatrix3x2(_Matrix):
    """Floating-point matrix with three columns and two rows."""

    _columns, _rows = 3, 2


class QMatrix3x3(_Matrix):
    """Floating-point matrix with three columns and three rows."""

    _columns, _rows = 3, 3


class QMatrix3x4(_Matrix):
    """Floating-point matrix with three columns and four rows."""

    _columns, _rows = 3, 4


class QMatrix4x2(_Matrix):
    """Floating-point matrix with four columns and two rows."""

    _columns, _rows = 4, 2


class QMatrix4x3(_Matrix):
    """Floating-point matrix with four columns and three rows."""

    _columns, _rows = 4, 3


class QMatrix4x4(_Matrix):
    """A four-by-four matrix for affine and perspective transformations."""

    _columns = _rows = 4

    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], QTransform):
            t = args[0]
            args = ((t.m11(), t.m21(), 0, t.m31(), t.m12(), t.m22(), 0, t.m32(),
                     0, 0, 1, 0, t.m13(), t.m23(), 0, t.m33()),)
        super().__init__(*args)

    def _apply(self, matrix):
        self._values = self._values @ matrix

    def translate(self, *args):
        """Append a translation specified by a 3D vector or coordinate values."""
        values = args[0]._values if len(args) == 1 and isinstance(args[0], QVector3D) else args
        x, y, z = (*values, 0) if len(values) == 2 else values
        matrix = np.eye(4)
        matrix[:3, 3] = x, y, z
        self._apply(matrix)

    def scale(self, *args):
        """Append uniform or per-axis scaling."""
        if len(args) == 1:
            values = args[0]._values if isinstance(args[0], QVector3D) else args * 3
        else:
            values = (*args, 1) if len(args) == 2 else args
        x, y, z = values
        self._apply(np.diag((x, y, z, 1)))

    def rotate(self, rotation, *axis):
        """Append rotation by a quaternion or by degrees about an axis."""
        from .quaternion import QQuaternion

        if not isinstance(rotation, QQuaternion):
            if len(axis) in (2, 3):
                axis = (QVector3D(*axis),)
            rotation = QQuaternion.fromAxisAndAngle(axis[0], rotation)
        matrix = np.eye(4)
        matrix[:3, :3] = rotation.toRotationMatrix()._values
        self._apply(matrix)

    def ortho(self, *args):
        """Append an OpenGL-style orthographic projection."""
        if len(args) == 1:
            rect = args[0]
            left, right = rect.x(), rect.x() + rect.width()
            bottom, top = rect.y() + rect.height(), rect.y()
            near, far = -1, 1
        else:
            left, right, bottom, top, near, far = args
        w, h, d = right - left, top - bottom, far - near
        if w and h and d:
            self._apply(((2 / w, 0, 0, -(right + left) / w),
                         (0, 2 / h, 0, -(top + bottom) / h),
                         (0, 0, -2 / d, -(far + near) / d), (0, 0, 0, 1)))

    def frustum(self, left, right, bottom, top, near, far):
        """Append a perspective frustum using positive near and far distances."""
        w, h, d = right - left, top - bottom, far - near
        if w and h and d:
            self._apply(((2 * near / w, 0, (right + left) / w, 0),
                         (0, 2 * near / h, (top + bottom) / h, 0),
                         (0, 0, -(far + near) / d, -2 * far * near / d), (0, 0, -1, 0)))

    def perspective(self, verticalAngle, aspectRatio, nearPlane, farPlane):
        """Append a perspective projection with a vertical field of view in degrees."""
        if not aspectRatio or nearPlane == farPlane:
            return
        height = nearPlane * tan(radians(verticalAngle) / 2)
        width = height * aspectRatio
        self.frustum(-width, width, -height, height, nearPlane, farPlane)

    def lookAt(self, eye, center, up):
        """Append a view mapping eye to the origin and center down the negative z-axis."""
        forward = (center - eye).normalized()
        if forward.isNull():
            return
        side = QVector3D.crossProduct(forward, up).normalized()
        upward = QVector3D.crossProduct(side, forward)
        axes = side, upward, -forward
        rows = [(*axis._values, -axis.dotProduct(axis, eye)) for axis in axes]
        self._apply((*rows, (0, 0, 0, 1)))

    def viewport(self, *args):
        """Append a mapping from normalized device coordinates to a viewport and depth range."""
        if isinstance(args[0], (QRect, QRectF)):
            rect, *depth = args
            args = (*rect.getRect(), *depth)
        left, bottom, width, height, *depth = args
        near, far = (*depth, 1.) if len(depth) == 1 else depth or (0., 1.)
        self._apply(((width / 2, 0, 0, left + width / 2),
                     (0, height / 2, 0, bottom + height / 2),
                     (0, 0, (far - near) / 2, (far + near) / 2), (0, 0, 0, 1)))

    def inverted(self):
        """Return the inverse and success flag, or identity and False for a singular matrix."""
        try:
            return QMatrix4x4(np.linalg.inv(self._values)), True
        except np.linalg.LinAlgError:
            return QMatrix4x4(), False

    def normalMatrix(self):
        """Return the inverse transpose of the upper-left 3×3, or identity if singular."""
        try:
            return QMatrix3x3(np.linalg.inv(self._values[:3, :3]).T)
        except np.linalg.LinAlgError:
            return QMatrix3x3()

    def determinant(self):
        """Return the determinant."""
        return float(np.linalg.det(self._values))

    def isAffine(self):
        """Return whether the homogeneous last row is (0, 0, 0, 1)."""
        return np.array_equal(self._values[3], (0, 0, 0, 1))

    def map(self, value):
        """Map a point or vector through the matrix, dividing positions by w."""
        return self._map(value, self._values)

    @staticmethod
    def _map(value, matrix):
        if isinstance(value, QVector4D):
            return QVector4D(*(matrix @ value._values))
        if isinstance(value, QVector3D):
            x, y, z, w = matrix @ (*value._values, 1.)
            return QVector3D(x / (w or 1.), y / (w or 1.), z / (w or 1.))
        if isinstance(value, (QPoint, QPointF)):
            x, y, _, w = matrix @ (value.x(), value.y(), 0., 1.)
            x, y = x / (w or 1.), y / (w or 1.)
            return QPoint(_round(x), _round(y)) if isinstance(value, QPoint) else QPointF(x, y)
        return NotImplemented

    def __mul__(self, other):
        if isinstance(other, (QVector3D, QVector4D, QPoint, QPointF)):
            return self.map(other)
        return super().__mul__(other)

    def __rmul__(self, other):
        if isinstance(other, (QVector3D, QVector4D, QPoint, QPointF)):
            return self._map(other, self._values.T)
        return super().__rmul__(other)

    def mapVector(self, vector):
        """Map a direction using the upper-left linear transform alone."""
        return QVector3D(*(self._values[:3, :3] @ vector._values))

    def mapRect(self, rect):
        """Return the bounding rectangle of the transformed corners."""
        return self.toTransform().mapRect(rect)

    def toTransform(self, distanceToPlane=0.):
        """Project the matrix onto a QTransform with an optional perspective distance."""
        values = self._values.copy()
        if distanceToPlane:
            values[3] -= values[2] / distanceToPlane
        return QTransform(*values[np.ix_((0, 1, 3), (0, 1, 3))].T.ravel())

    def row(self, index):
        """Return a copy of a matrix row."""
        return QVector4D(*self._values[index])

    def column(self, index):
        """Return a copy of a matrix column."""
        return QVector4D(*self._values[:, index])

    def setRow(self, index, value):
        """Replace a matrix row with a four-component vector."""
        self._values[index] = value._values

    def setColumn(self, index, value):
        """Replace a matrix column with a four-component vector."""
        self._values[:, index] = value._values

    def optimize(self):
        """Keep the matrix ready for transformation without changing its entries."""


_TYPES = {(cls._columns, cls._rows): cls for cls in (
    QMatrix2x2, QMatrix2x3, QMatrix2x4, QMatrix3x2, QMatrix3x3, QMatrix3x4,
    QMatrix4x2, QMatrix4x3, QMatrix4x4,
)}
