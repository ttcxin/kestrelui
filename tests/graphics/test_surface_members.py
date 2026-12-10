"""Graphics View compatibility exercised through ownership, rendering and input."""

import pytest

from kestrelui.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from kestrelui.QtGui import QColor, QImage, QPainter, QTransform
from kestrelui.QtWidgets import QAction, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QGraphicsWidget
from kestrelui.platform.base import WheelEvent
from kestrelui.test import QSignalSpy, QTest


@pytest.mark.parametrize("margins", [(0, 0, 0, 0), (2, 14, 3, 6), (5, 19, 7, 4), (9.5, 22, 1, 3)])
@pytest.mark.parametrize("size", [(1, 1), (24, 38), (60, 30), (240, 136), (32.5, 15.5)])
@pytest.mark.parametrize("position", [(0, 0), (-8, 80), (72, 3), (10.5, -20), (-100, -70), (65, 2)])
def test_window_frame_margins_track_geometry(app, margins, size, position):
    widget = QGraphicsWidget(None, Qt.Window)
    widget.setGeometry(*position, *size)
    widget.setWindowFrameMargins(*margins)
    left, top, right, bottom = margins
    width, height = size
    expected = QRectF(-left, -top, width + left + right, height + top + bottom)
    assert widget.getWindowFrameMargins() == margins
    assert widget.windowFrameRect() == expected
    assert widget.windowFrameGeometry() == expected.translated(*position)
    assert widget.boundingRect() == expected
    assert widget.rect() == QRectF(0, 0, width, height)
    widget.unsetWindowFrameMargins()
    assert widget.getWindowFrameMargins() != margins


@pytest.mark.parametrize("rect", [(0, 0, 8, 4), (3, 5, 13, 7), (-20, -13, 12, 6), (0.5, -1.5, 6.5, 23.5)])
@pytest.mark.parametrize("scale", [(1, 1), (2, 3), (0.5, 2), (-2, 1), (1, -1), (2, 0.5), (1.5, 1.5)])
@pytest.mark.parametrize("angle", [0, 30, 90, 180, -45])
def test_bounding_region_projects_item_bounds(rect, scale, angle):
    item = QGraphicsRectItem(*rect)
    item.setPen(Qt.NoPen)
    item.setBoundingRegionGranularity(0)
    transform = QTransform().translate(4, -5).rotate(angle).scale(*scale)
    bounds = transform.mapRect(item.boundingRect()).toAlignedRect()
    assert item.boundingRegion(transform).boundingRect() == bounds
    assert item.boundingRegionGranularity() == 0
    item.setBoundingRegionGranularity(-1)
    assert item.boundingRegionGranularity() == 0


@pytest.mark.parametrize("count", [1, 2, 3, 5, 8, 12, 19])
@pytest.mark.parametrize("removal", [None, 0, -1, 1, 2])
def test_advance_is_two_phase_and_removal_safe(count, removal):
    trace = []

    class Item(QGraphicsRectItem):
        def __init__(self, number):
            super().__init__(number, 0, 1, 1)
            self.number = number

        def advance(self, phase):
            trace.append((self.number, phase))
            if self.number == 0 and phase == 0 and removal is not None and -count <= removal < count:
                scene.removeItem(items[removal])

    scene = QGraphicsScene()
    items = [Item(index) for index in range(count)]
    for item in items:
        scene.addItem(item)
    scene.advance()
    removed = removal % count if removal is not None and -count <= removal < count else None
    before = [(i, 0) for i in range(count) if i != removed or i == 0]
    after = [(i, 1) for i in range(count) if i != removed]
    assert trace == before + after


@pytest.mark.parametrize("modality", [QGraphicsWidget.NonModal, QGraphicsWidget.PanelModal,
                                     QGraphicsWidget.SceneModal])
@pytest.mark.parametrize("relationship", ["sibling", "unrelated", "parent", "child"])
def test_panel_modality_applies_to_its_interaction_scope(app, modality, relationship):
    scene = QGraphicsScene()
    parent = QGraphicsWidget()
    scene.addItem(parent)
    modal = QGraphicsWidget(parent, Qt.Window)
    modal.resize(60, 40)
    if relationship == "parent":
        target = parent
    else:
        target = QGraphicsWidget(modal if relationship == "child" else parent if relationship == "sibling" else None)
        if relationship == "unrelated":
            scene.addItem(target)
    target.setFocusPolicy(Qt.StrongFocus)
    target.setFocus()
    modal.setPanelModality(modality)
    blocked = (modality == modal.SceneModal and relationship != "child"
               or modality == modal.PanelModal and relationship in ("parent", "sibling"))
    assert target.isBlockedByModalPanel() == (blocked, modal if blocked else None)
    assert (scene.focusItem() is target) == (not blocked)
    modal.hide()
    target.setFocus()
    assert scene.focusItem() is (None if relationship == "child" else target)
    if relationship == "child":
        modal.show()
        target.setFocus()
        assert scene.focusItem() is target


