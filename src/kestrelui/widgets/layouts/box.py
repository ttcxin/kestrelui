"""Single-axis layouts and their horizontal and vertical variants."""

from enum import IntEnum

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QSize, Qt

from ..sizepolicy import QSizePolicy
from .base import QLayout
from .items import AXES, MAX_SIZE, QSpacerItem, QWidgetItem, _axis_spec, _content_width, _layout_measurement, _positions


class QBoxLayout(QLayout):
    """Arrange items in a row or column, optionally reversing their order."""

    class Direction(IntEnum):
        """Physical directions for laying out consecutive items."""

        LeftToRight = 0
        RightToLeft = 1
        TopToBottom = 2
        BottomToTop = 3
        Down = TopToBottom
        Up = BottomToTop

    def __init__(self, direction, parent=None):
        self._direction = self.Direction(direction)
        self._strut = 0
        super().__init__(parent)

    def direction(self):
        """Return the current placement direction."""
        return self._direction

    def setDirection(self, direction):
        """Change the main axis and placement order."""
        self._direction = self.Direction(direction)
        _virtual(self, "invalidate")()

    def _index(self, index):
        return _virtual(self, "count")() if index < 0 else index

    def insertItem(self, index, item):
        """Insert an item, with a negative index appending it."""
        self._insert_entry(self._index(index), item, 0)

    def addItem(self, item):
        """Append a layout item."""
        type(self).insertItem(self, -1, item)

    def insertWidget(self, index, widget, stretch=0, alignment=Qt.AlignmentFlag(0)):
        """Insert a widget with an optional stretch and alignment."""
        item = QWidgetItem(widget)
        type(item).setAlignment(item, alignment)
        self._insert_entry(self._index(index), item, max(0, stretch))

    def addWidget(self, widget, stretch=0, alignment=Qt.AlignmentFlag(0)):
        """Append a widget with an optional stretch and alignment."""
        type(self).insertWidget(self, -1, widget, stretch, alignment)

    def insertLayout(self, index, layout, stretch=0):
        """Insert a child layout with an optional stretch."""
        self._insert_entry(self._index(index), layout, max(0, stretch))

    def addLayout(self, layout, stretch=0):
        """Append a child layout with an optional stretch."""
        type(self).insertLayout(self, -1, layout, stretch)

    def insertSpacerItem(self, index, spacerItem):
        """Insert an existing spacer item."""
        type(self).insertItem(self, index, spacerItem)

    def addSpacerItem(self, spacerItem):
        """Append an existing spacer item."""
        type(self).insertSpacerItem(self, -1, spacerItem)

    def insertSpacing(self, index, size):
        """Insert fixed space on the main axis."""
        horizontal = self._axis() == 0
        type(self).insertItem(self, index, QSpacerItem(size if horizontal else 0, 0 if horizontal else size,
                                          QSizePolicy.Fixed, QSizePolicy.Fixed))

    def addSpacing(self, size):
        """Append fixed space on the main axis."""
        type(self).insertSpacing(self, -1, size)

    def insertStretch(self, index, stretch=0):
        """Insert an expanding spacer on the main axis."""
        horizontal = self._axis() == 0
        spacer = QSpacerItem(0, 0, QSizePolicy.Expanding if horizontal else QSizePolicy.Fixed,
                             QSizePolicy.Fixed if horizontal else QSizePolicy.Expanding)
        self._insert_entry(self._index(index), spacer, max(0, stretch))

    def addStretch(self, stretch=0):
        """Append an expanding spacer on the main axis."""
        type(self).insertStretch(self, -1, stretch)

    def addStrut(self, size):
        """Increase the minimum dimension perpendicular to the main axis."""
        self._strut = max(self._strut, size)
        _virtual(self, "invalidate")()

    def stretch(self, index):
        """Return the explicit stretch factor of the indexed item."""
        return self._entries[index].data if 0 <= index < _virtual(self, "count")() else 0

    def setStretch(self, index, stretch):
        """Set the explicit stretch factor of the indexed item."""
        if 0 <= index < _virtual(self, "count")():
            self._entries[index].data = max(0, stretch)
            _virtual(self, "invalidate")()

    def setStretchFactor(self, target, stretch):
        """Set a contained widget or layout's stretch and report whether it exists."""
        index = _virtual(self, "indexOf")(target)
        if index < 0:
            return False
        type(self).setStretch(self, index, stretch)
        return True

    def _axis(self):
        return int(self._direction >= self.TopToBottom)

    def _active_entries(self):
        return _layout_measurement((id(self), "entries"), self._collect_entries)

    def _collect_entries(self):
        return [entry for entry in self._entries if not _virtual(entry.item, "isEmpty")()]

    def _measure(self, attribute):
        return QSize(*_layout_measurement((id(self), attribute), self._measure_size, attribute))

    def _measure_size(self, attribute):
        axis = self._axis()
        entries = self._active_entries()
        main = sum(getattr(_axis_spec(entry.item, axis), attribute) for entry in entries)
        main += max(0, len(entries) - 1) * self._gap(axis)
        cross = max((getattr(_axis_spec(entry.item, 1 - axis), attribute) for entry in entries),
                    default=MAX_SIZE if attribute == "maximum" else 0)
        if not entries and attribute == "maximum":
            main = MAX_SIZE
        cross = max(self._strut, cross)
        size = self._outer_size(main, cross) if axis == 0 else self._outer_size(cross, main)
        return size.width(), size.height()

    def isEmpty(self):
        """Return whether the box contributes any items or strut."""
        return self._strut == 0 and super().isEmpty()

    def sizeHint(self):
        """Return the preferred size of the box and its margins."""
        return self._measure("hint")

    def minimumSize(self):
        """Return the minimum size of the box and its margins."""
        return self._measure("minimum")

    def maximumSize(self):
        """Return the maximum size of the box and its margins."""
        return self._measure("maximum")

    def expandingDirections(self):
        """Return the children's expanding directions and the stretched main axis."""
        return _layout_measurement((id(self), "box-expanding"), self._box_expanding_directions)

    def _box_expanding_directions(self):
        directions = super().expandingDirections()
        axis = self._axis()
        if any(_axis_spec(entry.item, axis, entry.data).stretch for entry in self._active_entries()):
            directions |= AXES[axis]
        return directions

    def _height_specs(self, entries, width, spacing):
        if self._axis() == 0:
            widths = _positions([_axis_spec(entry.item, 0, entry.data) for entry in entries],
                                width, spacing, type(self).alignment(self), 0)
            return [_axis_spec(entry.item, 1, width=_content_width(entry.item, allocation[1]))
                    for entry, allocation in zip(entries, widths)]
        return [_axis_spec(entry.item, 1, entry.data, _content_width(entry.item, width))
                for entry in entries]

    def _height_for_width(self, width, attribute):
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        left, top, right, bottom = type(self).getContentsMargins(self)
        width = max(0, self._aligned_width(width) - left - right)
        spacing = self._gap(self._axis())
        specs = self._height_specs(self._active_entries(), width, spacing)
        if self._axis() == 0:
            height = max(self._strut, max(getattr(spec, attribute) for spec in specs))
        else:
            height = sum(getattr(spec, attribute) for spec in specs) + (len(specs) - 1) * spacing
        return height + top + bottom

    def heightForWidth(self, width):
        """Return the preferred box height after distributing the given width."""
        return self._height_for_width(width, "hint")

    def minimumHeightForWidth(self, width):
        """Return the minimum box height after distributing the given width."""
        return self._height_for_width(width, "minimum")

    def _arrange(self, rect):
        entries = self._active_entries()
        axis = self._axis()
        spacing = self._gap(self._axis())
        reverse = self._direction in (self.RightToLeft, self.BottomToTop)
        if axis == 0:
            specs = [_axis_spec(entry.item, 0, entry.data) for entry in entries]
            positions = _positions(specs, rect.width(), spacing, type(self).alignment(self), 0, reverse)
            for entry, (start, length) in zip(entries, positions):
                _virtual(entry.item, "setGeometry")(QRect(rect.x() + start, rect.y(), length, rect.height()))
        else:
            specs = self._height_specs(entries, rect.width(), spacing)
            positions = _positions(specs, rect.height(), spacing, type(self).alignment(self), 1, reverse)
            for entry, (start, length) in zip(entries, positions):
                _virtual(entry.item, "setGeometry")(QRect(rect.x(), rect.y() + start, rect.width(), length))


for _name, _value in QBoxLayout.Direction.__members__.items():
    setattr(QBoxLayout, _name, _value)


class QHBoxLayout(QBoxLayout):
    """Arrange items horizontally from left to right by default."""

    def __init__(self, parent=None):
        super().__init__(self.LeftToRight, parent)


class QVBoxLayout(QBoxLayout):
    """Arrange items vertically from top to bottom by default."""

    def __init__(self, parent=None):
        super().__init__(self.TopToBottom, parent)
