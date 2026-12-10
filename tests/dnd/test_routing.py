"""In-process drag routing, native drop assembly, and overlay pixels."""

import ctypes as C
from itertools import product
from types import SimpleNamespace

import pytest

from kestrelui.core import QEvent, QMimeData, QPoint, QPointF, QRect, QTimer, Qt
from kestrelui.gui import QColor, QDrag, QDragEnterEvent, QDragMoveEvent, QDropEvent, QPixmap
from kestrelui.platform.base import FileDropEvent, MouseButtonEvent, MouseMoveEvent
from kestrelui.platform.sdl2 import _bindings as sdl
from kestrelui.platform.sdl2.backend import SdlPlatform
from kestrelui.test import QSignalSpy, QTest, grabWindow, offscreen_fixture as offscreen, simulateExternalDrop
from kestrelui.widgets import QWidget
from kestrelui.widgets import _dragdrop


class Receiver(QWidget):
    def __init__(self, parent=None, *, accepts=True, enable=True):
        super().__init__(parent)
        self.records = []
        self.accepts = accepts
        self.setAcceptDrops(enable)
        self.answer = None

    def dragEnterEvent(self, event):
        self.records.append(event)
        event.setAccepted(self.accepts)

    def dragMoveEvent(self, event):
        self.records.append(event)
        if self.answer is None:
            event.acceptProposedAction()
        else:
            keep, area = self.answer
            (event.accept if keep else event.ignore)(area)

    def dragLeaveEvent(self, event):
        self.records.append(event)

    def dropEvent(self, event):
        self.records.append(event)
        event.acceptProposedAction()

    def events(self):
        return [event.type() for event in self.records]


def _window(x=0, y=0, w=350, h=140):
    widget = QWidget()
    widget.setGeometry(x, y, w, h)
    return widget


def _mime():
    mime = QMimeData()
    mime.setText("Drag me")
    return mime


def _execute(drag, callback, actions=Qt.CopyAction | Qt.MoveAction | Qt.LinkAction, default=Qt.MoveAction):
    QTimer.singleShot(0, callback)
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(QDrag.cancel)
    guard.start(400)
    try:
        return drag.exec(actions, default)
    finally:
        guard.stop()


@pytest.mark.parametrize("platform", ["linux", "win32", "darwin"])
@pytest.mark.parametrize("modifiers", [Qt.NoModifier, Qt.ControlModifier, Qt.ShiftModifier,
                                       Qt.ControlModifier | Qt.ShiftModifier, Qt.AltModifier])
@pytest.mark.parametrize("default", [Qt.MoveAction, Qt.CopyAction, Qt.LinkAction])
@pytest.mark.parametrize("scope", ["same-window", "cross-window"])
def test_routes_proposed_action_and_coordinates(offscreen, monkeypatch, platform, modifiers, default, scope):
    monkeypatch.setattr(_dragdrop, "sys", SimpleNamespace(platform=platform))
    root = _window()
    source = QWidget(root)
    source.setGeometry(5, 5, 40, 35)
    other = root if scope == "same-window" else _window(500, 100)
    target = Receiver(other)
    target.setGeometry(90, 20, 130, 90)
    root.show()
    other.show()
    offscreen.processEvents()
    QTest.mousePress(source, pos=QPoint(8, 8))
    drag = QDrag(source)
    mime = _mime()
    drag.setMimeData(mime)
    target_changes = QSignalSpy(drag.targetChanged)
    action_changes = QSignalSpy(drag.actionChanged)

    def complete():
        QTest.mouseMove(target, QPoint(6, 8), modifier=modifiers)
        QTest.mouseMove(target, QPoint(17, 16), modifier=modifiers)
        QTest.mouseRelease(target, modifier=modifiers, pos=QPoint(20, 18))

    expected = {
        Qt.ControlModifier: Qt.CopyAction,
        Qt.ShiftModifier: Qt.MoveAction,
        Qt.ControlModifier | Qt.ShiftModifier: Qt.LinkAction,
    }.get(modifiers, default)
    if platform == "darwin":
        expected = Qt.CopyAction if modifiers == Qt.AltModifier else default
    assert _execute(drag, complete, default=default) == expected
    assert target.events() == [QEvent.DragEnter, QEvent.DragMove, QEvent.Drop]
    assert [event.pos() for event in target.records] == [QPoint(6, 8), QPoint(17, 16), QPoint(20, 18)]
    assert all(event.mimeData() is mime and event.source() is source and event.spontaneous()
               for event in target.records)
    assert target.records[-1].keyboardModifiers() == modifiers
    assert target.records[0].mouseButtons() == Qt.LeftButton
    assert target.records[-1].mouseButtons() == Qt.NoButton
    assert target_changes == [[target]] and action_changes == [[expected]]
    assert drag.target() is target


