"""Introspection and thread-affine invocation of Python QObject members."""

from enum import Enum, Flag, IntEnum
from inspect import Parameter, signature
import sys
from threading import Event
from weakref import WeakKeyDictionary

from kestrelui.core._dispatch import _signal

from ._posted_call import _PostedCall
from .application import QCoreApplication
from .eventloop import _current_data, _routing_lock
from .qt import Qt
from .signals import Connection, Property, Signal


def _text(value):
    return value if isinstance(value, str) else bytes(value).decode()


def _type_name(value):
    if isinstance(value, str):
        return {"str": "QString", "bytes": "QByteArray", "float": "double",
                "object": "PyQt_PyObject", "QObject": "QObject*"}.get(value, value)
    if isinstance(value, type) and getattr(value, "metaObject", None) is not None:
        return value.__name__ + "*"
    return {str: "QString", bytes: "QByteArray", float: "double", object: "PyQt_PyObject",
            None: "void"}.get(value, getattr(value, "__name__", str(value)))


def _signature(name, types):
    return (name + "(" + ",".join(map(_type_name, types)) + ")").encode()


def _signature_key(value):
    return b"".join((value.encode() if isinstance(value, str) else bytes(value)).split())


class QGenericArgument:
    """A typed value passed to an invoked member."""

    def __init__(self, type=None, value=None):
        self._type = type
        self._value = value

    def name(self):
        """Return the argument's declared type name."""
        return _type_name(self._type)


class QGenericReturnArgument(QGenericArgument):
    """Request the return value from a direct or blocking invocation."""


def Q_ARG(type, value):
    """Package one typed argument for invokeMethod."""
    return QGenericArgument(type, value)


def Q_RETURN_ARG(type):
    """Request a return value of the indicated type."""
    return QGenericReturnArgument(type)


def Q_ENUM(enum):
    """Register an Enum in the surrounding QObject class body."""
    if not isinstance(enum, type) or not issubclass(enum, Enum):
        raise TypeError("Q_ENUM expects an Enum class")
    namespace = sys._getframe(1).f_locals
    if "__module__" in namespace and "__qualname__" in namespace:
        namespace.setdefault("__kestrelui_enums__", []).append(enum)
    return enum


def pyqtClassInfo(name, value):
    """Record a metadata entry in a class body or via a class decorator."""
    entry = QMetaClassInfo(name, value)
    namespace = sys._getframe(1).f_locals
    if "__module__" in namespace and "__qualname__" in namespace:
        namespace.setdefault("__kestrelui_classinfo__", []).append(entry)

    def decorate(cls):
        cls.__kestrelui_classinfo__ = (*vars(cls).get("__kestrelui_classinfo__", ()), entry)
        _meta_cache.pop(cls, None)
        return cls

    return decorate


class QMetaClassInfo:
    """A textual name and value attached to a class."""

    def __init__(self, name="", value=""):
        self._name = str(name)
        self._value = str(value)

    def name(self):
        """Return the class-info key."""
        return self._name

    def value(self):
        """Return the class-info value."""
        return self._value


class QMetaEnum:
    """Introspect a Python enum registered on a QObject class."""

    def __init__(self, enum=None, scope=""):
        self._enum = enum
        self._scope = scope
        self._members = tuple(enum.__members__.items()) if enum is not None else ()

    def name(self):
        """Return the enum's declared name."""
        return self._enum.__name__ if self._enum is not None else ""

    def scope(self):
        """Return the declaring class name."""
        return self._scope

    def isValid(self):
        """Return whether this describes a registered enum."""
        return self._enum is not None

    def isFlag(self):
        """Return whether this enum represents combinable flags."""
        return self._enum is not None and issubclass(self._enum, Flag)

    def isScoped(self):
        """Return whether this represents a Python enum class."""
        return self.isValid()

    def keyCount(self):
        """Return the number of named members, including aliases."""
        return len(self._members)

    def key(self, index):
        """Return the name at the given index."""
        return self._members[index][0] if 0 <= index < self.keyCount() else None

    def value(self, index):
        """Return the numeric value of the given member."""
        return int(self._members[index][1].value) if 0 <= index < self.keyCount() else -1

    def keyToValue(self, key):
        """Return the numeric value and whether the key was found."""
        name = _text(key).rsplit("::", 1)[-1]
        for index, (member, _) in enumerate(self._members):
            if member == name:
                return self.value(index), True
        return -1, False

    def valueToKey(self, value):
        """Return the first matching key for a numeric value."""
        return next((name for index, (name, _) in enumerate(self._members)
                     if self.value(index) == value), None)

    def keysToValue(self, keys):
        """Combine pipe-separated flag names and report whether each exists."""
        result = 0
        for key in _text(keys).split("|"):
            value, found = self.keyToValue(key.strip())
            if not found:
                return -1, False
            result |= value
        return result, True

    def valueToKeys(self, value):
        """Return the names representing the numeric flag combination."""
        exact = self.valueToKey(value)
        if exact is not None:
            return exact.encode()
        keys = []
        for index, (key, _) in reversed(list(enumerate(self._members))):
            flag = self.value(index)
            if flag > 0 and value & flag == flag:
                value &= ~flag
                keys.append(key)
        return "|".join(reversed(keys)).encode() if not value else b""


