"""Value semantics and coordinate conventions for geometry primitives."""

import copy

import pytest

from kestrelui.core import QLine, QLineF, QMargins, QMarginsF, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt


def test_point_defaults_to_origin():
    assert QPoint().isNull()
    assert not QPoint()


def test_point_setters():
    point = QPoint(1, 2)
    point.setX(-3)
    point.setY(9)
    assert (point.x(), point.y()) == (-3, 9)


def test_point_copy_is_independent():
    point = QPoint(3, 5)
    clone = QPoint(point)
    clone.setX(2)
    assert point == QPoint(3, 5)


def test_point_addition_and_subtraction():
    point = QPoint(2, 4)
    assert point + QPoint(-2, 8) == QPoint(0, 12)
    assert point - QPoint(-2, 8) == QPoint(4, -4)


def test_point_scale_rounds_away_at_half():
    assert QPoint(-3, 3) * 0.5 == QPoint(-2, 2)
    assert 0.5 * QPoint(-3, 3) == QPoint(-2, 2)


def test_point_division_and_negation():
    assert QPoint(4, -3) / 2 == QPoint(2, -2)
    assert -QPoint(-1, 2) == QPoint(1, -2)


def test_point_in_place_operators_retain_identity():
    point = alias = QPoint(1, 3)
    point += QPoint(2, 4)
    point *= 2
    assert point is alias
    assert alias == QPoint(6, 14)


def test_point_manhattan_length_and_dot_product():
    assert QPoint(-8, 3).manhattanLength() == 11
    assert QPoint.dotProduct(QPoint(-2, 4), QPoint(4, 3)) == 4


def test_point_transposes():
    assert QPoint(-2, 5).transposed() == QPoint(5, -2)


def test_point_roundtrip_from_float():
    assert QPointF(-1.5, 3.49).toPoint() == QPoint(-2, 3)
    assert QPointF(QPoint(2, 3)) == QPointF(2, 3)


def test_float_point_arithmetic_does_not_truncate():
    point = QPointF(2, 3) / 2
    assert point == QPointF(1, 1.5)
    assert QPoint(2, 3) + point == QPointF(3, 4.5)


def test_point_repr_and_slots():
    point = QPoint(1, 2)
    assert repr(point) == "QPoint(1, 2)"
    assert not hasattr(point, "__dict__")


def test_size_default_is_invalid():
    assert QSize() == QSize(-1, -1)
    assert QSize().isEmpty()
    assert not QSize().isValid()


def test_size_null_is_valid_but_empty():
    size = QSize(0, 0)
    assert size.isNull()
    assert size.isEmpty()
    assert size.isValid()
    assert not size


def test_size_setters():
    size = QSize()
    size.setWidth(2)
    size.setHeight(3)
    assert (size.width(), size.height()) == (2, 3)


def test_size_componentwise_bounds():
    size = QSize(4, 7)
    assert size.expandedTo(QSize(6, 2)) == QSize(6, 7)
    assert size.boundedTo(QSize(6, 2)) == QSize(4, 2)


def test_size_transpose_in_place_and_copy():
    size = QSize(4, 7)
    assert size.transposed() == QSize(7, 4)
    size.transpose()
    assert size == QSize(7, 4)


def test_size_scale_ignore_aspect_ratio():
    assert QSize(4, 2).scaled(5, 9, Qt.IgnoreAspectRatio) == QSize(5, 9)


def test_size_scale_to_fit():
    assert QSize(4, 2).scaled(QSize(8, 9), Qt.KeepAspectRatio) == QSize(8, 4)


def test_size_scale_to_cover():
    size = QSize(4, 2)
    size.scale(8, 9, Qt.KeepAspectRatioByExpanding)
    assert size == QSize(18, 9)


def test_size_float_scale_and_round():
    size = QSizeF(4, 2).scaled(QSizeF(3.5, 9), Qt.KeepAspectRatio)
    assert size == QSizeF(3.5, 1.75)
    assert size.toSize() == QSize(4, 2)


def test_size_operators():
    assert (QSize(2, 4) + QSize(1, 2)) * 2 - QSize(2, 4) == QSize(4, 8)


def test_margins_default_and_setters():
    margins = QMargins()
    assert margins.isNull()
    margins.setLeft(1)
    margins.setTop(2)
    margins.setRight(3)
    margins.setBottom(4)
    assert (margins.left(), margins.top(), margins.right(), margins.bottom()) == (1, 2, 3, 4)


