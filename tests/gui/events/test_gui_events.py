"""Exercise event payloads, overloads and inherited event semantics."""

import pytest

from kestrelui.core import QEvent, QPoint, QPointF, QRect, QSize, Qt
from kestrelui.gui import keysequence
from kestrelui.gui.cursor import QCursor
from kestrelui.gui.events import (
    QActionEvent, QCloseEvent, QContextMenuEvent, QEnterEvent, QFocusEvent,
    QHideEvent, QHoverEvent, QInputEvent, QInputMethodEvent, QInputMethodQueryEvent,
    QKeyEvent, QMouseEvent, QMoveEvent, QPaintEvent, QResizeEvent, QShortcutEvent,
    QShowEvent, QStatusTipEvent, QWhatsThisClickedEvent, QWheelEvent,
    QWindowStateChangeEvent,
)
from kestrelui.gui.keysequence import QKeySequence


@pytest.mark.parametrize(("factory", "args", "event_type"), [
    (QCloseEvent, (), QEvent.Close),
    (QShowEvent, (), QEvent.Show),
    (QHideEvent, (), QEvent.Hide),
    (QStatusTipEvent, ("ready",), QEvent.StatusTip),
    (QWhatsThisClickedEvent, ("help.html",), QEvent.WhatsThisClicked),
    (QWindowStateChangeEvent, (Qt.WindowMinimized,), QEvent.WindowStateChange),
    (QInputMethodEvent, (), QEvent.InputMethod),
    (QInputMethodQueryEvent, (Qt.ImCursorPosition,), QEvent.InputMethodQuery),
    (QShortcutEvent, (QKeySequence("Ctrl+S"), 1), QEvent.Shortcut),
    (QPaintEvent, (QRect(1, 2, 3, 4),), QEvent.Paint),
    (QMoveEvent, (QPoint(1, 2), QPoint()), QEvent.Move),
    (QResizeEvent, (QSize(1, 2), QSize()), QEvent.Resize),
    (QEnterEvent, (QPointF(), QPointF(), QPointF()), QEvent.Enter),
    (QContextMenuEvent, (QContextMenuEvent.Keyboard, QPoint()), QEvent.ContextMenu),
])
def test_event_type_and_acceptance(factory, args, event_type):
    event = factory(*args)
    assert isinstance(event, QEvent)
    assert event.type() is event_type
    assert event.isAccepted()
    assert not event.spontaneous()
    event.ignore()
    assert not event.isAccepted()
    event.accept()
    assert event.isAccepted()
    assert not hasattr(event, "__dict__")


def test_input_timestamp_and_modifiers():
    event = QInputEvent(QEvent.KeyPress, Qt.AltModifier | Qt.ShiftModifier)
    assert event.timestamp() == 0
    assert event.modifiers() == Qt.AltModifier | Qt.ShiftModifier
    event.setTimestamp(1234)
    event.setModifiers(Qt.MetaModifier)
    assert event.timestamp() == 1234
    assert event.modifiers() == Qt.MetaModifier


@pytest.mark.parametrize("event_type", [
    QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick, QEvent.MouseMove,
])
def test_full_mouse_event(event_type):
    local, window, screen = QPointF(-2.5, 1.5), QPointF(5.75, 6.25), QPointF(7.5, -8.5)
    button = Qt.NoButton if event_type == QEvent.MouseMove else Qt.RightButton
    event = QMouseEvent(event_type, local, window, screen, button,
                        Qt.LeftButton | Qt.RightButton, Qt.ControlModifier, 2, flags=1)
    assert event.type() is event_type
    assert event.pos() == QPoint(-3, 2)
    assert (event.x(), event.y()) == (-3, 2)
    assert event.globalPos() == QPoint(8, -9)
    assert (event.globalX(), event.globalY()) == (8, -9)
    assert (event.localPos(), event.windowPos(), event.screenPos()) == (local, window, screen)
    assert event.button() == button
    assert event.buttons() == Qt.LeftButton | Qt.RightButton
    assert event.modifiers() == Qt.ControlModifier
    assert event.source() == 2
    assert event.flags() == 1
    local.setX(15)
    event.localPos().setY(15)
    event.windowPos().setX(15)
    event.screenPos().setX(15)
    assert event.localPos() == QPointF(-2.5, 1.5)
    assert event.windowPos() == window
    assert event.screenPos() == screen


