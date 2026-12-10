"""Click routing, checked transitions, configuration, and timing."""

import pytest

from kestrelui.core import QPoint, QSize, Qt
from kestrelui.gui import QIcon, QPixmap
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QCheckBox, QPushButton, QRadioButton, QToolButton


CLASSES = [QPushButton, QToolButton, QCheckBox, QRadioButton]


def make_button(cls, host, text="&Activate"):
    button = cls(host)
    button.setText(text)
    button.setGeometry(24, 24, 128, 32)
    button.show()
    button.setFocus()
    host._kestrel_app.processEvents()
    return button


def signals(button):
    events = []
    for name in ("pressed", "released", "toggled", "clicked"):
        getattr(button, name).connect(lambda *args, name=name: events.append((name, *args)))
    return events


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("activation", ["mouse", "double", "space", "mnemonic", "call", "outside", "return"])
def test_input_signals(scene, cls, enabled, activation):
    _, host, _ = scene
    button = make_button(cls, host)
    button.setCheckable(False)
    button.setEnabled(enabled)
    events = signals(button)
    if activation == "mouse":
        QTest.mouseClick(button)
    elif activation == "double":
        QTest.mouseDClick(button)
    elif activation == "space":
        QTest.keyPress(button, Qt.Key_Space)
        assert button.isDown() == enabled
        QTest.keyRelease(button, Qt.Key_Space)
    elif activation == "mnemonic":
        QTest.keyClick(host, Qt.Key_A, Qt.AltModifier)
    elif activation == "call":
        button.click()
    elif activation == "outside":
        QTest.mousePress(button)
        QTest.mouseRelease(host, pos=QPoint(4, 4))
    else:
        QTest.keyClick(button, Qt.Key_Return)
        QTest.keyClick(button, Qt.Key_Enter)
    expected = [("pressed",), ("released",), ("clicked", False)]
    if not enabled or activation == "return":
        assert events == []
    elif activation == "outside":
        assert events == expected[:2]
    elif activation == "double":
        assert events == expected * 2
    else:
        assert events == expected
    assert not button.isDown()


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("initial", [False, True])
@pytest.mark.parametrize("activate", ["mouse", "space", "method"])
def test_checkable_signals(scene, cls, initial, activate):
    _, host, _ = scene
    button = make_button(cls, host)
    button.setAutoExclusive(False)
    button.setCheckable(True)
    events = signals(button)
    button.setChecked(initial)
    assert events == ([("toggled", True)] if initial else [])
    events.clear()
    button.setChecked(initial)
    assert not events
    if activate == "mouse":
        QTest.mouseClick(button)
    elif activate == "space":
        QTest.keyClick(button, Qt.Key_Space)
    else:
        button.click()
    assert button.isChecked() == (not initial)
    assert events == [("pressed",), ("released",), ("toggled", not initial), ("clicked", not initial)]


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("key", [Qt.Key_A, Qt.Key_B, Qt.Key_C])
@pytest.mark.parametrize("enabled", [True, False])
def test_explicit_shortcut_replaces_mnemonic(scene, cls, key, enabled):
    _, host, _ = scene
    button = make_button(cls, host)
    button.setShortcut(int(key) | int(Qt.ControlModifier))
    button.setEnabled(enabled)
    spy = QSignalSpy(button.clicked[bool])
    QTest.keyClick(host, Qt.Key_A, Qt.AltModifier)
    assert not spy
    QTest.keyClick(host, key, Qt.ControlModifier)
    assert len(spy) == int(enabled)
    button.setShortcut("")
    QTest.keyClick(host, key, Qt.ControlModifier)
    assert len(spy) == int(enabled)


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("source", ["mouse", "space"])
@pytest.mark.parametrize("hold, repeats", [(299, 0), (310, 1), (500, 3), (650, 4)])
def test_repeat_deadlines(scene, cls, source, hold, repeats):
    app, host, clock = scene
    button = make_button(cls, host)
    assert button.autoRepeatDelay() == 300 and button.autoRepeatInterval() == 100
    button.setAutoRepeat(True)
    spy = QSignalSpy(button.clicked)
    if source == "mouse":
        QTest.mousePress(button)
    else:
        QTest.keyPress(button, Qt.Key_Space)
    clock.ms = hold
    app.processEvents()
    assert len(spy) == repeats
    if source == "mouse":
        QTest.mouseRelease(button)
    else:
        QTest.keyRelease(button, Qt.Key_Space)
    assert len(spy) == repeats + 1
    clock.ms += 1000
    app.processEvents()
    assert len(spy) == repeats + 1


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("cancel", ["hide", "disable", "restart", "none"])
def test_animated_click(scene, cls, cancel):
    app, host, clock = scene
    button = make_button(cls, host)
    events = signals(button)
    button.animateClick(40)
    assert events == [("pressed",)]
    clock.ms = 10
    if cancel == "hide":
        button.hide()
    elif cancel == "disable":
        button.setDisabled(True)
    elif cancel == "restart":
        button.animateClick(80)
    clock.ms = 40
    app.processEvents()
    if cancel != "none":
        assert not any(event[0] == "clicked" for event in events)
    clock.ms = 90
    app.processEvents()
    assert sum(event[0] == "clicked" for event in events) == int(cancel in ("restart", "none"))
    assert not button.isDown()


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("will_return", [False, True])
def test_mouse_drag_exits_and_reenters_hit_rect(scene, cls, will_return):
    _, host, _ = scene
    button = make_button(cls, host)
    events = signals(button)
    QTest.mousePress(button)
    QTest.mouseMove(host, QPoint(6, 6))
    assert not button.isDown()
    assert events == [("pressed",), ("released",)]
    if will_return:
        QTest.mouseMove(button)
        assert button.isDown()
        QTest.mouseRelease(button)
        assert events[-1][0] == "clicked"
    else:
        QTest.mouseRelease(host, pos=QPoint(6, 6))
        assert events == [("pressed",), ("released",)]


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("property_name,value", [
    ("down", True), ("checkable", True), ("autoRepeatDelay", 720), ("autoRepeatInterval", 29),
    ("autoRepeat", True), ("autoExclusive", True), ("iconSize", QSize(19, 21)), ("text", "A && B"),
])
def test_properties(scene, cls, property_name, value):
    _, host, _ = scene
    button = make_button(cls, host)
    assert button.setProperty(property_name, value)
    assert button.property(property_name.encode()) == value


