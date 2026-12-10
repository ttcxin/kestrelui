"""Graphics transform ordering, hit-test invalidation, and scene drop/help dispatch."""

from math import cos, radians, sin

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, QTimer, Qt, delete
from kestrelui.QtGui import QDrag, QTransform, QVector3D
from kestrelui.QtWidgets import (
    QGraphicsRectItem, QGraphicsRotation, QGraphicsScale, QGraphicsScene, QGraphicsSceneDragDropEvent,
    QGraphicsSceneHelpEvent, QGraphicsView, QLineEdit, QToolTip, QWidget,
)
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.mark.parametrize("axis", (Qt.XAxis, Qt.YAxis, Qt.ZAxis))
@pytest.mark.parametrize("angle", (-130, -90, -30, 0, 20, 90, 215))
@pytest.mark.parametrize("origin", ((0, 0), (2, -7), (-20, 11), (34, 9)))
def test_graphics_rotation_projects_each_axis_around_origin(axis, angle, origin):
    transform = QGraphicsRotation()
    transform.setOrigin(QVector3D(*origin, 0))
    transform.setAxis(axis)
    transform.setAngle(angle)
    item = QGraphicsRectItem(3, 2, 10, 8)
    item.setTransformations([transform])
    point = QPointF(origin[0] + 11, origin[1] - 17)
    x, y = 11, -17
    c, s = cos(radians(angle)), sin(radians(angle))
    if axis == Qt.XAxis:
        rx, ry, z = x, y * c, y * s
    elif axis == Qt.YAxis:
        rx, ry, z = x * c, y, -x * s
    else:
        rx, ry, z = x*c - y*s, x*s + y*c, 0
    divisor = 1 - z / 1024
    actual = item.mapToScene(point)
    assert (actual.x(), actual.y()) == pytest.approx((origin[0] + rx / divisor, origin[1] + ry / divisor))
    assert item.mapToScene(QPointF(*origin)).toPoint() == QPoint(*origin)


@pytest.mark.parametrize("base", ((-2, 7), (19, 5), (32, -63)))
@pytest.mark.parametrize("point", ((0, 0), (3, 8), (10, 14), (-7, -12)))
@pytest.mark.parametrize("reverse", (True, False))
def test_graphics_array_order_composes_with_base_rotation_and_scale(base, point, reverse):
    item = QGraphicsRectItem(0, 0, 10, 10)
    r = QGraphicsRotation()
    r.setAngle(90)
    s = QGraphicsScale()
    s.setXScale(2.)
    s.setYScale(3.)
    item.setTransform(QTransform.fromTranslate(*base))
    item.setRotation(90)
    item.setScale(.5)
    item.setTransformations([s, r] if reverse else [r, s])
    x, y = point
    x, y = (-y * .5 + base[0], x * .5 + base[1])
    expected = (-y * 2, x * 3) if reverse else (-y * 3, x * 2)
    actual = item.mapToScene(QPointF(*point))
    assert (actual.x(), actual.y()) == pytest.approx(expected)
    copy = item.transformations()
    copy.clear()
    assert len(item.transformations()) == 2


