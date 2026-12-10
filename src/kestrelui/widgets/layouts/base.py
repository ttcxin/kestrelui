"""Layout ownership, activation, and default metrics."""

from dataclasses import dataclass
from enum import IntEnum
from weakref import ref

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QObject, QMargins, QRect, QSize, Qt

from ..sizepolicy import QSizePolicy
from .items import (ALIGN_MASKS, MAX_SIZE, QLayoutItem, QWidgetItem, _axis_spec,
                    _clear_axis_measurements, _content_width, _layout_measurement,
                    _measurement_pass, _offset)

_top_level_margin = 16
_default_spacing = 8


def setDefaultLayoutMetrics(top_level_margin=16, spacing=8):
    """Set the style defaults used by layouts without overrides."""
    global _top_level_margin, _default_spacing
    _top_level_margin = max(0, top_level_margin)
    _default_spacing = max(0, spacing)


@dataclass(eq=False, slots=True)
class _Entry:
    item: QLayoutItem
    data: object = None


class QLayout(QObject, QLayoutItem):
    """Own and arrange layout items within a widget or another layout."""

    class SizeConstraint(IntEnum):
        """Select how the host widget derives its size bounds from a layout."""

        SetDefaultConstraint = 0
        SetNoConstraint = 1
        SetMinimumSize = 2
        SetFixedSize = 3
        SetMaximumSize = 4
        SetMinAndMaxSize = 5

    def __init__(self, parent=None):
        QObject.__init__(self)
        QLayoutItem.__init__(self)
        self._entries = []
        self._menu_bar = None
        self._widget_ref = None
        self._margins = (-1, -1, -1, -1)
        self._spacing = -1
        self._constraint = self.SetDefaultConstraint
        self._enabled = True
        self._dirty = True
        self._measurements = {}
        self._measurements_defaults = None
        self._activating = False
        self._notifying = False
        if isinstance(parent, QLayout):
            type(self).setParent(self, parent)
        elif parent is not None and hasattr(parent, "setLayout"):
            type(parent).setLayout(parent, self)
            if type(self).parentWidget(self) is None and type(parent).layout(parent) is self:
                self._reparentChildWidgets(parent)
        elif parent is not None:
            type(self).setParent(self, parent)

    def layout(self):
        """Return this layout as a layout item."""
        return self

    def parentWidget(self):
        """Return the widget that contains this layout, if attached."""
        parent = type(self).parent(self)
        if isinstance(parent, QLayout):
            return type(parent).parentWidget(parent)
        if parent is not None and hasattr(parent, "contentsRect"):
            return parent
        return self._widget_ref() if self._widget_ref is not None else None

    def _reparentChildWidgets(self, widget):
        """Attach the root to its host and register all existing child widgets."""
        if not isinstance(type(self).parent(self), QLayout):
            if isinstance(widget, QObject):
                type(self).setParent(self, widget)
            else:
                try:
                    self._widget_ref = ref(widget)
                except TypeError:
                    self._widget_ref = lambda: widget
        self._clear_measurements()
        if self._menu_bar is not None and widget is not None:
            widget._layoutAddedChild(self._menu_bar)
        for item in tuple(self._items()):
            if _virtual(self, "indexOf")(item) >= 0:
                self._register_item(item, widget)

    def _items(self):
        # Custom layouts can provide their own storage behind the virtual API.
        item_at = _virtual(self, "itemAt")
        return map(item_at, range(_virtual(self, "count")()))

    def _register_item(self, item, host):
        if host is None:
            return
        widget = _virtual(item, "widget")()
        if widget is not None:
            old_host = type(widget).parentWidget(widget)
            for ancestor in self._widget_ancestors(host):
                if ancestor is widget:
                    raise ValueError("a layout cannot manage an ancestor of its host widget")
            if old_host is not None and old_host is not host:
                old_layout = type(old_host).layout(old_host)
                if isinstance(old_layout, QLayout):
                    old_layout._remove_widget(widget)
            root = self._top_layout()
            while root._remove_widget(widget, exclude=item):
                pass
            host._layoutAddedChild(widget)
        elif _virtual(item, "layout")() is not None:
            _virtual(item, "layout")()._reparentChildWidgets(host)

    def _top_layout(self):
        layout = self
        while isinstance(type(layout).parent(layout), QLayout):
            layout = type(layout).parent(layout)
        return layout

    @staticmethod
    def _widget_ancestors(widget):
        while widget is not None:
            yield widget
            widget = type(widget).parentWidget(widget)

    def _remove_widget(self, widget, exclude=None):
        items = tuple(self._items())
        for index, item in enumerate(items):
            if item is not exclude and _virtual(item, "widget")() is widget:
                _virtual(self, "takeAt")(index)
                return True
        return any(_virtual(item, "layout")()._remove_widget(widget, exclude) for item in items
                   if _virtual(item, "layout")() is not None)

    def _check_child_layout(self, child_layout):
        if type(child_layout).parent(child_layout) not in (None, self) or child_layout._widget_ref is not None:
            raise ValueError("layout already has a parent")
        if _virtual(self, "indexOf")(child_layout) >= 0:
            raise ValueError("layout is already in this layout")
        ancestor = self
        while isinstance(ancestor, QLayout):
            if ancestor is child_layout:
                raise ValueError("nesting would create a layout cycle")
            ancestor = type(ancestor).parent(ancestor)

    def _insert_entry(self, index, item, data=None):
        child_layout = _virtual(item, "layout")()
        if child_layout is not None:
            self._check_child_layout(child_layout)
            type(child_layout).setParent(child_layout, self)
        widget = _virtual(item, "widget")()
        if widget is not None:
            if any(ancestor is widget for ancestor in self._widget_ancestors(type(self).parentWidget(self))):
                raise ValueError("a layout cannot manage an ancestor of its host widget")
            previous = _virtual(self, "indexOf")(widget)
            if previous >= 0 and previous < index:
                index -= 1
            self._top_layout()._remove_widget(widget)
        index = min(len(self._entries), max(0, index))
        self._entries.insert(index, _Entry(item, data))
        self._register_item(item, type(self).parentWidget(self))
        index = _virtual(self, "indexOf")(item)
        self._entry_inserted(index)
        _virtual(self, "invalidate")()
        return index

    def _entry_inserted(self, index):
        pass

    def _entry_removed(self, index, entry):
        pass


    def addChildLayout(self, layout):
        """Adopt a child layout for use by a custom layout implementation."""
        self._check_child_layout(layout)
        layout.setParent(self)
        host = type(self).parentWidget(self)
        if host is not None:
            layout._reparentChildWidgets(host)

    def contentsRect(self):
        """Return assigned geometry excluding the layout's contents margins."""
        return self._inner_rect(_virtual(self, "geometry")())

    def alignmentRect(self, rect):
        """Fit the layout's size hints and alignment into the given rectangle."""
        alignment = type(self).alignment(self)
        preferred = _virtual(self, "sizeHint")()
        limit = _virtual(self, "maximumSize")()
        width = min(rect.width(), limit.width(), preferred.width() if alignment & ALIGN_MASKS[0] else rect.width())
        height = preferred.height()
        if _virtual(self, "hasHeightForWidth")():
            height = _virtual(self, "heightForWidth")(width)
        height = min(rect.height(), limit.height(), height if alignment & ALIGN_MASKS[1] else rect.height())
        return QRect(rect.x() + _offset(rect.width() - width, alignment, 0),
                     rect.y() + _offset(rect.height() - height, alignment, 1), width, height)

    @staticmethod
    def closestAcceptableSize(widget, size):
        """Clamp a candidate size to widget bounds and height-for-width requirements."""
        from ..widget import QWidget

        size = QSize(size).expandedTo(QWidget.minimumSize(widget)).boundedTo(QWidget.maximumSize(widget))
        layout = QWidget.layout(widget)
        if _virtual(widget, "hasHeightForWidth")():
            height = (layout.totalHeightForWidth(size.width()) if layout is not None
                      else _virtual(widget, "heightForWidth")(size.width()))
            if height > size.height():
                size.setHeight(min(QWidget.maximumHeight(widget), height))
        return size

    def menuBar(self):
        """Return the menu bar reserved above the layout."""
        return self._menu_bar

    def setMenuBar(self, widget):
        """Reserve an optional menu widget above the managed content."""
        if widget is self._menu_bar:
            return
        if self._menu_bar is not None:
            self._menu_bar.hide()
        self._menu_bar = widget
        host = type(self).parentWidget(self)
        if widget is not None and host is not None:
            type(self).addChildWidget(self, widget)
        _virtual(self, "invalidate")()

    def widgetEvent(self, event):
        """Update top-level layout geometry in response to host widget events."""
        from kestrelui.core import QEvent

        if event.type() in (QEvent.Resize, QEvent.LayoutRequest, QEvent.Show):
            type(self).activate(self)
        elif event.type() == QEvent.ChildRemoved and event.child() is self._menu_bar:
            self._menu_bar = None
            _virtual(self, "invalidate")()

    def _menu_extent(self, width):
        bar = self._menu_bar
        if bar is None or type(bar).isHidden(bar):
            return 0
        height = _virtual(bar, "heightForWidth")(width) if _virtual(bar, "hasHeightForWidth")() else -1
        return max(0, height if height >= 0 else _virtual(bar, "sizeHint")().height())

    def addItem(self, item):
        """Append a layout item and adopt its widget or layout."""
        self._insert_entry(_virtual(self, "count")(), item)

    def addWidget(self, widget):
        """Wrap a widget and append it to the layout."""
        add_item = _virtual(self, "addItem")
        if getattr(add_item, "__func__", None) is not QLayout.addItem:
            type(self).addChildWidget(self, widget)
        add_item(QWidgetItem(widget))

    def addChildWidget(self, widget):
        """Prepare a widget for insertion into a custom layout."""
        self._register_item(QWidgetItem(widget), type(self).parentWidget(self))

    def addLayout(self, layout):
        """Append a nested layout."""
        _virtual(self, "addItem")(layout)

    def indexOf(self, target):
        """Return the immediate index of a widget or item, or -1."""
        if target is not None:
            for index, item in enumerate(self._items()):
                if item is target or _virtual(item, "widget")() is target:
                    return index
        return -1

    def count(self):
        """Return the number of immediate items."""
        return len(self._entries)

    def itemAt(self, index):
        """Return the immediate item at index, or None."""
        return self._entries[index].item if 0 <= index < _virtual(self, "count")() else None

    def takeAt(self, index):
        """Remove and return an item without deleting its widget or layout."""
        if not 0 <= index < _virtual(self, "count")():
            return None
        entry = self._entries.pop(index)
        layout = _virtual(entry.item, "layout")()
        if layout is not None:
            layout.setParent(None)
        self._entry_removed(index, entry)
        _virtual(self, "invalidate")()
        return entry.item

    def childEvent(self, event):
        """Drop nested layouts that are destroyed or detached externally."""
        if event.removed() and not self._destroying:
            for index, entry in enumerate(self._entries):
                if entry.item is event.child():
                    self._entries.pop(index)
                    self._entry_removed(index, entry)
                    _virtual(self, "invalidate")()
                    break
        super().childEvent(event)

    def removeWidget(self, widget):
        """Remove an immediate widget from layout management."""
        _virtual(self, "takeAt")(_virtual(self, "indexOf")(widget))

    def removeItem(self, item):
        """Remove an immediate layout item."""
        _virtual(self, "takeAt")(_virtual(self, "indexOf")(item))

    def replaceWidget(self, fromWidget, toWidget, options=Qt.FindChildrenRecursively):
        """Replace a widget in place and return its former item."""
        if fromWidget is toWidget or fromWidget is None or toWidget is None:
            return None
        index = next((i for i, entry in enumerate(self._entries)
                      if _virtual(entry.item, "widget")() is fromWidget), -1)
        if index < 0:
            if options & Qt.FindChildrenRecursively:
                for item in self._items():
                    layout = _virtual(item, "layout")()
                    if layout is not None:
                        replaced = layout.replaceWidget(fromWidget, toWidget, options)
                        if replaced is not None:
                            return replaced
            return None
        if any(ancestor is toWidget for ancestor in self._widget_ancestors(type(self).parentWidget(self))):
            raise ValueError("a layout cannot manage an ancestor of its host widget")
        entry = self._entries[index]
        self._top_layout()._remove_widget(toWidget)
        old = entry.item
        replacement = QWidgetItem(toWidget)
        replacement.setAlignment(old.alignment())
        entry.item = replacement
        self._register_item(replacement, type(self).parentWidget(self))
        self._item_replaced(old, replacement)
        _virtual(self, "invalidate")()
        return old

    def _item_replaced(self, old, replacement):
        pass

    def setAlignment(self, *args):
        """Align this layout, or align an immediate widget or child layout."""
        if len(args) == 1:
            QLayoutItem.setAlignment(self, args[0])
            _virtual(self, "invalidate")()
            return None
        target, alignment = args
        item = _virtual(self, "itemAt")(_virtual(self, "indexOf")(target))
        if item is None:
            return False
        type(item).setAlignment(item, alignment)
        if _virtual(item, "layout")() is None:
            _virtual(self, "invalidate")()
        return True

    def contentsMargins(self):
        """Return the resolved margins as a new QMargins value."""
        default = _top_level_margin if (
            type(self).parentWidget(self) is not None and not isinstance(type(self).parent(self), QLayout)
        ) else 0
        return QMargins(*(default if side < 0 else side for side in self._margins))

    def getContentsMargins(self):
        """Return the resolved left, top, right, and bottom margins."""
        margins = type(self).contentsMargins(self)
        return margins.left(), margins.top(), margins.right(), margins.bottom()

    def setContentsMargins(self, *args):
        """Set margins from a QMargins or four integers, using -1 for defaults."""
        margins = QMargins(*args)
        self._margins = margins.left(), margins.top(), margins.right(), margins.bottom()
        _virtual(self, "invalidate")()

    def unsetContentsMargins(self):
        """Restore style-driven margins."""
        type(self).setContentsMargins(self, -1, -1, -1, -1)

    def spacing(self):
        """Return the gap between items or the inherited style default."""
        horizontal, vertical = self._gap(0), self._gap(1)
        return horizontal if horizontal == vertical else -1

    def _gap(self, axis):
        if self._spacing >= 0:
            return self._spacing
        parent = type(self).parent(self)
        if isinstance(parent, QLayout):
            return parent._gap(axis)
        if getattr(parent, "_qss_context", None) is not None:
            return parent._qss_layout_spacing(_default_spacing)
        return _default_spacing

    def setSpacing(self, spacing):
        """Set the gap between items, or pass -1 to inherit it."""
        self._spacing = spacing
        _virtual(self, "invalidate")()

    def sizeConstraint(self):
        """Return the size constraint the host should apply."""
        return self._constraint

    def setSizeConstraint(self, constraint):
        """Set the host size constraint and request a layout update."""
        self._constraint = self.SizeConstraint(constraint)
        _virtual(self, "invalidate")()

    def isEnabled(self):
        """Return whether layout activation is enabled."""
        return self._enabled

    def setEnabled(self, enabled):
        """Enable or suspend automatic geometry management."""
        enabled = bool(enabled)
        if enabled != self._enabled:
            self._enabled = enabled
            _virtual(self, "invalidate")()

    def _measure_for_host(self):
        from kestrelui.gui.text import FontResolver, defaultLocale

        defaults = _top_level_margin, _default_spacing, defaultLocale(), FontResolver()._revision
        if defaults != self._measurements_defaults:
            self._measurements.clear()
            self._measurements_defaults = defaults
        return _measurement_pass(self._measurements)

    def _clear_measurements(self):
        self._dirty = True
        self._measurements.clear()

    def _invalidate_tree(self):
        self._clear_measurements()
        for item in self._items():
            layout = _virtual(item, "layout")()
            if layout is None:
                _virtual(item, "invalidate")()
            else:
                layout._invalidate_tree()

    def invalidate(self):
        """Discard geometry measurements and notify the root host."""
        _clear_axis_measurements()
        self._invalidate_tree()
        parent = type(self).parent(self)
        root = self
        while isinstance(parent, QLayout):
            root = parent
            root._clear_measurements()
            parent = type(root).parent(root)
        host = type(root).parentWidget(root)
        if host is not None and not root._notifying:
            root._notifying = True
            try:
                host._layoutChanged()
            finally:
                root._notifying = False

    def update(self):
        """Request geometry recalculation through the host's layout hook."""
        _virtual(self, "invalidate")()

    def activate(self):
        """Lay out a dirty or resized host and report whether work was done."""
        root = self._top_layout()
        if root is not self:
            return root.activate()
        host = type(self).parentWidget(self)
        if not self._enabled or host is None or self._activating:
            return False
        rect = type(host).contentsRect(host)
        if not self._dirty and rect == _virtual(self, "geometry")():
            return False
        self._activating = True
        try:
            _virtual(self, "setGeometry")(rect)
        finally:
            self._activating = False
        return True

    @_measurement_pass()
    def setGeometry(self, rect):
        """Store the assigned rectangle and arrange children inside its margins."""
        if not self._enabled:
            return
        QLayoutItem.setGeometry(self, rect)
        self._dirty = False
        if self._menu_bar is not None:
            height = self._menu_extent(rect.width())
            if height:
                type(self._menu_bar).setGeometry(self._menu_bar, rect.x(), rect.y(), rect.width(), height)
                rect = rect.adjusted(0, height, 0, 0)
        if isinstance(type(self).parent(self), QLayout) and type(self).alignment(self):
            width = self._aligned_width(rect.width())
            height = rect.height()
            if type(self).alignment(self) & ALIGN_MASKS[1]:
                preferred = _virtual(self, "heightForWidth")(width) if _virtual(self, "hasHeightForWidth")() else -1
                if preferred < 0:
                    preferred = _virtual(self, "sizeHint")().height()
                height = min(height, preferred)
            rect = QRect(
                rect.x() + _offset(rect.width() - width, type(self).alignment(self), 0),
                rect.y() + _offset(rect.height() - height, type(self).alignment(self), 1),
                width, height,
            )
        try:
            self._arrange(self._inner_rect(rect))
        except Exception:
            self._dirty = True
            raise

    def _arrange(self, rect):
        for item in self._active_items():
            _virtual(item, "setGeometry")(rect)

    def _inner_rect(self, rect):
        left, top, right, bottom = type(self).getContentsMargins(self)
        return QRect(rect.x() + left, rect.y() + top, max(0, rect.width() - left - right),
                     max(0, rect.height() - top - bottom))

    def _aligned_width(self, width):
        if isinstance(type(self).parent(self), QLayout) and type(self).alignment(self) & ALIGN_MASKS[0]:
            return max(_virtual(self, "minimumSize")().width(), min(width, _virtual(self, "sizeHint")().width()))
        return width

    def _outer_size(self, width, height):
        left, top, right, bottom = type(self).getContentsMargins(self)
        return QSize(min(MAX_SIZE, width + left + right), min(MAX_SIZE, height + top + bottom))

    def _active_items(self):
        return [item for item in self._items() if not _virtual(item, "isEmpty")()]

    def isEmpty(self):
        """Return whether the layout has any space-occupying items."""
        return not self._active_items()

    def controlTypes(self):
        """Return the union of the contained items' control categories."""
        result = QSizePolicy.ControlType(0)
        for item in self._active_items():
            result |= _virtual(item, "controlTypes")()
        return result

    def expandingDirections(self):
        """Return orientations in which contained items request extra space."""
        directions = Qt.Orientation(0)
        for item in self._active_items():
            directions |= _virtual(item, "expandingDirections")()
        return directions

    def sizeHint(self):
        """Return the preferred size, including this layout's margins."""
        sizes = [_virtual(item, "sizeHint")() for item in self._active_items()]
        return self._outer_size(max((size.width() for size in sizes), default=0),
                                max((size.height() for size in sizes), default=0))

    def minimumSize(self):
        """Return the minimum size, including this layout's margins."""
        sizes = [_virtual(item, "minimumSize")() for item in self._active_items()]
        return self._outer_size(max((size.width() for size in sizes), default=0),
                                max((size.height() for size in sizes), default=0))

    def totalSizeHint(self):
        """Return the preferred layout size including margins."""
        return _virtual(self, "sizeHint")()

    def totalMinimumSize(self):
        """Return the minimum layout size including margins."""
        return _virtual(self, "minimumSize")()

    def totalMaximumSize(self):
        """Return the maximum layout size including margins."""
        return _virtual(self, "maximumSize")()

    def totalHeightForWidth(self, width):
        """Return the preferred height for a width including margins."""
        return _virtual(self, "heightForWidth")(width)

    def hasHeightForWidth(self):
        """Return whether any participating item depends on its width."""
        return _layout_measurement((id(self), "has-height-for-width"), self._has_height_for_width)

    def _has_height_for_width(self):
        return any(_virtual(item, "hasHeightForWidth")() for item in self._active_items())

    def _height_for_width(self, width, attribute):
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        left, top, right, bottom = type(self).getContentsMargins(self)
        width = max(0, self._aligned_width(width) - left - right)
        heights = [getattr(_axis_spec(item, 1, width=_content_width(item, width)), attribute)
                   for item in self._active_items()]
        return max(heights) + top + bottom

    def heightForWidth(self, width):
        """Return the preferred layout height at the given width."""
        return self._height_for_width(width, "hint")

    def minimumHeightForWidth(self, width):
        """Return the minimum layout height at the given width."""
        height_for_width = _virtual(self, "heightForWidth")
        if getattr(height_for_width, "__func__", None) is not QLayout.heightForWidth:
            return height_for_width(width)
        return self._height_for_width(width, "minimum")


for _name, _value in QLayout.SizeConstraint.__members__.items():
    setattr(QLayout, _name, _value)


class _AxisSpacedLayout(QLayout):
    def __init__(self, parent=None):
        self._gaps = [-1, -1]
        super().__init__(parent)

    def setSpacing(self, spacing):
        """Set the horizontal and vertical spacing together."""
        self._gaps[:] = [-1, -1]
        super().setSpacing(spacing)

    def _gap(self, axis):
        gap = self._gaps[axis]
        return gap if gap >= 0 else super()._gap(axis)

    def setHorizontalSpacing(self, spacing):
        """Set the gap between occupied columns."""
        self._gaps[0] = spacing
        _virtual(self, "invalidate")()

    def horizontalSpacing(self):
        """Return the resolved gap between columns."""
        return self._gap(0)

    def setVerticalSpacing(self, spacing):
        """Set the gap between occupied rows."""
        self._gaps[1] = spacing
        _virtual(self, "invalidate")()

    def verticalSpacing(self):
        """Return the resolved gap between rows."""
        return self._gap(1)