@pytest.mark.parametrize("accepts,finish", list(product([False, True], ["escape", "outside", "return", "cancel"])))
def test_leave_and_ignored_enter(offscreen, accepts, finish):
    root = _window()
    receiver = Receiver(root, accepts=accepts)
    receiver.setGeometry(80, 5, 60, 60)
    ignored = Receiver(root, enable=False)
    ignored.setGeometry(150, 5, 60, 60)
    root.show()
    offscreen.processEvents()
    QTest.mousePress(root, pos=QPoint(10, 10))
    drag = QDrag(root)
    drag.setMimeData(_mime())

    def complete():
        QTest.mouseMove(receiver, QPoint(5, 5))
        QTest.mouseMove(ignored, QPoint(5, 5))
        if finish == "escape":
            QTest.keyClick(root, Qt.Key_Escape)
        elif finish == "cancel":
            QDrag.cancel()
        elif finish == "return":
            QTest.mouseMove(receiver, QPoint(10, 10))
            QTest.mouseRelease(receiver, pos=QPoint(12, 10))
        else:
            QTest.mouseRelease(ignored, pos=QPoint(10, 10))

    assert _execute(drag, complete) == (Qt.MoveAction if accepts and finish == "return" else Qt.IgnoreAction)
    expected = [QEvent.DragEnter]
    if accepts:
        expected.append(QEvent.DragLeave)
    if finish == "return":
        expected.append(QEvent.DragEnter)
        if accepts:
            expected.append(QEvent.Drop)
    assert receiver.events() == expected and not ignored.records


@pytest.mark.parametrize("accept,wait", list(product([False, True], [False, True])))
def test_answer_rectangle_and_move_throttle(offscreen, accept, wait):
    root = _window()
    target = Receiver(root)
    target.setGeometry(70, 0, 220, 120)
    target.answer = accept, QRect(0, 0, 100, 100)
    root.show()
    QTest.mousePress(root, pos=QPoint(5, 5))
    drag = QDrag(root)
    drag.setMimeData(_mime())

    def complete():
        QTest.mouseMove(target, QPoint(5, 6))
        QTest.mouseMove(target, QPoint(15, 7))
        for x in range(20, 29):
            QTest.mouseMove(target, QPoint(x, 8))
        if wait:
            QTest.mouseMove(target, QPoint(130, 8))
            QTest.qWait(25)
        QTest.mouseRelease(target, pos=QPoint(30, 9))

    assert _execute(drag, complete) == (Qt.MoveAction if accept or wait else Qt.IgnoreAction)
    moves = [event for event in target.records if event.type() == QEvent.DragMove]
    assert [event.pos().x() for event in moves] == ([15, 130] if wait else [15])
    assert all(event.answerRect() == target.answer[1] for event in moves)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("adjustment", [(0, 0), (7, 4), (-2, 6)])
@pytest.mark.parametrize("custom_cursor", [False, True])
def test_drag_overlay_hotspot_and_cleanup(offscreen, adjustment, custom_cursor):
    root = _window()
    root.show()
    offscreen.processEvents()
    scale = int(root.devicePixelRatioF())
    pointer = QPoint(90, 60)
    hotspot = QPoint(*adjustment)
    origin = pointer - hotspot
    red = QColor("red")
    backdrop = grabWindow(root).pixelColor(origin.x() * scale, origin.y() * scale)
    pixmap = QPixmap(22 * scale, 16 * scale)
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(red)
    QTest.mousePress(root, pos=QPoint(6, 6))
    drag = QDrag(root)
    drag.setMimeData(_mime())
    drag.setPixmap(pixmap)
    drag.setHotSpot(hotspot)
    if custom_cursor:
        cursor = QPixmap(3 * scale, 3 * scale)
        cursor.setDevicePixelRatio(scale)
        cursor.fill(QColor("blue"))
        drag.setDragCursor(cursor, Qt.IgnoreAction)
    observed = []

    def complete():
        QTest.mouseMove(root, pointer)
        frame = grabWindow(root)
        observed.append(frame.pixelColor((origin.x() + 12) * scale, (origin.y() + 9) * scale))
        if custom_cursor:
            observed.append(frame.pixelColor(pointer.x() * scale, pointer.y() * scale))
        QTest.keyClick(root, Qt.Key_Escape)

    assert _execute(drag, complete) == Qt.IgnoreAction
    offscreen.processEvents()
    blended = [round(0.8 * a + 0.2 * b) for a, b in zip(red.getRgb(), backdrop.getRgb())]
    assert all(abs(value - expected) <= 1 for value, expected in zip(observed[0].getRgb(), blended))
    if custom_cursor:
        assert observed[1] == QColor("blue")
    assert grabWindow(root).pixelColor((origin.x() + 12) * scale, (origin.y() + 9) * scale) == backdrop


