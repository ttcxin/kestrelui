"""Vector and transform properties, shared style hints, and cache behavior."""

from itertools import product
from math import cos, radians, sin

import numpy as np
import pytest

from kestrelui import QtGui
from kestrelui.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from kestrelui.QtGui import (
    QColor, QColorConstants, QGuiApplication, QMatrix4x4, QPixmap, QPixmapCache,
    QQuaternion, QRgba64, QStyleHints, QTransform, QVector2D, QVector3D, QVector4D,
)
from kestrelui.QtWidgets import QApplication
from kestrelui.test import QSignalSpy, offscreen


@pytest.mark.parametrize("seed", range(40))
def test_matrix_inverse_composes_in_both_orders(seed):
    rng = np.random.default_rng(seed)
    scale = rng.uniform(.2, 8., 3) * rng.choice((-1, 1), 3)
    plane = rng.uniform(.3, 3.)
    matrix = QMatrix4x4()
    matrix.perspective(rng.uniform(30, 120), 1.5, plane, 75)
    matrix.translate(QVector3D(*rng.normal(size=3)))
    matrix.rotate(rng.uniform(-360, 360), QVector3D(*rng.normal(size=3)))
    matrix.scale(*scale)
    inverse, valid = matrix.inverted()
    assert valid
    assert (matrix * inverse).copyDataTo() == pytest.approx(QMatrix4x4().copyDataTo(), abs=1e-11)
    assert (inverse * matrix).copyDataTo() == pytest.approx(QMatrix4x4().copyDataTo(), abs=1e-11)
    assert inverse.determinant() * matrix.determinant() == pytest.approx(1.)


@pytest.mark.parametrize("seed", range(32))
def test_quaternion_rotation_and_euler_roundtrip(seed):
    rng = np.random.default_rng(1000 + seed)
    angles = QVector3D(rng.uniform(-89, 89), *rng.uniform(-175, 175, 2))
    vector = QVector3D(*rng.normal(size=3))
    rotation = QQuaternion.fromEulerAngles(angles)
    matrix = QMatrix4x4()
    matrix.rotate(rotation)
    assert rotation.toEulerAngles() == angles
    assert matrix.mapVector(vector) == rotation.rotatedVector(vector)
    assert QQuaternion.fromRotationMatrix(rotation.toRotationMatrix()).rotatedVector(vector) == matrix * vector
    assert rotation.inverted().rotatedVector(rotation.rotatedVector(vector)) == vector
    axes = rotation.getAxes()
    assert QQuaternion.fromAxes(*axes).rotatedVector(vector) == matrix * vector
    assert rotation.rotatedVector(vector).length() == pytest.approx(vector.length())


@pytest.mark.parametrize("seed", range(24))
def test_look_at_project_unproject(seed):
    rng = np.random.default_rng(3000 + seed)
    eye = QVector3D(*rng.uniform(3., 9., 3))
    model = QMatrix4x4()
    model.lookAt(eye, QVector3D(), QVector3D(0, 1, 0))
    assert model * eye == QVector3D()
    assert model * QVector3D() == QVector3D(0, 0, -eye.length())
    projection = QMatrix4x4()
    near, far = rng.uniform(.2, 2), rng.uniform(20, 100)
    projection.perspective(60, 4/3, near, far)
    assert projection.map(QVector3D(0, 0, -near)) == QVector3D(0, 0, -1)
    assert projection.map(QVector3D(0, 0, -far)) == QVector3D(0, 0, 1)
    point = QVector3D(*rng.uniform(-1, 1, 3))
    viewport = QRect(-10, 15, 640, 480)
    window = point.project(model, projection, viewport)
    assert 0 <= window.z() <= 1
    assert window.unproject(model, projection, viewport) == point


@pytest.mark.parametrize("first,second", tuple(product((-165, -45, 0, 35, 130), (-135, 0, 40, 175))))
def test_interpolating_quaternions(first, second):
    start = QQuaternion.fromAxisAndAngle(0, 0, 1, first)
    end = QQuaternion.fromAxisAndAngle(QVector3D(0, 0, 1), second)
    change = (second - first + 180) % 360 - 180
    vector = QVector3D(1, 0, 0)
    for interpolate in (QQuaternion.slerp, QQuaternion.nlerp):
        assert interpolate(start, end, 0) == start
        assert interpolate(start, end, 1) == end
        middle = interpolate(start, end, .5)
        angle = radians(first + change / 2)
        assert middle.rotatedVector(vector) == QVector3D(cos(angle), sin(angle), 0)
        assert middle.length() == pytest.approx(1.)


