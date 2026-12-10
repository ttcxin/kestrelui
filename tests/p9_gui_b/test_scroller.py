"""Scroll negotiation, kinetic release, snapping, and overshoot."""

from itertools import product

import pytest

from kestrelui.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRectF, QSizeF, QStringListModel, Qt
from kestrelui.QtWidgets import QListView, QScroller, QScrollerProperties, QWidget
from kestrelui.QtGui import QScrollEvent
from kestrelui.test import QSignalSpy, QTest, offscreen


class Target(QWidget):
    def __init__(self, size, bounds, accept=True):
        super().__init__()
        self.viewport_size = size
        self.bounds = bounds
        self.position = QPointF(bounds.x(), bounds.y())
        self.samples = []
        self.prepare = []
        self.accept_scroll = accept

    def event(self, event):
        if event.type() == QEvent.ScrollPrepare:
            self.prepare.append(event.startPos())
            if self.accept_scroll:
                event.setViewportSize(self.viewport_size)
                event.setContentPosRange(self.bounds)
                event.setContentPos(self.position)
                event.accept()
            return True
        if event.type() == QEvent.Scroll:
            self.position = event.contentPos()
            self.samples.append((event.scrollState(), self.position, event.overshootDistance()))
            return True
        return super().event(event)


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("origin", ((0, 0), (10, 8), (-100, -60)))
@pytest.mark.parametrize("destination", ((80, 50), (180, 130), (-20, -60), (500, 260), (8, 77), (177, 4)))
@pytest.mark.parametrize("duration", (40, 180))
def test_scrollto_reports_exact_clipped_endpoint(dpr, origin, destination, duration):
    clock = [0.]
    with offscreen(clock=lambda: clock[0], dpr=dpr) as app:
        bounds = QRectF(*origin, 240, 185)
        target = Target(QSizeF(80, 90), bounds)
        scroller = QScroller.scroller(target)
        changes = QSignalSpy(scroller.stateChanged)
        to = QPointF(*destination)
        x = max(bounds.left(), min(to.x(), bounds.right()))
        y = max(bounds.top(), min(to.y(), bounds.bottom()))
        scroller.scrollTo(to, duration)
        assert target.prepare == [QPointF()]
        assert scroller.finalPosition() == QPointF(x, y)
        if target.position == QPointF(x, y):
            assert not changes
        else:
            assert scroller.state() == scroller.Scrolling
            clock[0] = duration / 2000
            app.processEvents()
            assert target.position != QPointF(x, y)
            clock[0] = duration / 1000 + .02
            app.processEvents()
            assert target.position == QPointF(x, y)
            assert scroller.velocity().isNull()
            assert [entry[0] for entry in changes] == [scroller.Scrolling, scroller.Inactive]
            states = [entry[0] for entry in target.samples]
            assert states[0] == QScrollEvent.ScrollStarted and states[-1] == QScrollEvent.ScrollFinished


@pytest.mark.parametrize("receiver", ("viewport", "list"))
@pytest.mark.parametrize("gesture", (QScroller.TouchGesture, QScroller.LeftMouseButtonGesture))
@pytest.mark.parametrize("dpr", (1, 2))
def test_1000_row_flick_drag_then_deceleration(receiver, gesture, dpr):
    clock = [0.]
    with offscreen(clock=lambda: clock[0], dpr=dpr) as app:
        view = QListView()
        view.setUniformItemSizes(True)
        view.setModel(QStringListModel([f"Row {i}" for i in range(1000)], view))
        view.resize(260, 460)
        view.show()
        app.processEvents()
        viewport = view.viewport()
        target = view if receiver == "list" else viewport
        QScroller.grabGesture(target, gesture)
        scroller = QScroller.scroller(target)
        spy = QSignalSpy(scroller.stateChanged)
        start, end = QPoint(60, 360), QPoint(60, 60)
        if gesture == scroller.TouchGesture:
            device = QTest.createTouchDevice()
            QTest.touchEvent(viewport, device).press(23, start).commit()
        else:
            QTest.mousePress(viewport, pos=start)
        assert scroller.state() == scroller.Pressed
        clock[0] = .1
        if gesture == scroller.TouchGesture:
            QTest.touchEvent(viewport, device).move(23, end).commit()
            QTest.touchEvent(viewport, device).release(23, end).commit()
        else:
            QTest.mouseMove(viewport, pos=end)
            QTest.mouseRelease(viewport, pos=end)
        bar = view.verticalScrollBar()
        assert bar.value() == 300
        assert scroller.state() == scroller.Scrolling
        for time in (.24, .38, .52, .66, 1.3):
            clock[0] = time
            app.processEvents()
        assert bar.value() > 300
        assert scroller.state() == scroller.Inactive
        assert len(QScroller.activeScrollers()) == 0
        assert [entry[0] for entry in spy] == [
            scroller.Pressed, scroller.Dragging, scroller.Scrolling, scroller.Inactive,
        ]
        scroller.scrollTo(QPointF(0, 715), 100)
        clock[0] += .2
        app.processEvents()
        assert bar.value() == 715
        QScroller.ungrabGesture(target)
        assert QScroller.grabbedGesture(target) == 0