@pytest.mark.parametrize("payload", ["text", "urls", "both"])
@pytest.mark.parametrize("position", [(15, 15), (115, 20), (205, 20), (305, 20)])
@pytest.mark.parametrize("accept", [True, False])
def test_simulated_external_drop_hit_testing(offscreen, payload, position, accept):
    root = Receiver(accepts=accept)
    root.setGeometry(400, 300, 350, 100)
    deep = Receiver(root, accepts=accept)
    deep.setGeometry(100, 10, 80, 80)
    transparent = Receiver(root)
    transparent.setGeometry(200, 10, 80, 80)
    transparent.setAttribute(Qt.WA_TransparentForMouseEvents)
    passive = Receiver(root, enable=False)
    passive.setGeometry(300, 10, 40, 70)
    root.show()
    mime = QMimeData()
    if payload in ("text", "both"):
        mime.setText("external")
    if payload in ("urls", "both"):
        mime.setUrls(["file:///tmp/a%20b", "file:///tmp/%E6%97%A5"])
    simulateExternalDrop(root, QPointF(*position), mime)
    target = deep if position[0] == 115 else root
    assert target.events() == ([QEvent.DragEnter, QEvent.Drop] if accept else [QEvent.DragEnter])
    for event in target.records:
        assert event.source() is None and event.mimeData() is mime
        assert event.posF() == (QPointF(15, 10) if target is deep else QPointF(*position))
        assert event.possibleActions() == Qt.CopyAction
    assert not transparent.records and not passive.records


@pytest.mark.parametrize("has_pointer", [True, False])
@pytest.mark.parametrize("phases", [("file",), ("text",), ("file", "text")])
def test_sdl_drop_transaction(offscreen, has_pointer, phases):
    root = Receiver()
    root.resize(200, 120)
    root.show()
    offscreen.processEvents()
    if has_pointer:
        QTest.mouseMove(root, QPoint(14, 17))
    platform = offscreen._platform
    platform.inject(FileDropEvent(root.winId(), "begin"))
    for phase in phases:
        for path in ("/tmp/first name", "/tmp/日本語"):
            platform.inject(FileDropEvent(root.winId(), phase, path))
    offscreen.processEvents()
    assert not root.records
    platform.inject(FileDropEvent(root.winId(), "complete"))
    offscreen.processEvents()
    assert root.events() == [QEvent.DragEnter, QEvent.Drop]
    drop = root.records[-1]
    assert drop.pos() == (QPoint(14, 17) if has_pointer else QPoint(100, 60))
    if "file" in phases:
        assert bytes(drop.mimeData().data("text/uri-list")).splitlines() == [
            b"file:///tmp/first%20name", b"file:///tmp/%E6%97%A5%E6%9C%AC%E8%AA%9E"]
    if "text" in phases:
        assert drop.mimeData().text() == "/tmp/first name\n/tmp/日本語"


@pytest.mark.parametrize("kind,phase", [(sdl.SDL_DROPBEGIN, "begin"), (sdl.SDL_DROPFILE, "file"),
                                       (sdl.SDL_DROPTEXT, "text"), (sdl.SDL_DROPCOMPLETE, "complete")])
