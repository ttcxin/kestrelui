"""Check projective transforms, polygon values, path contours and regions."""

import math
import operator

import pytest

from kestrelui.core import QLine, QLineF, QPoint, QPointF, QRect, QRectF, Qt
from kestrelui.gui import QPainterPath, QPainterPathStroker, QPen, QPolygon, QPolygonF, QRegion, QTransform


@pytest.mark.parametrize("transform,kind,det", [
    (QTransform(), QTransform.TxNone, 1),
    (QTransform.fromTranslate(12, 13), QTransform.TxTranslate, 1),
    (QTransform.fromScale(2, 3), QTransform.TxScale, 6),
    (QTransform().rotate(90), QTransform.TxRotate, 1),
    (QTransform().shear(.2, .25), QTransform.TxShear, .95),
    (QTransform(1, 0, .001, 0, 1, .002, 10, 4, 1), QTransform.TxProject, .982),
])
def test_transform_classification_and_inverse(transform, kind, det):
    assert transform.type() == kind
    assert transform.isAffine() == (kind != QTransform.TxProject)
    assert transform.isIdentity() == (kind == QTransform.TxNone)
    assert transform.determinant() == pytest.approx(det)
    inverse, ok = transform.inverted()
    assert ok
    result = inverse.map(transform.map(QPointF(3, 5)))
    assert (result.x(), result.y()) == pytest.approx((3, 5))


def test_transform_order_and_mapped_types():
    rotation = QTransform().rotate(90)
    translation = QTransform().translate(10, 0)
    transform = QTransform(translation).rotate(90)
    assert transform == rotation * translation
    assert transform.map(QPointF(1, 0)) == QPointF(10, 1)
    assert transform.map(QPoint(1, 0)) == QPoint(10, 1)
    assert transform.map(1., 0.) == (10., 1.)
    assert transform.map(QLine(0, 0, 1, 2)) == QLine(10, 0, 8, 1)
    assert transform.map(QLineF(0, 0, 1.5, 2.5)) == QLineF(10, 0, 7.5, 1.5)
    assert transform.mapRect(QRect(0, 0, 2, 3)) == QRect(7, 0, 3, 2)
    assert transform.mapRect(QRectF(0, 0, 2.5, 3.5)) == QRectF(6.5, 0, 3.5, 2.5)
    polygon = QPolygon([QPoint(0, 0), QPoint(2, 1)])
    assert transform.map(polygon) == QPolygon([QPoint(10, 0), QPoint(9, 2)])
    assert QTransform.fromScale(1, 0).inverted() == (QTransform(), False)


@pytest.mark.parametrize("axis", [Qt.XAxis, Qt.YAxis, Qt.ZAxis])
def test_axis_rotation(axis):
    transform = QTransform().rotate(30, axis)
    assert transform == QTransform().rotateRadians(math.radians(30), axis)
    assert transform.map(QPointF()) == QPointF()
    assert transform.isAffine() == (axis == Qt.ZAxis)


@pytest.mark.parametrize("polygon_type,point_type,rect_type,width", [
    (QPolygon, QPoint, QRect, 6), (QPolygonF, QPointF, QRectF, 5),
])
def test_polygon_bounds_edits_and_containment(polygon_type, point_type, rect_type, width):
    a = polygon_type([point_type(1, 2), point_type(6, 2), point_type(6, 7), point_type(1, 7)])
    assert a.boundingRect() == rect_type(1, 2, width, width)
    assert a.containsPoint(point_type(3, 3), Qt.OddEvenFill)
    assert not a.containsPoint(point_type(0, 0), Qt.WindingFill)
    assert not a.isClosed()
    a.append(a[0])
    assert a.isClosed()
    moved = a.translated(2, 3)
    assert moved[0] == point_type(3, 5)
    moved.setPoint(0, 4, 5)
    assert a[0] == point_type(1, 2)
    assert not moved.isClosed()


def _path(*rects):
    path = QPainterPath()
    for rect in rects:
        path.addRect(QRectF(*rect))
    return path


@pytest.mark.parametrize("operation,contains", [
    ("united", (True, True, True)), ("intersected", (False, True, False)),
    ("subtracted", (True, False, False)),
])
def test_path_boolean_operations(operation, contains):
    a, b = _path((0, 0, 6, 4)), _path((4, 0, 6, 4))
    combined = getattr(a, operation)(b)
    assert a.intersects(b)
    assert tuple(combined.contains(QPointF(x, 2)) for x in (2, 5, 8)) == contains
    assert a.contains(QRectF(1, 1, 2, 2))
    assert not a.contains(QRectF(3, 1, 5, 2))
    assert a.contains(b) is False


@pytest.mark.parametrize("rule,inside", [(Qt.OddEvenFill, False), (Qt.WindingFill, True)])
def test_path_fill_rules_and_polygons(rule, inside):
    path = _path((0, 0, 10, 10), (2, 2, 5, 5), (20, 20, 4, 4))
    path.setFillRule(rule)
    assert path.fillRule() == rule
    assert path.contains(QPointF(4, 4)) == inside
    assert path.simplified().contains(QPointF(4, 4)) == inside
    assert len(path.toSubpathPolygons()) == 3
    assert len(path.toFillPolygons()) == 2
    assert path.toFillPolygon().isClosed()


