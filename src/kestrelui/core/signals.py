"""Signal descriptors, connections, slot annotations, and properties."""

from functools import partial
from inspect import CO_VARARGS, Parameter, signature
from threading import Event, local
from types import FunctionType, MethodType
import weakref

from kestrelui.core._dispatch import _virtual

from .eventloop import _current_data, _report_exception, _routing_lock
from .events import _MetaCallEvent
from .qt import Qt


_connection_lock = _routing_lock
_sender_context = local()
_AUTO = int(Qt.AutoConnection)
_DIRECT = int(Qt.DirectConnection)
_BLOCKING = int(Qt.BlockingQueuedConnection)
_ANY_THREAD = object()


def _sender_for(receiver):
    context = getattr(_sender_context, "current", None)
    if context is not None and context[0] is receiver:
        return None if context[1]._deleted else context[1]
    return None



def _sender_signal_index(receiver):
    context = getattr(_sender_context, "current", None)
    if context is None or context[0] is not receiver or context[1]._deleted:
        return -1
    return _meta_signal(context[1], context[2])[0]


def _meta_signal(source, key):
    from .metaobject import _signature
    from .object import QObject

    signal, overload = key
    meta = QObject.metaObject(source)
    index = meta.indexOfSignal(_signature(signal.name, signal._overloads[overload]))
    return index, meta.method(index)


def _notify_connection(source, hook, key):
    from .object import QObject

    callback = _virtual(source, hook)
    if getattr(callback, "__func__", None) is getattr(QObject, hook):
        return
    from .metaobject import QMetaMethod

    method = QMetaMethod() if key is None else _meta_signal(source, key)[1]
    try:
        callback(method)
    except BaseException:
        _report_exception()

def _positional_limit(slot):
    bound = type(slot) is MethodType
    function = slot.__func__ if bound else slot
    if (type(function) is FunctionType
            and "__signature__" not in function.__dict__
            and "__wrapped__" not in function.__dict__):
        code = function.__code__
        return None if code.co_flags & CO_VARARGS else max(0, code.co_argcount - bound)
    try:
        parameters = signature(slot).parameters.values()
    except (TypeError, ValueError):
        return None
    limit = 0
    for parameter in parameters:
        if parameter.kind == Parameter.VAR_POSITIONAL:
            return None
        if parameter.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD):
            limit += 1
    return limit


def _receiver_of(slot):
    from .object import QObject

    while isinstance(slot, partial):
        slot = slot.func
    candidate = getattr(slot, "__self__", slot)
    return candidate if isinstance(candidate, QObject) else None


def _slot_key(slot):
    if isinstance(slot, _BoundSignal):
        return slot._owner(), slot._key
    method = getattr(slot, "__func__", None)
    owner = getattr(slot, "__self__", None)
    if owner is None:
        return (id(slot),)
    return id(owner), method if method is not None else getattr(slot, "__name__", id(slot))


def _weak_invoker(slot, receiver, on_collect):
    if isinstance(slot, partial):
        inner = _weak_invoker(slot.func, receiver, on_collect)
        args, keywords = slot.args, slot.keywords

        def resolve():
            function = inner()
            return None if function is None else partial(function, *args, **keywords)

        return resolve
    if slot is receiver:
        return weakref.ref(receiver, on_collect)
    if getattr(slot, "__func__", None) is not None:
        return weakref.WeakMethod(slot, on_collect)
    ref = weakref.ref(receiver, on_collect)
    name = slot.__name__

    def resolve():
        target = ref()
        return None if target is None else getattr(target, name)

    return resolve


