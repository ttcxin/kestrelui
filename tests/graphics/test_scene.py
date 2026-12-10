"""Coordinate, stacking, spatial-index, and scene ownership checks."""

from random import Random

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, QRectF, QSizeF, Qt
from kestrelui.QtGui import QBrush, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from kestrelui.QtWidgets import (
    QGraphicsItemGroup,
    QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene, QGraphicsSceneContextMenuEvent,
    QGraphicsSceneHoverEvent, QGraphicsSceneMouseEvent, QGraphicsSceneMoveEvent,
    QGraphicsSceneResizeEvent, QGraphicsSceneWheelEvent, QGraphicsView, QStyleOptionGraphicsItem,
)
from kestrelui.test import QSignalSpy


def rect_path(*coords):
    path = QPainterPath()
    path.addRect(QRectF(*coords))
    return path


def assert_point(actual, expected):
    assert (actual.x(), actual.y()) == pytest.approx((expected.x(), expected.y()), abs=1e-6)


def _transform(rng):
    return (QTransform().translate(rng.uniform(-40, 40), rng.uniform(-40, 40))
            .rotate(rng.uniform(-165, 165)).scale(rng.uniform(.5, 3), rng.uniform(.5, 3)))


@pytest.mark.parametrize("seed", range(30))
@pytest.mark.parametrize("depth", [1, 2, 3])
def test_item_scene_transform_composition(seed, depth):
    rng = Random(seed)
    item = None
    matrices = []
    for _ in range(depth):
        base = _transform(rng)
        position = QPointF(rng.random() * 100, rng.random() * 100)
        rotation, scale = rng.uniform(-90, 90), rng.uniform(.5, 2)
        origin = QPointF(rng.random() * 10, rng.random() * 10)
        item = QGraphicsRectItem(QRectF(0, 0, 20, 10), item)
        item.setTransform(base)
        item.setRotation(rotation)
        item.setScale(scale)
        item.setTransformOriginPoint(origin)
        item.setPos(position)
        local = (QTransform().translate(origin.x(), origin.y()).rotate(rotation)
                 .scale(scale, scale).translate(-origin.x(), -origin.y()))
        matrices.append(local * base * QTransform.fromTranslate(position.x(), position.y()))
    point = QPointF(rng.uniform(-80, 80), rng.uniform(-80, 80))
    expected = point
    for matrix in reversed(matrices):
        expected = matrix.map(expected)
    assert_point(item.sceneTransform().map(point), expected)
    assert_point(item.mapFromScene(expected), point)


@pytest.mark.parametrize("seed", range(30))
def test_view_round_trip_at_subpixel_precision(app, seed):
    rng = Random(seed)
    scene = QGraphicsScene(-100, -100, 500, 460)
    view = QGraphicsView(scene)
    view.resize(240, 160)
    view.setTransform(_transform(rng))
    view.centerOn(25, 28)
    point = QPointF(rng.uniform(-100, 100), rng.uniform(-100, 100))
    assert_point(view.mapToScene(view.mapFromScene(point)), point)


@pytest.mark.parametrize("kind", ["point", "rect", "polygon", "path"])
@pytest.mark.parametrize("relationship", ["parent", "scene", "item", "bounds"])
def test_item_mapping_overloads(kind, relationship):
    parent = QGraphicsRectItem()
    parent.setPos(20, 40)
    child = QGraphicsRectItem(parent)
    child.setPos(5, 10)
    marker = QGraphicsRectItem()
    marker.setPos(-2, 4)
    local_rect = QRectF(2, 3, 6, 7)
    value = {
        "point": QPointF(2, 3),
        "rect": local_rect,
        "polygon": QPolygonF([QPointF(2, 3), QPointF(8, 3), QPointF(2, 10)]),
        "path": rect_path(2, 3, 6, 7),
    }[kind]
    if relationship == "parent":
        mapped = child.mapToParent(value)
        dx, dy = 5, 10
    elif relationship == "scene":
        mapped = child.mapToScene(value)
        dx, dy = 25, 50
    elif relationship == "item":
        mapped = child.mapToItem(marker, value)
        dx, dy = 27, 46
    else:
        assert child.mapRectFromItem(marker, child.mapRectToItem(marker, local_rect)) == local_rect
        return
    point = mapped if kind == "point" else mapped.boundingRect().topLeft()
    assert point == QPointF(2 + dx, 3 + dy)


