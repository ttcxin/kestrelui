"""Quaternions for rotating vectors and interpolating orientations."""

from math import acos, asin, atan2, cos, degrees, hypot, isclose, radians, sin, sqrt
from numbers import Real

from .matrices import QMatrix3x3
from .vectors import QVector3D, QVector4D


class QQuaternion:
    """A scalar and three imaginary components representing a rotation or value."""

    __slots__ = ("_scalar", "_vector")

    def __init__(self, scalar=1., *vector):
        if isinstance(scalar, QQuaternion):
            self._scalar, self._vector = scalar.scalar(), scalar.vector()
        elif isinstance(scalar, QVector4D):
            self._scalar, self._vector = scalar.w(), scalar.toVector3D()
        else:
            self._scalar, self._vector = float(scalar), QVector3D(*vector)

    def scalar(self):
        """Return the real component."""
        return self._scalar

    def setScalar(self, scalar):
        """Replace the real component."""
        self._scalar = float(scalar)

    def vector(self):
        """Return the imaginary components."""
        return QVector3D(self._vector)

    def setVector(self, *vector):
        """Replace the imaginary components."""
        self._vector = QVector3D(*vector)

    def x(self):
        """Return the x imaginary component."""
        return self._vector.x()

    def y(self):
        """Return the y imaginary component."""
        return self._vector.y()

    def z(self):
        """Return the z imaginary component."""
        return self._vector.z()

    def setX(self, value):
        """Set the x imaginary component."""
        self._vector.setX(value)

    def setY(self, value):
        """Set the y imaginary component."""
        self._vector.setY(value)

    def setZ(self, value):
        """Set the z imaginary component."""
        self._vector.setZ(value)

    def toVector4D(self):
        """Return the imaginary components followed by the real component."""
        return QVector4D(self._vector, self._scalar)

    def isNull(self):
        """Return whether all four components are zero."""
        return self._scalar == 0 and self._vector.isNull()

    def isIdentity(self):
        """Return whether the quaternion is the identity rotation."""
        return self._scalar == 1 and self._vector.isNull()

    def length(self):
        """Return the Euclidean norm of the four components."""
        return hypot(self._scalar, *self._vector._values)

    def lengthSquared(self):
        """Return the squared Euclidean norm."""
        return self.dotProduct(self, self)

    def normalized(self):
        """Return a unit quaternion with the same orientation."""
        norm = self.length()
        return self / norm if norm else QQuaternion(0.)

    def normalize(self):
        """Normalize in place."""
        normalized = self.normalized()
        self._scalar, self._vector = normalized._scalar, normalized._vector

    def conjugated(self):
        """Negate the imaginary components."""
        return QQuaternion(self._scalar, -self._vector)

    def inverted(self):
        """Return the multiplicative inverse, or zero for a null quaternion."""
        norm = self.lengthSquared()
        return self.conjugated() / norm if norm else QQuaternion(0.)

    @staticmethod
    def dotProduct(first, second):
        """Return the scalar product of two quaternions."""
        return first._scalar * second._scalar + QVector3D.dotProduct(first._vector, second._vector)

    def rotatedVector(self, vector):
        """Rotate a vector using this quaternion and its conjugate."""
        return (self * QQuaternion(0., vector) * self.conjugated()).vector()

    @staticmethod
    def fromAxisAndAngle(*args):
        """Construct a rotation about an axis, with the angle in degrees."""
        *axis, angle = args
        vector = QVector3D(*axis).normalized()
        if vector.isNull():
            return QQuaternion()
        half = radians(angle) / 2
        return QQuaternion(cos(half), vector * sin(half))

    def getAxisAndAngle(self):
        """Return a unit rotation axis and the angle in degrees."""
        vector = self._vector
        length = vector.length()
        if not length:
            return QVector3D(), 0.
        return vector / length, degrees(2 * atan2(length, self._scalar))

    @staticmethod
    def fromEulerAngles(*args):
        """Construct a rotation applying roll about z, pitch about x, then yaw about y."""
        pitch, yaw, roll = QVector3D(*args)._values
        x = QQuaternion.fromAxisAndAngle(1, 0, 0, pitch)
        y = QQuaternion.fromAxisAndAngle(0, 1, 0, yaw)
        z = QQuaternion.fromAxisAndAngle(0, 0, 1, roll)
        return y * x * z

    def toEulerAngles(self):
        """Return pitch, yaw and roll in degrees."""
        matrix = self.toRotationMatrix()
        pitch = asin(max(-1., min(1., -matrix[1, 2])))
        if abs(cos(pitch)) < 1e-7:
            yaw, roll = atan2(-matrix[2, 0], matrix[0, 0]), 0.
        else:
            yaw = atan2(matrix[0, 2], matrix[2, 2])
            roll = atan2(matrix[1, 0], matrix[1, 1])
        return QVector3D(degrees(pitch), degrees(yaw), degrees(roll))

    def toRotationMatrix(self):
        """Return the orthogonal three-by-three rotation matrix."""
        normalized = self.normalized()
        w = normalized._scalar
        x, y, z = normalized._vector._values
        return QMatrix3x3((1 - 2 * (y*y + z*z), 2 * (x*y - w*z), 2 * (x*z + w*y),
                           2 * (x*y + w*z), 1 - 2 * (x*x + z*z), 2 * (y*z - w*x),
                           2 * (x*z - w*y), 2 * (y*z + w*x), 1 - 2 * (x*x + y*y)))

    @staticmethod
    def fromRotationMatrix(matrix):
        """Construct a rotation from a three-by-three orthogonal matrix."""
        trace = sum(matrix[i, i] for i in range(3))
        if trace > 0:
            scale = 2 * sqrt(trace + 1)
            return QQuaternion(scale / 4, (matrix[2, 1] - matrix[1, 2]) / scale,
                               (matrix[0, 2] - matrix[2, 0]) / scale,
                               (matrix[1, 0] - matrix[0, 1]) / scale)
        i = max(range(3), key=lambda axis: matrix[axis, axis])
        j, k = (i + 1) % 3, (i + 2) % 3
        scale = 2 * sqrt(max(0., 1 + matrix[i, i] - matrix[j, j] - matrix[k, k]))
        if not scale:
            return QQuaternion()
        vector = QVector3D()
        vector[i] = scale / 4
        vector[j] = (matrix[j, i] + matrix[i, j]) / scale
        vector[k] = (matrix[k, i] + matrix[i, k]) / scale
        return QQuaternion((matrix[k, j] - matrix[j, k]) / scale, vector)

    @staticmethod
    def fromAxes(xAxis, yAxis, zAxis):
        """Construct the rotation whose matrix columns are the supplied axes."""
        return QQuaternion.fromRotationMatrix(QMatrix3x3(tuple(zip(
            xAxis._values, yAxis._values, zAxis._values))))

    def getAxes(self):
        """Return the three rotated coordinate axes."""
        matrix = self.toRotationMatrix()
        return tuple(QVector3D(*matrix._values[:, index]) for index in range(3))

    @staticmethod
    def fromDirection(direction, up):
        """Align positive z with direction and positive y as closely as possible with up."""
        forward = direction.normalized()
        if forward.isNull():
            return QQuaternion()
        right = QVector3D.crossProduct(up, forward).normalized()
        if right.isNull():
            return QQuaternion.rotationTo(QVector3D(0, 0, 1), forward)
        return QQuaternion.fromAxes(right, QVector3D.crossProduct(forward, right), forward)

    @staticmethod
    def rotationTo(first, second):
        """Return the shortest rotation from the first direction to the second."""
        first, second = first.normalized(), second.normalized()
        if first.isNull() or second.isNull():
            return QQuaternion()
        dot = QVector3D.dotProduct(first, second)
        axis = QVector3D.crossProduct(first, second)
        if dot < 0 and axis.length() < 1e-12:
            basis = QVector3D()
            basis[min(range(3), key=lambda index: abs(first[index]))] = 1.
            return QQuaternion(0., QVector3D.normal(first, basis))
        return QQuaternion(1 + dot, axis).normalized()

    @staticmethod
    def slerp(first, second, t):
        """Interpolate rotations along the shortest spherical arc."""
        if t <= 0:
            return QQuaternion(first)
        if t >= 1:
            return QQuaternion(second)
        dot = QQuaternion.dotProduct(first, second)
        if dot < 0:
            second, dot = -second, -dot
        if dot > .9995:
            return QQuaternion.nlerp(first, second, t)
        angle = acos(dot)
        return (first * sin((1 - t) * angle) + second * sin(t * angle)) / sin(angle)

    @staticmethod
    def nlerp(first, second, t):
        """Linearly blend components on the shorter arc and normalize the result."""
        if t <= 0:
            return QQuaternion(first)
        if t >= 1:
            return QQuaternion(second)
        if QQuaternion.dotProduct(first, second) < 0:
            second = -second
        return (first * (1 - t) + second * t).normalized()

    def __mul__(self, other):
        if isinstance(other, QQuaternion):
            left, right = self._vector, other._vector
            return QQuaternion(self._scalar * other._scalar - QVector3D.dotProduct(left, right),
                               self._scalar * right + other._scalar * left + QVector3D.crossProduct(left, right))
        if isinstance(other, QVector3D):
            return self.rotatedVector(other)
        if isinstance(other, Real):
            return QQuaternion(self._scalar * other, self._vector * other)
        return NotImplemented

    def __rmul__(self, other):
        return self * other if isinstance(other, Real) else NotImplemented

    def __truediv__(self, factor):
        return self * (1. / factor)

    def __neg__(self):
        return QQuaternion(-self._scalar, -self._vector)

    def __add__(self, other):
        if isinstance(other, QQuaternion):
            return QQuaternion(self._scalar + other._scalar, self._vector + other._vector)
        return NotImplemented

    def __sub__(self, other):
        if isinstance(other, QQuaternion):
            return self + -other
        return NotImplemented

    def __eq__(self, other):
        return (isinstance(other, QQuaternion) and self._vector == other._vector
                and isclose(self._scalar, other._scalar, rel_tol=1e-6, abs_tol=1e-7))

    def __repr__(self):
        return f"QQuaternion({self._scalar}, {self.x()}, {self.y()}, {self.z()})"
