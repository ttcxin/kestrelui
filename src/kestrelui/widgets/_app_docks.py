"""Layout nodes for split and tabbed dock panels."""

from dataclasses import dataclass, field

from kestrelui.core import QEvent, QRect, Qt
from kestrelui.gui import QPainter

from ._app_support import oriented
from .style import QStyleOption
from .style.kestrel._mainwindow import DOCK_DIVIDER
from .tabbar import QTabBar
from .tabwidget import QTabWidget
from .widget import QWidget


class DockTabBar(QTabBar):
    """A document tab strip that follows the dock area's configured edge."""

    _honor_tab_shape = True


class DockDivider(QWidget):
    """Resize a dock area from its boundary with the central region."""

    def __init__(self, owner, area, axis):
        super().__init__(owner)
        self._area = area
        self._axis = axis
        self._anchor = None
        self.extent = 0
        type(self).setCursor(self, Qt.SplitHCursor if axis == Qt.Horizontal else Qt.SplitVCursor)

    def _coordinate(self, event):
        point = event.globalPos()
        return point.x() if self._axis == Qt.Horizontal else point.y()

    def mousePressEvent(self, event):
        """Remember the pointer and dock size at the start of a drag."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        self._anchor = self._coordinate(event), self.extent
        event.accept()

    def mouseMoveEvent(self, event):
        """Resize from the original pointer position despite handle movement."""
        if self._anchor is None:
            return super().mouseMoveEvent(event)
        start, extent = self._anchor
        delta = self._coordinate(event) - start
        if self._area in (Qt.RightDockWidgetArea, Qt.BottomDockWidgetArea):
            delta = -delta
        owner = type(self).parentWidget(self)
        owner._dock_sizes[self._area] = max(1, extent + delta)
        owner._arrange()
        event.accept()

    def mouseReleaseEvent(self, event):
        """Finish the current resize gesture."""
        if event.button() != Qt.LeftButton or self._anchor is None:
            return super().mouseReleaseEvent(event)
        self._anchor = None
        event.accept()

    def event(self, event):
        """Clear the drag when the handle disappears or loses its grab."""
        if event.type() in (QEvent.Hide, QEvent.UngrabMouse):
            self._anchor = None
        return super().event(event)

    def paintEvent(self, event):
        """Draw the divider inside the resize hit area."""
        option = QStyleOption()
        option.initFrom(self)
        option.orientation = self._axis
        with QPainter(self) as painter:
            type(self).style(self).drawPrimitive(DOCK_DIVIDER, option, painter, self)


@dataclass(eq=False)
class DockTabs:
    """A dock leaf with one or more panels and a current panel."""

    docks: list
    current: object = None
    bar: object = None

    def visible(self):
        """Return whether at least one panel participates."""
        return any(dock._requested_visible for dock in self.docks)

    def leaf(self, dock):
        """Find the leaf containing a dock."""
        return self if dock in self.docks else None

    def prompt_size(self, orientation):
        """Measure the largest visible panel on the indicated axis."""
        hints = [dock.sizeHint() for dock in self.docks if dock._requested_visible]
        return max((size.width() if orientation == Qt.Horizontal else size.height()
                    for size in hints), default=0)

    def minimum_size(self, orientation):
        """Return the visible panels' effective minimum on the given axis."""
        hints = (dock.minimumSizeHint().expandedTo(dock.minimumSize())
                 for dock in self.docks if dock._requested_visible)
        return max((hint.width() if orientation == Qt.Horizontal else hint.height()
                    for hint in hints), default=0)

    def place(self, owner, rect):
        """Show the selected panel and arrange the tab strip when needed."""
        visible = [dock for dock in self.docks if dock._requested_visible]
        if self.current not in visible:
            self.current = visible[0] if visible else None
        if len(visible) > 1:
            bar = owner._dock_tab_bar(self, visible)
            position = owner.tabPosition(owner.dockWidgetArea(self.current))
            bar.setShape(QTabBar.Shape(int(position) + 4 * int(owner.tabShape())))
            if position in (QTabWidget.North, QTabWidget.South):
                height = min(bar.sizeHint().height(), rect.height())
                y = rect.y() if position == QTabWidget.North else rect.bottom() + 1 - height
                bar.setGeometry(rect.x(), y, rect.width(), height)
                rect = rect.adjusted(0, height, 0, 0) if position == QTabWidget.North else rect.adjusted(0, 0, 0, -height)
            else:
                width = min(bar.sizeHint().width(), rect.width())
                x = rect.x() if position == QTabWidget.West else rect.right() + 1 - width
                bar.setGeometry(x, rect.y(), width, rect.height())
                rect = rect.adjusted(width, 0, 0, 0) if position == QTabWidget.West else rect.adjusted(0, 0, -width, 0)
            if bar.isHidden():
                bar.show()
        elif self.bar is not None:
            self.bar.hide()
        for dock in self.docks:
            if dock is self.current:
                dock.setGeometry(rect)
            dock._select_tab(dock is self.current)

    def release(self):
        """Dispose of a no-longer-used tab strip."""
        if self.bar is not None:
            self.bar.hide()
            self.bar.deleteLater()
            self.bar = None