@pytest.mark.parametrize("method", [QGraphicsScene.BspTreeIndex, QGraphicsScene.NoIndex])
@pytest.mark.parametrize("mode", [Qt.ContainsItemShape, Qt.IntersectsItemShape,
                                  Qt.ContainsItemBoundingRect, Qt.IntersectsItemBoundingRect])
@pytest.mark.parametrize("query", ["inside", "overlap", "exterior", "boundary-box"])
@pytest.mark.parametrize("kind", ["rect", "path"])
def test_indexed_area_selection_matches_shape(method, mode, query, kind):
    scene = QGraphicsScene()
    scene.setItemIndexMethod(method)
    circle = scene.addEllipse(0, 0, 20, 20, Qt.NoPen)
    other = scene.addRect(-190, 105, 23, 28)
    coords = {
        "inside": (-2, -2, 24, 24), "overlap": (14, 4, 10, 9),
        "exterior": (25, 4, 3, 3), "boundary-box": (0, 0, 1, 1),
    }[query]
    area = QRectF(*coords) if kind == "rect" else rect_path(*coords)
    hits = scene.items(area, mode)
    expected = query == "inside" or (query == "overlap" and mode & 1) or (
        query == "boundary-box" and mode == Qt.IntersectsItemBoundingRect)
    assert hits == ([circle] if expected else [])
    assert other not in hits


@pytest.mark.parametrize("index", [QGraphicsScene.BspTreeIndex, QGraphicsScene.NoIndex])
@pytest.mark.parametrize("which", ["parent", "behind", "negative", "front", "other", "reordered"])
def test_stacking_relationships(index, which):
    scene = QGraphicsScene()
    scene.setItemIndexMethod(index)
    parent = scene.addRect(0, 0, 30, 30)
    child = QGraphicsRectItem(0, 0, 26, 26, parent)
    other = scene.addRect(0, 0, 28, 28)
    point = QPointF(10, 10)
    expected = child
    if which in ("parent", "behind", "negative", "front"):
        parent.setZValue(1)
    if which == "parent":
        child.setFlag(child.ItemStacksBehindParent)
        expected = parent
    elif which == "behind":
        child.setZValue(5)
        child.setFlag(child.ItemStacksBehindParent)
        expected = parent
    elif which == "negative":
        child.setFlag(child.ItemNegativeZStacksBehindParent)
        child.setZValue(-1)
        expected = parent
    elif which == "front":
        child.setZValue(-10)
    elif which == "other":
        expected = other
    else:
        other.stackBefore(parent)
    assert scene.itemAt(point, QTransform()) is expected
    asc = scene.items(point, Qt.IntersectsItemShape, Qt.AscendingOrder)
    assert asc[-1] is expected
    assert asc[::-1] == scene.items(point)


@pytest.mark.parametrize("method", [QGraphicsScene.BspTreeIndex, QGraphicsScene.NoIndex])
@pytest.mark.parametrize("mutation", ["move", "geometry", "parent", "transform", "hide", "remove", "cross-cell"])
def test_item_motion_removes_stale_index_entries(method, mutation):
    scene = QGraphicsScene()
    scene.setItemIndexMethod(method)
    parent = scene.addRect(0, 0, 1, 1)
    item = QGraphicsRectItem(0, 0, 19, 19, parent)
    point = QPointF(5, 5)
    assert scene.itemAt(point, QTransform()) is item
    if mutation == "move":
        item.setPos(-300, 120)
    elif mutation == "geometry":
        item.setRect(300, 100, 19, 19)
    elif mutation == "parent":
        parent.setPos(-300, 120)
    elif mutation == "transform":
        item.setTransform(QTransform.fromTranslate(-300, 120))
    elif mutation == "hide":
        parent.hide()
    elif mutation == "remove":
        scene.removeItem(parent)
    else:
        item.setPos(62, 66)
    assert scene.itemAt(point, QTransform()) is None
    if mutation not in ("hide", "remove"):
        assert scene.itemAt(item.mapToScene(item.boundingRect().center()), QTransform()) is item


