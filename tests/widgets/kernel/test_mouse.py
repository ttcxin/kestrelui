import pytest

from kestrelui.core import QEvent, QPoint, QPointF, Qt
from kestrelui.gui import QCursor
from kestrelui.platform.base import MouseMoveEvent, WheelEvent, WindowEvent, WindowEventKind
from kestrelui.test import QTest
from kestrelui.widgets import QWidget


class MouseRecorder(QWidget):
    def __init__(self, parent=None, *, accept=True, name=None, trace=None):
        super().__init__(parent)
        self.accepts = accept
        self.events = []
        self.name = name
        self.trace = trace

    def event(self, event):
        if event.type() in (QEvent.Enter, QEvent.Leave) and self.trace is not None:
            self.trace.append((self.name, event.type()))
            assert self.underMouse() == (event.type() == QEvent.Enter)
        if event.type() in (QEvent.HoverEnter, QEvent.HoverLeave, QEvent.HoverMove):
            self.events.append(event)
        return super().event(event)

    def record(self, event):
        self.events.append(event)
        event.setAccepted(self.accepts)

    mouseMoveEvent = mousePressEvent = mouseReleaseEvent = mouseDoubleClickEvent = record
    wheelEvent = contextMenuEvent = record


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("outside", [QPoint(-40, 5), QPoint(20, 200), QPoint(150, 10)])
def test_grab_outside_window(offscreen, explicit, outside):
    window = QWidget()
    window.setGeometry(30, 40, 100, 100)
    child = MouseRecorder(window)
    child.setGeometry(10, 15, 40, 50)
    window.show()
    if explicit:
        child.grabMouse(Qt.CrossCursor)
    QTest.mousePress(child)
    assert QWidget.mouseGrabber() is child
    QTest.mouseMove(window, outside)
    QTest.mouseRelease(window, pos=outside)
    assert [event.type() for event in child.events] == [
        QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease]
    assert child.events[-1].pos() == outside - child.pos()
    if explicit:
        assert QCursor(Qt.CrossCursor).shape() == offscreen.overrideCursor().shape()
        child.releaseMouse()
    assert QWidget.mouseGrabber() is None


@pytest.mark.parametrize("stop", [False, True])
@pytest.mark.parametrize("disabled", [False, True])
@pytest.mark.parametrize("offset", [(2, 4), (20, 10), (40, 19)])
def test_mouse_propagation(offscreen, stop, disabled, offset):
    root = MouseRecorder()
    root.setGeometry(50, 60, 100, 100)
    child = MouseRecorder(root, accept=False)
    child.setGeometry(*offset, 20, 20)
    child.setDisabled(disabled)
    child.setAttribute(Qt.WA_NoMousePropagation, stop)
    root.show()
    QTest.mousePress(child, pos=QPoint(2, 3))
    assert bool(child.events) is not disabled
    assert bool(root.events) == (not stop and not disabled)
    if root.events:
        assert root.events[0].pos() == QPoint(offset[0] + 2, offset[1] + 3)
        assert root.events[0].globalPos() == root.mapToGlobal(root.events[0].pos())
        assert QWidget.mouseGrabber() is root


@pytest.mark.parametrize("seconds", [0, 0.39, 0.41, 1.0])
@pytest.mark.parametrize("distance", [0, 7, 9])
@pytest.mark.parametrize("button", [Qt.LeftButton, Qt.MiddleButton])
def test_double_click_policy(offscreen, seconds, distance, button):
    now = [12.0]
    offscreen._clock = lambda: now[0]
    root = MouseRecorder()
    root.resize(80, 60)
    root.show()
    QTest.mouseClick(root, button, pos=QPoint(10, 15))
    now[0] += seconds
    QTest.mouseClick(root, button, pos=QPoint(10 + distance, 15))
    second = QEvent.MouseButtonDblClick if seconds <= 0.4 and distance <= 8 else QEvent.MouseButtonPress
    assert [event.type() for event in root.events] == [QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                                                       second, QEvent.MouseButtonRelease]


