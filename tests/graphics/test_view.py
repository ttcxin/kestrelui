"""Graphics View event delivery, cache behavior, and region culling."""

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, setAnimationsEnabled
from kestrelui.QtGui import QColor, QTransform
from kestrelui.QtWidgets import QGraphicsItem, QGraphicsObject, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QLineEdit
from kestrelui.test import QSignalSpy, QTest


def show_view(app, scene, size=(320, 220)):
    view = QGraphicsView(scene)
    view.resize(*size)
    view.show()
    view.centerOn(100, 70)
    app.processEvents()
    return view


def viewport_pos(view, x, y):
    return view.mapFromScene(x, y).toPoint()


@pytest.mark.parametrize("delta", [(20, 12), (40, 0), (0, 28), (-22, -8)])
@pytest.mark.parametrize("clamp", [False, True])
def test_scaled_drag_allows_position_change_adjustment(app, delta, clamp):
    class Item(QGraphicsRectItem):
        changes = []

        def itemChange(self, change, value):
            if change == self.ItemPositionChange:
                self.changes.append(value)
                if clamp:
                    return QPointF(max(-3, min(6, value.x())), value.y())
            return value

    scene = QGraphicsScene(0, 0, 640, 480)
    item = Item(60, 50, 45, 25)
    item.setFlags(item.ItemIsMovable | item.ItemIsSelectable | item.ItemSendsGeometryChanges)
    scene.addItem(item)
    view = show_view(app, scene)
    view.scale(2, 2)
    view.centerOn(100, 70)
    start = viewport_pos(view, 66, 59)
    end = start + QPoint(*delta)
    QTest.mousePress(view.viewport(), pos=start)
    assert scene.mouseGrabberItem() is item
    QTest.mouseMove(view.viewport(), end)
    QTest.mouseRelease(view.viewport(), pos=end)
    dx, dy = delta[0] / 2, delta[1] / 2
    assert item.changes == [QPointF(dx, dy)]
    assert item.pos() == QPointF(max(-3, min(6, dx)) if clamp else dx, dy)
    assert item.isSelected() and scene.mouseGrabberItem() is None


def test_ctrl_click_toggles_without_clearing_other_selection(app):
    scene = QGraphicsScene(0, 0, 300, 180)
    items = [scene.addRect(x, 10, 25, 25) for x in (10, 50, 100)]
    for item in items:
        item.setFlag(item.ItemIsSelectable)
    a, b, c = items
    view = show_view(app, scene)
    changed = QSignalSpy(scene.selectionChanged)
    QTest.mouseClick(view.viewport(), pos=viewport_pos(view, 20, 20))
    QTest.mouseClick(view.viewport(), modifier=Qt.ControlModifier, pos=viewport_pos(view, 62, 20))
    assert set(scene.selectedItems()) == {a, b}
    QTest.mouseClick(view.viewport(), modifier=Qt.ControlModifier, pos=viewport_pos(view, 20, 20))
    assert scene.selectedItems() == [b]
    QTest.mouseClick(view.viewport(), pos=viewport_pos(view, 112, 20))
    assert scene.selectedItems() == [c] and len(changed) == 4


@pytest.mark.parametrize("mode", [Qt.ContainsItemShape, Qt.IntersectsItemShape,
                                  Qt.ContainsItemBoundingRect, Qt.IntersectsItemBoundingRect])
def test_rubber_band_selection_and_reset_signal(app, mode):
    scene = QGraphicsScene(0, 0, 310, 200)
    inside = scene.addRect(50, 50, 20, 20)
    partial = scene.addRect(95, 70, 20, 20)
    outside = scene.addRect(145, 90, 20, 20)
    for item in (inside, partial, outside):
        item.setFlag(item.ItemIsSelectable)
    view = show_view(app, scene)
    view.setDragMode(view.RubberBandDrag)
    view.setRubberBandSelectionMode(mode)
    rubber = QSignalSpy(view.rubberBandChanged)
    QTest.mousePress(view.viewport(), pos=viewport_pos(view, 30, 37))
    QTest.mouseMove(view.viewport(), viewport_pos(view, 102, 84))
    assert view.rubberBandRect().isValid()
    expected = {inside, partial} if mode & 1 else {inside}
    assert set(scene.selectedItems()) == expected
    QTest.mouseRelease(view.viewport(), pos=viewport_pos(view, 102, 84))
    assert view.rubberBandRect().isNull()
    assert len(rubber) == 2 and rubber[-1][0].isNull()