@pytest.mark.parametrize("seed", range(24))
def test_vector_geometry(seed):
    rng = np.random.default_rng(4000 + seed)
    u, v, point = [QVector3D(*coords) for coords in rng.normal(size=(3, 3))]
    cross = QVector3D.crossProduct(u, v)
    assert QVector3D.dotProduct(cross, u) == pytest.approx(0.)
    assert QVector3D.dotProduct(cross, v) == pytest.approx(0.)
    assert QVector3D.normal(u, v) == cross.normalized()
    assert QVector3D.normal(point, point + u, point + v) == cross.normalized()
    assert cross.lengthSquared() == pytest.approx(cross.length() ** 2)
    assert (u + v - v) == u
    assert u.distanceToPoint(v) == pytest.approx((u - v).length())
    assert (point + u * 2).distanceToLine(point, u) == pytest.approx(0.)
    assert (point + cross).distanceToPlane(point, point + u, point + v) == pytest.approx(cross.length())
    assert QVector3D(u.toVector2D(), u.z()) == u
    assert QVector4D(u * 4, 4).toVector3DAffine() == u
    assert QVector2D(u.toPointF()).toVector4D() == QVector4D(u.x(), u.y(), 0, 0)


@pytest.mark.parametrize("columns,rows", tuple(product((2, 3, 4), (2, 3, 4))))
def test_generic_matrix_storage_and_arithmetic(columns, rows):
    cls = getattr(QtGui, f"QMatrix{columns}x{rows}")
    value = cls()
    assert value.isIdentity()
    value.fill(4)
    assert not value.isIdentity()
    assert value.copyDataTo() == [4.] * (columns * rows)
    options = np.arange(columns * rows, dtype=float).reshape(rows, columns)
    value = cls(options.ravel())
    flipped = value.transposed()
    assert value.data() == options.ravel(order="F").tolist()
    assert flipped.data() == options.ravel().tolist()
    assert value * flipped == getattr(QtGui, f"QMatrix{rows}x{rows}")(options @ options.T)
    assert value + value == 2 * value
    assert value - value == 0 * value
    assert value / 2 == .5 * value
    assert value[0, 1] == 1
    value[0, 1] = 3
    assert value[0, 1] == 3
    if isinstance(value, QMatrix4x4):
        value.setRow(0, QVector4D(1, 2, 3, 4))
        value.setColumn(2, QVector4D(5, 6, 7, 8))
        assert value.column(2) == QVector4D(5, 6, 7, 8)
        assert value.row(0) == QVector4D(1, 2, 5, 4)


@pytest.mark.parametrize("spec", ["ortho", "frustum", "viewport", "rect"])
def test_projection_and_rect_overloads(spec):
    matrix = QMatrix4x4()
    if spec == "ortho":
        matrix.ortho(-2, 4, -3, 5, 1, 9)
        assert matrix.map(QVector3D(-2, -3, -1)) == QVector3D(-1, -1, -1)
        assert matrix.map(QVector3D(4, 5, -9)) == QVector3D(1, 1, 1)
        matrix.setToIdentity()
        matrix.ortho(QRect(1, 2, 3, 4))
        point = matrix.map(QPointF(4, 6))
        assert (point.x(), point.y()) == pytest.approx((1, -1))
    elif spec == "frustum":
        matrix.frustum(-2, 4, -3, 5, 1, 9)
        assert matrix.map(QVector3D(-2, -3, -1)) == QVector3D(-1, -1, -1)
        assert matrix.map(QVector3D(36, 45, -9)) == QVector3D(1, 1, 1)
    elif spec == "viewport":
        matrix.viewport(QRect(20, 10, 320, 200), .2, .8)
        assert matrix.map(QVector3D()) == QVector3D(180, 110, .5)
        assert matrix.map(QVector3D(-1, -1, -1)) == QVector3D(20, 10, .2)
    else:
        transform = QTransform().translate(5, 6).scale(2, 3)
        matrix = QMatrix4x4(transform)
        assert matrix.toTransform() == transform
        assert matrix.map(QPoint(1, 2)) == QPoint(7, 12)
        assert matrix.mapRect(QRectF(0, 0, 4, 5)) == QRectF(5, 6, 8, 15)
        assert matrix.mapVector(QVector3D(1, 2, 3)) == QVector3D(2, 6, 3)
        matrix.scale(1, 0, 1)
        assert matrix.inverted() == (QMatrix4x4(), False)


@pytest.mark.parametrize("direction", [(1, 0, 0), (0, 0, -1), (0, 1, 0), (-1, 2, 4), (0, 0, 1)])
def test_rotation_from_direction_and_opposite_vectors(direction):
    positive_z = QVector3D(0, 0, 1)
    unit = QVector3D(*direction).normalized()
    first = QQuaternion.rotationTo(positive_z, unit)
    second = QQuaternion.fromDirection(unit, QVector3D(0, 1, 0))
    assert first.rotatedVector(positive_z) == unit
    assert second.rotatedVector(positive_z) == unit


@pytest.mark.parametrize("alpha", (0, 1, 33, 127, 128, 220, 254, 255))
@pytest.mark.parametrize("channels", ((0, 0, 0), (10, 50, 209), (255, 255, 255), (255, 0, 20)))
def test_rgba64_channels(channels, alpha):
    color = QRgba64.fromRgba(*channels, alpha)
    assert (color.red(), color.green(), color.blue(), color.alpha()) == tuple(
        c * 257 for c in (*channels, alpha))
    assert color.isOpaque() == (alpha == 255)
    assert color.isTransparent() == (alpha == 0)
    assert QRgba64.fromArgb32(color.toArgb32()) == color
    premultiplied = color.premultiplied()
    assert premultiplied.alpha() == color.alpha()
    expected = [round(c * 257 * alpha / 255) for c in channels]
    assert (premultiplied.red(), premultiplied.green(), premultiplied.blue()) == tuple(expected)
    restored = premultiplied.unpremultiplied()
    if alpha:
        assert restored.toArgb32() == color.toArgb32()
    else:
        assert restored == premultiplied


