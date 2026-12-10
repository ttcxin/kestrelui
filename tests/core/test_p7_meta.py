"""Meta-object metadata, invocation and signal helper behavior."""

from enum import IntFlag
from threading import Event
from time import monotonic, sleep

import pytest

from kestrelui.QtCore import (
    Q_ARG, Q_ENUM, Q_RETURN_ARG, QMetaMethod, QMetaObject, QObject, QObjectCleanupHandler,
    QSignalBlocker, QSignalMapper, QThread, Qt, delete, isDeleted,
    pyqtClassInfo, pyqtProperty, pyqtSignal, pyqtSlot,
)
from kestrelui.QtWidgets import QApplication, QPushButton, QWidget
from kestrelui.platform.offscreen import OffscreenPlatform


@pyqtClassInfo("author", "Kestrel")
class Receiver(QObject):
    changed = pyqtSignal(int, arguments=["newValue"])
    overloaded = pyqtSignal([int], [str])

    class Option(IntFlag):
        Read = 1
        Write = 2
        Extra = 4

    Q_ENUM(Option)
    pyqtClassInfo("purpose", "test")

    def __init__(self):
        super().__init__()
        self._number = 0
        self.calls = []

    @pyqtSlot(int, name="twice", result=int)
    def double(self, number):
        self.calls.append((number, QThread.currentThread()))
        return number * 2

    @pyqtProperty(int, notify=changed)
    def number(self):
        return self._number

    @number.setter
    def number(self, value):
        self._number = value
        self.changed.emit(value)

    @number.resetter
    def number(self):
        self.number = 0


def test_meta_object_declarations():
    receiver = Receiver()
    meta = receiver.metaObject()
    assert meta.className() == "Receiver"
    assert meta.superClass().className() == "QObject"
    assert meta.methodCount() > meta.methodOffset()
    assert meta.method(meta.indexOfSignal("changed(int)")).parameterNames() == [b"newValue"]
    assert meta.indexOfSignal(b"overloaded(QString)") >= meta.methodOffset()
    assert meta.indexOfSlot("changed(int)") == -1
    slot = meta.method(meta.indexOfSlot(b"twice( int )"))
    assert slot.methodType() == QMetaMethod.Slot
    assert slot.name() == b"twice" and slot.methodSignature() == b"twice(int)"
    assert slot.parameterTypes() == [b"int"] and slot.parameterNames() == [b"number"]
    assert slot.invoke(receiver, Q_RETURN_ARG(int), Q_ARG(int, 21)) == 42
    assert meta.indexOfMethod("missing(int)") == -1
    assert not meta.method(-1).isValid()
    prop = meta.property(meta.indexOfProperty("number"))
    assert prop.typeName() == "int" and prop.isWritable()
    assert prop.hasNotifySignal()
    assert prop.notifySignal().methodSignature() == b"changed(int)"
    assert prop.write(receiver, 3) and prop.read(receiver) == 3
    assert prop.reset(receiver) and prop.read(receiver) == 0
    assert meta.indexOfProperty("objectName") >= 0
    assert meta.classInfo(meta.indexOfClassInfo("author")).value() == "Kestrel"
    assert meta.classInfo(meta.indexOfClassInfo("purpose")).value() == "test"


@pytest.mark.parametrize("number", range(8))
def test_registered_flag_introspection(number):
    meta = Receiver().metaObject()
    assert meta.enumeratorCount() == 1
    enum = meta.enumerator(meta.indexOfEnumerator("Option"))
    assert enum.isValid() and enum.isFlag() and enum.isScoped()
    assert enum.scope() == "Receiver" and enum.keyCount() == 3
    names = enum.valueToKeys(number)
    if number:
        assert enum.keysToValue(names) == (number, True)
    else:
        assert names == b""
    assert enum.keyToValue("Option::Read") == (1, True)
    assert enum.keyToValue("unknown") == (-1, False)


@pytest.mark.parametrize("mode", [Qt.AutoConnection, Qt.DirectConnection, Qt.QueuedConnection,
                                 Qt.BlockingQueuedConnection])
@pytest.mark.parametrize("from_worker", [False, True])
def test_invocation_and_affinity(app, mode, from_worker):
    receiver = Receiver()
    results, errors = [], []
    completed = Event()

    def invoke():
        try:
            args = (Q_RETURN_ARG(int),) if mode == Qt.BlockingQueuedConnection or mode == Qt.DirectConnection else ()
            results.append(QMetaObject.invokeMethod(receiver, "twice", mode, *args, Q_ARG(int, 9)))
        except RuntimeError as error:
            errors.append(str(error))
        finally:
            completed.set()

    worker = QThread.create(invoke) if from_worker else None
    if worker:
        worker.start()
    else:
        invoke()
    deadline = monotonic() + 2
    expect_failure = mode == Qt.BlockingQueuedConnection and not from_worker
    while monotonic() < deadline and (not completed.is_set() or not (receiver.calls or errors)):
        app.processEvents()
        sleep(0.001)
    if worker:
        assert worker.wait(1000)
    if expect_failure:
        assert "deadlock" in errors[0]
        assert not receiver.calls
    else:
        assert not errors
        target = worker if from_worker and mode == Qt.DirectConnection else app.thread()
        assert receiver.calls == [(9, target)]
        assert results == ([18] if mode in (Qt.DirectConnection, Qt.BlockingQueuedConnection) else [None])