class QMetaMethod:
    """Describe a signal or decorated slot and invoke it on an object."""

    class MethodType(IntEnum):
        """The kind of declaration."""
        Method = 0
        Signal = 1
        Slot = 2
        Constructor = 3

    locals().update(MethodType.__members__)

    def __init__(self, name="", attr="", types=(), names=(), kind=Method, result=None):
        self._name, self._attr = name, attr
        self._types, self._names = types, names
        self._kind, self._result = kind, result

    def isValid(self):
        """Return whether this descriptor refers to a method."""
        return bool(self._name)

    def name(self):
        """Return the declared member name as bytes."""
        return self._name.encode()

    def methodSignature(self):
        """Return the member name and parameter types as bytes."""
        return _signature(self._name, self._types) if self.isValid() else b""

    def methodType(self):
        """Return whether this describes a signal, slot or other method."""
        return self._kind

    def typeName(self):
        """Return the declared return type."""
        return _type_name(self._result)

    def parameterCount(self):
        """Return the number of declared parameters."""
        return len(self._types)

    def parameterTypes(self):
        """Return the declared argument type names as bytes."""
        return [_type_name(value).encode() for value in self._types]

    def parameterNames(self):
        """Return parameter names, using empty bytes for unnamed arguments."""
        return [(self._names[index] if index < len(self._names) else "").encode()
                for index in range(self.parameterCount())]

    def _bind(self, obj):
        if self._kind == self.Signal:
            return _signal(obj, self._attr)[self._types].emit
        return getattr(obj, self._attr)

    def invoke(self, obj, *args):
        """Invoke this exact member with the supplied argument wrappers."""
        if not self.isValid():
            raise RuntimeError("cannot invoke an invalid meta-method")
        mode, result, arguments = _invoke_arguments(args)
        if tuple(arg.name() for arg in arguments) != tuple(map(_type_name, self._types)):
            raise RuntimeError("argument types do not match the meta-method")
        return _invoke(obj, self._bind(obj), mode, result, arguments)


class QMetaProperty:
    """Describe a declared QObject property."""

    def __init__(self, name="", descriptor=None, notify=None):
        self._name, self._descriptor = name, descriptor
        self._notify = notify

    def isValid(self):
        """Return whether this is a declared property."""
        return self._descriptor is not None

    def name(self):
        """Return the property's name."""
        return self._name

    def typeName(self):
        """Return the declared property type."""
        return _type_name(self._descriptor.type) if self.isValid() else None

    def isReadable(self):
        """Return whether the property supplies a getter."""
        return self.isValid() and self._descriptor.fget is not None

    def isWritable(self):
        """Return whether the property supplies a setter."""
        return self.isValid() and self._descriptor.fset is not None

    def isResettable(self):
        """Return whether the property supplies a reset function."""
        return self.isValid() and self._descriptor.freset is not None

    def read(self, obj):
        """Read the property's value from obj."""
        return self._descriptor.fget(obj) if self.isReadable() else None

    def write(self, obj, value):
        """Write a value and return whether the property is writable."""
        if not self.isWritable():
            return False
        self._descriptor.fset(obj, value)
        return True

    def reset(self, obj):
        """Call the property's reset function if available."""
        if not self.isResettable():
            return False
        self._descriptor.freset(obj)
        return True

    def hasNotifySignal(self):
        """Return whether the property is associated with a signal."""
        return self._notify is not None

    def notifySignal(self):
        """Return the property's notification signal descriptor."""
        return self._notify or QMetaMethod()


_meta_cache = WeakKeyDictionary()


def _parameters(function):
    try:
        return [value.name for value in signature(function).parameters.values()
                if value.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)]
    except (TypeError, ValueError):
        return []