@pytest.mark.parametrize("name,hex_color", [
    ("aliceblue", "#f0f8ff"), ("antiquewhite", "#faebd7"), ("cyan", "#00ffff"),
    ("black", "#000000"), ("green", "#008000"), ("seagreen", "#2e8b57"),
])
def test_color_constants_are_independent_values(name, hex_color):
    constant = getattr(QColorConstants.Svg, name)
    assert constant == QColor(hex_color)
    constant.setAlpha(0)
    assert getattr(QColorConstants.Svg, name) == QColor(hex_color)
    assert QColorConstants.green == QColor(Qt.green)


@pytest.fixture
def pixmap_cache():
    before = QPixmapCache.cacheLimit()
    QPixmapCache.clear()
    QPixmapCache.setCacheLimit(8)
    yield QPixmapCache
    QPixmapCache.clear()
    QPixmapCache.setCacheLimit(before)


@pytest.mark.parametrize("generated", (False, True))
@pytest.mark.parametrize("recent", (0, 1, 2))
def test_cache_access_refreshes_lru(pixmap_cache, generated, recent):
    cache = pixmap_cache
    cache.setCacheLimit(3)
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.red)
    keys = []
    for number in range(3):
        if generated:
            key = cache.insert(pixmap)
            assert key.isValid()
        else:
            key = str(number)
            assert cache.insert(key, pixmap)
        keys.append(key)
    assert cache.find(keys[recent]).toImage().pixelColor(0, 0) == QColor(Qt.red)
    assert cache.insert("new", pixmap)
    evicted = 1 if recent == 0 else 0
    assert cache.find(keys[evicted]) is None
    assert cache.find(keys[recent]) is not None
    if generated:
        assert not keys[evicted].isValid()
    cache.remove(keys[recent])
    assert cache.find(keys[recent]) is None


def test_pixmap_cache_copies_replaces_and_trims(pixmap_cache):
    cache = pixmap_cache
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.blue)
    key = cache.insert(pixmap)
    copy = cache.Key(key)
    assert copy == key and hash(copy) == hash(key)
    pixmap.fill(Qt.red)
    assert cache.find(copy).toImage().pixelColor(0, 0) == QColor(Qt.blue)
    assert cache.replace(copy, pixmap)
    output = QPixmap()
    assert cache.find(key, output)
    assert output.toImage().pixelColor(0, 0) == QColor(Qt.red)
    cache.setCacheLimit(0)
    assert not cache.find(key, output)
    assert not cache.insert(pixmap).isValid()
    assert not cache.replace(key, pixmap)


@pytest.mark.parametrize("getter,hint,setter", (
    ("doubleClickInterval", "mouseDoubleClickInterval", "setDoubleClickInterval"),
    ("startDragDistance", "startDragDistance", "setStartDragDistance"),
    ("startDragTime", "startDragTime", "setStartDragTime"),
    ("cursorFlashTime", "cursorFlashTime", "setCursorFlashTime"),
    ("wheelScrollLines", "wheelScrollLines", "setWheelScrollLines"),
    ("keyboardInputInterval", "keyboardInputInterval", "setKeyboardInputInterval"),
))
def test_style_hints_follow_application_settings(getter, hint, setter):
    with offscreen() as app:
        hints = app.styleHints()
        assert isinstance(hints, QStyleHints)
        assert QGuiApplication.styleHints() is QApplication.styleHints() is hints
        get_app, set_app = getattr(app, getter), getattr(app, setter)
        get_hint = getattr(hints, hint)
        set_hint = getattr(hints, "set" + hint[0].upper() + hint[1:])
        changes = QSignalSpy(getattr(hints, hint + "Changed"))
        original = get_app()
        try:
            assert get_hint() == original
            set_app(original + 10)
            assert get_app() == get_hint() == original + 10
            set_hint(original + 10)
            assert len(changes) == 1
            set_hint(original + 20)
            assert get_app() == get_hint() == original + 20
            assert list(changes) == [[original + 10], [original + 20]]
        finally:
            set_app(original)


def test_style_hints_static_platform_defaults():
    with offscreen() as app:
        hints = app.styleHints()
        assert hints.passwordMaskCharacter() == "\u2022"
        assert hints.passwordMaskDelay() >= 0 and hints.fontSmoothingGamma() > 0
        assert not hints.showIsFullScreen()
        assert hints.tabFocusBehavior() == Qt.TabFocusBehavior.TabFocusAllControls
        assert not hints.singleClickActivation()
        assert not hints.useRtlExtensions()
        assert not hints.setFocusOnTouchRelease()
