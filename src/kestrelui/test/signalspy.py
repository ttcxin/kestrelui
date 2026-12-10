"""Capture QObject signal emissions for assertions."""

from weakref import ref

from kestrelui.core import QObject

from .qtest import _wait_for


class _Recorder(QObject):
    def __init__(self, spy):
        super().__init__()
        self._spy = ref(spy)

    def record(self, *args):
        spy = self._spy()
        if spy is not None:
            spy.append(list(args))


class QSignalSpy(list):
    """Record each signal emission as a list of arguments."""

    def __init__(self, signal):
        super().__init__()
        self._signal = signal
        self._recorder = _Recorder(self)
        signal.connect(self._recorder.record)

    def signal(self):
        """Return the observed signal."""
        return self._signal

    def wait(self, timeout=5000):
        """Process events until another signal is recorded or the timeout expires."""
        count = len(self)
        return _wait_for(lambda: len(self) > count, timeout)

    def isValid(self):
        """Return whether a signal was connected to this spy."""
        return True