class Connection:
    """A handle for one signal subscription. It is truthy while connected."""

    __slots__ = ("_source", "_key", "_slot", "_resolver", "_receiver", "_slot_key",
                 "_limit", "_mode", "_thread", "_plain_thread", "_active", "__weakref__")

    def __init__(self, source, key, slot, receiver, mode):
        self._key = key
        self._slot_key = _slot_key(slot)
        if isinstance(slot, _BoundSignal):
            self._slot_key = (id(receiver), slot._key)
        self._limit = None if isinstance(slot, _BoundSignal) else _positional_limit(slot)
        self._mode = mode
        self._thread = None if receiver is not None else _current_data()
        self._plain_thread = None
        if receiver is None:
            if mode == _DIRECT:
                self._plain_thread = _ANY_THREAD
            elif mode == _AUTO:
                self._plain_thread = self._thread
        self._active = True
        self._slot = None
        self._resolver = None
        self._receiver = None
        self_ref = weakref.ref(self)

        def on_collect(_):
            connection = self_ref()
            if connection is not None:
                connection._active = False

        self._source = weakref.ref(source, on_collect)
        if receiver is not None:
            self._receiver = weakref.ref(receiver, on_collect)
            if isinstance(slot, _BoundSignal):
                self._slot = slot.emit
            else:
                self._resolver = _weak_invoker(slot, receiver, on_collect)
        else:
            self._slot = slot

    def __bool__(self):
        return self._active and self._source() is not None

    def _disconnect(self):
        with _connection_lock:
            self._active = False
            source = self._source()
            if source is not None:
                entries = source._signal_connections.get(self._key, ())
                kept = tuple(entry for entry in entries if entry is not self)
                if kept:
                    source._signal_connections[self._key] = kept
                else:
                    source._signal_connections.pop(self._key, None)
            receiver = self._receiver() if self._receiver is not None else None
            if receiver is not None:
                receiver._incoming_connections.discard(self)

    def _invoke(self, args, sender, receiver):
        slot = self._slot if self._resolver is None else self._resolver()
        if slot is None:
            return
        if receiver is not None:
            previous = getattr(_sender_context, "current", None)
            _sender_context.current = (receiver, sender, self._key) if sender is not None else None
        try:
            slot(*args)
        except BaseException:
            _report_exception()
        finally:
            if receiver is not None:
                _sender_context.current = previous


class _BoundSignal:
    """A signal overload bound to one emitting object."""

    __slots__ = ("_owner", "_key", "_signal")

    def __init__(self, owner, signal, overload):
        self._owner = weakref.ref(owner)
        self._signal = signal
        self._key = signal, overload

    def _source(self):
        source = self._owner()
        if source is None or source._deleted:
            raise RuntimeError("wrapped object has been deleted")
        return source

    def __getitem__(self, types):
        if isinstance(types, list):
            types = tuple(types)
        elif not isinstance(types, tuple):
            types = (types,)
        try:
            overload = self._signal._overloads.index(types)
        except ValueError:
            raise KeyError(types) from None
        return _BoundSignal(self._source(), self._signal, overload)

    def connect(self, slot, type=Qt.AutoConnection):
        """Connect a callable or bound signal. A duplicate unique request returns None."""
        source = self._source()
        if isinstance(slot, _BoundSignal):
            receiver = slot._source()
            key = id(receiver), slot._key
        elif callable(slot):
            receiver = _receiver_of(slot)
            key = _slot_key(slot)
        else:
            raise TypeError("slot must be callable or a bound signal")
        mode = int(type) & ~int(Qt.UniqueConnection)
        if mode not in (Qt.AutoConnection, Qt.DirectConnection, Qt.QueuedConnection,
                        Qt.BlockingQueuedConnection):
            raise ValueError("invalid connection type")
        connection = Connection(source, self._key, slot, receiver, mode)
        with _connection_lock:
            source._check_alive()
            if receiver is not None and receiver.__dict__.get("_deleted", False):
                receiver._check_alive()
            entries = self._prune(source)
            if type & Qt.UniqueConnection and any(entry._slot_key == key for entry in entries):
                return None
            source._signal_connections[self._key] = (*entries, connection)
            if receiver is not None:
                incoming = receiver.__dict__.get("_incoming_connections")
                if incoming is None:
                    incoming = receiver._incoming_connections = set()
                incoming.difference_update([entry for entry in incoming if not entry._active])
                incoming.add(connection)
        _notify_connection(source, "connectNotify", self._key)
        return connection

    def disconnect(self, slot=None):
        """Disconnect all slots, a particular callable, or one connection handle."""
        source = self._source()
        with _connection_lock:
            entries = self._prune(source)
            if isinstance(slot, Connection):
                matches = tuple(entry for entry in entries if entry is slot)
            elif slot is None:
                matches = entries
            else:
                key = (id(slot._owner()), slot._key) if isinstance(slot, _BoundSignal) else _slot_key(slot)
                matches = tuple(entry for entry in entries if entry._slot_key == key)
            if not matches:
                raise TypeError("slot is not connected")
            for entry in matches:
                entry._disconnect()
        _notify_connection(source, "disconnectNotify", self._key)

    def _prune(self, source):
        with _connection_lock:
            entries = source._signal_connections.get(self._key, ())
            active = tuple(entry for entry in entries if entry._active)
            if active:
                source._signal_connections[self._key] = active
            else:
                source._signal_connections.pop(self._key, None)
            return active

    def emit(self, *args):
        """Invoke direct slots and post queued calls to their destination threads."""
        source = self._owner()
        if source is None or source._deleted:
            raise RuntimeError("wrapped object has been deleted")
        self._emit(source, args)

    def _emit(self, source, args, *, force=False):
        if source._signals_blocked and not force:
            return
        entries = source._signal_connections.get(self._key, ())
        if not entries:
            return
        current = _current_data()
        nargs = len(args)
        saw_dead = False
        for entry in entries:
            if not entry._active:
                saw_dead = True
                continue
            limit = entry._limit
            passed = args if limit is None or limit >= nargs else args[:limit]
            if entry._plain_thread is current or entry._plain_thread is _ANY_THREAD:
                # Plain callables have no QObject sender context or weak resolver.
                try:
                    entry._slot(*passed)
                except BaseException:
                    _report_exception()
                continue
            mode = entry._mode
            receiver = None
            destination = entry._thread
            if entry._receiver is not None:
                receiver = entry._receiver()
                if receiver is None:
                    saw_dead = True
                    continue
                destination = receiver.__dict__.get("_thread_data")
                if destination is None or receiver._deleted:
                    continue
            if mode == _DIRECT or (mode == _AUTO and destination is current):
                entry._invoke(passed, source, receiver)
                continue
            done = None
            with _routing_lock:
                if receiver is not None:
                    if receiver._deleted:
                        continue
                    destination = receiver._thread_data
                if mode == _BLOCKING:
                    if destination is current:
                        raise RuntimeError("blocking queued connection to the current thread")
                    done = Event()
                destination._post(receiver, _MetaCallEvent(entry, passed, self._owner, done))
            if done is not None:
                done.wait()
        if saw_dead:
            self._prune(source)


