"""Public facade for the current thread's event dispatcher."""

from threading import Event

from kestrelui.core._dispatch import _signal

from .eventloop import QEventLoop, _current_data, _report_exception, _routing_lock
from .object import QObject
from .signals import Signal


class QAbstractNativeEventFilter:
    """Observe and optionally consume raw platform events."""

    def nativeEventFilter(self, eventType, message):
        """Return True or (True, result) to consume the native event."""
        return False, 0


class QAbstractEventDispatcher(QObject):
    """Process, wake or interrupt the event dispatcher for a specific thread."""

    aboutToBlock = Signal()
    awake = Signal()

    @staticmethod
    def instance(thread=None):
        """Return the public dispatcher associated with the given or current thread."""
        data = _current_data() if thread is None else thread._worker_data
        with _routing_lock:
            dispatcher = data._public_dispatcher
            if dispatcher is None or dispatcher._deleted:
                dispatcher = data._public_dispatcher = QAbstractEventDispatcher()
                dispatcher._thread_data = data
            return dispatcher

    def __init__(self, parent=None):
        super().__init__(parent)
        self._interrupted = Event()
        self._native_filters = []

    def processEvents(self, flags=QEventLoop.AllEvents):
        """Process events for this dispatcher from its owning thread."""
        if _current_data() is not self._thread_data:
            raise RuntimeError("event dispatcher belongs to another thread")
        return QEventLoop().processEvents(flags)

    def registerSocketNotifier(self, notifier):
        """Enable a descriptor notifier in this dispatcher's thread."""
        if notifier._thread_data is self._thread_data:
            notifier.setEnabled(True)

    def unregisterSocketNotifier(self, notifier):
        """Disable a descriptor notifier in this dispatcher's thread."""
        if notifier._thread_data is self._thread_data:
            notifier.setEnabled(False)

    def wakeUp(self):
        """Wake an active native wait, if any."""
        self._thread_data.dispatcher.wakeUp()

    def interrupt(self):
        """Interrupt the dispatcher's current or next native wait."""
        self._interrupted.set()
        type(self).wakeUp(self)

    def installNativeEventFilter(self, filterObj):
        """Give a native event filter priority over previously installed filters."""
        type(self).removeNativeEventFilter(self, filterObj)
        self._native_filters.insert(0, filterObj)

    def removeNativeEventFilter(self, filterObj):
        """Remove a previously installed native event filter."""
        self._native_filters[:] = [item for item in self._native_filters if item is not filterObj]

    def _filter_native(self, event_type, message):
        for event_filter in tuple(self._native_filters):
            try:
                result = event_filter.nativeEventFilter(event_type, message)
                if result[0] if isinstance(result, tuple) else result:
                    return True
            except BaseException:
                _report_exception()
        return False

    def _process_native(self, backend, timeout):
        if self._interrupted.is_set():
            self._interrupted.clear()
            timeout = 0
        if timeout == 0:
            return backend.processNative(0)
        _signal(self, "aboutToBlock").emit()
        try:
            return backend.processNative(timeout)
        finally:
            self._interrupted.clear()
            _signal(self, "awake").emit()