@pytest.mark.parametrize("cls", CLASSES)
@pytest.mark.parametrize("width,height", [(16, 16), (24, 16), (20, 28)])
def test_icon_setters_and_default_size(scene, cls, width, height):
    _, host, _ = scene
    button = make_button(cls, host, "")
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.black)
    button.setIcon(QIcon(pixmap))
    button.setIconSize(QSize(width, height))
    assert not button.icon().isNull()
    assert button.iconSize() == QSize(width, height)
    assert button.minimumSizeHint() == button.sizeHint()
    assert button.sizeHint().height() >= 32


@pytest.mark.parametrize("start,expected", [
    (Qt.Unchecked, [1, 2, 0]), (Qt.PartiallyChecked, [2, 0, 1]), (Qt.Checked, [0, 1, 2]),
])
def test_tristate_cycle(scene, start, expected):
    _, host, _ = scene
    button = make_button(QCheckBox, host)
    button.setTristate()
    button.setCheckState(start)
    spy = QSignalSpy(button.stateChanged)
    for state in expected:
        QTest.mouseClick(button)
        assert button.checkState() == state
        assert button.isChecked() == bool(state)
    assert spy == [[value] for value in expected]


def test_partial_to_checked_does_not_toggle(scene):
    _, host, _ = scene
    button = make_button(QCheckBox, host)
    button.setCheckState(Qt.PartiallyChecked)
    assert button.isTristate()
    toggles = QSignalSpy(button.toggled)
    states = QSignalSpy(button.stateChanged)
    button.setChecked(True)
    assert states == [[2]]
    assert not toggles


@pytest.mark.parametrize("mode", list(QToolButton.ToolButtonPopupMode))
def test_tool_action_hook(scene, mode):
    _, host, _ = scene
    button = make_button(QToolButton, host)

    class Action:
        calls = 0

        def text(self):
            return "&Write"

        def icon(self):
            return QIcon()

        def isCheckable(self):
            return True

        def trigger(self):
            self.calls += 1

    action = Action()
    button.setPopupMode(mode)
    button.setDefaultAction(action)
    assert button.defaultAction() is action and button.popupMode() == mode
    assert button.text() == "&Write" and button.isCheckable()
    triggered = QSignalSpy(button.triggered)
    QTest.keyClick(host, Qt.Key_W, Qt.AltModifier)
    assert action.calls == 1 and triggered == [[action]]
    button.setDefaultAction(None)
    QTest.mouseClick(button)
    assert action.calls == 1


def test_push_menu_hook(scene):
    _, host, _ = scene
    button = make_button(QPushButton, host)
    size = button.sizeHint()
    points = []

    class Menu:
        def popup(self, pos):
            points.append(pos)

    menu = Menu()
    button.setMenu(menu)
    assert button.menu() is menu and button.sizeHint().width() > size.width()
    button.showMenu()
    QTest.mouseClick(button)
    assert points == [button.mapToGlobal(QPoint(0, 32))] * 2
    button.setMenu(None)
    assert button.sizeHint() == size


def test_disabled_programmatic_down_does_not_arm_repeat(scene):
    app, host, clock = scene
    button = make_button(QPushButton, host)
    button.setAutoRepeat(True)
    button.setEnabled(False)
    clicked = QSignalSpy(button.clicked)
    button.setDown(True)
    clock.ms = 1000
    app.processEvents()
    assert button.isDown()
    assert not clicked
    assert button._repeat_timer is None
