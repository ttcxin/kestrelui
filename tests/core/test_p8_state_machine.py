"""State chart behavior through the public Qt-compatible entry points."""

from itertools import permutations
from threading import Thread
from time import monotonic

import pytest

from kestrelui.QtCore import (
    QAbstractState, QAbstractTransition, QEvent, QEventTransition, QFinalState, QHistoryState,
    QObject, QParallelAnimationGroup, QPropertyAnimation, QSignalTransition, QState,
    QPoint, QRect, QStateMachine, QSize, Qt, pyqtProperty, pyqtSignal,
)
from kestrelui.QtWidgets import (
    QKeyEventTransition, QLCDNumber, QMouseEventTransition, QPlainTextEdit, QPushButton,
    QSpinBox, QWidget,
)
from kestrelui.core import animation as animation_module
from kestrelui.core.animation import _AnimationDriver
from kestrelui.gui import QPainterPath
from kestrelui.test import QSignalSpy, QTest, offscreen

GO = QEvent.Type(QEvent.User + 40)
BACK = QEvent.Type(QEvent.User + 41)
LEAVE = QEvent.Type(QEvent.User + 42)


class OnEvent(QAbstractTransition):
    def __init__(self, kind, source=None, target=None):
        self.kind = kind
        super().__init__(source)
        self.setTargetState(target)

    def eventTest(self, event):
        return event.type() == self.kind


class Sender(QObject):
    sent = pyqtSignal([str, int], [int], [bool])
    other = pyqtSignal()


def chart(app):
    return QStateMachine(app)


def start(app, machine, first):
    machine.setInitialState(first)
    machine.start()
    app.processEvents()


def post(app, machine, kind):
    machine.postEvent(QEvent(kind))
    app.processEvents()


@pytest.mark.parametrize("overload,args", [((str, int), ("value", 17)), ((int,), (23,)), ((bool,), (True,))])
@pytest.mark.parametrize("construction", ["factory", "bound", "signature", "setters"])
@pytest.mark.parametrize("worker", [False, True])
def test_signal_overload_and_arguments(app, overload, args, construction, worker):
    class Inspect(QSignalTransition):
        def onTransition(self, event):
            received.append((event.sender(), event.signalIndex(), event.arguments()))

    machine, sender = chart(app), Sender()
    before, after = QState(machine), QState(machine)
    signal = sender.sent[overload]
    received = []
    signature = { (str, int): b"sent(QString,int)", (int,): b"sent(int)", (bool,): b"sent(bool)"}[overload]
    if construction == "factory":
        transition = before.addTransition(signal, after)
        transition.triggered.connect(lambda: received.append((sender, sender.metaObject().indexOfSignal(signature), list(args))))
    elif construction == "bound":
        transition = Inspect(signal, before)
    elif construction == "signature":
        transition = Inspect(sender, b"2" + signature, before)
    else:
        transition = Inspect(before)
        transition.setSenderObject(sender)
        transition.setSignal(signal)
    transition.setTargetState(after)
    assert transition.senderObject() is sender and transition.signal() == signature
    start(app, machine, before)
    sender.other.emit()
    app.processEvents()
    assert machine.configuration() == {before}
    if worker:
        thread = Thread(target=signal.emit, args=args)
        thread.start()
        thread.join()
    else:
        signal.emit(*args)
    assert not received
    app.processEvents()
    assert machine.configuration() == {after}
    assert received == [(sender, sender.metaObject().indexOfSignal(signature), list(args))]