@pytest.mark.parametrize("native_leave", [False, True])
@pytest.mark.parametrize("hover", [False, True])
def test_enter_leave_order(offscreen, native_leave, hover):
    trace = []
    root = MouseRecorder(name="window", trace=trace)
    root.resize(100, 100)
    outer = MouseRecorder(root, name="outer", trace=trace)
    outer.setGeometry(5, 5, 60, 60)
    inner = MouseRecorder(outer, name="inner", trace=trace)
    inner.setGeometry(5, 5, 20, 20)
    inner.setAttribute(Qt.WA_Hover, hover)
    root.show()
    QTest.mouseMove(inner)
    QTest.mouseMove(inner, QPoint(4, 4))
    if native_leave:
        offscreen._platform.inject(WindowEvent(root.winId(), WindowEventKind.LEAVE))
        offscreen.processEvents()
    else:
        QTest.mouseMove(root, QPoint(-2, -2))
    assert trace == [
        ("window", QEvent.Enter), ("outer", QEvent.Enter), ("inner", QEvent.Enter),
        ("inner", QEvent.Leave), ("outer", QEvent.Leave), ("window", QEvent.Leave),
    ]
    assert [ev.type() for ev in inner.events] == (
        [QEvent.HoverEnter, QEvent.HoverMove, QEvent.HoverLeave] if hover else [])


@pytest.mark.parametrize("delta", [-2, -1, 0.25, 0.5, 1, 2])
@pytest.mark.parametrize("precise", [False, True])
def test_wheel_goes_to_pointer(offscreen, delta, precise):
    root = MouseRecorder()
    root.resize(100, 100)
    child = MouseRecorder(root, accept=False)
    child.setGeometry(10, 20, 30, 40)
    root.show()
    root.grabMouse()
    offscreen._platform.inject(WheelEvent(root.winId(), 15, 22, 0, delta, precise, True, Qt.ShiftModifier))
    offscreen.processEvents()
    assert child.events[0].pos() == QPoint(5, 2)
    assert root.events[0].pos() == QPoint(15, 22)
    for event in (child.events[0], root.events[0]):
        assert event.angleDelta() == QPoint(0, round(delta * 120))
        assert event.pixelDelta() == QPoint(0, round(delta) if precise else 0)
        assert event.inverted()
        assert event.modifiers() == Qt.ShiftModifier


@pytest.mark.parametrize("policy", [Qt.NoContextMenu, Qt.DefaultContextMenu, Qt.CustomContextMenu,
                                   Qt.PreventContextMenu])
def test_context_menu_policy(offscreen, policy):
    root = MouseRecorder()
    child = MouseRecorder(root, accept=False)
    child.setContextMenuPolicy(policy)
    child.move(12, 13)
    signals = []
    child.customContextMenuRequested.connect(signals.append)
    root.show()
    QTest.mouseClick(child, Qt.RightButton, pos=QPoint(3, 7))
    assert child.events[0].type() == QEvent.MouseButtonPress
    assert root.events[1].type() == QEvent.MouseButtonRelease
    assert signals == ([QPoint(3, 7)] if policy == Qt.CustomContextMenu else [])
    assert any(ev.type() == QEvent.ContextMenu for ev in root.events) == (
        policy in (Qt.NoContextMenu, Qt.DefaultContextMenu))


def test_cursor_inheritance_and_overrides(offscreen):
    root = QWidget()
    child = QWidget(root)
    root.show()
    root.setCursor(Qt.IBeamCursor)
    QTest.mouseMove(child)
    assert child.underMouse()
    assert offscreen._platform.cursorShape == Qt.IBeamCursor
    offscreen.setOverrideCursor(Qt.WaitCursor)
    child.setCursor(Qt.CrossCursor)
    assert offscreen._platform.cursorShape == Qt.WaitCursor
    offscreen.changeOverrideCursor(Qt.BusyCursor)
    assert offscreen._platform.cursorShape == Qt.BusyCursor
    offscreen.restoreOverrideCursor()
    assert offscreen._platform.cursorShape == Qt.CrossCursor
    child.unsetCursor()
    assert offscreen._platform.cursorShape == Qt.IBeamCursor