def test_mouse_overloads(monkeypatch):
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(21, 37)))
    local, screen = QPointF(1, 2), QPointF(5, 6)
    buttons = Qt.NoButton, Qt.LeftButton, Qt.NoModifier
    local_only = QMouseEvent(QEvent.MouseMove, local, *buttons)
    local_global = QMouseEvent(QEvent.MouseMove, local, screen, *buttons)
    keywords = QMouseEvent(QEvent.MouseMove, local, globalPos=screen, buttons=Qt.LeftButton)
    assert local_only.windowPos() == local
    assert local_only.globalPos() == QPoint(21, 37)
    assert local_global.windowPos() == local
    assert local_global.screenPos() == keywords.screenPos() == screen
    assert local_only.source() == 0
    assert local_only.flags() == 0


@pytest.mark.parametrize("event_type", [QEvent.HoverEnter, QEvent.HoverMove, QEvent.HoverLeave])
def test_hover(event_type):
    position, previous = QPointF(1.6, 3.1), QPointF(-1, -1)
    event = QHoverEvent(event_type, position, previous, Qt.ShiftModifier)
    assert event.type() is event_type
    assert event.modifiers() == Qt.ShiftModifier
    assert event.pos() == QPoint(2, 3)
    assert event.oldPos() == QPoint(-1, -1)
    assert event.posF() == position
    assert event.oldPosF() == previous
    position.setX(4)
    event.oldPosF().setX(4)
    assert event.posF() == QPointF(1.6, 3.1)
    assert event.oldPosF() == previous


@pytest.mark.parametrize(("phase", "inverted", "source"), [
    (0, False, 0), (1, False, 1), (2, True, 2), (3, True, 3), (4, False, 0),
])
def test_wheel(phase, inverted, source):
    local, global_position = QPointF(1.1, 2.9), QPointF(101.5, 55.5)
    pixel, angular = QPoint(6, 12), QPoint(-240, QWheelEvent.DefaultDeltasPerStep)
    event = QWheelEvent(local, global_position, pixel, angular, Qt.RightButton,
                        Qt.MetaModifier, phase, inverted, source)
    assert event.type() is QEvent.Wheel
    assert event.position() == local
    assert event.globalPosition() == global_position
    assert event.pos() == QPoint(1, 3)
    assert event.globalPos() == QPoint(102, 56)
    assert event.pixelDelta() == QPoint(6, 12)
    assert event.angleDelta() == QPoint(-240, 120)
    assert event.phase() == phase
    assert event.inverted() is inverted
    assert event.source() == source
    assert event.buttons() == Qt.RightButton
    assert event.modifiers() == Qt.MetaModifier
    angular.setY(0)
    event.pixelDelta().setX(0)
    event.position().setX(0)
    event.globalPosition().setX(0)
    assert (event.position(), event.globalPosition()) == (local, global_position)
    assert event.pixelDelta() == QPoint(6, 12)
    assert event.angleDelta().y() == 120


@pytest.mark.parametrize(("event_type", "accepted"), [
    (QEvent.KeyPress, True), (QEvent.KeyRelease, True), (QEvent.ShortcutOverride, False),
])
def test_key_event_native_overload(event_type, accepted):
    event = QKeyEvent(event_type, Qt.Key_E, Qt.ShiftModifier, 10, 20, 30, "É", True, 2)
    assert event.type() is event_type
    assert event.isAccepted() is accepted
    assert event.key() == Qt.Key_E
    assert event.text() == "É"
    assert event.modifiers() == Qt.ShiftModifier
    assert event.isAutoRepeat()
    assert event.count() == 2
    assert (event.nativeScanCode(), event.nativeVirtualKey(), event.nativeModifiers()) == (10, 20, 30)


