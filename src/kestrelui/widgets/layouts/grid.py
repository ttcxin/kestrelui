"""Two-axis layout with shared row and column tracks."""

from dataclasses import dataclass

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, Qt

from .._layoutengine import ItemSpec, _weighted_sizes
from .base import _AxisSpacedLayout
from .items import MAX_SIZE, QWidgetItem, _axis_spec, _content_width, _positions


@dataclass(slots=True)
class _Track:
    minimum: int = 0
    hint: int = 0
    maximum: int = 0
    stretch: int = 0
    grow: bool = False
    expand: bool = False
    shrink: bool = False

    def _include(self, spec):
        self.minimum = max(self.minimum, spec.minimum)
        self.hint = max(self.hint, spec.hint)
        self.maximum = max(self.maximum, spec.maximum)
        self.stretch = max(self.stretch, spec.stretch)
        self.grow |= spec.grow
        self.expand |= spec.expand
        self.shrink |= spec.shrink

    def _spec(self):
        return ItemSpec(self.minimum, self.hint, max(self.hint, self.maximum),
                        self.stretch, self.grow, self.expand, self.shrink)


def _spread(tracks, attribute, demand, spacing, ceiling=None):
    required = demand - (len(tracks) - 1) * spacing
    sizes = [getattr(track, attribute) for track in tracks]
    remaining = required - sum(sizes)
    if remaining <= 0:
        return
    indices = range(len(tracks))
    capacity = ([remaining] * len(tracks) if ceiling is None else
                [getattr(track, ceiling) - size for track, size in zip(tracks, sizes)])
    weights = [track.stretch for track in tracks]
    stretched = [i for i in indices if weights[i] and capacity[i] > 0]
    zero = [0] * len(tracks)
    amount = min(remaining, sum(capacity[i] for i in stretched))
    for i, share in _weighted_sizes(amount, stretched, weights, zero, capacity).items():
        capacity[i] -= share
        sizes[i] += share
    remaining -= amount
    if remaining:
        eligible = [i for i in indices if capacity[i] > 0]
        amount = min(remaining, sum(capacity[i] for i in eligible))
        for i, share in _weighted_sizes(amount, eligible, [1] * len(tracks), zero, capacity).items():
            sizes[i] += share
    for track, size in zip(tracks, sizes):
        setattr(track, attribute, size)


