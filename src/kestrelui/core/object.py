"""The object tree, ownership, event handling, and thread affinity."""

from inspect import signature
import sys as _sys
import re
import weakref

from kestrelui.core._dispatch import _signal, _virtual

from .eventloop import ThreadData, _current_data, _report_exception, _routing_lock
from .events import QChildEvent, QDynamicPropertyChangeEvent, QEvent, _DeferredDeleteEvent
from .qt import Qt
from .regularexpression import QRegularExpression
from .signals import (
    Connection as _Connection, Property, Signal, _BoundSignal, _connection_lock, _notify_connection,
    _sender_for, _sender_signal_index,
)


def _accepts_arguments(method, *args):
    if not callable(method):
        return False
    try:
        signature(method).bind(*args)
    except (TypeError, ValueError):
        return False
    return True


def _method_property(obj, name):
    # Indexed methods such as data(index) cannot read a scalar property.
    suffix = name[:1].upper() + name[1:]
    aliases = obj._property_setter_aliases
    setter_name = aliases.get(name, "set" + suffix)
    cls = type(obj)
    setter = getattr(cls, setter_name, None) if setter_name is not None else None
    setter = setter.__get__(obj, cls) if callable(setter) else None
    if setter_name is None or _accepts_arguments(setter, None):
        for getter_name in (name, "is" + suffix, "has" + suffix, "to" + suffix):
            getter = getattr(cls, getter_name, None)
            if callable(getter):
                getter = getter.__get__(obj, cls)
                if _accepts_arguments(getter):
                    return getter, setter
    return None, None


def _read_named_property(obj, name):
    descriptor = getattr(type(obj), name, None)
    if isinstance(descriptor, Property):
        return type(obj).property(obj, name) if descriptor.fget is not None else None
    if isinstance(descriptor, property):
        return getattr(obj, name) if descriptor.fget is not None else None
    getter, _ = _method_property(obj, name)
    return getter() if getter is not None else type(obj).property(obj, name)


def _write_named_property(obj, name, value):
    descriptor = getattr(type(obj), name, None)
    if isinstance(descriptor, Property):
        type(obj).setProperty(obj, name, value)
    elif isinstance(descriptor, property):
        if descriptor.fset is not None:
            setattr(obj, name, value)
    else:
        getter, setter = _method_property(obj, name)
        if setter is not None:
            setter(value)
        elif getter is None:
            type(obj).setProperty(obj, name, value)


class _QObjectType(type):
    """Allow QObject subclasses to combine their metaclass with other bases."""



class _StaticMetaObject:
    def __get__(self, instance, owner):
        from .metaobject import _meta_for_class

        return _meta_for_class(owner)

