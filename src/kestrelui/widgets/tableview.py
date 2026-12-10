"""Virtualized rectangular item view with independent headers."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QRect, Qt
from kestrelui.gui import QFont, QFontMetrics

from ._views_properties import view_property
from .abstractitemview import QAbstractItemView
from .headerview import QHeaderView
from .style.kestrel._views import ITEM_GRID
from .toolbutton import QToolButton


class _CornerButton(QToolButton):
    _qss_class_name = "QTableCornerButton"


class QTableView(QAbstractItemView):
    """Display a model grid with rows, columns, spans and headers."""

    def __init__(self, parent=None):
        self._headers = {}
        self._aligning_headers = False
        self._grid = True
        self._grid_style = Qt.SolidLine
        self._sorting = False
        self._corner_enabled = True
        self._word_wrap = True
        self._spans = {}
        self._span_limits = {}
        super().__init__(parent)
        type(self).setDragDropOverwriteMode(self, True)
        self._tab_navigation = True
        self._corner_button = _CornerButton(self)
        type(self._corner_button).setFocusPolicy(self._corner_button, Qt.NoFocus)
        _signal(self._corner_button, "clicked").connect(_class_method(self, "selectAll"))
        type(self).setHorizontalHeader(self, QHeaderView(Qt.Horizontal, self))
        type(self).setVerticalHeader(self, QHeaderView(Qt.Vertical, self))

    def horizontalHeader(self):
        """Return the header above the grid."""
        return self._headers.get(Qt.Horizontal)

    def verticalHeader(self):
        """Return the header beside the grid."""
        return self._headers.get(Qt.Vertical)

    def setHorizontalHeader(self, header):
        """Replace the horizontal header."""
        self._replace_header(Qt.Horizontal, header)

    def setVerticalHeader(self, header):
        """Replace the vertical header."""
        self._replace_header(Qt.Vertical, header)

    def _replace_header(self, orientation, header):
        old = self._headers.get(orientation)
        if old is header:
            return
        if not isinstance(header, QHeaderView) or type(header).orientation(header) != orientation:
            raise ValueError("header orientation must match the table axis")
        if old is not None:
            old.hide()
            old.geometriesChanged.disconnect(self._header_geometry_changed)
            for signal, callback in self._section_callbacks(old):
                signal.disconnect(callback)
            if orientation == Qt.Horizontal:
                old.sortIndicatorChanged.disconnect(self._sort_indicator_changed)
            old.deleteLater()
        type(header).setParent(header, self)
        self._headers[orientation] = header
        _virtual(header, "setModel")(type(self).model(self))
        _virtual(header, "setRootIndex")(type(self).rootIndex(self))
        type(header).setSectionsClickable(header, orientation == Qt.Horizontal)
        type(header).setHighlightSections(header, True)
        _signal(header, "geometriesChanged").connect(self._header_geometry_changed)
        for signal, callback in self._section_callbacks(header):
            signal.connect(callback)
        if orientation == Qt.Horizontal:
            type(header).setSortIndicatorShown(header, self._sorting)
            _signal(header, "sortIndicatorChanged").connect(self._sort_indicator_changed)
        type(header).show(header)
        self._header_geometry_changed()


    def _section_callbacks(self, header):
        if type(header).orientation(header) == Qt.Horizontal:
            callbacks = _class_method(self, "columnCountChanged"), _class_method(self, "columnMoved"), _class_method(self, 'columnResized')
        else:
            callbacks = _class_method(self, "rowCountChanged"), _class_method(self, "rowMoved"), _class_method(self, 'rowResized')
        return zip((_signal(header, "sectionCountChanged"), _signal(header, "sectionMoved"), _signal(header, "sectionResized")), callbacks)

    def setModel(self, model):
        """Install a model on the table and both headers."""
        if model is type(self).model(self):
            return
        type(self).clearSpans(self)
        for header in self._headers.values():
            _virtual(header, "setModel")(model)
        super().setModel(model)
        if self._sorting and model is not None:
            self._sort_indicator_changed(type(self).horizontalHeader(self).sortIndicatorSection(),
                                         type(self).horizontalHeader(self).sortIndicatorOrder())

    def currentChanged(self, current, previous):
        """Submit pending edits when the current cell leaves its row."""
        model = type(self).model(self)
        if (previous.isValid() and previous.model() is model
                and (previous.row() != current.row() or previous.parent() != current.parent())):
            type(model).submit(model)
        super().currentChanged(current, previous)

    def setRootIndex(self, index):
        """Display the grid belonging to the supplied index."""
        super().setRootIndex(index)
        for header in self._headers.values():
            header.setRootIndex(type(self).rootIndex(self))
        self._header_geometry_changed()


    def rowCountChanged(self, oldCount, newCount):
        """Refresh table geometry after the vertical header changes size."""
        _virtual(self, "updateGeometries")()

    def columnCountChanged(self, oldCount, newCount):
        """Refresh table geometry after the horizontal header changes size."""
        _virtual(self, "updateGeometries")()

    def rowMoved(self, row, oldIndex, newIndex):
        """Repaint the table after a vertical header reorder."""
        _virtual(self, "updateGeometries")()

    def columnMoved(self, column, oldIndex, newIndex):
        """Repaint the table after a horizontal header reorder."""
        _virtual(self, "updateGeometries")()

    def rowResized(self, row, oldHeight, newHeight):
        """Relayout the cells after resizing a row."""
        _virtual(self, "updateGeometries")()

    def columnResized(self, column, oldWidth, newWidth):
        """Relayout the cells after resizing a column."""
        _virtual(self, "updateGeometries")()

    def horizontalScrollbarAction(self, action):
        """Keep the horizontal header aligned after a scroll action."""
        super().horizontalScrollbarAction(action)
        self._sync_headers()

    def verticalScrollbarAction(self, action):
        """Keep the vertical header aligned after a scroll action."""
        super().verticalScrollbarAction(action)
        self._sync_headers()

    def updateGeometries(self):
        """Align table headers, viewport, and child cell editors."""
        super().updateGeometries()
        self._header_geometry_changed()

    def _header_geometry_changed(self):
        if self._destroying or self._aligning_headers or not hasattr(self, "_corner_button"):
            return
        self._aligning_headers = True
        try:
            horizontal, vertical = type(self).horizontalHeader(self), type(self).verticalHeader(self)
            top = _virtual(horizontal, "sizeHint")().height() if horizontal is not None and not type(horizontal).isHidden(horizontal) else 0
            side = _virtual(vertical, "sizeHint")().width() if vertical is not None and not type(vertical).isHidden(vertical) else 0
            rtl = type(self).layoutDirection(self) == Qt.RightToLeft
            type(self).setViewportMargins(self, 0 if rtl else side, top, side if rtl else 0, 0)
            self._place_headers()
            _class_method(type(self).viewport(self), "update")()
        finally:
            self._aligning_headers = False

    def _place_headers(self):
        horizontal, vertical = type(self).horizontalHeader(self), type(self).verticalHeader(self)
        rect = _class_method(type(self).viewport(self), "geometry")()
        base = type(self).contentsRect(self)
        side = type(self).viewportMargins(self).left() + type(self).viewportMargins(self).right()
        top = type(self).viewportMargins(self).top()
        xside = base.right() - side + 1 if type(self).layoutDirection(self) == Qt.RightToLeft else base.x()
        if horizontal is not None:
            type(horizontal).setGeometry(horizontal, rect.x(), base.y(), rect.width(), top)
        if vertical is not None:
            type(vertical).setGeometry(vertical, xside, rect.y(), side, rect.height())
        if hasattr(self, "_corner_button"):
            self._set_child_geometry(self._corner_button, QRect(xside, base.y(), side, top), self._corner_enabled and bool(side and top))
        self._sync_headers()

    def _sync_headers(self):
        if len(self._headers) != 2:
            return
        x, y = self._offsets(_class_method(type(self).viewport(self), "width")())
        type(self).horizontalHeader(self)._set_offset(x, not self._paging)
        type(self).verticalHeader(self)._set_offset(y, not self._paging)

    def changeEvent(self, event):
        """Relayout the side header when the layout direction changes."""
        super().changeEvent(event)
        if event.type() == QEvent.LayoutDirectionChange:
            self._header_geometry_changed()

    def _position_content(self):
        super()._position_content()
        self._place_headers()

    def scrollContentsBy(self, dx, dy):
        """Keep both headers aligned while the viewport scrolls."""
        super().scrollContentsBy(dx, dy)
        self._sync_headers()

    def selectionChanged(self, selected, deselected):
        """Refresh header highlights along with the selected cells."""
        super().selectionChanged(selected, deselected)
        if not self._paging:
            for header in self._headers.values():
                _class_method(header.viewport(), "update")()

    def _request_page_frame(self):
        super()._request_page_frame()
        for header in self._headers.values():
            _class_method(header.viewport(), "update")()

    def _vertical_geometry(self):
        return type(self).verticalHeader(self)._section_geometry(_class_method(type(self).viewport(self), "height")())

    def _row_count(self):
        header = type(self).verticalHeader(self)
        if header is None:
            return super()._row_count()
        geometry = self._vertical_geometry()
        return geometry.count - len(geometry.hidden)

    def _row_info(self, slot):
        header = type(self).verticalHeader(self)
        return type(header).logicalIndex(header, self._vertical_geometry().slot(slot)), type(self).rootIndex(self), 0

    def _slot(self, index):
        row = super()._slot(index)
        if row < 0:
            return -1
        header = type(self).verticalHeader(self)
        if type(header).isSectionHidden(header, row):
            return -1
        slot = type(header).visualIndex(header, row)
        return self._vertical_geometry().visible(slot) if slot >= 0 else -1

    def _row_y(self, slot, width):
        geometry = self._vertical_geometry()
        return geometry.pos(min(geometry.count, geometry.slot(slot)))

    def _y_slot(self, y, width):
        geometry = self._vertical_geometry()
        if y < 0:
            return -1
        slot = geometry.at(y)
        return geometry.visible(slot if slot >= 0 else geometry.count)

    def _row_height(self, slot, width):
        geometry = self._vertical_geometry()
        return geometry.size(geometry.slot(slot))

    def _layout_columns(self, width):
        header = type(self).horizontalHeader(self)
        if header is None:
            return super()._layout_columns(width)
        geometry = header._section_geometry(width)
        return [(type(header).logicalIndex(header, slot), geometry.pos(slot), geometry.size(slot))
                for slot in range(geometry.count) if geometry.size(slot)]

    def rowAt(self, y):
        """Return the logical row at a viewport y coordinate."""
        if type(self).model(self) is None or y < 0:
            return -1
        slot = self._y_slot(y + self._offsets(_class_method(type(self).viewport(self), "width")())[1], _class_method(type(self).viewport(self), "width")())
        return self._row_info(slot)[0] if slot < self._row_count() else -1

    def columnAt(self, x):
        """Return the logical column at a viewport x coordinate."""
        return type(self).horizontalHeader(self).logicalIndexAt(x)

    def rowViewportPosition(self, row):
        """Return the viewport y coordinate of a logical row."""
        return type(self).verticalHeader(self).sectionViewportPosition(row)

    def columnViewportPosition(self, column):
        """Return the viewport x coordinate of a logical column."""
        return type(self).horizontalHeader(self).sectionViewportPosition(column)

    def selectRow(self, row):
        """Select a logical row through the current selection model."""
        from kestrelui.core import QItemSelectionModel

        self._select_axis(row, 0, QItemSelectionModel.Rows, self.SelectColumns)

    def selectColumn(self, column):
        """Select a logical column through the current selection model."""
        from kestrelui.core import QItemSelectionModel

        self._select_axis(0, column, QItemSelectionModel.Columns, self.SelectRows)

    def _select_axis(self, row, column, axis, opposite_behavior):
        from kestrelui.core import QItemSelectionModel

        if self._model is None or self._selection_mode == self.NoSelection or self._selection_behavior == opposite_behavior:
            return
        index = _virtual(self._model, "index")(row, column, type(self).rootIndex(self))
        if index.isValid():
            self._selection.setCurrentIndex(index, QItemSelectionModel.ClearAndSelect | axis)

    def rowHeight(self, row):
        """Return a row's effective height."""
        return type(self).verticalHeader(self).sectionSize(row)

    def setRowHeight(self, row, height):
        """Change the height of a logical row."""
        type(self).verticalHeader(self).resizeSection(row, height)

    def columnWidth(self, column):
        """Return the width of a logical column."""
        return type(self).horizontalHeader(self).sectionSize(column)

    def setColumnWidth(self, column, width):
        """Change the width of a logical column."""
        type(self).horizontalHeader(self).resizeSection(column, width)

    def setRowHidden(self, row, hide):
        """Set the visibility of a row."""
        type(self).verticalHeader(self).setSectionHidden(row, hide)

    def setColumnHidden(self, column, hide):
        """Set the visibility of a column."""
        type(self).horizontalHeader(self).setSectionHidden(column, hide)

    def isRowHidden(self, row):
        """Return whether a row is hidden."""
        return type(self).verticalHeader(self).isSectionHidden(row)

    def isColumnHidden(self, column):
        """Return whether a column is hidden."""
        return type(self).horizontalHeader(self).isSectionHidden(column)

    def hideRow(self, row):
        """Hide a logical row."""
        type(self).setRowHidden(self, row, True)

    def showRow(self, row):
        """Show a logical row."""
        type(self).setRowHidden(self, row, False)

    def hideColumn(self, column):
        """Hide a logical column."""
        type(self).setColumnHidden(self, column, True)

    def showColumn(self, column):
        """Show a logical column."""
        type(self).setColumnHidden(self, column, False)

    showGrid, setShowGrid = view_property("showGrid", "_grid", bool, "_invalidate_items")
    gridStyle, setGridStyle = view_property("gridStyle", "_grid_style", Qt.PenStyle, "_invalidate_items")
    wordWrap, setWordWrap = view_property("wordWrap", "_word_wrap", bool, "_invalidate_items")
    isCornerButtonEnabled, setCornerButtonEnabled = view_property(
        "isCornerButtonEnabled", "_corner_enabled", bool, "_header_geometry_changed")

    def _wrap_items(self):
        return self._word_wrap

    def isSortingEnabled(self):
        """Return whether the table sorts in response to its header."""
        return self._sorting

    def setSortingEnabled(self, enabled):
        """Set header-driven sorting and immediately apply the indicated sort."""
        enabled = bool(enabled)
        if enabled != self._sorting:
            self._sorting = enabled
            header = type(self).horizontalHeader(self)
            header.setSortIndicatorShown(enabled)
            if enabled:
                self._sort_indicator_changed(header.sortIndicatorSection(), header.sortIndicatorOrder())

    def _sort_indicator_changed(self, column, order):
        if self._sorting and type(self).model(self) is not None:
            _virtual(type(self).model(self), "sort")(column, order)

    def sortByColumn(self, column, order):
        """Sort the model and show the requested indicator."""
        header = type(self).horizontalHeader(self)
        before = header.sortIndicatorSection(), header.sortIndicatorOrder()
        header.setSortIndicator(column, order)
        if type(self).model(self) is not None and (not self._sorting or before == (column, order)):
            _virtual(type(self).model(self), "sort")(column, order)

    def _header_content_size(self, orientation, section):
        model = type(self).model(self)
        if model is None:
            return 0
        root, option = type(self).rootIndex(self), self._style_option()
        horizontal = orientation == Qt.Horizontal
        # Bound offscreen probing for column widths, as does Qt's default precision.
        header = type(self).horizontalHeader(self) if horizontal else type(self).verticalHeader(self)
        precision = header.resizeContentsPrecision()
        count = _virtual(model, "rowCount")(root) if horizontal else _virtual(model, "columnCount")(root)
        if precision == 0:
            size = _class_method(type(self).viewport(self), "height")() if horizontal else _class_method(type(self).viewport(self), "width")()
            opposite = type(self).verticalHeader(self) if horizontal else type(self).horizontalHeader(self)
            precision = max(1, size // max(1, opposite.defaultSectionSize()))
        if precision >= 0:
            count = min(precision, count)
        hints = []
        for coordinate in range(count):
            index = _virtual(model, "index")(coordinate, section, root) if horizontal else _virtual(model, "index")(section, coordinate, root)
            delegate = type(self).itemDelegate(self, index)
            if index.isValid() and delegate is not None:
                hint = delegate.sizeHint(option, index)
                height = hint.height()
                if not horizontal and self._word_wrap and index.data(Qt.SizeHintRole) is None:
                    text = index.data(Qt.DisplayRole)
                    if text is not None:
                        font = index.data(Qt.FontRole)
                        metrics = QFontMetrics(font) if isinstance(font, QFont) else option.fontMetrics
                        width = max(1, type(self).columnWidth(self, index.column()) - 16)
                        height = max(height, metrics.boundingRect(QRect(0, 0, width, 0), Qt.TextWordWrap, str(text)).height() + 8)
                hints.append(hint.width() if horizontal else height)
        return max(hints, default=0)

    def sizeHintForColumn(self, column):
        """Measure the widest sampled cell in a column."""
        return self._header_content_size(Qt.Horizontal, column)

    def sizeHintForRow(self, row):
        """Measure the tallest cell in a row."""
        return self._header_content_size(Qt.Vertical, row)

    def resizeColumnToContents(self, column):
        """Resize a column to its header and measured cells."""
        type(self).setColumnWidth(self, column, type(self).horizontalHeader(self).sectionSizeFromContents(column).width())

    def resizeRowToContents(self, row):
        """Resize a row to its measured cells."""
        type(self).setRowHeight(self, row, type(self).verticalHeader(self).sectionSizeFromContents(row).height())

    def resizeColumnsToContents(self):
        """Resize all columns to their measured contents."""
        for column in range(type(self).horizontalHeader(self).count()):
            type(self).resizeColumnToContents(self, column)

    def resizeRowsToContents(self):
        """Resize all rows to their measured contents."""
        for row in range(type(self).verticalHeader(self).count()):
            type(self).resizeRowToContents(self, row)

    def setSpan(self, row, column, rowSpan, columnSpan):
        """Span an item across neighboring rows and columns."""
        if row < 0 or column < 0 or rowSpan < 1 or columnSpan < 1:
            return
        key = row, column
        if rowSpan == columnSpan == 1:
            self._spans.pop(key, None)
        elif any(other != key and row < other[0] + rs and other[0] < row + rowSpan
                 and column < other[1] + cs and other[1] < column + columnSpan
                 for other, (rs, cs) in self._spans.items()):
            return
        else:
            self._spans[key] = rowSpan, columnSpan
        self._span_limits.clear()
        self._invalidate_items()

    def _span_at(self, row, column):
        key = row, column
        if key in self._span_limits:
            return self._span_limits[key]
        match = next(((r, c, rs, cs) for (r, c), (rs, cs) in self._spans.items()
                      if r <= row < r + rs and c <= column < c + cs), None)
        if match is None:
            return row, column, 1, 1
        if len(self._span_limits) >= 2048:
            self._span_limits.clear()
        self._span_limits[key] = match
        return match

    def rowSpan(self, row, column):
        """Return the height of the span covering a cell."""
        return self._span_at(row, column)[2] if self._spans else 1

    def columnSpan(self, row, column):
        """Return the width of the span covering a cell."""
        return self._span_at(row, column)[3] if self._spans else 1

    def clearSpans(self):
        """Remove all multi-cell spans."""
        self._spans.clear()
        self._span_limits.clear()
        self._invalidate_items()

    def _logical_cell_rect(self, slot, column, width):
        if not self._spans:
            return super()._logical_cell_rect(slot, column, width)
        row, _, _ = self._row_info(slot)
        top, left, row_count, column_count = self._span_at(row, column)
        if row_count == column_count == 1:
            return super()._logical_cell_rect(slot, column, width)
        horizontal, vertical = type(self).horizontalHeader(self), type(self).verticalHeader(self)
        hg, vg = horizontal._section_geometry(width), self._vertical_geometry()
        hslots = [horizontal.visualIndex(c) for c in range(left, left + column_count)]
        vslots = [vertical.visualIndex(r) for r in range(top, top + row_count)]
        hslots = [i for i in hslots if hg.size(i)]
        vslots = [i for i in vslots if vg.size(i)]
        if not hslots or not vslots:
            return QRect()
        x, y = hg.pos(min(hslots)), vg.pos(min(vslots))
        return QRect(x, y, hg.pos(max(hslots) + 1) - x, vg.pos(max(vslots) + 1) - y)

    def _index_at_contents(self, x, y, width):
        index = super()._index_at_contents(x, y, width)
        if self._spans and index.isValid():
            r, c, _, _ = self._span_at(index.row(), index.column())
            return _virtual(type(self).model(self), "index")(r, c, type(self).rootIndex(self))
        return index

    def _may_extend_cells(self):
        return bool(self._spans)

    def _paint_slots(self, damage, xoffset, yoffset, width):
        slots = super()._paint_slots(damage, xoffset, yoffset, width)
        if not self._spans:
            return slots
        model, parent = type(self).model(self), type(self).rootIndex(self)
        extra = set()
        for row, column in self._spans:
            index = _virtual(model, "index")(row, column, parent)
            slot = self._slot(index)
            if slot >= 0 and slot not in slots and _virtual(self, "visualRect")(index).intersects(damage):
                extra.add(slot)
        return sorted(extra.union(slots)) if extra else slots

    def _paint_cell_rect(self, index, rect, width):
        if not self._spans:
            return rect
        top, left, rs, cs = self._span_at(index.row(), index.column())
        if (top, left) != (index.row(), index.column()):
            return QRect()
        return _virtual(self, "visualRect")(index) if rs != 1 or cs != 1 else rect

    def _paint_extras(self, painter, option, damage):
        if self._grid and self._grid_style != Qt.NoPen:
            option.rect = damage
            _virtual(type(self).style(self), "drawPrimitive")(ITEM_GRID, option, painter, self)