@pytest.mark.parametrize("root,child", [(a, b) for a in (0., .3, .5, 1.) for b in (0., .4, 1.)])
@pytest.mark.parametrize("propagation", ["default", "ignore", "stop"])
def test_effective_opacity(root, child, propagation):
    parent = QGraphicsRectItem()
    first = QGraphicsRectItem(parent)
    second = QGraphicsRectItem(first)
    parent.setOpacity(root)
    first.setOpacity(child)
    if propagation == "ignore":
        first.setFlag(first.ItemIgnoresParentOpacity)
    elif propagation == "stop":
        parent.setFlag(parent.ItemDoesntPropagateOpacityToChildren)
    assert second.effectiveOpacity() == pytest.approx(child * (root if propagation == "default" else 1.))


@pytest.mark.parametrize("event_class,field,value", [
    (cls, field, value)
    for cls in (QGraphicsSceneMouseEvent, QGraphicsSceneHoverEvent,
                QGraphicsSceneWheelEvent, QGraphicsSceneContextMenuEvent)
    for field, value in (
        ("Pos", QPointF(12.5, -4)), ("ScenePos", QPointF(-32.25, 19)),
        ("ScreenPos", QPoint(30, 40)), ("Modifiers", Qt.ShiftModifier | Qt.ControlModifier),
        ("Timestamp", 550),
    )
] + [
    (QGraphicsSceneMouseEvent, "LastPos", QPointF(8, 9)),
    (QGraphicsSceneMouseEvent, "LastScenePos", QPointF(2, 9)),
    (QGraphicsSceneMouseEvent, "LastScreenPos", QPoint(12, 29)),
    (QGraphicsSceneMouseEvent, "Buttons", Qt.LeftButton | Qt.RightButton),
    (QGraphicsSceneMouseEvent, "Button", Qt.RightButton),
    (QGraphicsSceneHoverEvent, "LastPos", QPointF(8, 9)),
    (QGraphicsSceneHoverEvent, "LastScenePos", QPointF(2, 9)),
    (QGraphicsSceneHoverEvent, "LastScreenPos", QPoint(12, 29)),
    (QGraphicsSceneWheelEvent, "Orientation", Qt.Horizontal),
    (QGraphicsSceneWheelEvent, "Delta", -120),
    (QGraphicsSceneContextMenuEvent, "Reason", QGraphicsSceneContextMenuEvent.Keyboard),
    (QGraphicsSceneMoveEvent, "NewPos", QPointF(9.5, 9)),
    (QGraphicsSceneMoveEvent, "OldPos", QPointF(3.5, 9)),
    (QGraphicsSceneResizeEvent, "NewSize", QSizeF(192.5, 120)),
    (QGraphicsSceneResizeEvent, "OldSize", QSizeF(123.5, 53)),
])
def test_scene_event_fields(event_class, field, value):
    event = event_class()
    getattr(event, "set" + field)(value)
    assert getattr(event, field[0].lower() + field[1:])() == value
    event.ignore()
    assert not event.isAccepted()


@pytest.mark.parametrize("button", [Qt.LeftButton, Qt.RightButton, Qt.MiddleButton])
def test_mouse_event_records_independent_button_down_positions(button):
    event = QGraphicsSceneMouseEvent(QEvent.GraphicsSceneMousePress)
    event.setButtonDownPos(button, QPointF(4, 5))
    event.setButtonDownScenePos(button, QPointF(60, 30))
    event.setButtonDownScreenPos(button, QPoint(40, 60))
    assert event.buttonDownPos(button) == QPointF(4, 5)
    assert event.buttonDownScenePos(button) == QPointF(60, 30)
    assert event.buttonDownScreenPos(button) == QPoint(40, 60)
    assert event.buttonDownScreenPos(Qt.BackButton).isNull()