@pytest.mark.parametrize("chain_length", range(1, 11))
def test_focus_proxy_chain_reports_focus_and_rejects_cycles(app, chain_length):
    scene = QGraphicsScene()
    chain = [QGraphicsWidget() for _ in range(chain_length + 1)]
    for widget in chain:
        scene.addItem(widget)
    for source, proxy in zip(chain, chain[1:]):
        source.setFocusProxy(proxy)
    chain[-1].setFocusProxy(chain[0])
    assert chain[-1].focusProxy() is None
    chain[-1].setFocusPolicy(Qt.StrongFocus)
    spy = QSignalSpy(scene.focusItemChanged)
    chain[0].setFocus()
    assert all(widget.hasFocus() for widget in chain)
    assert scene.focusItem() is chain[-1]
    assert spy == [[chain[-1], None, Qt.OtherFocusReason]]
    chain[0].clearFocus()
    assert scene.focusItem() is None


@pytest.mark.parametrize("key", [Qt.Key_A, Qt.Key_Z, Qt.Key_F2, Qt.Key_Right])
@pytest.mark.parametrize("modifiers", [Qt.NoModifier, Qt.ShiftModifier, Qt.ControlModifier])
def test_view_dispatches_scene_key_and_ime_overrides(app, key, modifiers):
    seen = []

    class Scene(QGraphicsScene):
        def keyPressEvent(self, event):
            seen.append(("press", event.key(), event.modifiers()))
            event.accept()

        def keyReleaseEvent(self, event):
            seen.append(("release", event.key(), event.modifiers()))
            event.accept()

        def inputMethodEvent(self, event):
            if event.commitString():
                seen.append(("input", event.commitString()))
            super().inputMethodEvent(event)

        def inputMethodQuery(self, query):
            seen.append(("query", query))
            return super().inputMethodQuery(query)

    from kestrelui.QtWidgets import QGraphicsTextItem

    scene = Scene()
    text = QGraphicsTextItem()
    text.setTextInteractionFlags(Qt.TextEditorInteraction)
    scene.addItem(text)
    view = QGraphicsView(scene)
    view.show()
    view.setFocus()
    text.setFocus()
    app.processEvents()
    seen.clear()
    QTest.keyClick(view, key, modifiers)
    QTest.inputMethod(view, commit="界")
    assert ("press", key, modifiers) in seen
    assert ("release", key, modifiers) in seen
    assert ("input", "界") in seen
    assert text.toPlainText() == "界"
    assert view.inputMethodQuery(Qt.ImSurroundingText) == "界"
    assert ("query", Qt.ImSurroundingText) in seen


def test_scene_wheel_context_and_focus_dispatch(app):
    calls = []

    class Scene(QGraphicsScene):
        def wheelEvent(self, event):
            calls.append(("wheel", event.delta(), event.orientation()))
            event.accept()

        def contextMenuEvent(self, event):
            calls.append(("menu", event.scenePos()))
            event.accept()

        def focusInEvent(self, event):
            calls.append(("in", event.reason()))
            super().focusInEvent(event)

        def focusOutEvent(self, event):
            calls.append(("out", event.reason()))
            super().focusOutEvent(event)

    from kestrelui.QtGui import QContextMenuEvent

    scene = Scene(0, 0, 160, 100)
    view = QGraphicsView(scene)
    view.show()
    view.setFocus()
    app.processEvents()
    viewport = view.viewport()
    point = QPoint(40, 30)
    raw = viewport.mapTo(view, point)
    app._platform.inject(WheelEvent(view.winId(), raw.x(), raw.y(), 0, 1, False, False, Qt.NoModifier))
    app.processEvents()
    app.sendEvent(viewport, QContextMenuEvent(QContextMenuEvent.Mouse, point, viewport.mapToGlobal(point)))
    view.clearFocus()
    assert any(call[0] == "in" for call in calls)
    assert any(call[0] == "out" for call in calls)
    assert ("wheel", 120, Qt.Vertical) in calls
    assert ("menu", view.mapToScene(point)) in calls