def test_hover_and_scene_filter_deliver_to_visible_targets(app):
    class Item(QGraphicsRectItem):
        def __init__(self, *args):
            super().__init__(*args)
            self.events = []

        def hoverEnterEvent(self, event):
            self.events.append((event.type(), event.pos()))

        def hoverMoveEvent(self, event):
            self.events.append((event.type(), event.pos()))

        def hoverLeaveEvent(self, event):
            self.events.append((event.type(), event.pos()))

        def sceneEventFilter(self, watched, event):
            if event.type() == QEvent.GraphicsSceneMousePress:
                self.events.append((event.type(), event.buttonDownPos(Qt.LeftButton)))
                return True
            return False

    scene = QGraphicsScene(0, 0, 300, 180)
    target, filter_ = Item(0, 0, 30, 30), Item(190, 80, 25, 25)
    target.setPos(20, 30)
    target.setFlag(target.ItemIsSelectable)
    target.setAcceptHoverEvents(True)
    target.setToolTip("Node")
    target.setCursor(Qt.PointingHandCursor)
    scene.addItem(target)
    scene.addItem(filter_)
    target.installSceneEventFilter(filter_)
    view = show_view(app, scene)
    QTest.mouseMove(view.viewport(), viewport_pos(view, 35, 45))
    assert view.viewport().cursor().shape() == Qt.PointingHandCursor
    from kestrelui.gui import QHelpEvent
    from kestrelui.widgets import QToolTip

    point = viewport_pos(view, 35, 45)
    help_event = QHelpEvent(QEvent.ToolTip, point, view.viewport().mapToGlobal(point))
    assert app.sendEvent(view.viewport(), help_event)
    assert QToolTip.text() == "Node"
    QToolTip.hideText()
    assert target.events[:2] == [(QEvent.GraphicsSceneHoverEnter, QPointF(15, 15)),
                                (QEvent.GraphicsSceneHoverMove, QPointF(15, 15))]
    QTest.mouseClick(view.viewport(), pos=viewport_pos(view, 35, 45))
    assert not target.isSelected()
    assert filter_.events == [(QEvent.GraphicsSceneMousePress, QPointF(15, 15))]
    QTest.mouseMove(view.viewport(), viewport_pos(view, 90, 45))
    assert target.events[-1][0] == QEvent.GraphicsSceneHoverLeave
    assert not view.viewport().toolTip()


@pytest.mark.parametrize("text", ["Diagram", "张三", "Tree 🌳", "Línea"])
@pytest.mark.parametrize("proxy", [False, True])
def test_qtest_keyboard_edits_document_or_embedded_line_edit(app, text, proxy):
    scene = QGraphicsScene(0, 0, 320, 220)
    if proxy:
        control = QLineEdit()
        item = scene.addWidget(control)
        read = control.text
        assert control.graphicsProxyWidget() is item
        assert control.windowHandle() is None
    else:
        item = scene.addText("")
        item.setTextWidth(100)
        item.setTextInteractionFlags(Qt.TextEditorInteraction)
        read = item.toPlainText
    item.setPos(20, 25)
    view = show_view(app, scene)
    QTest.mouseClick(view.viewport(), pos=viewport_pos(view, 25, 30))
    assert scene.focusItem() is item
    QTest.keyClicks(view, text)
    assert read() == text
    QTest.keyClick(view, Qt.Key_Backspace)
    assert read() == text[:-1]