def test_grouping_preserves_parent_transforms():
    scene = QGraphicsScene()
    group = QGraphicsItemGroup()
    scene.addItem(group)
    group.setPos(50, 50)
    group.setRotation(35)
    item = scene.addRect(5, 2, 40, 19)
    item.setPos(-10, 12)
    item.setScale(1.4)
    item.setRotation(21)
    samples = [QPointF(), QPointF(5, 8), QPointF(15, 2)]
    expected = [item.mapToScene(point) for point in samples]
    group.addToGroup(item)
    assert item.parentItem() is group
    for point, target in zip(samples, expected):
        assert_point(item.mapToScene(point), target)
    group.removeFromGroup(item)
    assert item.parentItem() is None and item.scene() is scene
    for point, target in zip(samples, expected):
        assert_point(item.mapToScene(point), target)


@pytest.mark.parametrize("hint", [(.5, .5), (1, 1), (.5, 2), (1, 4), (17, .25), (-4, .25)])
def test_level_of_detail_from_axis_lengths(hint):
    x, y = hint
    transform = QTransform().rotate(45).scale(x, y).translate(30, 40)
    assert QStyleOptionGraphicsItem.levelOfDetailFromTransform(transform) == pytest.approx(abs(x*y)**.5)


def test_scene_growth_and_changes_are_coalesced(app):
    scene = QGraphicsScene()
    rectangle_changes = QSignalSpy(scene.sceneRectChanged)
    damage = QSignalSpy(scene.changed)
    a = scene.addRect(0, 0, 10, 10, Qt.NoPen)
    b = scene.addRect(50, 50, 10, 10, Qt.NoPen)
    app.processEvents()
    assert len(rectangle_changes) == len(damage) == 1
    assert scene.sceneRect() == QRectF(0, 0, 60, 60)
    scene.removeItem(b)
    app.processEvents()
    assert scene.sceneRect() == QRectF(0, 0, 60, 60)
    assert scene.itemsBoundingRect() == a.boundingRect()
    assert rectangle_changes[0][0] == QRectF(0, 0, 60, 60)
    assert len(damage) == 2


def test_shape_geometry_and_collision():
    scene = QGraphicsScene()
    parent = scene.addRect(0, 0, 40, 30, QPen(Qt.NoPen), QBrush(Qt.red))
    inner = scene.addEllipse(10, 5, 10, 8)
    far = scene.addLine(50, 50, 80, 80)
    assert inner.isObscuredBy(parent)
    assert parent.collidingItems() == [inner]
    assert inner.collidingItems() == [parent]
    far.setPos(-43, -40)
    assert far in parent.collidingItems()
    inner.setSpanAngle(90 * 16)
    assert inner.contains(QPointF(16, 8))
    assert not inner.contains(QPointF(12, 10))


@pytest.mark.parametrize("mode", [QGraphicsPixmapItem.MaskShape, QGraphicsPixmapItem.BoundingRectShape,
                                  QGraphicsPixmapItem.HeuristicMaskShape])
def test_pixmap_shape_respects_device_pixel_ratio(mode):
    from kestrelui.QtGui import QPainter
    pixmap = QPixmap(12, 8)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        painter.fillRect(0, 0, 2, 2, Qt.red)
    item = QGraphicsPixmapItem(pixmap)
    item.setOffset(10, 12)
    item.setShapeMode(mode)
    assert item.boundingRect() == QRectF(10, 12, 6, 4)
    assert item.contains(QPointF(11, 13))
    assert item.contains(QPointF(14, 15)) == (mode == item.BoundingRectShape)


def test_core_event_and_selection_enum_bindings():
    assert int(QEvent.Type.GraphicsSceneMousePress) == int(QEvent.GraphicsSceneMousePress) == 156
    assert int(QEvent.Type.GraphicsSceneHoverMove) == int(QEvent.GraphicsSceneHoverMove) == 161
    assert int(QEvent.Type.GraphicsSceneMove) == int(QEvent.GraphicsSceneMove) == 182
    assert Qt.ItemSelectionMode.IntersectsItemBoundingRect is Qt.IntersectsItemBoundingRect
    assert Qt.ItemSelectionOperation.AddToSelection is Qt.AddToSelection
    assert Qt.AnchorPoint.AnchorLeft is Qt.AnchorLeft
    assert Qt.SizeHint.PreferredSize is Qt.PreferredSize