class Signal:
    """Declare a signal on a QObject subclass, optionally with multiple overloads."""

    __slots__ = ("_overloads", "name", "arguments")

    def __init__(self, *types, name=None, arguments=None):
        self._overloads = tuple(tuple(typeset) for typeset in types) if types and isinstance(types[0], list) else (types,)
        self.name = name
        self.arguments = tuple(arguments or ())

    def __set_name__(self, owner, name):
        if self.name is None:
            self.name = name

    def __get__(self, instance, owner=None):
        return self if instance is None else _BoundSignal(instance, self, 0)


def Slot(*types, name=None, result=None):
    """Record a slot signature while preserving the decorated callable."""

    def decorate(function):
        signatures = getattr(function, "__kestrelui_slots__", ())
        function.__kestrelui_slots__ = (*signatures, (types, name, result))
        return function

    return decorate


class Property(property):
    """A Python descriptor carrying the declared type and notification signal."""

    def __init__(self, type, fget=None, fset=None, freset=None, doc=None, *, notify=None):
        super().__init__(fget, fset, None, doc)
        self.type = type
        self.freset = freset
        self.notify = notify

    def __call__(self, function):
        return self.getter(function)

    def getter(self, function):
        """Return a property with the supplied getter and the same metadata."""
        return type(self)(self.type, function, self.fset, self.freset, notify=self.notify)

    def setter(self, function):
        """Return a property with the supplied setter and the same metadata."""
        return type(self)(self.type, self.fget, function, self.freset, self.__doc__, notify=self.notify)

    def resetter(self, function):
        """Return a property with the supplied reset function."""
        return type(self)(self.type, self.fget, self.fset, function, self.__doc__, notify=self.notify)


pyqtSignal = Signal
pyqtSlot = Slot
pyqtProperty = Property
