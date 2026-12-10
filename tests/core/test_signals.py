"""Signal dispatch, slot signatures, connection ownership, and properties."""

from functools import partial
import gc
import sys
import weakref

import pytest

from kestrelui.core import (
    Property, QCoreApplication, QObject, Qt, Signal, Slot,
    pyqtProperty, pyqtSignal, pyqtSlot,
)


class Emitter(QObject):
    fired = Signal(bool)
    pair = Signal(int, str)
    overload = Signal([int], [str], [], [int, str])
    named = Signal(int, name="custom", arguments=["value"])


class Receiver(QObject):
    def __init__(self):
        super().__init__()
        self.values = []

    def put(self, value):
        self.values.append(value)

    def capture(self, value):
        self.values.append((self.sender(), value))


def test_signal_trims_to_zero_arguments():
    source, seen = Emitter(), []
    source.fired.connect(lambda: seen.append("called"))
    source.fired.emit(True)
    assert seen == ["called"]


def test_signal_trims_to_one_argument():
    source, seen = Emitter(), []

    def slot(value):
        seen.append(value)

    source.pair.connect(slot)
    source.pair.emit(4, "text")
    assert seen == [4]


def test_varargs_receive_every_argument():
    source, seen = Emitter(), []
    source.pair.connect(lambda *values: seen.append(values))
    source.pair.emit(4, "text")
    assert seen == [(4, "text")]


def test_bound_method_inspection():
    source, receiver = Emitter(), Receiver()
    source.pair.connect(receiver.put)
    source.pair.emit(7, "unused")
    assert receiver.values == [7]


def test_partial_inspection():
    source, seen = Emitter(), []
    source.pair.connect(partial(lambda prefix, value: seen.append((prefix, value)), "prefix"))
    source.pair.emit(8, "unused")
    assert seen == [("prefix", 8)]


def test_callable_object_inspection():
    class Collector:
        def __call__(self, value):
            seen.append(value)

    source, seen = Emitter(), []
    source.pair.connect(Collector())
    source.pair.emit(5, "unused")
    assert seen == [5]


def test_inspectable_builtin_is_trimmed():
    source, seen = Emitter(), []
    source.pair.connect(seen.append)
    source.pair.emit(9, "unused")
    assert seen == [9]


def test_builtin_without_signature_gets_all_arguments():
    source, seen = Emitter(), {}
    source.pair.connect(seen.update)
    source.pair.emit()
    assert seen == {}
    source.fired.connect(seen.update)
    source.fired.emit({"key": 3})
    assert seen == {"key": 3}


def test_positional_only_slot():
    source, seen = Emitter(), []

    def collect(value, /):
        seen.append(value)

    source.pair.connect(collect)
    source.pair.emit(4, "unused")
    assert seen == [4]


def test_optional_keyword_only_parameter_is_untouched():
    source, seen = Emitter(), []
    source.pair.connect(lambda value, *, label="default": seen.append((value, label)))
    source.pair.emit(4, "ignored")
    assert seen == [(4, "default")]


def test_overload_default_is_first_without_strict_validation():
    source, seen = Emitter(), []
    source.overload[int].connect(seen.append)
    source.overload.emit("not an int")
    assert seen == ["not an int"]


def test_overloads_route_independently():
    source, integers, strings = Emitter(), [], []
    source.overload.connect(integers.append)
    source.overload[str].connect(strings.append)
    source.overload[str].emit("value")
    source.overload[int].emit(3)
    assert integers == [3]
    assert strings == ["value"]


def test_overload_selection_accepts_empty_and_multiple_signatures():
    source, seen = Emitter(), []
    source.overload[()].connect(lambda: seen.append(()))
    source.overload[int, str].connect(lambda *args: seen.append(args))
    source.overload[()].emit()
    source.overload[int, str].emit(1, "a")
    assert seen == [(), (1, "a")]


def test_unknown_overload_rejected():
    with pytest.raises(KeyError):
        Emitter().overload[float]


def test_signal_metadata():
    assert Emitter.named.name == "custom"
    assert Emitter.named.arguments == ("value",)
    assert Emitter.fired.name == "fired"


def test_signal_chain_passes_arguments():
    source, sink, seen = Emitter(), Emitter(), []
    source.fired.connect(sink.fired)
    sink.fired.connect(seen.append)
    source.fired.emit(True)
    assert seen == [True]


def test_signal_chain_does_not_keep_sink_alive():
    source, sink = Emitter(), Emitter()
    handle = source.fired.connect(sink.fired)
    ref = weakref.ref(sink)
    del sink
    gc.collect()
    assert ref() is None
    assert not handle