class QObject(metaclass=_QObjectType):
    """Base class for objects with signals, event handling, and parent ownership.

    Explicit deletion emits destroyed and deletes the children. Python garbage
    collection releases references without running either destruction step.
    """

    staticMetaObject = _StaticMetaObject()
    destroyed = Signal(object)
    objectNameChanged = Signal(str)
    _property_setter_aliases = {}

    def __init__(self, parent=None):
        self._deleted = False
        self._destroying = False
        self._moving = False
        self._delete_posted = False
        self._timer_ref = weakref.ref(self)
        self._parent_ref = None
        self._children = []
        self._send_child_added = True
        self._object_name = ""
        self._properties = {}
        self._event_filters = []
        self._signals_blocked = False
        self._signal_connections = {}
        self.__dict__.setdefault("_incoming_connections", set())
        self._thread_data = _current_data()
        self._parked = False
        if parent is not None:
            type(self).setParent(self, parent)

    def metaObject(self):
        """Return the metadata for the object's Python class."""
        from .metaobject import _meta_for_class

        self._check_alive()
        return _meta_for_class(type(self))


    def inherits(self, className):
        """Return whether the class name appears in this object's QObject ancestry."""
        self._check_alive()
        return any(cls.__name__ == className and issubclass(cls, QObject)
                   for cls in type(self).__mro__)

    def isWidgetType(self):
        """Return whether this is a QWidget object."""
        self._check_alive()
        return bool(getattr(type(self), "_qobject_widget_type", False))

    def isWindowType(self):
        """Return whether this is a QWindow object."""
        self._check_alive()
        return bool(getattr(type(self), "_qobject_window_type", False))

    def pyqtConfigure(self, **properties):
        """Set writable properties and connect slots by member name."""
        self._check_alive()
        for name, value in properties.items():
            descriptor = getattr(type(self), name, None)
            if isinstance(descriptor, Signal):
                descriptor.__get__(self).connect(value)
            elif isinstance(descriptor, property) and descriptor.fset is not None:
                descriptor.__set__(self, value)
            else:
                _, setter = _method_property(self, name)
                if setter is None:
                    raise AttributeError(f"{name!r} is not a writable Qt property or signal")
                setter(value)

    def connectNotify(self, signal):
        """Receive a notification after a signal connection is installed."""
        return self._check_alive()

    def disconnectNotify(self, signal):
        """Receive a notification after a signal disconnection."""
        return self._check_alive()

    def isSignalConnected(self, signal):
        """Return whether a signal described by a meta-method has live receivers."""
        from .metaobject import QMetaMethod

        self._check_alive()
        if not isinstance(signal, QMetaMethod):
            raise TypeError("expected a QMetaMethod")
        if not signal.isValid() or signal.methodType() != QMetaMethod.Signal:
            return False
        _, entries = self._connections_for_meta_signal(signal)
        return any(entry._active for entry in entries)

    def _connections_for_meta_signal(self, method):
        from .metaobject import _signature

        for key, entries in tuple(self._signal_connections.items()):
            signal, overload = key
            if _signature(signal.name, signal._overloads[overload]) == method.methodSignature():
                return key, entries
        return None, ()

    def receivers(self, signal):
        """Count active connections to the supplied bound signal overload."""
        self._check_alive()
        if not isinstance(signal, _BoundSignal):
            raise TypeError("expected a bound signal")
        return sum(entry._active for entry in self._signal_connections.get(signal._key, ()))

    def senderSignalIndex(self):
        """Return the sender's signal index inside a slot, or minus one."""
        self._check_alive()
        return _sender_signal_index(self)

    def disconnect(self, *args):
        """Disconnect all outgoing signals or disconnect a connection handle."""
        if isinstance(self, _Connection) and not args:
            connection = self
        elif len(args) == 1 and isinstance(args[0], _Connection):
            connection = args[0]
        elif isinstance(self, QObject) and not args:
            self._check_alive()
            with _connection_lock:
                for entries in tuple(self._signal_connections.values()):
                    for entry in entries:
                        entry._disconnect()
            _notify_connection(self, "disconnectNotify", None)
            return None
        else:
            raise TypeError("expected a connection handle")
        with _connection_lock:
            if not connection:
                return False
            source = connection._source()
            connection._disconnect()
        if source is not None:
            _notify_connection(source, "disconnectNotify", connection._key)
        return True

    def dumpObjectTree(self):
        """Print this object and its QObject descendants to standard error."""
        self._check_alive()
        pending = [(self, 0)]
        while pending:
            obj, depth = pending.pop()
            print(f"{'    ' * depth}{type(obj).__name__}::{obj._object_name}", file=_sys.stderr)
            pending.extend((child, depth + 1) for child in reversed(obj._children))

    def dumpObjectInfo(self):
        """Print this object's active incoming and outgoing signal links."""
        self._check_alive()
        print(f"OBJECT {type(self).__name__}::{self._object_name}", file=_sys.stderr)
        for label, entries in (
            ("SIGNALS OUT", [entry for group in self._signal_connections.values() for entry in group]),
            ("SIGNALS IN", list(self._incoming_connections)),
        ):
            print(f"  {label}", file=_sys.stderr)
            for entry in entries:
                source = entry._source()
                if entry._active and source is not None:
                    signal, _ = entry._key
                    receiver = entry._receiver() if entry._receiver is not None else None
                    target = type(receiver).__name__ if receiver is not None else repr(entry._slot)
                    print(f"    {type(source).__name__}::{signal.name} -> {target}", file=_sys.stderr)

    @classmethod
    def tr(cls, sourceText, disambiguation=None, n=-1):
        """Translate a message with this object's class name as its context."""
        from .application import QCoreApplication

        return QCoreApplication.translate(cls.__name__, sourceText, disambiguation, n)

    def _check_alive(self):
        if self._deleted:
            raise RuntimeError("wrapped object has been deleted")

    def setParent(self, parent):
        """Change the owning parent and deliver child removal and addition events."""
        from .application import QCoreApplication

        self._check_alive()
        if parent is not None:
            if not isinstance(parent, QObject):
                raise TypeError("parent must be a QObject or None")
            parent._check_alive()
            if self._destroying or parent._destroying:
                raise RuntimeError("cannot parent an object during destruction")
            if parent._thread_data is not self._thread_data:
                raise RuntimeError("parent and child must belong to the same thread")
            ancestor = parent
            while ancestor is not None:
                if ancestor is self:
                    raise ValueError("parenting would create a cycle")
                ancestor = QObject.parent(ancestor)
        old_parent = QObject.parent(self)
        if old_parent is parent:
            return
        if self._moving or (parent is not None and parent._moving) or (old_parent is not None and old_parent._moving):
            raise RuntimeError("cannot change parent during thread migration")
        if old_parent is not None:
            old_parent._children[:] = [child for child in old_parent._children if child is not self]
        self._parent_ref = weakref.ref(parent) if parent is not None else None
        if parent is not None:
            parent._children.append(self)
        if old_parent is not None:
            QCoreApplication.sendEvent(old_parent, QChildEvent(QEvent.ChildRemoved, self))
        if (self._send_child_added and parent is not None and not self._deleted
                and QObject.parent(self) is parent):
            QCoreApplication.sendEvent(parent, QChildEvent(QEvent.ChildAdded, self))

    def parent(self):
        """Return the owning parent, if any."""
        self._check_alive()
        return self._parent_ref() if self._parent_ref is not None else None

    def children(self):
        """Return a snapshot of the children in insertion order."""
        self._check_alive()
        return list(self._children)

    def _find(self, object_type, name, recursive, first_only=False):
        if isinstance(name, QRegularExpression):
            if not name.isValid():
                return
            pattern = name._compiled
        else:
            pattern = name if isinstance(name, re.Pattern) else None

        def matches(child):
            if not isinstance(child, object_type):
                return False
            if pattern is not None:
                return pattern.search(child.objectName()) is not None
            return name is None or child.objectName() == name

        if first_only:
            for child in self._children:
                if matches(child):
                    yield child
                    return
            if recursive:
                for child in self._children:
                    found = next(child._find(object_type, name, True, True), None)
                    if found is not None:
                        yield found
                        return
        else:
            for child in self._children:
                if matches(child):
                    yield child
                if recursive:
                    yield from child._find(object_type, name, True)

    def findChild(self, type, name=None, options=Qt.FindChildrenRecursively):
        """Find the closest matching child by type and optional name or regex."""
        self._check_alive()
        return next(self._find(type, name, options & Qt.FindChildrenRecursively, True), None)

    def findChildren(self, type, name=None, options=Qt.FindChildrenRecursively):
        """Return all matching children by type and optional name or regex."""
        self._check_alive()
        return list(self._find(type, name, options & Qt.FindChildrenRecursively))

    def objectName(self):
        """Return the name of this object."""
        self._check_alive()
        return self._object_name

    def setObjectName(self, name):
        """Change the name and emit objectNameChanged if it changed."""
        self._check_alive()
        name = str(name)
        if name != self._object_name:
            self._object_name = name
            _signal(self, "objectNameChanged").emit(name)

    def setProperty(self, name, value):
        """Write a declared property or update a dynamic property."""
        from .application import QCoreApplication

        self._check_alive()
        if isinstance(name, bytes):
            name = name.decode()
        if name == "objectName":
            type(self).setObjectName(self, value)
            return True
        descriptor = getattr(type(self), name, None)
        if isinstance(descriptor, Property):
            if descriptor.fset is None:
                return False
            setattr(self, name, value)
            return True
        missing = object()
        previous = self._properties.get(name, missing)
        if value is None:
            if previous is missing:
                return False
            del self._properties[name]
        else:
            if previous is value:
                return False
            if type(value) is type(previous):
                try:
                    if previous == value:
                        return False
                except (TypeError, ValueError):
                    pass
            self._properties[name] = value
        QCoreApplication.sendEvent(self, QDynamicPropertyChangeEvent(name))
        return False

    def property(self, name):
        """Read a declared or dynamic property by name."""
        self._check_alive()
        if isinstance(name, bytes):
            name = name.decode()
        if name == "objectName":
            return type(self).objectName(self)
        if isinstance(getattr(type(self), name, None), Property):
            return getattr(self, name)
        return self._properties.get(name)

    def dynamicPropertyNames(self):
        """Return the names of dynamic properties as UTF-8 byte strings."""
        self._check_alive()
        return [name.encode() for name in self._properties]

    def blockSignals(self, block):
        """Set signal blocking and return the previous setting."""
        self._check_alive()
        previous = self._signals_blocked
        self._signals_blocked = bool(block)
        return previous

    def signalsBlocked(self):
        """Return whether ordinary signal emission is blocked."""
        self._check_alive()
        return self._signals_blocked

    def installEventFilter(self, filterObj):
        """Install a filter, moving any existing installation to the front."""
        self._check_alive()
        filterObj._check_alive()
        if filterObj._thread_data is not self._thread_data:
            return
        type(self).removeEventFilter(self, filterObj)
        self._event_filters.append(weakref.ref(filterObj))

    def removeEventFilter(self, obj):
        """Remove the specified filter if it is installed."""
        self._check_alive()
        self._event_filters[:] = [ref for ref in self._event_filters
                                 if ref() is not obj and ref() is not None]

    def _filter_event(self, receiver, event, *, application=False):
        filters = self._event_filters
        if not filters:
            return False
        # Snapshot the order. The first slot is still installed, and earlier
        # callbacks can remove or reinstall any of the subsequent slots.
        for position, ref in enumerate(reversed(tuple(filters))):
            handler = ref()
            if handler is None or handler._deleted:
                continue
            if position and not any(ref is item for item in filters):
                continue
            affinity = self._thread_data if application else receiver._thread_data
            if handler._thread_data is affinity and _virtual(handler, "eventFilter")(receiver, event):
                return True
            if receiver._deleted:
                return True
        return False

    def event(self, event):
        """Dispatch a core event to the associated specialized handler."""
        self._check_alive()
        kind = event.type()
        if kind == QEvent.Timer:
            _virtual(self, "timerEvent")(event)
        elif kind in (QEvent.ChildAdded, QEvent.ChildPolished, QEvent.ChildRemoved):
            _virtual(self, "childEvent")(event)
        elif kind == QEvent.DeferredDelete:
            self._destroy()
        elif kind == QEvent.MetaCall:
            event.invoke(self)
        elif kind >= QEvent.User:
            _virtual(self, "customEvent")(event)
        else:
            return False
        return True

    def eventFilter(self, watched, event):
        """Return True to consume an event before it reaches the watched object."""
        self._check_alive()
        return False

    def timerEvent(self, event):
        """Handle a timer event."""
        self._check_alive()

    def childEvent(self, event):
        """Handle a change to the child list."""
        self._check_alive()

    def customEvent(self, event):
        """Handle a custom event."""
        self._check_alive()

    def startTimer(self, interval, timerType=Qt.CoarseTimer):
        """Start a repeating timer and return its ID, or zero on invalid input."""
        Qt.TimerType(timerType)
        return self._start_timer(interval)

    def _start_timer(self, interval, lifetime=None):
        self._check_alive()
        interval = int(interval)
        with _routing_lock:
            if interval < 0 or self._thread_data is not _current_data():
                return 0
            return self._thread_data._add_timer(self, interval, lifetime=lifetime)

    def killTimer(self, id):
        """Stop a timer owned by this object."""
        self._check_alive()
        data = self._thread_data
        with _routing_lock, data._lock:
            timer = data._timers.get(id)
            if (data is _current_data() and timer is not None
                    and timer.owner is self._timer_ref):
                del data._timers[id]

    def sender(self):
        """Return the sender of the current slot invocation, if any."""
        self._check_alive()
        return _sender_for(self)

    def thread(self):
        """Return the QThread associated with this object's affinity."""
        from .thread import _thread_for_data

        self._check_alive()
        return None if self._parked else _thread_for_data(self._thread_data)

    def moveToThread(self, thread):
        """Move a parentless object and its children to a different affinity."""
        from .application import QCoreApplication
        from .thread import QThread

        self._check_alive()
        if thread is not None and not isinstance(thread, QThread):
            raise TypeError("thread must be a QThread or None")
        if (thread is None and self._parked) or (thread is not None and thread._worker_data is self._thread_data):
            return
        if QObject.parent(self) is not None:
            raise RuntimeError("cannot move an object with a parent")
        if self._moving or self._destroying:
            raise RuntimeError("cannot move an object during migration or destruction")
        if not self._parked and _current_data() is not self._thread_data:
            raise RuntimeError("moveToThread must be called from the object's current thread")
        if self._parked and thread is not None and thread._worker_data is not _current_data():
            raise RuntimeError("an object without affinity can only be moved to the current thread")
        destination = ThreadData() if thread is None else thread._worker_data
        original = self._thread_data

        objects = []

        def notify(obj):
            objects.append(obj)
            obj._moving = True
            QCoreApplication.sendEvent(obj, QEvent(QEvent.ThreadChange))
            if not obj._deleted:
                for child in QObject.children(obj):
                    if not child._moving and QObject.parent(child) is obj:
                        notify(child)

        try:
            notify(self)
            with _routing_lock:
                if self._deleted or QObject.parent(self) is not None:
                    return
                moving = {id(self)}
                transferring = [self]
                for obj in objects[1:]:
                    if not obj._deleted and id(QObject.parent(obj)) in moving:
                        moving.add(id(obj))
                        transferring.append(obj)
                for obj in transferring:
                    obj._thread_data = destination
                    obj._parked = thread is None
                original._transfer(transferring, destination)
        finally:
            for obj in objects:
                obj._moving = False

    def deleteLater(self):
        """Schedule destruction at the current processing depth or its return."""
        with _routing_lock:
            self._check_alive()
            if self._destroying or self._delete_posted:
                return
            data = self._thread_data
            self._delete_posted = True
            depth = data.depth if data is _current_data() else 0
            data._post(self, _DeferredDeleteEvent(depth))

    def _destroy(self):
        from .application import QCoreApplication

        with _routing_lock:
            if self._deleted or self._destroying:
                return
            self._destroying = True
        try:
            _signal(self, "destroyed")._emit(self, (self,), force=True)
        except BaseException:
            _report_exception()
        for child in QObject.children(self):
            child._destroy()
        with _connection_lock:
            for connection in tuple(self._incoming_connections):
                connection._disconnect()
            for entries in tuple(self._signal_connections.values()):
                for connection in entries:
                    connection._disconnect()
            old_parent = self._parent_ref() if self._parent_ref is not None else None
            self._parent_ref = None
            if old_parent is not None:
                old_parent._children[:] = [child for child in old_parent._children if child is not self]
            self._deleted = True
        with _routing_lock:
            data = self._thread_data
            data._clear_timers(self)
            data._remove(self, 0)
        self._children.clear()
        self._event_filters.clear()
        self._properties.clear()
        if old_parent is not None and not old_parent._deleted:
            try:
                QCoreApplication.sendEvent(old_parent, QChildEvent(QEvent.ChildRemoved, self))
            except BaseException:
                _report_exception()


def isDeleted(obj):
    """Return whether a QObject wrapper has been destroyed."""
    return isinstance(obj, QObject) and obj._deleted


def delete(obj):
    """Destroy a QObject and its children immediately in its affinity thread."""
    if not isinstance(obj, QObject):
        raise TypeError("delete expects a QObject")
    obj._check_alive()
    if not obj._parked and obj._thread_data is not _current_data():
        raise RuntimeError("delete must run in the object's affinity thread")
    obj._destroy()
