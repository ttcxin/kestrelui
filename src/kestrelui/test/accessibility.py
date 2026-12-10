"""In-process accessibility observer and tree walker for tests."""

from kestrelui.gui.accessible import QAccessible
from kestrelui.platform.a11y import AccessibilityBridge


class AccessibilityObserver(AccessibilityBridge):
    """Collect accessibility events while installed as a context manager."""

    def __init__(self):
        self.events = []

    def start(self):
        """Start recording events and activate accessibility."""
        QAccessible._attach(self)
        return True

    def close(self):
        """Stop recording events."""
        QAccessible._detach(self)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()

    def notify(self, event):
        """Append the original event to the ordered record."""
        self.events.append(event)

    def clear(self):
        """Clear the current event record."""
        self.events.clear()

    def walk(self, root=None):
        """Yield interfaces in depth-first order starting at the supplied root."""
        iface = QAccessible.queryAccessibleInterface(root if root is not None else QAccessible._root_object())
        seen = set()

        def visit(node):
            if node is None or node in seen or not node.isValid():
                return
            seen.add(node)
            yield node
            for index in range(node.childCount()):
                yield from visit(node.child(index))

        yield from visit(iface)