def test_unique_connections_reject_duplicate_plain_slots():
    source, seen = Emitter(), []
    assert source.fired.connect(seen.append, Qt.UniqueConnection)
    assert source.fired.connect(seen.append, Qt.UniqueConnection) is None
    source.fired.emit(True)
    assert seen == [True]


def test_unique_connections_reject_duplicate_bound_methods():
    source, receiver = Emitter(), Receiver()
    assert source.fired.connect(receiver.put, Qt.DirectConnection | Qt.UniqueConnection)
    assert source.fired.connect(receiver.put, Qt.UniqueConnection) is None


def test_unique_connections_distinguish_signal_overloads():
    source, sink = Emitter(), Emitter()
    assert source.fired.connect(sink.overload[int], Qt.UniqueConnection)
    assert source.fired.connect(sink.overload[str], Qt.UniqueConnection)
    assert source.fired.connect(sink.overload[int], Qt.UniqueConnection) is None


def test_disconnect_handle_only_removes_one_connection():
    source, seen = Emitter(), []
    first = source.fired.connect(seen.append)
    second = source.fired.connect(seen.append)
    source.fired.disconnect(first)
    source.fired.emit(True)
    assert not first and second and seen == [True]


def test_disconnect_slot_removes_matching_connections():
    source, seen = Emitter(), []
    source.fired.connect(seen.append)
    source.fired.connect(seen.append)
    source.fired.disconnect(seen.append)
    source.fired.emit(True)
    assert seen == []


def test_disconnect_without_slot_removes_current_overload():
    source, seen = Emitter(), []
    source.overload[int].connect(seen.append)
    source.overload[str].connect(seen.append)
    source.overload.disconnect()
    source.overload.emit(1)
    source.overload[str].emit("a")
    assert seen == ["a"]


def test_disconnect_unconnected_raises():
    source = Emitter()
    with pytest.raises(TypeError):
        source.fired.disconnect(print)
    with pytest.raises(TypeError):
        source.fired.disconnect()


def test_disconnect_signal_target():
    source, receiver = Emitter(), Emitter()
    handle = source.fired.connect(receiver.fired)
    source.fired.disconnect(receiver.fired)
    assert not handle


def test_noncallable_slot_rejected():
    source = Emitter()
    with pytest.raises(TypeError):
        source.fired.connect(42)


def test_deleted_receiver_auto_disconnects(app):
    source, receiver = Emitter(), Receiver()
    handle = source.fired.connect(receiver.put)
    receiver.deleteLater()
    app.processEvents()
    source.fired.emit(True)
    assert not handle
    assert receiver.values == []


def test_collected_receiver_auto_disconnects():
    source, receiver = Emitter(), Receiver()
    handle = source.fired.connect(receiver.put)
    ref = weakref.ref(receiver)
    del receiver
    gc.collect()
    assert ref() is None
    assert not handle
    source.fired.emit(True)


def test_partial_bound_receiver_is_weak():
    source, receiver = Emitter(), Receiver()
    handle = source.fired.connect(partial(receiver.put, "fixed"))
    source.fired.emit(True)
    assert receiver.values == ["fixed"]
    ref = weakref.ref(receiver)
    del receiver
    gc.collect()
    assert ref() is None
    assert not handle


def test_plain_function_connection_is_strong():
    source, seen = Emitter(), []
    slot = lambda: seen.append(True)
    ref = weakref.ref(slot)
    handle = source.fired.connect(slot)
    del slot
    assert ref() is not None
    source.fired.emit(True)
    assert seen == [True]
    source.fired.disconnect(handle)


def test_sender_in_direct_slot_and_outside():
    source, receiver = Emitter(), Receiver()
    source.fired.connect(receiver.capture)
    source.fired.emit(True)
    assert receiver.values == [(source, True)]
    assert receiver.sender() is None


def test_sender_context_is_restored_after_nested_signal():
    first, second, receiver = Emitter(), Emitter(), Receiver()
    second.fired.connect(receiver.capture)

    class Relay(Receiver):
        def relay(self):
            self.values.append(self.sender())
            second.fired.emit(False)
            self.values.append(self.sender())

    relay = Relay()
    first.fired.connect(relay.relay)
    first.fired.emit(True)
    assert relay.values == [first, first]
    assert receiver.values == [(second, False)]


def test_queued_slot_records_sender(app):
    source, receiver = Emitter(), Receiver()
    source.fired.connect(receiver.capture, Qt.QueuedConnection)
    source.fired.emit(True)
    assert receiver.values == []
    app.processEvents()
    assert receiver.values == [(source, True)]
    assert receiver.sender() is None