@pytest.mark.parametrize("depth", [1, 2, 3, 5])
@pytest.mark.parametrize("source_level", ["leaf", "ancestor"])
@pytest.mark.parametrize("mode", [QAbstractTransition.InternalTransition, QAbstractTransition.ExternalTransition])
@pytest.mark.parametrize("destination", ["sibling", "self", "outside"])
def test_nested_transition_domain(app, depth, source_level, mode, destination):
    machine = chart(app)
    outside = QState(machine)
    chain = [QState(machine)]
    for _ in range(depth):
        child = QState(chain[-1])
        chain[-1].setInitialState(child)
        chain.append(child)
    leaf = chain[-1]
    alternate = QState(chain[-2])
    source = leaf if source_level == "leaf" else chain[-2]
    target = {"sibling": alternate, "self": source, "outside": outside}[destination]
    t = OnEvent(GO, source, target)
    t.setTransitionType(mode)
    exits, entries = [], []
    for state in [*chain, alternate, outside]:
        state.entered.connect(lambda state=state: entries.append(state))
        state.exited.connect(lambda state=state: exits.append(state))
    start(app, machine, chain[0])
    assert entries == chain
    entries.clear()
    post(app, machine, GO)
    if destination == "outside":
        assert exits == chain[::-1] and entries == [outside]
    elif destination == "self" and source_level == "ancestor":
        assert exits == chain[-2:][::-1] and entries == chain[-2:]
    elif destination == "sibling" and source_level == "ancestor" and mode == t.ExternalTransition:
        assert exits == chain[-2:][::-1] and entries == [chain[-2], alternate]
    else:
        assert exits == [leaf] and entries == [target]
    assert target.active()


def test_twelve_step_entry_exit_trace(app):
    trace = []

    class State(QState):
        def __init__(self, name, parent):
            super().__init__(parent)
            self.setObjectName(name)

        def onEntry(self, event):
            trace.append(f"enter {self.objectName()}")

        def onExit(self, event):
            trace.append(f"exit {self.objectName()}")

    machine = chart(app)
    outer, outside = State("outer", machine), State("outside", machine)
    inner = State("inner", outer)
    a, b = State("a", inner), State("b", inner)
    outer.setInitialState(inner)
    inner.setInitialState(a)
    transition = OnEvent(GO, a, outside)
    transition.triggered.connect(lambda: trace.append("transition"))
    OnEvent(BACK, outside, b)
    start(app, machine, outer)
    post(app, machine, GO)
    post(app, machine, BACK)
    assert trace == [
        "enter outer", "enter inner", "enter a",
        "exit a", "exit inner", "exit outer", "transition", "enter outside",
        "exit outside", "enter outer", "enter inner", "enter b",
    ]


@pytest.mark.parametrize("history_type", [QHistoryState.ShallowHistory, QHistoryState.DeepHistory])
@pytest.mark.parametrize("depth", [1, 2, 3, 5])
@pytest.mark.parametrize("branch", [0, 1, 2])
@pytest.mark.parametrize("default_transition", [False, True])
def test_history_default_and_recursion(app, history_type, depth, branch, default_transition):
    machine = chart(app)
    outside, outer = QState(machine), QState(machine)
    history = QHistoryState(history_type, outer)
    inner = QState(outer)
    outer.setInitialState(history)
    parent = inner
    for _ in range(depth - 1):
        nested = QState(parent)
        parent.setInitialState(nested)
        parent = nested
    leaves = [QState(parent) for _ in range(3)]
    parent.setInitialState(leaves[0])
    runs = []
    if default_transition:
        default = OnEvent(GO, target=inner)
        default.triggered.connect(lambda: runs.append("default"))
        history.setDefaultTransition(default)
    else:
        history.setDefaultState(inner)
    assert history.defaultState() is inner
    OnEvent(GO, outside, history)
    OnEvent(BACK, leaves[0], leaves[branch])
    OnEvent(LEAVE, outer, outside)
    start(app, machine, outside)
    post(app, machine, GO)
    assert leaves[0].active() and not history.active()
    post(app, machine, BACK)
    assert leaves[branch].active()
    post(app, machine, LEAVE)
    assert machine.configuration() == {outside}
    post(app, machine, GO)
    assert (leaves[branch] if history_type == QHistoryState.DeepHistory else leaves[0]).active()
    assert runs == (["default"] if default_transition else [])


