"""One-column lists and wrapping icon grids."""

from bisect import bisect_left, bisect_right
from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent as _QEvent, QModelIndex, QPersistentModelIndex, QPoint as _QPoint, QRect as _QRect, QSize, Qt, Signal as _Signal

from ._views_properties import view_property
from .abstractitemview import QAbstractItemView


class QListView(QAbstractItemView):
    """Display one model column as a list or a wrapping icon grid."""

    class ViewMode(IntEnum):
        """Choose single-column or icon grid presentation."""

        ListMode, IconMode = range(2)

    class Flow(IntEnum):
        """Choose the direction in which consecutive items are laid out."""

        LeftToRight, TopToBottom = range(2)


    class Movement(IntEnum):
        """Choose whether visible items may be rearranged spatially."""

        Static, Free, Snap = range(3)

    class ResizeMode(IntEnum):
        """Choose when a list's arrangement reacts to viewport resizing."""

        Fixed, Adjust = range(2)

    class LayoutMode(IntEnum):
        """Choose synchronous or deferred layout."""

        SinglePass, Batched = range(2)

    locals().update(Movement.__members__)
    locals().update(ResizeMode.__members__)
    locals().update(LayoutMode.__members__)
    indexesMoved = _Signal(list)

    ListMode, IconMode = ViewMode
    LeftToRight, TopToBottom = Flow

    def __init__(self, parent=None):
        self._view_mode = self.ListMode
        self._flow = self.TopToBottom
        self._wrapping = False
        self._spacing = 0
        self._grid_size = QSize()
        self._uniform = False
        self._model_column = 0
        self._batch_size = 100
        self._hidden_rows = []
        self._hidden_indexes = {}
        self._layout_explicit = set()
        self._movement = self.Static
        self._resize_mode = self.Fixed
        self._layout_mode = self.SinglePass
        self._wrap_text = False
        self._item_alignment = Qt.AlignLeft
        self._selection_rect_visible = True
        self._item_positions = {}
        self._item_move_origin = None
        self._item_move_index = QModelIndex()
        super().__init__(parent)


    def movement(self):
        """Return the permitted item movement."""
        return self._movement

    def setMovement(self, movement):
        """Choose whether icon positions may be dragged or snapped."""
        self._layout_explicit.add("movement")
        self._movement = self.Movement(movement)
        self._invalidate_items()
    resizeMode, setResizeMode = view_property("resizeMode", "_resize_mode", ResizeMode, "_invalidate_items")
    layoutMode, setLayoutMode = view_property("layoutMode", "_layout_mode", LayoutMode, "_invalidate_items")
    wordWrap, setWordWrap = view_property("wordWrap", "_wrap_text", bool, "_invalidate_items")
    itemAlignment, setItemAlignment = view_property("itemAlignment", "_item_alignment", Qt.Alignment, "_invalidate_items")
    isSelectionRectVisible, setSelectionRectVisible = view_property(
        "isSelectionRectVisible", "_selection_rect_visible", bool, "_invalidate_items")

    def clearPropertyFlags(self):
        """Allow a later view-mode change to restore its preferred defaults."""
        self._layout_explicit.clear()

    def rectForIndex(self, index):
        """Return the item's rectangle in unscrolled content coordinates."""
        if not index.isValid():
            return _QRect()
        return self._logical_cell_rect(self._slot(index), index.column(), _class_method(type(self).viewport(self), "width")())

    def setPositionForIndex(self, position, index):
        """Set an item's position in content coordinates."""
        if not index.isValid() or self._slot(index) < 0:
            return
        point = _QPoint(position)
        if self._movement == self.Snap:
            w, h = self._tile(_class_method(type(self).viewport(self), "width")())
            point = _QPoint(round(point.x() / (w + type(self).spacing(self))) * (w + type(self).spacing(self)),
                           round(point.y() / (h + type(self).spacing(self))) * (h + type(self).spacing(self)))
        self._item_positions[QPersistentModelIndex(index)] = point
        self._invalidate_items()

    def _logical_cell_rect(self, slot, column, width):
        rect = super()._logical_cell_rect(slot, column, width)
        if self._item_positions and slot >= 0 and not rect.isEmpty():
            row, parent, _ = self._row_info(slot)
            index = _virtual(self._model, "index")(row, column, parent)
            point = next((value for key, value in self._item_positions.items() if key == index), None)
            if point is not None:
                rect.moveTopLeft(point)
        return rect

    def _apply_viewport_size(self, size):
        if self._layout_mode == self.Batched and self._delayed_layout is not None and self._delayed_layout.isActive():
            return
        super()._apply_viewport_size(size)

    def _wrap_items(self):
        return self._wrap_text

    def updateGeometries(self):
        """Refresh item measurements and scrollbars for the current layout."""
        super().updateGeometries()

    def rowsAboutToBeRemoved(self, parent, start, end):
        """Remove stored positions for the rows about to be removed."""
        self._item_positions = {index: point for index, point in self._item_positions.items()
                                if index.parent() != parent or not start <= index.row() <= end}
        super().rowsAboutToBeRemoved(parent, start, end)

    def viewportEvent(self, event):
        """Move an item after an unmodified icon drag in a movable list."""
        kind = event.type()
        if self._movement != self.Static and not type(self).dragEnabled(self):
            if kind == _QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._item_move_index = _virtual(self, "indexAt")(event.pos())
                self._item_move_origin = event.pos()
            elif kind == _QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                origin, self._item_move_origin = self._item_move_origin, None
                index = self._item_move_index
                if origin is not None and index.isValid():
                    delta = event.pos() - origin
                    if delta.manhattanLength() >= self._kestrel_app.startDragDistance():
                        type(self).setPositionForIndex(self, type(self).rectForIndex(self, index).topLeft() + delta, index)
                        _signal(self, "indexesMoved").emit([index])
        return super().viewportEvent(event)

    def viewMode(self):
        """Return the current layout mode."""
        return self._view_mode

    def setViewMode(self, mode):
        """Choose standard list or icon-grid presentation."""
        mode = self.ViewMode(mode)
        if mode == self._view_mode:
            return
        self._view_mode = mode
        if "flow" not in self._layout_explicit:
            self._flow = self.LeftToRight if mode == self.IconMode else self.TopToBottom
        if "wrapping" not in self._layout_explicit:
            self._wrapping = mode == self.IconMode
        if "movement" not in self._layout_explicit:
            self._movement = self.Free if mode == self.IconMode else self.Static
        self._invalidate_items()

    def flow(self):
        """Return the direction of consecutive items."""
        return self._flow

    def setFlow(self, flow):
        """Choose the direction of consecutive items."""
        self._layout_explicit.add("flow")
        self._flow = self.Flow(flow)
        self._invalidate_items()

    def isWrapping(self):
        """Return whether a new line begins at the viewport edge."""
        return self._wrapping

    def setWrapping(self, wrapping):
        """Choose whether item layout wraps at the viewport edge."""
        self._layout_explicit.add("wrapping")
        self._wrapping = bool(wrapping)
        self._invalidate_items()

    spacing, setSpacing = view_property("spacing", "_spacing", lambda value: max(0, int(value)), "_invalidate_items")
    gridSize, setGridSize = view_property("gridSize", "_grid_size", QSize, "_invalidate_items")
    uniformItemSizes, setUniformItemSizes = view_property(
        "uniformItemSizes", "_uniform", bool, "_invalidate_items")
    modelColumn, setModelColumn = view_property("modelColumn", "_model_column", int, "_invalidate_items")
    batchSize, setBatchSize = view_property("batchSize", "_batch_size", lambda value: max(1, int(value)))

    def isRowHidden(self, row):
        """Return whether a model row is explicitly hidden."""
        slot = bisect_left(self._hidden_rows, row)
        return slot < len(self._hidden_rows) and self._hidden_rows[slot] == row

    def setRowHidden(self, row, hide):
        """Show or hide a model row."""
        if not 0 <= row < super()._row_count():
            return
        pos = bisect_left(self._hidden_rows, row)
        old = pos < len(self._hidden_rows) and self._hidden_rows[pos] == row
        if bool(hide) != old:
            if hide:
                index = _virtual(type(self).model(self), "index")(row, self._model_column, type(self).rootIndex(self))
                self._hidden_indexes[row] = QPersistentModelIndex(index)
                self._hidden_rows.insert(pos, row)
            else:
                self._hidden_indexes.pop(row, None)
                self._hidden_rows.pop(pos)
            self._invalidate_items()

    def setModel(self, model):
        """Install a model and discard hidden rows from the previous model."""
        if model is not type(self).model(self):
            self._item_positions.clear()
            self._hidden_rows.clear()
            self._hidden_indexes.clear()
        super().setModel(model)

    def _model_structure(self, *args):
        root = type(self).rootIndex(self)
        self._hidden_indexes = {index.row(): index for index in self._hidden_indexes.values()
                                if index.isValid() and index.parent() == root}
        self._hidden_rows = sorted(self._hidden_indexes)
        super()._model_structure(*args)

    def _row_count(self):
        return max(0, super()._row_count() - len(self._hidden_rows))

    def _logical_row(self, slot):
        hidden = self._hidden_rows
        low, high = slot, slot + len(hidden)
        while low < high:
            mid = (low + high) // 2
            if mid - bisect_right(hidden, mid) < slot:
                low = mid + 1
            else:
                high = mid
        return low

    def _row_info(self, slot):
        return self._logical_row(slot), type(self).rootIndex(self), 0

    def _slot(self, index):
        logical = super()._slot(index)
        if logical < 0 or index.column() != self._model_column or type(self).isRowHidden(self, logical):
            return -1
        return logical - bisect_left(self._hidden_rows, logical)

    def _tile(self, width):
        spacing = self._spacing
        w = self._grid_size.width()
        h = self._grid_size.height()
        if self._view_mode == self.IconMode:
            w = w if w > 0 else max(88, self._icon_size.width() + 24)
            h = h if h > 0 else max(64, self._icon_size.height() + 32)
        else:
            w = w if w > 0 else max(1, width - 2 * spacing) if self._flow == self.TopToBottom and not self._wrapping else 112
            h = h if h > 0 else self._row_height_default
        return w, h

    def _tile_grid(self, width):
        w, h = self._tile(width)
        gap = self._spacing
        count = self._row_count()
        if self._flow == self.LeftToRight:
            columns = max(1, (width - gap) // (w + gap)) if self._wrapping else max(1, count)
            lines = max(1, (count + columns - 1) // columns)
        else:
            lines = max(1, (_class_method(type(self).viewport(self), "height")() - gap) // (h + gap)) if self._wrapping else max(1, count)
            columns = max(1, (count + lines - 1) // lines)
        return columns, lines

    def _is_grid(self):
        return self._view_mode == self.IconMode or self._wrapping or self._flow == self.LeftToRight

    def _layout_columns(self, width):
        return [(self._model_column, self._spacing, self._tile(width)[0])] if self._model is not None else []

    def _column_rects(self, slot, width):
        w, h = self._tile(width)
        if not self._is_grid():
            return [(self._model_column, self._spacing, w)]
        columns, lines = self._tile_grid(width)
        column = slot % columns if self._flow == self.LeftToRight else slot // lines
        return [(self._model_column, self._spacing + column * (w + self._spacing), w)]

    def _content_width(self, width):
        if not self._row_count():
            return 0
        w, h = self._tile(width)
        columns = self._tile_grid(width)[0]
        if self._flow == self.LeftToRight:
            columns = min(columns, self._row_count())
        return columns * (w + self._spacing) + self._spacing

    def _row_y(self, slot, width):
        _, h = self._tile(width)
        if not self._is_grid():
            return self._spacing + slot * (h + self._spacing)
        columns, lines = self._tile_grid(width)
        if slot >= self._row_count():
            return self._spacing + min(lines, self._row_count()) * (h + self._spacing)
        line = slot // columns if self._flow == self.LeftToRight else slot % lines
        return self._spacing + line * (h + self._spacing)

    def _row_height(self, slot, width):
        return self._tile(width)[1]

    def _y_slot(self, y, width):
        _, h = self._tile(width)
        line = (y - self._spacing) // (h + self._spacing)
        if self._is_grid() and self._flow == self.LeftToRight:
            return line * self._tile_grid(width)[0]
        return line

    def _paint_slots(self, damage, xoffset, yoffset, width):
        if self._item_positions:
            return range(self._row_count())
        if not self._is_grid():
            return super()._paint_slots(damage, xoffset, yoffset, width)
        w, h = self._tile(width)
        gap = self._spacing
        columns, lines = self._tile_grid(width)
        logical = self._rtl_rect(damage, width)
        left = max(0, (logical.left() + xoffset - gap) // (w + gap))
        right = min(columns - 1, (logical.right() + xoffset - gap) // (w + gap))
        top = max(0, (damage.top() + yoffset - gap) // (h + gap))
        bottom = min(lines - 1, (damage.bottom() + yoffset - gap) // (h + gap))
        return (slot for row in range(top, bottom + 1) for column in range(left, right + 1)
                if (slot := row * columns + column if self._flow == self.LeftToRight else column * lines + row)
                < self._row_count())

    def _index_at_contents(self, x, y, width):
        for index in reversed(self._item_positions):
            if index.isValid() and type(self).rectForIndex(self, index).contains(x, y):
                return QModelIndex(index)
        if not self._is_grid():
            index = super()._index_at_contents(x, y, width)
            return index if index.isValid() and self._logical_cell_rect(self._slot(index), index.column(), width).contains(x, y) else QModelIndex()
        w, h = self._tile(width)
        gap = self._spacing
        column, dx = divmod(x - gap, w + gap)
        row, dy = divmod(y - gap, h + gap)
        columns, lines = self._tile_grid(width)
        if not (0 <= column < columns and 0 <= row < lines and dx < w and dy < h):
            return QModelIndex()
        slot = row * columns + column if self._flow == self.LeftToRight else column * lines + row
        if slot >= self._row_count():
            return QModelIndex()
        logical, parent, _ = self._row_info(slot)
        index = _virtual(type(self).model(self), "index")(logical, self._model_column, parent)
        return index if self._logical_cell_rect(slot, index.column(), width).contains(x, y) else QModelIndex()

    def _horizontal_limit(self, size):
        width = size.width()
        overflow = max(0, self._content_width(width) - width)
        if self._hscroll_mode == self.ScrollPerPixel or self._is_grid():
            return overflow, width
        return super()._horizontal_limit(size)

    def _offsets(self, width):
        x, y = super()._offsets(width)
        if self._is_grid():
            x = type(self).horizontalScrollBar(self).value()
        return x, y

    def _vertical_limit(self, size):
        if not self._is_grid() or self._vscroll_mode == self.ScrollPerPixel:
            return super()._vertical_limit(size)
        width, height = size.width(), size.height()
        count = self._row_count()
        overflow = max(0, self._row_y(count, width) - height)
        increment = self._tile_grid(width)[0] if self._flow == self.LeftToRight else 1
        step = self._tile(width)[1] + self._spacing
        return min(max(0, count - 1), ((overflow + step - 1) // step) * increment), max(1, height // step * increment)

    def scrollTo(self, index, hint=QAbstractItemView.EnsureVisible):
        """Reveal the item, including the trailing columns of a grid."""
        super().scrollTo(index, hint)
        if self._is_grid():
            slot = self._slot(index)
            if slot < 0:
                return
            width = _class_method(type(self).viewport(self), "width")()
            rect = self._logical_cell_rect(slot, index.column(), width)
            bar = type(self).horizontalScrollBar(self)
            if rect.left() < bar.value():
                bar.setValue(rect.left())
            elif rect.right() >= bar.value() + width:
                bar.setValue(rect.right() + 1 - width)

    def _navigation_index(self, key, modifiers):
        if not self._is_grid() or key not in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            return super()._navigation_index(key, modifiers)
        if not self._row_count():
            return QModelIndex()
        columns, lines = self._tile_grid(_class_method(type(self).viewport(self), "width")())
        horizontal = 1 if self._flow == self.LeftToRight else lines
        vertical = columns if self._flow == self.LeftToRight else 1
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            horizontal = -horizontal
        delta = {Qt.Key_Left: -horizontal, Qt.Key_Right: horizontal, Qt.Key_Up: -vertical, Qt.Key_Down: vertical}[key]
        slot = self._slot(type(self).currentIndex(self))
        target = max(0, min(self._row_count() - 1, slot + delta)) if slot >= 0 else 0
        row, parent, _ = self._row_info(target)
        return _virtual(type(self).model(self), "index")(row, self._model_column, parent)

    def _style_option(self, rect=None):
        option = super()._style_option(rect)
        option.displayAlignment = self._item_alignment | Qt.AlignVCenter
        option._icon_grid = self._view_mode == self.IconMode
        return option

    def _full_row_backdrop(self):
        return not self._is_grid()

    def _before_cell(self, painter, option, index, rect, depth):
        # Icon-mode backgrounds are tile-sized and never extend into gaps.
        if self._is_grid():
            option._row_drawn = False