def test_margins_operate_elementwise():
    margins = QMargins(1, 2, 3, 4)
    assert margins + QMargins(3, 0, 1, 0) == QMargins(4, 2, 4, 4)
    assert margins - 1 == QMargins(0, 1, 2, 3)
    assert 1 + margins == QMargins(2, 3, 4, 5)


def test_margins_float_conversion():
    margins = QMarginsF(1.5, -1.5, 2.2, 2.8)
    assert margins.toMargins() == QMargins(2, -2, 2, 3)


def test_rect_integer_right_and_bottom_are_inclusive():
    rect = QRect(0, 0, 10, 10)
    assert (rect.right(), rect.bottom()) == (9, 9)
    assert rect.contains(9, 9)
    assert not rect.contains(10, 9)
    assert not rect.contains(9, 9, True)


def test_rect_constructs_with_two_corners():
    assert QRect(QPoint(1, 2), QPoint(3, 4)) == QRect(1, 2, 3, 3)


def test_rect_constructs_with_origin_and_size():
    assert QRect(QPoint(1, 2), QSize(3, 4)).getRect() == (1, 2, 3, 4)


def test_rect_getters_return_independent_values():
    rect = QRect(1, 2, 3, 4)
    rect.topLeft().setX(99)
    rect.size().setHeight(99)
    rect.bottomRight().setY(99)
    assert rect.getCoords() == (1, 2, 3, 5)


def test_rect_center_uses_inclusive_edges():
    assert QRect(0, 0, 10, 10).center() == QPoint(4, 4)


def test_rect_adjustment_does_not_change_original():
    rect = QRect(1, 2, 3, 4)
    assert rect.adjusted(-1, -2, 2, 1) == QRect(0, 0, 6, 7)
    assert rect == QRect(1, 2, 3, 4)


def test_rect_set_edges_preserves_opposite_edges():
    rect = QRect(2, 3, 5, 6)
    rect.setX(0)
    rect.setTop(1)
    assert rect.getCoords() == (0, 1, 6, 8)
    rect.setRight(2)
    rect.setBottom(4)
    assert rect.getRect() == (0, 1, 3, 4)


def test_rect_set_corner_preserves_opposite_corner():
    rect = QRect(2, 3, 5, 6)
    rect.setBottomLeft(QPoint(1, 7))
    assert rect.topRight() == QPoint(6, 3)
    assert rect.bottomLeft() == QPoint(1, 7)


def test_rect_move_preserves_size():
    rect = QRect(1, 2, 3, 4)
    rect.moveTo(QPoint(9, 8))
    rect.moveRight(20)
    rect.moveBottom(30)
    assert rect.bottomRight() == QPoint(20, 30)
    assert rect.size() == QSize(3, 4)


def test_rect_move_center_and_corners():
    rect = QRect(1, 2, 3, 5)
    rect.moveCenter(QPoint(8, 9))
    assert rect.center() == QPoint(8, 9)
    rect.moveTopRight(QPoint(1, 2))
    assert rect.topRight() == QPoint(1, 2)
    rect.moveBottomLeft(QPoint(4, 7))
    assert rect.bottomLeft() == QPoint(4, 7)


def test_rect_translations():
    rect = QRect(1, 2, 3, 4)
    assert rect.translated(QPoint(1, 1)) == QRect(2, 3, 3, 4)
    rect.translate(-1, -2)
    assert rect == QRect(0, 0, 3, 4)


def test_null_rect_is_empty_and_has_no_points():
    rect = QRect()
    assert rect.isNull() and rect.isEmpty() and not rect.isValid()
    assert not rect.contains(QPoint())


def test_zero_width_rect_has_no_intersection():
    assert not QRect(5, 2, 0, 2).intersects(QRect(0, 0, 10, 10))


def test_rect_normalizes_reversed_edges():
    rect = QRect(5, 5, -3, -2)
    assert rect.normalized().getCoords() == (1, 2, 5, 5)
    assert not rect.isValid()


def test_rect_normalization_leaves_null_extent_unchanged():
    rect = QRect(5, 5, 0, 9)
    assert rect.normalized() == rect


def test_rect_intersection_of_touching_pixels():
    first, second = QRect(0, 0, 4, 4), QRect(3, 3, 4, 4)
    assert first.intersects(second)
    assert first & second == QRect(3, 3, 1, 1)


def test_adjacent_rectangles_do_not_intersect():
    first, second = QRect(0, 0, 4, 4), QRect(4, 4, 4, 4)
    assert not first.intersects(second)
    assert (first & second).isNull()