def test_key_event_defaults_and_keyword_arguments():
    defaults = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)
    assert defaults.text() == ""
    assert not defaults.isAutoRepeat()
    assert defaults.count() == 1
    assert (defaults.nativeScanCode(), defaults.nativeVirtualKey(), defaults.nativeModifiers()) == (0, 0, 0)
    event = QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, "a", count=4, nativeScanCode=21)
    assert event.text() == "a"
    assert event.count() == 4
    assert event.nativeScanCode() == 21


@pytest.mark.parametrize("platform", ["linux", "win32", "darwin"])
def test_key_event_matches_copy(monkeypatch, platform):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    copy = QKeyEvent(QEvent.KeyPress, Qt.Key_C, Qt.ControlModifier)
    wrong = QKeyEvent(QEvent.KeyPress, Qt.Key_C, Qt.MetaModifier)
    assert copy.matches(QKeySequence.StandardKey.Copy)
    assert not copy.matches(QKeySequence.StandardKey.Cut)
    assert not wrong.matches(QKeySequence.StandardKey.Copy)
    alternative = QKeyEvent(QEvent.KeyPress, Qt.Key_Insert, Qt.ControlModifier)
    assert alternative.matches(QKeySequence.Copy) is (platform != "darwin")


@pytest.mark.parametrize(("event_type", "reason"), [
    (QEvent.FocusIn, Qt.TabFocusReason), (QEvent.FocusOut, Qt.PopupFocusReason),
])
def test_focus(event_type, reason):
    event = QFocusEvent(event_type, reason)
    assert event.type() is event_type
    assert event.reason() == reason
    assert event.gotFocus() is (event_type == QEvent.FocusIn)
    assert event.lostFocus() is (event_type == QEvent.FocusOut)
    assert QFocusEvent(event_type).reason() == Qt.OtherFocusReason


def test_enter_positions_are_independent_copies():
    positions = QPointF(1.1, 2.2), QPointF(3.3, 4.4), QPointF(5.5, 6.6)
    event = QEnterEvent(*positions)
    for source, getter in zip(positions, (event.localPos, event.windowPos, event.screenPos)):
        assert getter() == source
        copied = getter()
        copied.setY(100)
        source.setX(200)
        assert getter().x() != 200
        assert getter().y() != 100


@pytest.mark.parametrize("reason", list(QContextMenuEvent.Reason))
def test_context_menu(reason):
    event = QContextMenuEvent(reason, QPoint(2, 3), QPoint(52, 63), Qt.ShiftModifier)
    assert event.reason() is reason
    assert event.modifiers() == Qt.ShiftModifier
    assert event.pos() == QPoint(2, 3)
    assert (event.x(), event.y()) == (2, 3)
    assert (event.globalX(), event.globalY()) == (52, 63)
    event.globalPos().setX(5)
    assert event.globalPos() == QPoint(52, 63)


def test_move_and_resize_copy_their_values():
    position, previous = QPoint(3, 4), QPoint(30, 40)
    size, previous_size = QSize(100, 200), QSize(50, 60)
    move = QMoveEvent(position, previous)
    resize = QResizeEvent(size, previous_size)
    position.setX(100)
    move.oldPos().setX(100)
    size.setWidth(1)
    resize.oldSize().setWidth(1)
    assert (move.pos(), move.oldPos()) == (QPoint(3, 4), previous)
    assert (resize.size(), resize.oldSize()) == (QSize(100, 200), previous_size)


def test_paint_copies_rectangles_and_regions():
    rect = QRect(3, 4, 25, 30)
    event = QPaintEvent(rect)
    assert event.rect() == event.region().boundingRect() == rect
    assert event.region().rectCount() == 1
    assert QPaintEvent(QRect()).region().isEmpty()
    second = QPaintEvent(event.region())
    assert second.rect() == event.rect()
    assert second.region() is not event.region()
    rect.setWidth(8)
    second.rect().setHeight(8)
    assert event.rect() == second.rect() == QRect(3, 4, 25, 30)