class QGridLayout(_AxisSpacedLayout):
    """Arrange items in shared rows and columns, including spanning cells."""

    def __init__(self, parent=None):
        self._minimums = ({}, {})
        self._stretches = ({}, {})
        self._cells = ({}, {})
        self._origin_corner = Qt.TopLeftCorner
        self._default_positioning = (0, Qt.Horizontal)
        self._default_cell = 0
        self._measurement_tracks = None
        super().__init__(parent)


    def originCorner(self):
        """Return the corner from which the grid's row and column numbering starts."""
        return self._origin_corner

    def setOriginCorner(self, corner):
        """Flip grid placement to start at the given corner."""
        corner = Qt.Corner(corner)
        if corner != self._origin_corner:
            self._origin_corner = corner
            _virtual(self, "invalidate")()

    def setDefaultPositioning(self, n, orient):
        """Wrap automatically positioned items after n columns or rows."""
        self._default_positioning = max(0, int(n)), Qt.Orientation(orient)

    def _next_default_cell(self):
        count, orientation = self._default_positioning
        if not count:
            return type(self).rowCount(self), 0
        while True:
            row, col = divmod(self._default_cell, count)
            self._default_cell += 1
            if orientation == Qt.Vertical:
                row, col = col, row
            if type(self).itemAtPosition(self, row, col) is None:
                return row, col

    def addItem(self, item, row=None, column=None, rowSpan=1, columnSpan=1, alignment=0):
        """Place an item at a cell or in a new row when coordinates are omitted."""
        if row is None and column is None:
            row, column = self._next_default_cell()
        if row is None or column is None or row < 0 or column < 0:
            raise ValueError("grid row and column must be nonnegative")
        if isinstance(rowSpan, Qt.AlignmentFlag):
            alignment, rowSpan = rowSpan, 1
        if rowSpan == 0 or rowSpan < -1 or columnSpan == 0 or columnSpan < -1:
            raise ValueError("grid spans must be positive or -1")
        if alignment and _virtual(item, "layout")() is None:
            type(item).setAlignment(item, alignment)
        self._insert_entry(_virtual(self, "count")(), item, (row, column, rowSpan, columnSpan))
        if alignment and _virtual(item, "layout")() is not None:
            type(item).setAlignment(item, alignment)

    def addWidget(self, widget, row=None, column=None, rowSpan=1, columnSpan=1, alignment=0):
        """Place a widget at a cell with an optional span and alignment."""
        _virtual(self, "addItem")(QWidgetItem(widget), row, column, rowSpan, columnSpan, alignment)

    def addLayout(self, layout, row=None, column=None, rowSpan=1, columnSpan=1, alignment=0):
        """Place a child layout at a cell with an optional span and alignment."""
        _virtual(self, "addItem")(layout, row, column, rowSpan, columnSpan, alignment)

    def _set_track_value(self, maps, axis, index, value):
        if index >= 0:
            maps[axis][index] = max(0, value)
            _virtual(self, "invalidate")()

    def setRowStretch(self, row, stretch):
        """Set a row's vertical stretch factor."""
        self._set_track_value(self._stretches, 1, row, stretch)

    def rowStretch(self, row):
        """Return a row's configured stretch factor."""
        return self._stretches[1].get(row, 0)

    def setColumnStretch(self, column, stretch):
        """Set a column's horizontal stretch factor."""
        self._set_track_value(self._stretches, 0, column, stretch)

    def columnStretch(self, column):
        """Return a column's configured stretch factor."""
        return self._stretches[0].get(column, 0)

    def setRowMinimumHeight(self, row, minimum):
        """Set a lower bound on the height of a row."""
        self._set_track_value(self._minimums, 1, row, minimum)

    def rowMinimumHeight(self, row):
        """Return a row's configured minimum height."""
        return self._minimums[1].get(row, 0)

    def setColumnMinimumWidth(self, column, minimum):
        """Set a lower bound on the width of a column."""
        self._set_track_value(self._minimums, 0, column, minimum)

    def columnMinimumWidth(self, column):
        """Return a column's configured minimum width."""
        return self._minimums[0].get(column, 0)

    def _count_tracks(self, axis):
        component = 1 - axis
        explicit = max(max(self._minimums[axis], default=-1), max(self._stretches[axis], default=-1))
        return max(explicit + 1, max((entry.data[component] + max(1, entry.data[component + 2])
                                      for entry in self._entries), default=0))

    def rowCount(self):
        """Return the number of rows addressed by items or track settings."""
        return self._count_tracks(1)

    def columnCount(self):
        """Return the number of columns addressed by items or track settings."""
        return self._count_tracks(0)

    def _placement(self, data, counts):
        row, column, row_span, col_span = data
        return (row, column, counts[1] - row if row_span == -1 else row_span,
                counts[0] - column if col_span == -1 else col_span)

    def getItemPosition(self, index):
        """Return the row, column, row span, and column span of an item."""
        if _virtual(self, "itemAt")(index) is None:
            return -1, -1, 0, 0
        return self._placement(self._entries[index].data, (type(self).columnCount(self), type(self).rowCount(self)))

    def itemAtPosition(self, row, column):
        """Return the first item covering a cell, if there is one."""
        counts = type(self).columnCount(self), type(self).rowCount(self)
        for entry in self._entries:
            top, left, rows, columns = self._placement(entry.data, counts)
            if top <= row < top + rows and left <= column < left + columns:
                return entry.item
        return None

    def _clear_measurements(self):
        super()._clear_measurements()
        self._cells = ({}, {})
        self._measurement_tracks = None

    def cellRect(self, row, column):
        """Return a cell's rectangle from the most recent geometry assignment."""
        horizontal, vertical = self._cells
        if column not in horizontal or row not in vertical:
            return QRect()
        x, w = horizontal[column]
        y, h = vertical[row]
        return QRect(x, y, w, h)

    @staticmethod
    def _extent(positions, start, span):
        first, first_size = positions[start]
        last, last_size = positions[start + span - 1]
        origin = min(first, last)
        return origin, max(first + first_size, last + last_size) - origin

    def _placed_items(self):
        counts = type(self).columnCount(self), type(self).rowCount(self)
        return [(entry.item, self._placement(entry.data, counts))
                for entry in self._entries if not _virtual(entry.item, "isEmpty")()]

    def _tracks(self, items, axis, columns=None):
        tracks = {}
        minimums, stretches = self._minimums[axis], self._stretches[axis]
        for index in minimums.keys() | stretches.keys():
            minimum, stretch = minimums.get(index, 0), stretches.get(index, 0)
            if minimum or stretch:
                tracks[index] = _Track(minimum, minimum, MAX_SIZE if stretch else minimum,
                                       stretch, bool(stretch))

        spans = []
        component = 1 - axis
        for item, placement in items:
            start, span = placement[component], placement[component + 2]
            width = None
            if columns is not None and _virtual(item, "hasHeightForWidth")():
                _, allotted = self._extent(columns, placement[1], placement[3])
                width = _content_width(item, allotted)
            spec = _axis_spec(item, axis, width=width)
            if span == 1:
                tracks.setdefault(start, _Track())._include(spec)
            else:
                spans.append((span, start, spec))

        for span, start, spec in sorted(spans, key=lambda entry: entry[0]):
            covered = [tracks.setdefault(index, _Track()) for index in range(start, start + span)]
            gap = self._gap(axis)
            _spread(covered, "hint", spec.hint, gap)
            _spread(covered, "minimum", spec.minimum, gap, ceiling="hint")
            for track in covered:
                track.grow |= spec.grow
                track.expand |= spec.expand
                track.shrink |= spec.shrink
            _spread(covered, "maximum", spec.maximum, gap)
        return {i: tracks[i]._spec() for i in sorted(tracks)}

    def _track_size(self, tracks, axis, attribute):
        if not tracks:
            return MAX_SIZE if attribute == "maximum" else 0
        return sum(getattr(spec, attribute) for spec in tracks.values()) + (
            len(tracks) - 1
        ) * self._gap(axis)

    def _measure(self, attribute):
        from ..widget import QWidget

        # Installed widgets invalidate their layout when size hints or
        # visibility change. Standalone layouts also accept duck-typed items.
        cacheable = isinstance(type(self).parentWidget(self), QWidget)
        gaps = self._gap(0), self._gap(1)
        if self._measurement_tracks is not None and cacheable and self._measurement_tracks[0] == gaps:
            tracks = self._measurement_tracks[1]
        else:
            items = self._placed_items()
            tracks = self._tracks(items, 0), self._tracks(items, 1)
            if cacheable:
                self._measurement_tracks = gaps, tracks
        return self._outer_size(*(self._track_size(tracks[axis], axis, attribute) for axis in range(2)))

    def sizeHint(self):
        """Return the grid's preferred size including margins and gaps."""
        return self._measure("hint")

    def minimumSize(self):
        """Return the grid's minimum size including margins and gaps."""
        return self._measure("minimum")

    def maximumSize(self):
        """Return the grid's maximum size including margins and gaps."""
        return self._measure("maximum")

    def isEmpty(self):
        """Return whether the grid has any items or configured track space."""
        return super().isEmpty() and not any(
            any(values.values()) for values in (*self._minimums, *self._stretches)
        )

    def expandingDirections(self):
        """Return directions requested by items or stretched tracks."""
        directions = super().expandingDirections()
        if any(self._stretches[0].values()):
            directions |= Qt.Horizontal
        if any(self._stretches[1].values()):
            directions |= Qt.Vertical
        return directions

    def _track_positions(self, tracks, axis, space, origin=0):
        positions = _positions(list(tracks.values()), space, self._gap(axis), type(self).alignment(self), axis)
        return {index: (pos + origin, size) for index, (pos, size) in zip(tracks, positions)}

    def _height_for_width(self, width, attribute):
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        items = self._placed_items()
        left, top, right, bottom = type(self).getContentsMargins(self)
        width = max(0, self._aligned_width(width) - left - right)
        columns = self._track_positions(self._tracks(items, 0), 0, width)
        rows = self._tracks(items, 1, columns)
        return self._track_size(rows, 1, attribute) + top + bottom

    def heightForWidth(self, width):
        """Return the preferred height after distributing the given width."""
        return self._height_for_width(width, "hint")

    def minimumHeightForWidth(self, width):
        """Return the minimum height after distributing the given width."""
        return self._height_for_width(width, "minimum")

    def _arrange(self, rect):
        items = self._placed_items()
        columns = self._track_positions(self._tracks(items, 0), 0, rect.width(), rect.x())
        rows = self._track_positions(self._tracks(items, 1, columns), 1, rect.height(), rect.y())
        if self._origin_corner in (Qt.TopRightCorner, Qt.BottomRightCorner):
            columns = {index: (rect.left() + rect.right() + 1 - x - w, w) for index, (x, w) in columns.items()}
        if self._origin_corner in (Qt.BottomLeftCorner, Qt.BottomRightCorner):
            rows = {index: (rect.top() + rect.bottom() + 1 - y - h, h) for index, (y, h) in rows.items()}
        self._cells = columns, rows
        for item, (row, column, rows_spanned, columns_spanned) in items:
            x, width = self._extent(columns, column, columns_spanned)
            y, height = self._extent(rows, row, rows_spanned)
            _virtual(item, "setGeometry")(QRect(x, y, width, height))