@pytest.mark.parametrize("region_order", list(permutations(range(3))))
@pytest.mark.parametrize("simultaneous", [False, True])
def test_parallel_completion_once(app, region_order, simultaneous):
    machine = chart(app)
    group = QState(QState.ParallelStates, machine)
    all_final = []
    region_spies = []
    for region_index in region_order:
        region = QState(group)
        ready, done = QState(region), QFinalState(region)
        region.setInitialState(ready)
        OnEvent(GO if simultaneous else QEvent.User + 50 + region_index, ready, done)
        all_final.append(done)
        region_spies.append(QSignalSpy(region.finished))
    grouped = QSignalSpy(group.finished)
    final = QFinalState(machine)
    group.addTransition(group.finished, final)
    finished, stopped = QSignalSpy(machine.finished), QSignalSpy(machine.stopped)
    start(app, machine, group)
    if simultaneous:
        post(app, machine, GO)
    else:
        for index in range(3):
            post(app, machine, QEvent.User + 50 + index)
            assert len(grouped) == int(index == 2)
    assert machine.configuration() == {final}
    assert all(len(spy) == 1 for spy in region_spies)
    assert len(grouped) == len(finished) == 1 and not stopped
    assert not machine.isRunning()


@pytest.mark.parametrize("winner_index", range(4))
@pytest.mark.parametrize("conflict", ["same-source", "parallel-regions", "ancestor"])
def test_conflicting_transitions_fire_once(app, winner_index, conflict):
    machine = chart(app)
    parallel = QState(QState.ParallelStates, machine)
    outside = [QState(machine) for _ in range(4)]
    sources = [QState(parallel) for _ in range(4)]
    if conflict == "same-source":
        candidates = [sources[0]] * 4
    else:
        candidates = sources
    order = [winner_index, *(index for index in range(4) if index != winner_index)]
    if conflict == "parallel-regions":
        for source in sources:
            source.setParent(None)
        for index in order:
            sources[index].setParent(parallel)
    fired = []
    for index in order:
        t = OnEvent(GO, candidates[index], outside[index])
        t.triggered.connect(lambda index=index: fired.append(index))
    if conflict == "ancestor":
        for index, source in enumerate(sources):
            if index != winner_index:
                for t in source.transitions():
                    source.removeTransition(t)
        OnEvent(GO, parallel, outside[(winner_index + 1) % 4]).triggered.connect(lambda: fired.append(-1))
    start(app, machine, parallel)
    post(app, machine, GO)
    assert fired == [winner_index]
    assert machine.configuration() == {outside[winner_index]}


@pytest.mark.parametrize("policy", [QState.RestoreProperties, QState.DontRestoreProperties])
@pytest.mark.parametrize("property_name", ["testValue", "objectName"])
@pytest.mark.parametrize("descendant_has_value", [True, False])
@pytest.mark.parametrize("initial_value", ["baseline", ""])
def test_property_restore_across_nested_and_sibling_states(app, policy, property_name, descendant_has_value, initial_value):
    machine, obj = chart(app), QObject()
    obj.setProperty(property_name, initial_value)
    machine.setGlobalRestorePolicy(policy)
    outer, outside = QState(machine), QState(machine)
    inner, peer = QState(outer), QState(outer)
    outer.setInitialState(inner)
    outer.assignProperty(obj, property_name.encode(), "ancestor")
    if descendant_has_value:
        inner.assignProperty(obj, property_name, "descendant")
    OnEvent(GO, inner, peer)
    OnEvent(LEAVE, outer, outside)
    start(app, machine, outer)
    assert obj.property(property_name) == ("descendant" if descendant_has_value else "ancestor")
    post(app, machine, GO)
    assert obj.property(property_name) == ("descendant" if descendant_has_value and policy == QState.DontRestoreProperties
                                           else "ancestor")
    post(app, machine, LEAVE)
    if policy == QState.RestoreProperties:
        assert obj.property(property_name) == initial_value


@pytest.fixture
def widget_app():
    with offscreen() as app:
        yield app


@pytest.fixture
def animation_clock(monkeypatch):
    monkeypatch.setattr(animation_module, "_animations_enabled", True)
    driver = _AnimationDriver.instance()
    now = monotonic()
    driver.setClock(lambda: now)

    def advance(ms):
        nonlocal now
        now += ms / 1000
        driver._tick()

    try:
        yield advance
    finally:
        for animation in tuple(driver._running):
            animation.stop()
        driver.setClock(None)