def test_path_elements_and_closed_position():
    path = QPainterPath(QPointF(2, 2))
    assert path.isEmpty() and path.elementCount() == 1
    path.lineTo(5, 2)
    path.quadTo(QPointF(7, 2), QPointF(7, 5))
    path.cubicTo(6, 8, 3, 8, 2, 5)
    path.closeSubpath()
    assert path.elementCount() == 9
    assert path.elementAt(0).isMoveTo()
    assert path.elementAt(1).isLineTo()
    assert path.elementAt(2).isCurveTo()
    assert path.elementAt(8).isLineTo()
    assert path.currentPosition() == QPointF(2, 2)
    assert path.boundingRect().height() < path.controlPointRect().height()
    assert path.translated(10, 20).currentPosition() == QPointF(12, 22)
    assert QTransform.fromScale(2, 2).map(path).currentPosition() == QPointF(4, 4)


def test_path_connect_and_append():
    first, second = QPainterPath(), QPainterPath(QPointF(6, 0))
    first.lineTo(3, 0)
    second.lineTo(9, 0)
    independent = QPainterPath(first)
    independent.addPath(second)
    first.connectPath(second)
    assert first.length() == 9
    assert independent.length() == 6
    assert first.pointAtPercent(.5) == QPointF(4.5, 0)
    assert first.angleAtPercent(.5) == 0


def test_intersection_with_open_contours_and_touching_boundary():
    rectangle = _path((1, 1, 4, 4))
    horizontal = QPainterPath(QPointF(0, 3))
    horizontal.lineTo(6, 3)
    vertical = QPainterPath(QPointF(3, 0))
    vertical.lineTo(3, 6)
    assert horizontal.intersects(QRectF(1, 1, 4, 4))
    assert horizontal.intersects(vertical)
    assert not rectangle.intersects(QRectF(8, 8, 4, 4))
    assert not rectangle.contains(_path((1, 2, 2, 2)))
    assert not rectangle.contains(QPainterPath())


def test_rounded_rect_uses_cubic_corner_elements():
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, 12, 10), 2, 2)
    assert path.boundingRect() == QRectF(0, 0, 12, 10)
    assert path.elementCount() == 17
    assert sum(path.elementAt(i).isCurveTo() for i in range(path.elementCount())) == 4
    assert path.contains(QPointF(6, 5))
    assert not path.contains(QPointF(.1, .1))


@pytest.mark.parametrize("angle,start,end", [
    (0, (10, 5), (5, 0)), (90, (5, 0), (0, 5)), (180, (0, 5), (5, 10)),
    (270, (5, 10), (10, 5)),
])
def test_path_arc_orientation(angle, start, end):
    path = QPainterPath()
    path.arcMoveTo(0, 0, 10, 10, angle)
    assert path.currentPosition() == QPointF(*start)
    path.arcTo(QRectF(0, 0, 10, 10), angle, 90)
    assert path.currentPosition() == QPointF(*end)
    assert path.length() == pytest.approx(2.5 * math.pi, abs=.02)


@pytest.mark.parametrize("cap,left", [(Qt.FlatCap, 5), (Qt.SquareCap, 4), (Qt.RoundCap, 4)])
def test_stroker_outline(cap, left):
    line = QPainterPath(QPointF(5, 5))
    line.lineTo(15, 5)
    stroker = QPainterPathStroker()
    stroker.setWidth(2)
    stroker.setCapStyle(cap)
    outline = stroker.createStroke(line)
    assert outline.boundingRect() == QRectF(left, 4, 20 - 2*left, 2)
    assert outline.fillRule() == Qt.WindingFill
    assert outline.contains(QPointF(10, 5))
    dashed = QPainterPathStroker(QPen(Qt.DashLine))
    assert dashed.createStroke(line).boundingRect().height() == 1


@pytest.mark.parametrize("operation,expected", [
    (operator.or_, {0, 1, 2, 3, 4, 5}), (operator.and_, {2, 3}),
    (operator.sub, {0, 1}), (operator.xor, {0, 1, 4, 5}),
])
def test_region_boolean_operations(operation, expected):
    a, b = QRegion(0, 0, 4, 2), QRegion(2, 0, 4, 2)
    region = operation(a, b)
    assert {x for x in range(-1, 8) if region.contains(QPoint(x, 1))} == expected
    assert region.rectCount() == len(region.rects())
    assert region.translated(7, 8).translated(-7, -8) == region
    assert region.contains(QRect(-3, 1, 9, 1))


def test_ellipse_region_shapes_and_path_conversion():
    region = QRegion(QRect(1, 2, 10, 10), QRegion.Ellipse)
    assert region.contains(QPoint(6, 7)) and not region.contains(QPoint(1, 2))
    rebuilt = QRegion()
    rebuilt.setRects(region.rects())
    assert rebuilt == region
    moved = region.translated(QPoint(3, 4))
    assert moved.boundingRect() == QRect(4, 6, 10, 10)
    assert region == rebuilt
    moved.translate(-3, -4)
    assert moved == region
    path = QPainterPath()
    path.addRegion(region)
    assert path.contains(QPointF(6.5, 7.5))
    assert not path.contains(QPointF(1.5, 2.5))