@pytest.mark.parametrize("mode", [QGraphicsView.FullViewportUpdate, QGraphicsView.MinimalViewportUpdate,
                                  QGraphicsView.BoundingRectViewportUpdate, QGraphicsView.NoViewportUpdate])
def test_scene_damage_culls_unexposed_items(app, mode):
    class Item(QGraphicsRectItem):
        paints = 0

        def paint(self, painter, option, widget=None):
            self.paints += 1
            super().paint(painter, option, widget)

    scene = QGraphicsScene(0, 0, 400, 280)
    near, far, outside = (Item(x, y, 15, 15) for x, y in ((10, 10), (80, 90), (380, 260)))
    for item in (near, far, outside):
        scene.addItem(item)
    view = show_view(app, scene, (240, 160))
    assert near.paints and far.paints and not outside.paints
    for item in (near, far, outside):
        item.paints = 0
    view.setViewportUpdateMode(mode)
    near.update()
    app.processEvents()
    assert bool(far.paints) == (mode == view.FullViewportUpdate)
    assert bool(near.paints) == (mode != view.NoViewportUpdate)
    assert not outside.paints


@pytest.mark.parametrize("mode,paints", [(QGraphicsItem.NoCache, 2),
                                        (QGraphicsItem.ItemCoordinateCache, 1),
                                        (QGraphicsItem.DeviceCoordinateCache, 1)])
def test_item_caches_reuse_rasters_and_invalidate_on_update(app, mode, paints):
    class Item(QGraphicsRectItem):
        count = 0

        def paint(self, painter, option, widget=None):
            self.count += 1
            super().paint(painter, option, widget)

    scene = QGraphicsScene(0, 0, 300, 200)
    item = Item(15, 15, 25, 25)
    item.setBrush(Qt.red)
    item.setCacheMode(mode)
    scene.addItem(item)
    view = show_view(app, scene, (300, 200))
    item.count = 0
    item._cache_image = None
    image = view.viewport().grab().toImage()
    point = viewport_pos(view, 22, 22)
    dpr = view.devicePixelRatio()
    assert image.pixelColor(int(point.x()*dpr), int(point.y()*dpr)) == QColor(Qt.red)
    view.viewport().grab()
    assert item.count == paints
    item.update()
    view.viewport().grab()
    assert item.count == paints + 1
    item.setTransform(QTransform().scale(1.1, 1.1))
    view.viewport().grab()
    assert item.count == paints + 2


def test_background_cache_is_invalidated_independently(app):
    class Scene(QGraphicsScene):
        count = 0

        def drawBackground(self, painter, rect):
            self.count += 1
            painter.fillRect(rect, Qt.blue)

    scene = Scene(0, 0, 300, 200)
    item = scene.addRect(20, 20, 30, 30)
    view = show_view(app, scene)
    view.setCacheMode(view.CacheBackground)
    view.viewport().grab()
    count = scene.count
    item.update()
    view.viewport().grab()
    assert scene.count == count
    view.invalidateScene(QRectF(1, 1, 40, 40), scene.BackgroundLayer)
    view.viewport().grab()
    assert scene.count == count + 1


def test_item_ignoring_transform_stays_device_sized(app):
    scene = QGraphicsScene(0, 0, 310, 200)
    item = scene.addRect(0, 0, 20, 20)
    item.setPos(30, 30)
    item.setFlag(item.ItemIgnoresTransformations)
    view = show_view(app, scene)
    view.scale(2, 2)
    view.centerOn(100, 70)
    anchor = viewport_pos(view, 30, 30)
    assert view.itemAt(anchor + QPoint(10, 10)) is item
    assert view.itemAt(anchor + QPoint(30, 10)) is None


