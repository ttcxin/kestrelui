"""Composable matrix transformations for graphics items."""

from math import isfinite
from weakref import WeakSet

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, Qt, Signal
from kestrelui.gui import QMatrix4x4, QVector3D


class QGraphicsTransform(QObject):
    """Apply an operation to a graphics item's 3D transformation stack."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items = WeakSet()

    def applyTo(self, matrix):
        """Modify the supplied QMatrix4x4 in place."""
        raise NotImplementedError

    def update(self):
        """Invalidate the transform and redraw each affected item."""
        for item in tuple(self._items):
            item._invalidate_transform()
            item.update()

    def _destroy(self):
        if not self._deleted and not self._destroying:
            for item in tuple(self._items):
                item.setTransformations(t for t in item.transformations() if t is not self)
            super()._destroy()


class QGraphicsRotation(QGraphicsTransform):
    """Rotate about a 3D axis through the given origin."""

    originChanged = Signal()
    axisChanged = Signal()
    angleChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._origin = QVector3D()
        self._axis = QVector3D(0, 0, 1)
        self._angle = 0.

    def origin(self):
        """Return the center of rotation in item coordinates."""
        return QVector3D(self._origin)

    def setOrigin(self, point):
        """Set the center of rotation in item coordinates."""
        point = QVector3D(point)
        if point != self._origin:
            self._origin = point
            type(self).update(self)
            _signal(self, "originChanged").emit()

    def axis(self):
        """Return the rotation axis."""
        return QVector3D(self._axis)

    def setAxis(self, axis):
        """Choose a Cartesian axis or an arbitrary 3D vector."""
        if isinstance(axis, int):
            axis = {Qt.XAxis: QVector3D(1, 0, 0), Qt.YAxis: QVector3D(0, 1, 0),
                    Qt.ZAxis: QVector3D(0, 0, 1)}[Qt.Axis(axis)]
        else:
            axis = QVector3D(axis)
        if axis != self._axis:
            self._axis = axis
            type(self).update(self)
            _signal(self, "axisChanged").emit()

    def angle(self):
        """Return the angle in degrees."""
        return self._angle

    def setAngle(self, degrees):
        """Set the angle in degrees."""
        degrees = float(degrees)
        if degrees != self._angle:
            self._angle = degrees
            type(self).update(self)
            _signal(self, "angleChanged").emit()

    def applyTo(self, matrix):
        """Append the origin-relative rotation to a matrix."""
        if not self._angle or not isfinite(self._angle) or self._axis.isNull():
            return
        rotation = QMatrix4x4()
        rotation.rotate(self._angle, self._axis)
        matrix.translate(self._origin)
        matrix *= QMatrix4x4(rotation.toTransform(1024.))
        matrix.translate(-self._origin)


class QGraphicsScale(QGraphicsTransform):
    """Scale each of the three dimensions about an origin."""

    originChanged = Signal()
    xScaleChanged = Signal()
    yScaleChanged = Signal()
    zScaleChanged = Signal()
    scaleChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._origin = QVector3D()
        self._scale = [1., 1., 1.]

    def origin(self):
        """Return the fixed point of the scale."""
        return QVector3D(self._origin)

    def setOrigin(self, point):
        """Set the fixed point of the scale."""
        point = QVector3D(point)
        if point != self._origin:
            self._origin = point
            type(self).update(self)
            _signal(self, "originChanged").emit()

    def xScale(self):
        """Return the horizontal scale factor."""
        return self._scale[0]

    def yScale(self):
        """Return the vertical scale factor."""
        return self._scale[1]

    def zScale(self):
        """Return the depth scale factor."""
        return self._scale[2]

    def setXScale(self, value):
        """Set the horizontal scale factor."""
        self._set_factor(0, value, _signal(self, "xScaleChanged"))

    def setYScale(self, value):
        """Set the vertical scale factor."""
        self._set_factor(1, value, _signal(self, "yScaleChanged"))

    def setZScale(self, value):
        """Set the depth scale factor."""
        self._set_factor(2, value, _signal(self, "zScaleChanged"))

    def _set_factor(self, index, value, signal):
        value = float(value)
        if self._scale[index] != value:
            self._scale[index] = value
            type(self).update(self)
            signal.emit()
            _signal(self, "scaleChanged").emit()

    def applyTo(self, matrix):
        """Append the origin-relative scaling to a matrix."""
        matrix.translate(self._origin)
        matrix.scale(*self._scale)
        matrix.translate(-self._origin)