@pytest.mark.parametrize("payload", ["", "A b", "日本語", "🌍"])
def test_sdl_drop_struct_decode(kind, phase, payload):
    assert C.sizeof(sdl.SDL_Event) == 56
    assert sdl.SDL_DropEvent.file.offset == 8
    assert sdl.SDL_DropEvent.windowID.offset == 8 + C.sizeof(C.c_void_p)
    memory = C.create_string_buffer(payload.encode()) if phase in ("file", "text") else None
    freed = []
    event = sdl.SDL_Event()
    event.drop = sdl.SDL_DropEvent(kind, 17, C.addressof(memory) if memory else None, 42)
    backend = SimpleNamespace(_wake_event=0x8000, _sdl=SimpleNamespace(SDL_free=freed.append))
    assert SdlPlatform._translate(backend, event, {}) == FileDropEvent(42, phase, payload if memory else "")
    assert freed == ([C.addressof(memory)] if memory else [])


def test_pending_native_batch_can_finish_nested_drag(offscreen):
    class PressSource(QWidget):
        def mousePressEvent(self, event):
            drag = QDrag(self)
            drag.setMimeData(_mime())
            self.result = drag.exec(Qt.MoveAction)
            event.accept()

    root = _window()
    source = PressSource(root)
    source.setGeometry(0, 0, 60, 60)
    receiver = Receiver(root)
    receiver.setGeometry(100, 0, 100, 80)
    root.show()
    wid = root.winId()
    guard = QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(QDrag.cancel)
    guard.start(400)
    for event in (MouseButtonEvent(wid, 5, 8, Qt.LeftButton, True, 1, Qt.LeftButton, Qt.NoModifier),
                  MouseMoveEvent(wid, 120, 12, Qt.LeftButton, Qt.NoModifier),
                  MouseMoveEvent(wid, 130, 15, Qt.LeftButton, Qt.NoModifier),
                  MouseButtonEvent(wid, 140, 19, Qt.LeftButton, False, 1, Qt.NoButton, Qt.NoModifier)):
        offscreen._platform.inject(event)
    offscreen.processEvents()
    guard.stop()
    assert source.result == Qt.MoveAction
    assert receiver.events() == [QEvent.DragEnter, QEvent.DragMove, QEvent.Drop]


@pytest.mark.parametrize("allowed,requested", list(product([Qt.CopyAction, Qt.MoveAction, Qt.LinkAction],
                                                           [Qt.CopyAction, Qt.MoveAction, Qt.LinkAction, Qt.IgnoreAction])))
def test_event_action_fallback(allowed, requested):
    event = QDropEvent(QPointF(3.25, 4.75), allowed, _mime(), Qt.LeftButton, Qt.ControlModifier)
    assert not event.isAccepted() and event.pos() == QPoint(3, 5)
    assert event.posF() == QPointF(3.25, 4.75)
    event.setDropAction(requested)
    assert event.dropAction() == (requested if requested in (allowed, Qt.IgnoreAction) else allowed)
    event.acceptProposedAction()
    assert event.isAccepted() and event.dropAction() == allowed
    for event_type in (QDragEnterEvent, QDragMoveEvent):
        move = event_type(QPoint(3, 5), allowed, _mime(), Qt.NoButton, Qt.NoModifier)
        assert move.answerRect() == QRect(3, 5, 1, 1)


def test_quit_interrupts_a_drag_loop(offscreen):
    root = _window()
    root.show()
    QTest.mousePress(root, pos=QPoint(5, 5))
    drag = QDrag(root)
    drag.setMimeData(_mime())
    assert _execute(drag, offscreen.quit) == Qt.IgnoreAction
    assert offscreen._drag_session is None
    assert offscreen.exec() == 0


def test_modifier_key_down_is_carried_into_the_drag_release(offscreen, monkeypatch):
    monkeypatch.setattr(_dragdrop, "sys", SimpleNamespace(platform="linux"))
    root = _window()
    target = Receiver(root)
    target.setGeometry(80, 10, 160, 100)
    root.show()
    QTest.mousePress(root, pos=QPoint(5, 5))
    drag = QDrag(root)
    drag.setMimeData(_mime())

    def complete():
        QTest.mouseMove(target, QPoint(10, 10))
        QTest.keyPress(root, Qt.Key_Control)
        QTest.mouseRelease(target, pos=QPoint(12, 10))
        QTest.keyRelease(root, Qt.Key_Control)

    assert _execute(drag, complete) == Qt.CopyAction