def test_window_virtual_callbacks_run_during_view_painting_and_visibility(app):
    received = []

    class Window(QGraphicsWidget):
        def initStyleOption(self, option):
            received.append("style")
            super().initStyleOption(option)

        def paintWindowFrame(self, painter, option, widget=None):
            received.append("frame")
            super().paintWindowFrame(painter, option, widget)

        def polishEvent(self):
            received.append("polish")
            super().polishEvent()

        def hideEvent(self, event):
            received.append("hide")
            super().hideEvent(event)

        def closeEvent(self, event):
            received.append("close")
            super().closeEvent(event)

    scene = QGraphicsScene(0, 0, 120, 90)
    widget = Window(None, Qt.Window)
    widget.setGeometry(20, 40, 80, 36)
    widget.setWindowTitle("Notebook")
    widget.setAutoFillBackground(True)
    scene.addItem(widget)
    image = QImage(120, 90, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        scene.render(painter)
    assert image.pixelColor(25, 23).alpha() > 0
    assert {"style", "frame", "polish"} <= set(received)
    assert widget.close() and not widget.isVisible()
    assert received[-2:] == ["close", "hide"]


@pytest.mark.parametrize("context", [Qt.WidgetShortcut, Qt.WidgetWithChildrenShortcut,
                                     Qt.WindowShortcut, Qt.ApplicationShortcut])
def test_action_shortcut_follows_graphics_widget_association(app, context):
    scene = QGraphicsScene()
    widget = QGraphicsWidget()
    widget.resize(90, 50)
    widget.setFocusPolicy(Qt.StrongFocus)
    scene.addItem(widget)
    action = QAction("Raise", widget)
    action.setShortcut("Ctrl+G")
    action.setShortcutContext(context)
    widget.addAction(action)
    assert action.associatedGraphicsWidgets() == [widget]
    view = QGraphicsView(scene)
    view.show()
    view.setFocus()
    widget.setFocus()
    app.processEvents()
    spy = QSignalSpy(action.triggered)
    QTest.keyClick(view, Qt.Key_G, Qt.ControlModifier)
    assert spy == [[False]]
    widget.removeAction(action)
    QTest.keyClick(view, Qt.Key_G, Qt.ControlModifier)
    assert spy == [[False]] and action.associatedGraphicsWidgets() == []


@pytest.mark.parametrize("threshold", [0, 5, 10, 15, 20])
@pytest.mark.parametrize("size", [3, 5, 8, 12, 20])
def test_minimum_render_size_culls_paint_only(threshold, size):
    scene = QGraphicsScene(0, 0, 40, 40)
    item = scene.addRect(3, 3, size, size, Qt.NoPen, QColor("#307acf"))
    scene.setMinimumRenderSize(threshold)
    image = QImage(40, 40, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        scene.render(painter)
    assert bool(image.pixelColor(4, 4).alpha()) == (size >= threshold)
    assert scene.items(QPointF(4, 4)) == [item]


def test_drag_requests_reach_scene_then_item_through_platform(app):
    from kestrelui.QtCore import QMimeData
    from kestrelui.platform.base import ExternalDropEvent

    calls = []

    class Item(QGraphicsRectItem):
        def dragEnterEvent(self, event):
            calls.append(("item enter", event.mimeData().text(), event.pos()))
            event.acceptProposedAction()

        def dropEvent(self, event):
            calls.append(("item drop", event.mimeData().text(), event.pos()))
            event.acceptProposedAction()

    class Scene(QGraphicsScene):
        def dragEnterEvent(self, event):
            calls.append(("scene enter", event.mimeData().text(), event.scenePos()))
            super().dragEnterEvent(event)

        def dropEvent(self, event):
            calls.append(("scene drop", event.mimeData().text(), event.scenePos()))
            super().dropEvent(event)

    scene = Scene(0, 0, 160, 100)
    item = Item(0, 0, 50, 40)
    item.setPos(30, 25)
    item.setAcceptDrops(True)
    scene.addItem(item)
    view = QGraphicsView(scene)
    view.show()
    app.processEvents()
    point = view.mapFromScene(45, 40).toPoint()
    raw = view.viewport().mapTo(view, point)
    mime = QMimeData()
    mime.setText("observation")
    app._platform.inject(ExternalDropEvent(view.winId(), raw.x(), raw.y(), mime))
    app.processEvents()
    assert calls == [
        ("scene enter", "observation", QPointF(45, 40)),
        ("item enter", "observation", QPointF(15, 15)),
        ("scene drop", "observation", QPointF(45, 40)),
        ("item drop", "observation", QPointF(15, 15)),
    ]
