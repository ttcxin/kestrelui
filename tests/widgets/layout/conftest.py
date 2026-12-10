"""Duck-typed widgets for tests that do not require a window system."""

from kestrelui.core import QRect, QSize
from kestrelui.widgets import QSizePolicy


class FakeWidget:
    """Exercise the sizing, ownership, visibility, and layout request hooks."""

    def __init__(self, hint=(50, 20), minimum_hint=(0, 0), minimum=(0, 0),
                 maximum=(16777215, 16777215), policy=None, parent=None, hidden=False, hfw=None):
        self._hint = QSize(*hint)
        self._minimum_hint = QSize(*minimum_hint)
        self._minimum = QSize(*minimum)
        self._maximum = QSize(*maximum)
        self.policy = QSizePolicy() if policy is None else policy
        self._parent = parent
        self._hidden = hidden
        self._hfw = hfw
        self._geometry = QRect()
        self._layout = None
        self.contents = QRect(0, 0, 300, 100)
        self.added = []
        self.changes = 0
        self.visibility = []
        self.raises = 0
        self.show_queue = []

    def sizeHint(self):
        return QSize(self._hint)

    def minimumSizeHint(self):
        return QSize(self._minimum_hint)

    def minimumSize(self):
        return QSize(self._minimum)

    def maximumSize(self):
        return QSize(self._maximum)

    def sizePolicy(self):
        return QSizePolicy(self.policy)

    def geometry(self):
        return QRect(self._geometry)

    def setGeometry(self, geometry):
        self._geometry = QRect(geometry)

    def isHidden(self):
        return self._hidden

    def isWindow(self):
        return self._parent is None

    def isVisible(self):
        return not self._hidden and (self._parent is None or self._parent.isVisible())

    def setVisible(self, visible):
        self.visibility.append(visible)
        self._hidden = not visible

    def hasHeightForWidth(self):
        return self._hfw is not None

    def heightForWidth(self, width):
        return -1 if self._hfw is None else self._hfw(width)

    def contentsRect(self):
        return QRect(self.contents)

    def parentWidget(self):
        return self._parent

    def setParent(self, widget):
        self._parent = widget

    def layout(self):
        return self._layout

    def testAttribute(self, attribute):
        return False

    def setLayout(self, layout):
        self._layout = layout
        layout._reparentChildWidgets(self)

    def _layoutAddedChild(self, widget):
        self.added.append(widget)
        widget.setParent(self)
        if self.isVisible() and not widget.isHidden():
            self.show_queue.append(widget)

    def _layoutChanged(self):
        self.changes += 1

    def raise_(self):
        self.raises += 1