def test_rect_union_bounds_both_rectangles():
    first, second = QRect(1, 2, 3, 4), QRect(3, 1, 4, 3)
    assert first | second == QRect(1, 1, 6, 5)


def test_rect_union_with_null_returns_copy():
    rect = QRect(1, 2, 3, 4)
    result = QRect().united(rect)
    assert result == rect
    assert result is not rect


def test_rect_contains_rectangle_with_proper_flag():
    rect = QRect(0, 0, 10, 10)
    assert rect.contains(rect)
    assert not rect.contains(rect, True)
    assert rect.contains(QRect(1, 1, 8, 8), proper=True)


def test_rect_margins_round_trip():
    rect = QRect(1, 2, 6, 7)
    margins = QMargins(1, 2, 3, 4)
    expanded = rect + margins
    assert expanded == QRect(0, 0, 10, 13)
    assert expanded - margins == rect


def test_float_rect_uses_exclusive_right_and_bottom():
    rect = QRectF(0.25, 0.5, 4, 6)
    assert rect.right() == 4.25 and rect.bottom() == 6.5
    assert rect.contains(QPointF(4, 6))
    assert not rect.contains(rect.right(), rect.bottom())


def test_float_rect_uses_width_between_corners():
    assert QRectF(QPointF(0, 0), QPointF(4, 5)) == QRectF(0, 0, 4, 5)


def test_float_rect_normalizes_by_swapping_edges():
    assert QRectF(4.5, 3, -2.25, -1).normalized() == QRectF(2.25, 2, 2.25, 1)


def test_float_rect_touching_edges_have_no_area():
    assert not QRectF(0, 0, 2, 2).intersects(QRectF(2, 1, 3, 2))


def test_float_rect_rounds_to_integer():
    assert QRectF(1.5, 3.4, 3.5, 4.2).toRect() == QRect(2, 3, 4, 4)


def test_float_rect_alignment_covers_fractional_edges():
    assert QRectF(-0.25, 0.25, 1.5, 3.5).toAlignedRect() == QRect(-1, 0, 3, 4)


def test_rect_standard_copy_is_independent():
    original = QRectF(0.25, 1.25, 5, 6)
    clone = copy.copy(original)
    clone.moveTo(2, 3)
    assert clone != original
    assert original.x() == 0.25


def test_line_default_and_displacement():
    assert QLine().isNull()
    line = QLine(3, 4, 8, 2)
    assert (line.dx(), line.dy()) == (5, -2)


def test_line_point_getters_return_independent_values():
    line = QLine(QPoint(1, 2), QPoint(3, 4))
    line.p1().setX(10)
    line.p2().setY(10)
    assert line.p1() == QPoint(1, 2) and line.p2() == QPoint(3, 4)


def test_line_set_points_and_translate():
    line = QLine(1, 2, 3, 4)
    line.setP2(QPoint(4, 5))
    assert line.translated(QPoint(1, 1)) == QLine(2, 3, 5, 6)
    line.translate(2, 4)
    assert line == QLine(3, 6, 6, 9)


def test_float_line_length_and_unit_vector():
    line = QLineF(0, 0, 3, 4)
    assert line.length() == 5
    assert line.unitVector().length() == pytest.approx(1)
    assert line.pointAt(0.5) == QPointF(1.5, 2)


def test_float_line_angles_and_polar_conversion():
    east = QLineF.fromPolar(2, 0)
    north = QLineF.fromPolar(2, 90)
    assert east.angleTo(north) == pytest.approx(90)
    assert north.dy() == pytest.approx(-2)


def test_float_line_normal_vector_and_integer_conversion():
    line = QLineF(1, 1, 5, 3)
    normal = line.normalVector()
    assert normal == QLineF(1, 1, 3, -3)
    assert normal.toLine() == QLine(1, 1, 3, -3)


def test_float_line_bounded_intersection():
    line = QLineF(0, 0, 5, 5)
    assert line.intersects(QLineF(0, 5, 5, 0)) == (QLineF.BoundedIntersection, QPointF(2.5, 2.5))


def test_float_line_parallel_and_unbounded_intersections():
    line = QLineF(0, 0, 5, 5)
    assert line.intersect(QLineF(0, 1, 5, 6))[0] == QLineF.NoIntersection
    assert line.intersect(QLineF(7, 4, 7, 9)) == (QLineF.UnboundedIntersection, QPointF(7, 7))
