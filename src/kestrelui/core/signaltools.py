"""Signal blocking, sender mapping and object ownership helpers."""

from weakref import ref, WeakKeyDictionary

from kestrelui.core._dispatch import _class_method, _signal

from .object import QObject
from .signals import Signal


class QSignalBlocker:
    """Restore a QObject's previous signal-blocking state on scope exit."""

    def __init__(self, obj):
        self._object = ref(obj) if obj is not None else None
        self._previous = obj.blockSignals(True) if obj is not None else False
        self._active = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.unblock()

    def __del__(self):
        self.unblock()

    def _target(self):
        ref_obj = getattr(self, "_object", None)
        obj = ref_obj() if ref_obj is not None else None
        return obj if obj is not None and not obj._deleted else None

    def unblock(self):
        """Temporarily restore the signal state captured on construction."""
        obj = self._target()
        if obj is not None and self._active:
            obj.blockSignals(self._previous)
        self._active = False

    def reblock(self):
        """Block signals again after a temporary unblock."""
        obj = self._target()
        if obj is not None:
            obj.blockSignals(True)
        self._active = True


class QSignalMapper(QObject):
    """Publish a sender's associated integer, string or QObject value."""

    mappedInt = Signal(int)
    mappedString = Signal(str)
    mappedObject = Signal(QObject)
    mapped = Signal([int], [str], [QObject])

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mappings = WeakKeyDictionary()

    def setMapping(self, sender, value):
        """Add or replace the sender's mapping for this value type."""
        kind = self._kind(value)
        if sender not in self._mappings:
            sender.destroyed.connect(_class_method(self, "removeMappings"))
            self._mappings[sender] = {}
        self._mappings[sender][kind] = ref(value) if kind is QObject else value

    @staticmethod
    def _kind(value):
        for kind in (int, str, QObject):
            if isinstance(value, kind):
                return kind
        raise TypeError("mapping requires an integer, string or QObject")

    def removeMappings(self, sender):
        """Remove all mappings for the given sender."""
        if self._mappings.pop(sender, None) is not None:
            try:
                sender.destroyed.disconnect(_class_method(self, "removeMappings"))
            except TypeError:
                pass

    def mapping(self, value):
        """Find a sender with the given mapped value."""
        kind = self._kind(value)
        for sender, values in self._mappings.items():
            candidate = values.get(kind)
            if kind is QObject and candidate is not None:
                candidate = candidate()
            if candidate == value:
                return sender
        return None

    def map(self, sender=None):
        """Emit each mapped value for a sender or the current signal sender."""
        if not isinstance(sender, QObject):
            sender = type(self).sender(self)
        values = self._mappings.get(sender, {}) if sender is not None else {}
        for kind, signal in ((int, _signal(self, "mappedInt")), (str, _signal(self, "mappedString")), (QObject, _signal(self, "mappedObject"))):
            if kind not in values:
                continue
            value = values[kind]
            if kind is QObject:
                value = value()
                if value is None or value._deleted:
                    continue
            signal.emit(value)
            _signal(self, 'mapped')[kind].emit(value)


class QObjectCleanupHandler(QObject):
    """Track objects and explicitly destroy them together on clear."""

    def __init__(self):
        super().__init__()
        self._objects = {}

    def add(self, obj):
        """Track obj until it is removed or destroyed and return it."""
        if obj is not None and obj not in self._objects:
            self._objects[obj] = obj.destroyed.connect(_class_method(self, "remove"))
        return obj

    def remove(self, obj):
        """Stop tracking obj without destroying it."""
        connection = self._objects.pop(obj, None)
        if connection is not None:
            connection._disconnect()

    def isEmpty(self):
        """Return whether no live objects are tracked."""
        return not self._objects

    def clear(self):
        """Destroy each tracked object."""
        while self._objects:
            obj = next(reversed(self._objects))
            type(self).remove(self, obj)
            obj._destroy()

    def _destroy(self):
        type(self).clear(self)
        super()._destroy()

    def __del__(self):
        if hasattr(self, "_objects"):
            type(self).clear(self)
