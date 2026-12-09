"""Post callable work using the regular affinity-aware MetaCall queue."""

from .application import QCoreApplication
from .events import _MetaCallEvent


class _PostedCall(_MetaCallEvent):
    __slots__ = ("callback", "result", "error", "called")

    def __init__(self, callback, args=(), done=None):
        super().__init__(None, args, None, done)
        self.callback = callback
        self.result = self.error = None
        self.called = False

    def invoke(self, receiver=None):
        self.called = True
        if self.done is None:
            self.callback(*self.args)
        else:
            try:
                self.result = self.callback(*self.args)
            except BaseException as error:
                self.error = error


def _post_call(receiver, callback, *args):
    try:
        QCoreApplication.postEvent(receiver, _PostedCall(callback, args))
    except RuntimeError:
        # The receiver can be explicitly deleted while a worker prepares an event.
        pass