@pytest.mark.parametrize("attribute_type", list(QInputMethodEvent.AttributeType))
def test_input_method_attributes_are_copied(attribute_type):
    attribute = QInputMethodEvent.Attribute(attribute_type, 1, 2, "value")
    event = QInputMethodEvent("日本語", [attribute])
    assert event.preeditString() == "日本語"
    assert event.commitString() == ""
    assert event.replacementStart() == event.replacementLength() == 0
    attribute.start = 42
    returned = event.attributes()
    assert returned == [QInputMethodEvent.Attribute(attribute_type, 1, 2, "value")]
    returned[0].length = 30
    assert event.attributes()[0].length == 2
    event.setCommitString("日本", -2, 1)
    assert (event.commitString(), event.replacementStart(), event.replacementLength()) == ("日本", -2, 1)
    event.setCommitString("語")
    assert (event.replacementStart(), event.replacementLength()) == (0, 0)


def test_input_method_query_values():
    event = QInputMethodQueryEvent(Qt.ImCursorPosition | Qt.ImSurroundingText)
    assert event.queries() == Qt.ImCursorPosition | Qt.ImSurroundingText
    assert event.value(Qt.ImCursorPosition) is None
    event.setValue(Qt.ImCursorPosition, 4)
    event.setValue(Qt.ImSurroundingText, "abcα")
    event.setValue(Qt.ImCursorPosition, 2)
    assert event.value(Qt.ImCursorPosition) == 2
    assert event.value(Qt.ImSurroundingText) == "abcα"


@pytest.mark.parametrize("ambiguous", [False, True])
def test_shortcut_event(ambiguous):
    key = QKeySequence("Ctrl+O")
    event = QShortcutEvent(key, 31, ambiguous)
    assert event.key() == key
    assert event.key() is not key
    assert event.shortcutId() == 31
    assert event.isAmbiguous() is ambiguous


def test_window_and_help_payloads():
    flags = Qt.WindowActive | Qt.WindowFullScreen
    assert QWindowStateChangeEvent(flags).oldState() == flags
    assert QWindowStateChangeEvent(flags, True).isOverride()
    assert not QWindowStateChangeEvent(flags).isOverride()
    assert QStatusTipEvent("Select a file").tip() == "Select a file"
    assert QWhatsThisClickedEvent("help://open").href() == "help://open"


@pytest.mark.parametrize("event_type", [QEvent.ActionAdded, QEvent.ActionRemoved, QEvent.ActionChanged])
def test_action_payloads(event_type):
    action, before = object(), object()
    event = QActionEvent(event_type, action, before)
    assert event.type() is event_type
    assert event.action() is action
    assert event.before() is before
    assert QActionEvent(event_type, action).before() is None


def test_input_method_query_copies_geometry():
    event = QInputMethodQueryEvent(Qt.ImCursorRectangle)
    rectangle = QRect(1, 2, 3, 4)
    event.setValue(Qt.ImCursorRectangle, rectangle)
    rectangle.setWidth(10)
    event.value(Qt.ImCursorRectangle).setHeight(10)
    assert event.value(Qt.ImCursorRectangle) == QRect(1, 2, 3, 4)


def test_paint_region_uses_public_region_when_available(monkeypatch):
    from kestrelui import gui

    class Region:
        def __init__(self, value):
            self.rect = QRect(value.rect if isinstance(value, Region) else value)

        def boundingRect(self):
            return QRect(self.rect)

    monkeypatch.setattr(gui, "QRegion", Region, raising=False)
    rect = QRect(4, 5, 6, 7)
    event = QPaintEvent(rect)
    assert isinstance(event.region(), Region)
    assert event.region().boundingRect() == rect
    region = Region(rect)
    event = QPaintEvent(region)
    region.rect.setWidth(8)
    event.region().rect.setWidth(9)
    assert event.region().boundingRect() == rect