@pytest.mark.parametrize("dimension", (Qt.Horizontal, Qt.Vertical))
@pytest.mark.parametrize("policy,scrollable", list(product(QScrollerProperties.OvershootPolicy, (True, False))))
def test_overshoot_policy_is_applied_per_axis_and_returns_to_bounds(dimension, policy, scrollable):
    clock = [0.]
    with offscreen(clock=lambda: clock[0]) as app:
        extent = 200 if scrollable else 0
        target = Target(QSizeF(100, 100), QRectF(0, 0, extent, extent))
        scroller = QScroller.scroller(target)
        props = scroller.scrollerProperties()
        metric = props.HorizontalOvershootPolicy if dimension == Qt.Horizontal else props.VerticalOvershootPolicy
        props.setScrollMetric(metric, policy)
        props.setScrollMetric(props.OvershootScrollTime, .16)
        scroller.setScrollerProperties(props)
        delta = QPointF(90, 0) if dimension == Qt.Horizontal else QPointF(0, 90)
        scroller.handleInput(scroller.InputPress, QPointF())
        clock[0] = .05
        scroller.handleInput(scroller.InputMove, delta)
        over = target.samples[-1][2]
        enabled = policy == props.OvershootAlwaysOn or (policy == props.OvershootWhenScrollable and scrollable)
        assert (not over.isNull()) == enabled
        scroller.handleInput(scroller.InputRelease, delta)
        clock[0] = 2.
        app.processEvents()
        assert scroller.state() == scroller.Inactive
        assert target.position.isNull()
        assert target.samples[-1][2].isNull()


@pytest.mark.parametrize("destination", (25, 75, 150, 235))
@pytest.mark.parametrize("axis", ("x", "y"))
def test_ensure_visible_scrolls_only_what_is_required(destination, axis):
    with offscreen() as app:
        target = Target(QSizeF(100, 100), QRectF(0, 0, 500, 500))
        scroller = QScroller.scroller(target)
        point = QPointF(destination, 0) if axis == "x" else QPointF(0, destination)
        scroller.ensureVisible(QRectF(point.x(), point.y(), 20, 20), 5, 5, 0)
        expected = max(0., destination + 25 - 100)
        assert getattr(target.position, axis)() == expected


@pytest.mark.parametrize("repeating", (True, False))
@pytest.mark.parametrize("curve", (QEasingCurve.Linear, QEasingCurve.OutQuad, QEasingCurve.OutCubic))
def test_snap_after_slow_release_and_curve_setting(repeating, curve):
    clock = [0.]
    with offscreen(clock=lambda: clock[0]) as app:
        target = Target(QSizeF(100, 100), QRectF(0, 0, 400, 400))
        scroller = QScroller.scroller(target)
        props = QScrollerProperties()
        props.setScrollMetric(props.ScrollingCurve, QEasingCurve(curve))
        signals = QSignalSpy(scroller.scrollerPropertiesChanged)
        scroller.setScrollerProperties(props)
        scroller.setScrollerProperties(props)
        assert len(signals) == (0 if curve == QEasingCurve.OutQuad else 1)
        if repeating:
            scroller.setSnapPositionsY(0, 50)
        else:
            scroller.setSnapPositionsY([50, 100])
        scroller.handleInput(scroller.InputPress, QPointF(0, 90))
        clock[0] = .1
        scroller.handleInput(scroller.InputMove, QPointF(0, 13))
        clock[0] = .38
        scroller.handleInput(scroller.InputRelease, QPointF(0, 13))
        assert scroller.finalPosition().y() == 100
        clock[0] += .35
        app.processEvents()
        assert target.position.y() == 100


def test_rejected_prepare_keeps_scroller_inactive():
    with offscreen():
        target = Target(QSizeF(100, 100), QRectF(0, 0, 400, 400), accept=False)
        scroller = QScroller.scroller(target)
        scroller.scrollTo(QPointF(50, 50))
        assert scroller.state() == scroller.Inactive
        assert not target.samples