def _invoke_arguments(args):
    mode = Qt.AutoConnection
    if args and isinstance(args[0], int):
        mode, args = args[0], args[1:]
    result = None
    if args and isinstance(args[0], QGenericReturnArgument):
        result, args = args[0], args[1:]
    if any(not isinstance(arg, QGenericArgument) or isinstance(arg, QGenericReturnArgument) for arg in args):
        raise TypeError("invokeMethod arguments must be wrapped in Q_ARG")
    return mode, result, args


def _invoke(obj, method, mode, result, arguments):
    values = tuple(arg._value for arg in arguments)
    obj._check_alive()
    with _routing_lock:
        same_thread = obj._thread_data is _current_data()
        if mode == Qt.AutoConnection:
            mode = Qt.DirectConnection if same_thread else Qt.QueuedConnection
        if mode == Qt.BlockingQueuedConnection and same_thread:
            raise RuntimeError("BlockingQueuedConnection in the receiver thread would deadlock")
        if mode == Qt.QueuedConnection and result is not None:
            raise RuntimeError("queued invocation cannot return a value")
        if mode in (Qt.QueuedConnection, Qt.BlockingQueuedConnection):
            event = _PostedCall(method, values, Event() if mode == Qt.BlockingQueuedConnection else None)
            QCoreApplication.postEvent(obj, event)
    if mode == Qt.DirectConnection:
        value = method(*values)
    elif mode == Qt.QueuedConnection:
        return None
    elif mode == Qt.BlockingQueuedConnection:
        event.done.wait()
        if not event.called:
            raise RuntimeError("queued invocation was canceled")
        if event.error is not None:
            raise event.error
        value = event.result
    else:
        raise ValueError("invalid invocation connection type")
    return value if result is not None else None


