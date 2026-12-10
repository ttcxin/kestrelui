"""Post blocking system work back to its owner's dispatcher."""

from concurrent.futures import ThreadPoolExecutor
from weakref import ref

from ..core import QObject
from ..core._posted_call import _post_call


_workers = ThreadPoolExecutor(max_workers=8, thread_name_prefix="kestrelui-network")


class _Work(QObject):
    def __init__(self, callback, parent=None):
        super().__init__(parent)
        self._callback = callback
        self._generation = 0

    def _submit(self, function, *args):
        self._cancel()
        pointer = ref(self)
        generation = self._generation

        def done(future):
            owner = pointer()
            if owner is not None:
                _post_call(owner, owner._deliver, generation, future)

        _workers.submit(function, *args).add_done_callback(done)

    def _cancel(self):
        self._generation += 1

    def _deliver(self, generation, future):
        if generation == self._generation:
            self._callback(future)