def test_property_animation_drives_pos_and_x_notifications(app):
    class Item(QGraphicsObject):
        pass

    item = Item()
    seen = []
    item.xChanged.connect(lambda: seen.append(item.x()))
    motion = QPropertyAnimation(item, b"pos")
    motion.setStartValue(QPointF(0, 0))
    motion.setEndValue(QPointF(100, 0))
    motion.setDuration(200)
    from kestrelui.core.animation import _AnimationDriver

    seconds = 0.
    driver = _AnimationDriver.instance()
    driver.setClock(lambda: seconds)
    setAnimationsEnabled(True)
    try:
        motion.start()
        for time in range(0, 201, 20):
            seconds = time / 1000
            driver._tick()
    finally:
        setAnimationsEnabled(False)
        driver.setClock(None)
    assert item.pos() == QPointF(100, 0)
    assert len(seen) == 10 and sorted(seen) == seen
    assert item.property(b"pos") == item.pos()


def test_item_painter_transform_and_clip_do_not_leak_to_next_item(app):
    class Transformed(QGraphicsRectItem):
        def paint(self, painter, option, widget=None):
            painter.translate(21, 0)
            painter.setClipRect(QRectF(0, 0, 35, 35))
            super().paint(painter, option, widget)

    scene = QGraphicsScene(0, 0, 140, 100)
    scene.setBackgroundBrush(Qt.white)
    item = Transformed(2, 2, 30, 30)
    item.setBrush(Qt.red)
    scene.addItem(item)
    scene.addRect(80, 30, 20, 20, Qt.NoPen, Qt.blue)
    view = show_view(app, scene, (140, 100))
    view.centerOn(0, 0)
    image = view.viewport().grab().toImage()
    dpr = image.devicePixelRatio()

    def pixel(x, y):
        point = viewport_pos(view, x, y)
        return image.pixelColor(round(point.x()*dpr), round(point.y()*dpr))

    assert pixel(5, 5) == QColor(Qt.white)
    assert pixel(25, 5) == QColor(Qt.red)
    assert pixel(90, 40) == QColor(Qt.blue)


def test_dragging_back_to_press_origin_restores_position(app):
    scene = QGraphicsScene(0, 0, 300, 200)
    item = scene.addRect(50, 50, 25, 25)
    item.setFlag(item.ItemIsMovable)
    view = show_view(app, scene)
    point = viewport_pos(view, 60, 60)
    QTest.mousePress(view.viewport(), pos=point)
    QTest.mouseMove(view.viewport(), point + QPoint(35, 26))
    assert item.pos() == QPointF(35, 26)
    QTest.mouseMove(view.viewport(), point)
    QTest.mouseRelease(view.viewport(), pos=point)
    assert item.pos() == QPointF()


def test_ctrl_rubber_band_preserves_original_selection(app):
    scene = QGraphicsScene(0, 0, 290, 190)
    original = scene.addRect(140, 55, 18, 18)
    temporary = scene.addRect(70, 55, 16, 16)
    for item in (original, temporary):
        item.setFlag(item.ItemIsSelectable)
    original.setSelected(True)
    view = show_view(app, scene)
    view.setDragMode(view.RubberBandDrag)
    QTest.mousePress(view.viewport(), modifier=Qt.ControlModifier, pos=viewport_pos(view, 40, 35))
    QTest.mouseMove(view.viewport(), viewport_pos(view, 86, 72))
    assert set(scene.selectedItems()) == {original, temporary}
    QTest.mouseMove(view.viewport(), viewport_pos(view, 60, 72))
    QTest.mouseRelease(view.viewport(), pos=viewport_pos(view, 60, 72))
    assert scene.selectedItems() == [original]


def test_view_can_disable_the_painters_default_text_hint(app):
    from kestrelui.QtGui import QPainter

    class HintProbe(QGraphicsRectItem):
        def paint(self, painter, option, widget=None):
            self.observed = painter.renderHints()

    scene = QGraphicsScene(0, 0, 80, 60)
    item = HintProbe(10, 10, 20, 20)
    scene.addItem(item)
    view = show_view(app, scene, (100, 80))
    assert item.observed == QPainter.TextAntialiasing
    view.setRenderHint(QPainter.TextAntialiasing, False)
    view.setRenderHint(QPainter.Antialiasing)
    app.processEvents()
    assert item.observed == QPainter.Antialiasing