class QMetaObject:
    """A class's inherited and declared signals, slots, properties and metadata."""

    Connection = Connection

    def __init__(self, cls=None):
        from .object import QObject

        if cls is not None and not isinstance(cls, type):
            cls = type(cls)
        self._name = cls.__name__ if cls is not None else ""
        base = next((item for item in cls.__bases__ if issubclass(item, QObject)), None) if cls else None
        self._super = _meta_for_class(base) if base else None
        self._methods = list(self._super._methods) if self._super else []
        self._properties = list(self._super._properties) if self._super else []
        self._enums = list(self._super._enums) if self._super else []
        self._info = list(self._super._info) if self._super else []
        namespace = vars(cls) if cls is not None else {}
        signals = {}
        for attr, value in namespace.items():
            if isinstance(value, Signal):
                for types in value._overloads:
                    method = QMetaMethod(value.name, attr, types, value.arguments, QMetaMethod.Signal)
                    self._methods.append(method)
                    signals.setdefault(value, method)
            else:
                for types, name, result in getattr(value, "__kestrelui_slots__", ()):
                    names = _parameters(value)[1:len(types) + 1]
                    self._methods.append(QMetaMethod(name or attr, attr, types, names, QMetaMethod.Slot, result))
        for attr, value in namespace.items():
            if isinstance(value, Property):
                notify = signals.get(value.notify)
                if notify is None and isinstance(value.notify, Signal):
                    index = self.indexOfSignal(_signature(value.notify.name, value.notify._overloads[0]))
                    notify = self.method(index) if index >= 0 else None
                self._properties.append(QMetaProperty(attr, value, notify))
        if cls is QObject:
            self._properties.append(QMetaProperty("objectName", Property(
                str, QObject.objectName, QObject.setObjectName, notify=QObject.objectNameChanged),
                signals[QObject.objectNameChanged]))
        self._enums.extend(QMetaEnum(enum, self._name) for enum in namespace.get("__kestrelui_enums__", ()))
        self._info.extend(namespace.get("__kestrelui_classinfo__", ()))

    @staticmethod
    def invokeMethod(obj, member, *args):
        """Invoke a signal, slot or Python method using the requested connection."""
        mode, result, arguments = _invoke_arguments(args)
        name = _text(member)
        types = tuple(arg.name() for arg in arguments)
        meta = obj.metaObject()
        candidates = [method for method in reversed(meta._methods)
                      if name in (method._name, method._attr)]
        method = next((candidate._bind(obj) for candidate in candidates
                       if tuple(map(_type_name, candidate._types)) == types), None)
        if method is None and not candidates:
            method = getattr(obj, name, None)
        if not callable(method):
            raise RuntimeError(f"no matching member {name}{types}")
        return _invoke(obj, method, mode, result, arguments)

    @staticmethod
    def connectSlotsByName(obj):
        """Connect on_objectName_signal methods to matching child signals."""
        from .object import QObject

        for child in [*type(obj).findChildren(obj, QObject), obj]:
            name = type(child).objectName(child)
            if not name:
                continue
            groups = {}
            for method in reversed(type(child).metaObject(child)._methods):
                if method.methodType() == QMetaMethod.Signal:
                    groups.setdefault(method._name, {}).setdefault(method._types, method)
            for signal_name, group in groups.items():
                slot = getattr(obj, f"on_{name}_{signal_name}", None)
                if not callable(slot):
                    continue
                methods = tuple(group.values())
                declarations = getattr(slot, "__kestrelui_slots__", ())
                if not declarations:
                    _signal(child, methods[0]._attr).connect(slot)
                    continue
                selected = set()
                for declared_types, _, _ in declarations:
                    wanted = tuple(map(_type_name, declared_types))
                    matches = [method for method in methods
                               if tuple(map(_type_name, method._types[:len(wanted)])) == wanted]
                    if matches:
                        selected.add(min(matches, key=QMetaMethod.parameterCount))
                for method in methods:
                    if method in selected:
                        _signal(child, method._attr)[method._types].connect(slot)

    def className(self):
        """Return the declaring Python class name."""
        return self._name

    def superClass(self):
        """Return the primary QObject base class's metadata."""
        return self._super

    def methodCount(self):
        """Return the number of inherited and declared meta-methods."""
        return len(self._methods)

    def methodOffset(self):
        """Return the index of the first method declared on this class."""
        return self._super.methodCount() if self._super else 0

    def method(self, index):
        """Return the descriptor at a meta-method index."""
        return self._methods[index] if 0 <= index < self.methodCount() else QMetaMethod()

    def _index_of_method(self, signature, kind=None):
        key = _signature_key(signature)
        return next((index for index in range(len(self._methods) - 1, -1, -1)
                     if self._methods[index].methodSignature() == key
                     and (kind is None or self._methods[index].methodType() == kind)), -1)

    def indexOfMethod(self, method):
        """Find a method index by normalized signature."""
        return self._index_of_method(method)

    def indexOfSignal(self, signal):
        """Find a signal index by normalized signature."""
        return self._index_of_method(signal, QMetaMethod.Signal)

    def indexOfSlot(self, slot):
        """Find a slot index by normalized signature."""
        return self._index_of_method(slot, QMetaMethod.Slot)

    def propertyCount(self):
        """Return the number of inherited and declared properties."""
        return len(self._properties)

    def propertyOffset(self):
        """Return the index of the first property declared on this class."""
        return self._super.propertyCount() if self._super else 0

    def property(self, index):
        """Return the descriptor at a property index."""
        return self._properties[index] if 0 <= index < self.propertyCount() else QMetaProperty()

    def indexOfProperty(self, name):
        """Find a property index by name."""
        return self._lookup(name, self._properties)

    def enumeratorCount(self):
        """Return the number of registered enums."""
        return len(self._enums)

    def enumeratorOffset(self):
        """Return the index of the first enum registered on this class."""
        return self._super.enumeratorCount() if self._super else 0

    def enumerator(self, index):
        """Return the registered enum at index."""
        return self._enums[index] if 0 <= index < self.enumeratorCount() else QMetaEnum()

    def indexOfEnumerator(self, name):
        """Find a registered enum by name."""
        return self._lookup(name, self._enums)

    def classInfoCount(self):
        """Return the number of inherited and local class-info entries."""
        return len(self._info)

    def classInfoOffset(self):
        """Return the index of the first class-info entry declared here."""
        return self._super.classInfoCount() if self._super else 0

    def classInfo(self, index):
        """Return the class-info entry at index."""
        return self._info[index] if 0 <= index < self.classInfoCount() else QMetaClassInfo()

    def indexOfClassInfo(self, name):
        """Find a class-info entry by name."""
        return self._lookup(name, self._info)

    @staticmethod
    def _lookup(name, entries):
        name = _text(name)
        return next((index for index in range(len(entries) - 1, -1, -1)
                     if entries[index].name() == name), -1)


def _meta_for_class(cls):
    meta = _meta_cache.get(cls)
    if meta is None:
        _meta_cache[cls] = meta = QMetaObject(cls)
    return meta

class ClassInfo:
    """Register PySide-style textual metadata using a class decorator."""

    def __init__(self, **entries):
        self._entries = tuple(QMetaClassInfo(key, value) for key, value in entries.items())

    def __call__(self, cls):
        cls.__kestrelui_classinfo__ = (*vars(cls).get("__kestrelui_classinfo__", ()), *self._entries)
        _meta_cache.pop(cls, None)
        return cls
