"""A stack of interchangeable widget pages."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QObject, Signal

from .base import QLayout
from .items import MAX_SIZE, QWidgetItem


class QStackedLayout(QLayout):
    """Show one widget page at a time or layer all pages in the same space."""

    currentChanged = Signal(int)
    widgetRemoved = Signal(int)

    class StackingMode(IntEnum):
        """Choose whether inactive pages are hidden or layered below the current page."""

        StackOne = 0
        StackAll = 1

    def __init__(self, parent=None):
        self._current = -1
        self._mode = self.StackOne
        super().__init__(parent)

    def addItem(self, item):
        """Append an item wrapping a widget."""
        if item.widget() is None:
            raise TypeError("QStackedLayout accepts widget items only")
        self._insert_entry(_virtual(self, "count")(), item)

    def addWidget(self, widget):
        """Append a page and return its index."""
        return type(self).insertWidget(self, _virtual(self, "count")(), widget)

    def insertWidget(self, index, widget):
        """Insert a page and return its final index."""
        if index < 0:
            index = _virtual(self, "count")()
        return self._insert_entry(index, QWidgetItem(widget))

    def widget(self, index):
        """Return the page at index, if there is one."""
        item = _virtual(self, "itemAt")(index)
        return _virtual(item, "widget")() if item is not None else None

    def currentIndex(self):
        """Return the current page index, or -1 for an empty stack."""
        return self._current

    def currentWidget(self):
        """Return the current page, if there is one."""
        return _virtual(self, "widget")(self._current)

    def setCurrentIndex(self, index):
        """Select an existing page and emit currentChanged when it changes."""
        if index == self._current or not 0 <= index < _virtual(self, "count")():
            return
        self._current = index
        self._sync_visibility()
        _virtual(self, "invalidate")()
        _signal(self, "currentChanged").emit(index)

    def setCurrentWidget(self, widget):
        """Select the given page if it belongs to this stack."""
        type(self).setCurrentIndex(self, _virtual(self, "indexOf")(widget))

    def stackingMode(self):
        """Return the current stacking mode."""
        return self._mode

    def setStackingMode(self, mode):
        """Switch between showing one page and layering all pages."""
        mode = self.StackingMode(mode)
        if mode != self._mode:
            self._mode = mode
            self._sync_visibility()
            _virtual(self, "invalidate")()

    def _set_visible(self, widget, visible):
        # Showing a real unparented page would create a window. Its visibility
        # is synchronized again when the stack is attached to a host.
        if not visible or not isinstance(widget, QObject) or not type(widget).isWindow(widget):
            _virtual(widget, "setVisible")(visible)

    def _sync_visibility(self):
        current = type(self).currentWidget(self)
        for entry in self._entries:
            widget = _virtual(entry.item, "widget")()
            self._set_visible(widget, self._mode == self.StackAll or widget is current)
        if self._mode == self.StackAll and current is not None:
            raise_page = getattr(current, "raise_", None)
            if raise_page is not None:
                raise_page()

    def _entry_inserted(self, index):
        first = self._current < 0
        if first:
            self._current = index
        elif index <= self._current:
            self._current += 1
        self._sync_visibility()
        if first:
            _signal(self, "currentChanged").emit(self._current)

    def _entry_removed(self, index, entry):
        changed = index == self._current
        if changed:
            self._current = min(index, _virtual(self, "count")() - 1)
        elif index < self._current:
            self._current -= 1
        self._set_visible(entry.item.widget(), False)
        self._sync_visibility()
        if changed:
            _signal(self, "currentChanged").emit(self._current)
        _signal(self, "widgetRemoved").emit(index)

    def _item_replaced(self, old, replacement):
        self._set_visible(old.widget(), False)
        self._sync_visibility()
        if type(self).currentWidget(self) is replacement.widget():
            _signal(self, "currentChanged").emit(self._current)

    def _reparentChildWidgets(self, widget):
        super()._reparentChildWidgets(widget)
        self._sync_visibility()

    def isEmpty(self):
        """Return whether the stack has zero pages."""
        return not _virtual(self, "count")()

    @staticmethod
    def _page_item(item):
        return item if isinstance(item, QWidgetItem) else QWidgetItem(item.widget())

    def _measure(self, attribute):
        pages = [self._page_item(entry.item) for entry in self._entries]
        default = MAX_SIZE if attribute == "maximum" else 0
        return self._outer_size(*(max((getattr(item._spec(axis), attribute) for item in pages),
                                      default=default) for axis in range(2)))

    def sizeHint(self):
        """Return the preferred size needed for all pages, including hidden pages."""
        return self._measure("hint")

    def minimumSize(self):
        """Return the minimum size needed for all pages."""
        return self._measure("minimum")

    def maximumSize(self):
        """Return the largest size accepted by any page along each axis."""
        return self._measure("maximum")

    def hasHeightForWidth(self):
        """Return whether any page provides width-dependent heights."""
        return any(_virtual(_virtual(entry.item, "widget")(), "hasHeightForWidth")() for entry in self._entries)

    def _height_for_width(self, width, attribute):
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        left, top, right, bottom = type(self).getContentsMargins(self)
        width = max(0, self._aligned_width(width) - left - right)
        heights = []
        for entry in self._entries:
            page = self._page_item(entry.item)
            horizontal = page._spec(0)
            page_width = min(horizontal.maximum, max(width, horizontal.minimum))
            heights.append(getattr(page._spec(1, page_width), attribute))
        return max(heights) + top + bottom

    def heightForWidth(self, width):
        """Return the preferred height required by all pages at this width."""
        return self._height_for_width(width, "hint")

    def minimumHeightForWidth(self, width):
        """Return the minimum height required by all pages at this width."""
        return self._height_for_width(width, "minimum")

    def _arrange(self, rect):
        if self._mode == self.StackAll:
            super()._arrange(rect)
        else:
            item = _virtual(self, "itemAt")(self._current)
            if item is not None:
                _virtual(item, "setGeometry")(rect)


for _name, _value in QStackedLayout.StackingMode.__members__.items():
    setattr(QStackedLayout, _name, _value)
