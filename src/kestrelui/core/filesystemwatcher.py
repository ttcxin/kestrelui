"""Poll filesystem metadata and deliver changes in the watcher's thread."""

import os
import threading
from weakref import WeakMethod, ref

from kestrelui.core._dispatch import _signal

from ._posted_call import _post_call
from .object import QObject
from .signals import Signal


def _snapshot(path, directory):
    try:
        info = os.stat(path)
        if directory != os.path.isdir(path):
            return None
        children = tuple(sorted(os.listdir(path))) if directory else ()
        return info.st_mtime_ns, info.st_size, info.st_dev, info.st_ino, children
    except OSError:
        return None


class _Poller:
    def __init__(self, relay, callback):
        self.condition = threading.Condition()
        self.paths = {}
        self.stopped = False
        self.relay = ref(relay)
        self.callback = WeakMethod(callback)
        try:
            interval = int(os.environ.get("KESTRELUI_FSWATCH_INTERVAL_MS", "500"))
        except ValueError:
            interval = 500
        self.interval = max(1, interval) / 1000
        self.thread = None

    def _poll(self):
        while True:
            with self.condition:
                if self.condition.wait_for(lambda: self.stopped, self.interval):
                    return
                if not self.paths:
                    self.thread = None
                    return
                entries = tuple(self.paths.items())
            for path, (actual, directory, previous, generation) in entries:
                current = _snapshot(actual, directory)
                if current == previous:
                    continue
                with self.condition:
                    entry = self.paths.get(path)
                    if entry is None or entry[-1] is not generation or self.stopped:
                        continue
                    self.paths[path] = actual, directory, current, generation
                relay = self.relay()
                if relay is not None:
                    _post_call(relay, self._deliver, path, directory, generation, current is None)

    def _deliver(self, *args):
        callback = self.callback()
        if callback is not None:
            callback(*args)

    def stop(self):
        with self.condition:
            self.stopped = True
            self.paths.clear()
            self.condition.notify_all()


class QFileSystemWatcher(QObject):
    """Watch file metadata and directory listings using a polling thread."""

    fileChanged = Signal(str)
    directoryChanged = Signal(str)

    def __init__(self, paths=None, parent=None):
        from weakref import finalize

        if isinstance(paths, QObject):
            parent, paths = paths, None
        super().__init__(parent)
        self._relay = QObject(self)
        self._poller = _Poller(self._relay, self._changed)
        self._cleanup = finalize(self, self._poller.stop)
        if paths:
            type(self).addPaths(self, paths)

    def _changed(self, path, directory, generation, gone):
        poller = self._poller
        with poller.condition:
            entry = poller.paths.get(path)
            if entry is None or entry[-1] is not generation:
                return
            if gone:
                poller.paths.pop(path)
        (_signal(self, 'directoryChanged') if directory else _signal(self, "fileChanged")).emit(path)

    def addPath(self, path):
        """Watch one existing file or directory."""
        self._check_alive()
        path = os.fsdecode(path)
        if not path:
            return False
        actual = os.path.abspath(path)
        directory = os.path.isdir(actual)
        snapshot = _snapshot(actual, directory)
        if snapshot is None:
            return False
        poller = self._poller
        with poller.condition:
            if path in poller.paths:
                return False
            poller.paths[path] = actual, directory, snapshot, object()
            if poller.thread is None:
                poller.thread = threading.Thread(target=poller._poll, daemon=True)
                poller.thread.start()
        return True

    def addPaths(self, paths):
        """Watch a list of paths and return the paths that could not be added."""
        return [path for path in paths if not type(self).addPath(self, path)]

    def removePath(self, path):
        """Stop watching a previously added path."""
        with self._poller.condition:
            return self._poller.paths.pop(os.fsdecode(path), None) is not None

    def removePaths(self, paths):
        """Stop watching a list and return the paths that could not be removed."""
        return [path for path in paths if not type(self).removePath(self, path)]

    def files(self):
        """Return the watched file paths."""
        with self._poller.condition:
            return [path for path, entry in self._poller.paths.items() if not entry[1]]

    def directories(self):
        """Return the watched directory paths."""
        with self._poller.condition:
            return [path for path, entry in self._poller.paths.items() if entry[1]]

    def _destroy(self):
        self._cleanup()
        super()._destroy()