def test_invoke_plain_method_and_signal(app):
    receiver = Receiver()
    observed = []
    receiver.overloaded[str].connect(observed.append)
    QMetaObject.invokeMethod(receiver, "overloaded", Q_ARG(str, "message"))
    assert observed == ["message"]
    QMetaObject.invokeMethod(receiver, "setObjectName", Q_ARG("QString", "node"))
    assert receiver.objectName() == "node"
    with pytest.raises(RuntimeError, match="no matching"):
        QMetaObject.invokeMethod(receiver, "twice", Q_ARG(str, "invalid"))
    with pytest.raises(RuntimeError, match="cannot return"):
        QMetaObject.invokeMethod(receiver, "twice", Qt.QueuedConnection, Q_RETURN_ARG(int), Q_ARG(int, 1))


def test_connect_slots_by_name_selects_decorated_overload(app):
    class Panel(QObject):
        def __init__(self):
            super().__init__()
            self.received = []

        @pyqtSlot(str)
        def on_node_overloaded(self, value):
            self.received.append(value)

    receiver = Receiver()
    panel = Panel()
    receiver.setParent(panel)
    receiver.setObjectName("node")
    QMetaObject.connectSlotsByName(panel)
    receiver.overloaded[int].emit(10)
    receiver.overloaded[str].emit("matched")
    assert panel.received == ["matched"]


@pytest.mark.parametrize("initial", [False, True])
def test_signal_blocker_restores_and_reblocks(initial):
    receiver = Receiver()
    calls = []
    receiver.changed.connect(calls.append)
    receiver.blockSignals(initial)
    with QSignalBlocker(receiver) as blocker:
        receiver.changed.emit(1)
        blocker.unblock()
        assert receiver.signalsBlocked() == initial
        receiver.changed.emit(2)
        blocker.reblock()
        receiver.changed.emit(3)
    assert receiver.signalsBlocked() == initial
    receiver.changed.emit(4)
    assert calls == ([] if initial else [2, 4])


def test_button_autoconnection_and_mapped_overloads():
    app = QApplication(["test"], platform=OffscreenPlatform())
    try:
        class Panel(QWidget):
            def __init__(self):
                super().__init__()
                self.calls = []

            @pyqtSlot()
            def on_okButton_clicked(self):
                self.calls.append("ok")

        panel = Panel()
        mapper = QSignalMapper(panel)
        buttons = [QPushButton(text, panel) for text in ("OK", "Retry", "Skip")]
        buttons[0].setObjectName("okButton")
        messages, numbers, legacy, objects = [], [], [], []
        mapper.mappedInt.connect(numbers.append)
        mapper.mappedString.connect(messages.append)
        mapper.mapped[str].connect(legacy.append)
        mapper.mappedObject.connect(objects.append)
        QMetaObject.connectSlotsByName(panel)
        for index, button in enumerate(buttons):
            mapper.setMapping(button, index)
            mapper.setMapping(button, button.text())
            button.clicked.connect(mapper.map)
            button.click()
        mapper.setMapping(buttons[0], panel)
        mapper.map(buttons[0])
        assert panel.calls == ["ok"]
        assert numbers == [0, 1, 2, 0]
        assert messages == legacy == ["OK", "Retry", "Skip", "OK"]
        assert objects == [panel]
        assert mapper.mapping(2) is buttons[2]
        delete(buttons[2])
        assert mapper.mapping(2) is None
    finally:
        delete(app)


def test_qobject_cleanup_handler_tracks_explicit_destruction():
    handler = QObjectCleanupHandler()
    first, second, third = QObject(), QObject(), QObject()
    assert handler.isEmpty()
    for obj in (first, second, third):
        assert handler.add(obj) is obj
    handler.remove(first)
    delete(second)
    assert not handler.isEmpty()
    handler.clear()
    assert handler.isEmpty() and isDeleted(third)
    assert not isDeleted(first)


def test_slot_autoconnection_prefers_exact_signature(app):
    class Source(QObject):
        changed = pyqtSignal([int], [int, str])

    class Target(QObject):
        def __init__(self):
            super().__init__()
            self.values = []

        @pyqtSlot(int)
        def on_child_changed(self, value):
            self.values.append(value)

    target = Target()
    source = Source(target)
    source.setObjectName("child")
    QMetaObject.connectSlotsByName(target)
    source.changed[int, str].emit(1, "wide overload")
    source.changed[int].emit(2)
    assert target.values == [2]