@pytest.mark.parametrize("animated", [False, True])
@pytest.mark.parametrize("widget_type,name,getter,assigned", [
    (QPushButton, "enabled", "isEnabled", False),
    (QPushButton, "visible", "isVisible", False),
    (QPushButton, "text", "text", "Active"),
    (QPushButton, "checked", "isChecked", True),
    (QSpinBox, "value", "value", 80),
    (QWidget, "geometry", "geometry", QRect(40, 60, 140, 90)),
    (QWidget, "pos", "pos", QPoint(40, 60)),
    (QWidget, "size", "size", QSize(140, 90)),
    (QWidget, "windowTitle", "windowTitle", "Active window"),
    (QWidget, "toolTip", "toolTip", "Active tool tip"),
    (QWidget, "mouseTracking", "hasMouseTracking", True),
    (QWidget, "windowOpacity", "windowOpacity", 0.5),
    (QWidget, "minimumWidth", "minimumWidth", 60),
    (QWidget, "acceptDrops", "acceptDrops", True),
    (QPlainTextEdit, "plainText", "toPlainText", "Active content"),
    (QLCDNumber, "intValue", "intValue", 80),
], ids=[
    "enabled", "visible", "text", "checked", "value", "geometry", "pos", "size",
    "windowTitle", "toolTip", "mouseTracking", "windowOpacity", "minimumWidth",
    "acceptDrops", "plainText", "intValue",
])
def test_widget_property_assignment_and_restore(widget_app, animation_clock, animated, widget_type, name, getter, assigned):
    app = widget_app
    widget = widget_type()
    widget.setGeometry(10, 20, 100, 60)
    if isinstance(widget, QPushButton):
        widget.setCheckable(True)
        widget.setText("Original")
    widget.show()
    read = getattr(widget, getter)
    original = read()
    assert original != assigned

    machine = chart(app)
    before, after = QState(machine), QState(machine)
    machine.setGlobalRestorePolicy(QState.RestoreProperties)
    machine.setAnimated(animated)
    after.assignProperty(widget, name.encode(), assigned)
    OnEvent(GO, before, after)
    OnEvent(BACK, after, before)
    motion = QPropertyAnimation(widget, name, machine)
    motion.setDuration(100)
    machine.addDefaultAnimation(motion)
    completed = []
    motion.finished.connect(lambda: completed.append(read()))
    assigned_values = []
    after.propertiesAssigned.connect(lambda: assigned_values.append(read()))

    start(app, machine, before)
    post(app, machine, GO)
    if animated:
        assert not assigned_values
        animation_clock(50)
        if type(assigned) in (int, float, QRect, QPoint, QSize):
            assert read() not in (original, assigned)
        animation_clock(60)
    assert read() == assigned
    assert assigned_values == [assigned]
    assert name.encode() not in widget.dynamicPropertyNames()

    post(app, machine, BACK)
    if animated:
        animation_clock(50)
        if type(assigned) in (int, float, QRect, QPoint, QSize):
            assert read() not in (original, assigned)
        animation_clock(60)
        assert completed == [assigned, original]
    assert read() == original


def test_read_only_widget_property_does_not_become_dynamic(widget_app):
    widget = QWidget()
    original = widget.width()
    machine = chart(widget_app)
    state = QState(machine)
    state.assignProperty(widget, "width", original + 20)
    start(widget_app, machine, state)
    assert widget.width() == original
    assert b"width" not in widget.dynamicPropertyNames()