@dataclass(eq=False)
class DockSplit:
    """Two subtrees partitioned along an axis."""

    orientation: Qt.Orientation
    first: object
    second: object
    weights: list = field(default_factory=lambda: [1, 1])

    def visible(self):
        """Return whether any descendant panel participates."""
        return self.first.visible() or self.second.visible()

    def leaf(self, dock):
        """Find a descendant leaf by its dock."""
        return self.first.leaf(dock) or self.second.leaf(dock)

    def prompt_size(self, orientation):
        """Measure both subtrees on the indicated axis."""
        a, b = (node.prompt_size(orientation) for node in (self.first, self.second))
        return a + b if self.orientation == orientation else max(a, b)

    def minimum_size(self, orientation):
        """Measure child minima along or across this split."""
        a, b = (node.minimum_size(orientation) for node in (self.first, self.second))
        return a + b + (4 if a and b else 0) if self.orientation == orientation else max(a, b)

    def place(self, owner, rect):
        """Divide available space between visible subtrees."""
        first_visible, second_visible = self.first.visible(), self.second.visible()
        if first_visible and second_visible:
            length, breadth = oriented(self.orientation, rect.width(), rect.height())
            gap = min(4, length)
            remaining = max(0, length - gap)
            a = remaining * self.weights[0] // sum(self.weights)
            first_min = self.first.minimum_size(self.orientation)
            second_min = self.second.minimum_size(self.orientation)
            if first_min + second_min <= remaining:
                a = max(first_min, min(a, remaining - second_min))
            b = remaining - a
            dx, dy = oriented(self.orientation, a + gap, 0)
            self.first.place(owner, QRect(rect.x(), rect.y(), *oriented(self.orientation, a, breadth)))
            self.second.place(owner, QRect(rect.x() + dx, rect.y() + dy, *oriented(self.orientation, b, breadth)))
        else:
            self.first.place(owner, rect if first_visible else QRect())
            self.second.place(owner, rect if second_visible else QRect())

    def release(self):
        """Dispose of descendant tab strips."""
        self.first.release()
        self.second.release()


def replace(root, old, new):
    """Replace a subtree, collapsing splits with a missing child."""
    if root is old:
        return new
    if isinstance(root, DockSplit):
        root.first = replace(root.first, old, new)
        root.second = replace(root.second, old, new)
        if root.first is None or root.second is None:
            return root.first or root.second
    return root


def resize(root, sizes, orientation):
    """Apply requested relative sizes to matching split axes."""
    if isinstance(root, DockTabs):
        return max((sizes.get(dock, 0) for dock in root.docks), default=0)
    a = resize(root.first, sizes, orientation)
    b = resize(root.second, sizes, orientation)
    if root.orientation == orientation:
        if a or b:
            root.weights = [a or root.first.prompt_size(orientation) or 1,
                            b or root.second.prompt_size(orientation) or 1]
        return a + b
    return max(a, b)
