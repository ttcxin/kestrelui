"""Widget container backed by a stacked layout."""

from kestrelui.core._dispatch import _signal
from kestrelui.core import Signal

from .frame import QFrame
from .layout import QStackedLayout


class QStackedWidget(QFrame):
    """Keep several pages in the same space and show one at a time."""

    currentChanged = Signal(int)
    widgetRemoved = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stack = QStackedLayout()
        # The stack is an implementation detail, unlike user-added pages.
        self._stack._send_child_added = False
        type(self).setLayout(self, self._stack)
        type(self._stack).setContentsMargins(self._stack, 0, 0, 0, 0)
        _signal(self._stack, "currentChanged").connect(_signal(self, "currentChanged").emit)
        _signal(self._stack, "widgetRemoved").connect(_signal(self, "widgetRemoved").emit)

    def addWidget(self, widget):
        """Append a page and return its index."""
        return type(self._stack).addWidget(self._stack, widget)

    def insertWidget(self, index, widget):
        """Insert a page and return its final index."""
        return self._stack.insertWidget(index, widget)

    def removeWidget(self, widget):
        """Remove and hide a page while retaining widget ownership."""
        self._stack.removeWidget(widget)

    def currentIndex(self):
        """Return the active page index, or -1 when empty."""
        return self._stack.currentIndex()

    def setCurrentIndex(self, index):
        """Select a page by index."""
        self._stack.setCurrentIndex(index)

    def currentWidget(self):
        """Return the active page, if any."""
        return type(self._stack).currentWidget(self._stack)

    def setCurrentWidget(self, widget):
        """Select a page already in the stack."""
        type(self._stack).setCurrentWidget(self._stack, widget)

    def indexOf(self, widget):
        """Return the index of a page, or -1 if absent."""
        return self._stack.indexOf(widget)

    def count(self):
        """Return the number of pages."""
        return self._stack.count()

    def widget(self, index):
        """Return the page at index, or None if absent."""
        return self._stack.widget(index)