@pytest.mark.parametrize("animated", [False, True])
@pytest.mark.parametrize("name,original", [("amount", 20), ("dynamic", 20), ("property", None)])
def test_qobject_property_assignment_and_restore(app, animation_clock, animated, name, original):
    class Target(QObject):
        def __init__(self):
            super().__init__()
            self._amount = 20

        @pyqtProperty(int)
        def amount(self):
            return self._amount

        @amount.setter
        def amount(self, value):
            self._amount = value

    target = Target()
    if name != "amount" and original is not None:
        target.setProperty(name, original)
    machine = chart(app)
    before, after = QState(machine), QState(machine)
    machine.setGlobalRestorePolicy(QState.RestoreProperties)
    machine.setAnimated(animated)
    after.assignProperty(target, name, 80)
    OnEvent(GO, before, after)
    OnEvent(BACK, after, before)
    animation = QPropertyAnimation(target, name, machine)
    animation.setDuration(100)
    machine.addDefaultAnimation(animation)

    start(app, machine, before)
    post(app, machine, GO)
    if animated:
        animation_clock(50)
        if original is not None:
            assert 20 < target.property(name) < 80
        animation_clock(60)
    assert target.property(name) == 80
    post(app, machine, BACK)
    if animated:
        animation_clock(50)
        if original is not None:
            assert 20 < target.property(name) < 80
        animation_clock(60)
    assert target.property(name) == original
    assert (name.encode() in target.dynamicPropertyNames()) == (name == "dynamic")


@pytest.mark.parametrize("appended", [False, True])
@pytest.mark.parametrize("cancel", [False, True])
@pytest.mark.parametrize("delay", [0, 10, 500, 2000])
def test_delayed_events_and_cancellation(app, appended, cancel, delay):
    now = [monotonic()]
    app._thread_data._set_timer_clock(lambda: now[0])
    try:
        machine = chart(app)
        before, after = QState(machine), QState(machine)
        OnEvent(GO, before, after)
        assert machine.postDelayedEvent(QEvent(GO), delay) == -1
        start(app, machine, before)
        ids = []
        if appended:
            thread = Thread(target=lambda: ids.append(machine.postDelayedEvent(QEvent(GO), delay)))
            thread.start()
            thread.join()
        else:
            ids.append(machine.postDelayedEvent(QEvent(GO), delay))
        timer = ids[0]
        assert timer >= 0
        if cancel:
            assert machine.cancelDelayedEvent(timer)
            assert not machine.cancelDelayedEvent(timer)
        now[0] += (delay + 1) / 1000
        app.processEvents()
        app.processEvents()
        assert machine.configuration() == {before if cancel else after}
        assert not machine.cancelDelayedEvent(timer)
    finally:
        app._thread_data._set_timer_clock(monotonic)


@pytest.mark.parametrize("order", list(permutations((GO, BACK, LEAVE))))
@pytest.mark.parametrize("high", [GO, BACK, LEAVE])
def test_priority_queue_fifo(app, order, high):
    machine = chart(app)
    state = QState(machine)
    seen = []
    for kind in order:
        t = OnEvent(kind, state)
        t.triggered.connect(lambda kind=kind: seen.append(kind))
    start(app, machine, state)
    for kind in order:
        machine.postEvent(QEvent(kind), machine.HighPriority if kind == high else machine.NormalPriority)
    app.processEvents()
    assert seen == [high, *(kind for kind in order if kind != high)]
    assert machine.configuration() == {state}