def test_queued_arguments_are_passed_by_reference(app):
    source, receiver = Emitter(), Receiver()
    value = []
    source.fired.connect(receiver.put, Qt.QueuedConnection)
    source.fired.emit(value)
    value.append(1)
    app.processEvents()
    assert receiver.values[0] is value


def test_queued_receiver_stays_alive_until_delivery(app):
    source, receiver = Emitter(), Receiver()
    source.fired.connect(receiver.put, Qt.QueuedConnection)
    source.fired.emit(True)
    ref = weakref.ref(receiver)
    del receiver
    gc.collect()
    assert ref() is not None
    app.processEvents()
    gc.collect()
    assert ref() is None


def test_slot_exception_goes_to_hook_without_aborting_emit(monkeypatch):
    source, errors, seen = Emitter(), [], []
    monkeypatch.setattr(sys, "excepthook", lambda *info: errors.append(info))

    def broken():
        raise TypeError("error inside slot")

    source.fired.connect(broken)
    source.fired.connect(seen.append)
    source.fired.emit(True)
    assert seen == [True]
    assert len(errors) == 1 and errors[0][0] is TypeError
    assert str(errors[0][1]) == "error inside slot"
    assert errors[0][2] is not None


def test_blocked_signals_return_previous_state():
    source, seen = Emitter(), []
    source.fired.connect(seen.append)
    assert source.blockSignals(True) is False
    assert source.signalsBlocked()
    source.fired.emit(True)
    assert source.blockSignals(False) is True
    source.fired.emit(False)
    assert seen == [False]


def test_compatibility_aliases_are_identical():
    assert pyqtSignal is Signal
    assert pyqtSlot is Slot
    assert pyqtProperty is Property


def test_slot_decorator_preserves_function_and_records_signature():
    @Slot(int, name="square", result=int)
    def square(value):
        return value * value

    assert square(3) == 9
    assert square.__kestrelui_slots__ == (((int,), "square", int),)


def test_property_direct_style_with_notification():
    class Model(QObject):
        changed = Signal(int)

        def get_value(self):
            return getattr(self, "_value", 0)

        def set_value(self, value):
            self._value = value
            self.changed.emit(value)

        value = Property(int, get_value, set_value, notify=changed)

    model, updates = Model(), []
    model.changed.connect(updates.append)
    assert model.property("value") == 0
    assert model.setProperty("value", 12) is True
    assert model.value == 12
    assert updates == [12]
    assert Model.value.notify is Model.changed


def test_property_decorator_style_with_setter():
    class Model(QObject):
        changed = Signal(int)

        @Property(int, notify=changed)
        def value(self):
            """Return the model's current value."""
            return getattr(self, "_value", 0)

        @value.setter
        def value(self, number):
            self._value = number

    model = Model()
    model.value = 7
    assert model.value == 7
    assert Model.value.type is int
    assert Model.value.notify is Model.changed
    assert Model.value.__doc__ == "Return the model's current value."


def test_read_only_property_cannot_be_written_through_qobject():
    class Model(QObject):
        @Property(int)
        def value(self):
            return 5

    model = Model()
    assert model.setProperty("value", 9) is False
    assert model.property("value") == 5


def test_blocking_queued_to_same_thread_raises():
    source, receiver = Emitter(), Receiver()
    source.fired.connect(receiver.put, Qt.BlockingQueuedConnection)
    with pytest.raises(RuntimeError, match="current thread"):
        source.fired.emit(True)
    assert receiver.values == []


def test_disconnect_during_emission_skips_removed_slot():
    source, seen = Emitter(), []
    source.fired.connect(lambda: source.fired.disconnect(handle))
    handle = source.fired.connect(seen.append)
    source.fired.emit(True)
    assert seen == []


def test_queued_plain_function_uses_connecting_thread(app):
    source, seen = Emitter(), []
    source.fired.connect(seen.append, Qt.QueuedConnection)
    source.fired.emit(True)
    assert not seen
    QCoreApplication.sendPostedEvents()
    assert seen == [True]


@pytest.mark.parametrize("shadow", ["class", "instance"])
def test_object_lifetime_uses_the_owned_children_list(shadow):
    from kestrelui.core import delete, isDeleted

    class Browser(QObject):
        @staticmethod
        def children(path):
            return list(path.iterdir())

    owner = Browser() if shadow == "class" else QObject()
    child = QObject(owner)
    if shadow == "instance":
        owner.children = "application field"
    assert QObject.children(owner) == [child]
    delete(owner)
    assert isDeleted(owner) and isDeleted(child)