def test_shared_transform_change_invalidates_scene_index_and_destruction():
    scene = QGraphicsScene()
    first = scene.addRect(0, 0, 20, 20)
    second = scene.addRect(0, 0, 20, 20)
    scale = QGraphicsScale()
    spy = QSignalSpy(scale.scaleChanged)
    first.setTransformations([scale])
    second.setTransformations([scale])
    assert first not in scene.items(QPointF(25, 5))
    scale.setXScale(2.)
    scale.setXScale(2.)
    assert len(spy) == 1
    assert first in scene.items(QPointF(25, 5))
    assert second in scene.items(QPointF(25, 5))
    delete(scale)
    assert first.transformations() == second.transformations() == []
    assert first not in scene.items(QPointF(25, 5))


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("copy", (True, False))
@pytest.mark.parametrize("text", ("road", "east", "line"))
def test_graphics_item_accepts_selected_text_from_qlineedit(dpr, copy, text):
    class Target(QGraphicsRectItem):
        def __init__(self):
            super().__init__(0, 0, 70, 45)
            self.events = []
            self.setAcceptDrops(True)

        def dragEnterEvent(self, event):
            self.events.append(event)
            if event.mimeData().hasText():
                event.acceptProposedAction()

        def dropEvent(self, event):
            self.events.append(event)
            event.acceptProposedAction()

    with offscreen(dpr=dpr) as app:
        window = QWidget()
        window.setGeometry(15, 30, 430, 235)
        source = QLineEdit(text + " rest", window)
        source.setGeometry(10, 20, 110, 32)
        source.setDragEnabled(True)
        scene = QGraphicsScene(0, 0, 250, 160)
        view = QGraphicsView(scene, window)
        view.setGeometry(130, 10, 280, 200)
        target = Target()
        target.setPos(90, 55)
        scene.addItem(target)
        window.show()
        app.processEvents()
        source.setSelection(0, len(text))
        QTest.mousePress(source, pos=QPoint(13, 16))
        mods = Qt.ControlModifier if copy else Qt.NoModifier
        end = view.mapFromScene(QPointF(105, 65)).toPoint()
        timer = QTimer()
        timer.setInterval(1)

        def complete():
            if app._drag_session is not None:
                timer.stop()
                QTest.mouseRelease(view.viewport(), modifier=mods, pos=end)

        timer.timeout.connect(complete)
        timer.start()
        fallback = QTimer()
        fallback.setSingleShot(True)
        fallback.timeout.connect(QDrag.cancel)
        fallback.start(250)
        try:
            QTest.mouseMove(source, QPoint(90, 20), modifier=mods)
        finally:
            timer.stop()
            fallback.stop()
        assert [e.type() for e in target.events] == [QEvent.GraphicsSceneDragEnter, QEvent.GraphicsSceneDrop]
        event = target.events[-1]
        assert isinstance(event, QGraphicsSceneDragDropEvent)
        assert event.mimeData().text() == text
        assert event.source() is source
        assert event.pos().toPoint() == QPoint(15, 10)
        assert event.scenePos().toPoint() == QPoint(105, 65)
        assert event.dropAction() == (Qt.CopyAction if copy else Qt.MoveAction)
        assert source.text() == (text + " rest" if copy else " rest")


@pytest.mark.parametrize("dpr", (1, 2))
def test_graphics_item_receives_positioned_help_event_after_dwell(dpr):
    clock = [0.]
    received = []

    class Target(QGraphicsRectItem):
        def helpEvent(self, event):
            received.append(event)
            super().helpEvent(event)

    with offscreen(dpr=dpr, clock=lambda: clock[0]) as app:
        scene = QGraphicsScene(0, 0, 160, 100)
        target = Target(0, 0, 41, 31)
        target.setPos(20, 16)
        target.setToolTip("Item help")
        scene.addItem(target)
        view = QGraphicsView(scene)
        view.resize(180, 120)
        view.show()
        app.processEvents()
        point = view.mapFromScene(QPointF(27, 31)).toPoint()
        QTest.mouseMove(view.viewport(), point)
        clock[0] = .71
        app.processEvents()
        assert QToolTip.text() == "Item help"
        assert isinstance(received[0], QGraphicsSceneHelpEvent)
        assert received[0].scenePos().toPoint() == QPoint(27, 31)
        assert received[0].screenPos() == view.viewport().mapToGlobal(point)


@pytest.mark.parametrize("dpr", (1, 2))
def test_graphics_item_grabs_touch_gesture_in_viewport_coordinates(dpr):
    class Target(QGraphicsRectItem):
        def gestureEvent(self, event):
            gesture = event.gesture(Qt.TapGesture)
            received.append((gesture.position(), event.mapToGraphicsScene(gesture.hotSpot())))
            event.accept(gesture)

    with offscreen(dpr=dpr) as app:
        scene = QGraphicsScene(0, 0, 160, 100)
        target = Target(0, 0, 31, 22)
        target.setPos(25, 17)
        target.grabGesture(Qt.TapGesture)
        received = []
        scene.addItem(target)
        view = QGraphicsView(scene)
        view.resize(180, 120)
        view.show()
        app.processEvents()
        point = view.mapFromScene(QPointF(30, 25)).toPoint()
        viewport = view.viewport()
        device = QTest.createTouchDevice()
        QTest.touchEvent(viewport, device).press(1, point).commit()
        QTest.touchEvent(viewport, device).release(1, point).commit()
        assert len(received) == 1
        assert received[0][0].toPoint() == QPoint(5, 8)
        assert received[0][1].toPoint() == QPoint(30, 25)