@pytest.mark.parametrize("animation_location", ["transition", "default", "group"])
@pytest.mark.parametrize("duration", [40, 100, 240])
@pytest.mark.parametrize("animated", [True, False])
def test_properties_assigned_follows_animation(app, monkeypatch, animation_location, duration, animated):
    monkeypatch.setattr(animation_module, "_animations_enabled", True)
    driver = _AnimationDriver.instance()
    now = [monotonic()]
    driver.setClock(lambda: now[0])
    try:
        machine, obj = chart(app), QObject()
        obj.setProperty("amount", 0)
        obj.setProperty("second", 100)
        before, after = QState(machine), QState(machine)
        after.assignProperty(obj, "amount", 100)
        after.assignProperty(obj, "second", 0)
        transition = OnEvent(GO, before, after)
        machine.setAnimated(animated)
        movement = QPropertyAnimation(obj, b"amount", machine)
        movement.setDuration(duration)
        if animation_location == "transition":
            transition.addAnimation(movement)
        elif animation_location == "default":
            machine.addDefaultAnimation(movement)
        else:
            group = QParallelAnimationGroup(machine)
            second = QPropertyAnimation(obj, b"second")
            second.setDuration(duration // 2)
            group.addAnimation(movement)
            group.addAnimation(second)
            transition.addAnimation(group)
        emitted = []
        after.propertiesAssigned.connect(lambda: emitted.append((obj.property("amount"), obj.property("second"))))
        start(app, machine, before)
        post(app, machine, GO)
        if animated:
            assert emitted == []
            now[0] += duration / 2000
            driver._tick()
            assert 0 < obj.property("amount") < 100
            assert emitted == []
            now[0] += duration / 1000
            driver._tick()
        assert emitted == [(100, 0)]
        assert movement.endValue() is None
    finally:
        for animation in tuple(driver._running):
            animation.stop()
        driver.setClock(None)


@pytest.mark.parametrize("type", [QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.KeyPress, QEvent.KeyRelease])
@pytest.mark.parametrize("modifiers", [Qt.NoModifier, Qt.ShiftModifier, Qt.ControlModifier])
@pytest.mark.parametrize("plain", [False, True])
def test_event_filter_through_qtest(type, modifiers, plain):
    with offscreen() as app:
        window = QWidget()
        window.resize(200, 120)
        button = QPushButton("Change", window)
        button.setGeometry(8, 8, 110, 32)
        machine = chart(window)
        before, after = QState(machine), QState(machine)
        mouse = type in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease)
        if plain:
            transition = QEventTransition(button, type, before)
        elif mouse:
            path = QPainterPath()
            path.addRect(0, 0, 110, 32)
            transition = QMouseEventTransition(button, type, Qt.LeftButton, before)
            transition.setHitTestPath(path)
            transition.setModifierMask(modifiers)
        else:
            transition = QKeyEventTransition(button, type, Qt.Key_Space, before)
            transition.setModifierMask(modifiers)
        transition.setTargetState(after)
        window.show()
        button.setFocus()
        start(app, machine, before)
        if mouse:
            QTest.mouseClick(button, Qt.LeftButton, modifiers)
        else:
            QTest.keyClick(button, Qt.Key_Space, modifiers)
        app.processEvents()
        assert machine.configuration() == {after}
        window.close()


def test_button_signal_assigns_and_restores_geometry():
    with offscreen() as app:
        window = QWidget()
        button = QPushButton("Go", window)
        button.setGeometry(0, 0, 80, 32)
        label = QWidget(window)
        baseline = QRect(0, 48, 80, 24)
        moved = QRect(80, 48, 80, 24)
        label.setGeometry(baseline)
        machine = chart(window)
        machine.setGlobalRestorePolicy(machine.RestoreProperties)
        before, after = QState(machine), QState(machine)
        before.addTransition(button.clicked, after)
        after.addTransition(button.clicked, before)
        after.assignProperty(label, "geometry", moved)
        window.resize(240, 120)
        window.show()
        start(app, machine, before)
        QTest.mouseClick(button)
        app.processEvents()
        assert machine.configuration() == {after} and label.geometry() == moved
        QTest.mouseClick(button)
        app.processEvents()
        assert machine.configuration() == {before} and label.geometry() == baseline
        window.close()


@pytest.mark.parametrize("invalid", ["compound", "history", "foreign", "parallel-root"])
@pytest.mark.parametrize("recover", [False, True])
def test_error_and_recovery(app, invalid, recover):
    machine = chart(app)
    entry, fallback = QState(machine), QState(machine)
    if recover:
        machine.setErrorState(fallback)
    expected = {
        "compound": machine.NoInitialStateError, "history": machine.NoDefaultStateInHistoryStateError,
        "foreign": machine.NoCommonAncestorForTransitionError,
        "parallel-root": machine.StateMachineChildModeSetToParallelError,
    }[invalid]
    if invalid == "compound":
        QState(entry)
    elif invalid == "history":
        history = QHistoryState(entry)
        entry.setInitialState(history)
        QState(entry)
    elif invalid == "foreign":
        foreign = QState()
        OnEvent(GO, entry, foreign)
    else:
        machine.setChildMode(machine.ParallelStates)
    start(app, machine, entry)
    if invalid == "foreign":
        post(app, machine, GO)
    assert machine.error() == expected
    assert machine.errorString()
    assert machine.isRunning() == recover
    if recover:
        assert machine.configuration() == {fallback}
    machine.clearError()
    assert machine.error() == machine.NoError and machine.errorString() == ""


def test_lifecycle_eventless_and_explicit_stop(app):
    machine = chart(app)
    a, b = QState(machine), QState()
    machine.addState(b)
    assert isinstance(a, QAbstractState)
    assert a.parentState() is a.machine() is machine
    transition = a.addTransition(b)
    assert a.transitions() == [transition]
    active, running = QSignalSpy(a.activeChanged), QSignalSpy(machine.runningChanged)
    started, stopped = QSignalSpy(machine.started), QSignalSpy(machine.stopped)
    machine.setInitialState(a)
    machine.setRunning(True)
    assert not machine.isRunning()
    app.processEvents()
    assert running == [[True]] and active == [[True], [False]]
    assert len(started) == 1 and machine.configuration() == {b}
    machine.setRunning(False)
    app.processEvents()
    assert running == [[True], [False]] and len(stopped) == 1
    a.removeTransition(transition)
    machine.removeState(b)
    assert not a.transitions() and b.machine() is None and transition.sourceState() is None


def test_transition_targets_multiple_parallel_regions(app):
    machine = chart(app)
    outside = QState(machine)
    parallel = QState(QState.ParallelStates, machine)
    regions, preferred = [], []
    for _ in range(3):
        region = QState(parallel)
        before, after = QState(region), QState(region)
        region.setInitialState(before)
        regions.append(region)
        preferred.append(after)
    transition = OnEvent(GO, outside)
    transition.setTargetStates(preferred[:2])
    start(app, machine, outside)
    post(app, machine, GO)
    assert machine.configuration() == {parallel, *regions, *preferred[:2], regions[2].initialState()}


def test_animation_retarget_starts_from_the_current_property(app, monkeypatch):
    monkeypatch.setattr(animation_module, "_animations_enabled", True)
    driver = _AnimationDriver.instance()
    now = [monotonic()]
    driver.setClock(lambda: now[0])
    try:
        machine, item = chart(app), QObject()
        item.setProperty("value", 0)
        before, middle, after = (QState(machine) for _ in range(3))
        middle.assignProperty(item, "value", 100)
        after.assignProperty(item, "value", 200)
        OnEvent(GO, before, middle)
        OnEvent(BACK, middle, after)
        animation = QPropertyAnimation(item, b"value", machine)
        animation.setDuration(100)
        machine.addDefaultAnimation(animation)
        complete = QSignalSpy(after.propertiesAssigned)
        start(app, machine, before)
        post(app, machine, GO)
        now[0] += 0.050
        driver._tick()
        halfway = item.property("value")
        assert 45 <= halfway <= 55
        post(app, machine, BACK)
        assert item.property("value") == halfway
        now[0] += 0.110
        driver._tick()
        assert item.property("value") == 200 and len(complete) == 1
    finally:
        for animation in tuple(driver._running):
            animation.stop()
        driver.setClock(None)


def test_input_path_and_modifiers_reject_nonmatches():
    from kestrelui.QtCore import QPoint

    with offscreen() as app:
        window = QWidget()
        window.resize(200, 120)
        machine = chart(window)
        before, after = QState(machine), QState(machine)
        path = QPainterPath()
        path.addRect(0, 0, 50, 50)
        t = QMouseEventTransition(window, QEvent.MouseButtonPress, Qt.LeftButton, before)
        t.setTargetState(after)
        t.setModifierMask(Qt.ShiftModifier)
        t.setHitTestPath(path)
        assert t.hitTestPath() == path
        window.show()
        start(app, machine, before)
        QTest.mouseClick(window, Qt.LeftButton, Qt.ShiftModifier, QPoint(80, 80))
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(20, 20))
        app.processEvents()
        assert machine.configuration() == {before}
        QTest.mouseClick(window, Qt.LeftButton, Qt.ShiftModifier, QPoint(40, 40))
        app.processEvents()
        assert machine.configuration() == {after}
        window.close()
