"""A virtualized tree outline with expandable sibling runs."""

from bisect import bisect_right

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QItemSelection, QModelIndex, QPersistentModelIndex, QRect, Qt, Signal
from kestrelui.gui.accessible import QAccessible as _Accessible

from . import _accessible_notify as _a11y

from ._views_properties import view_property
from .abstractitemview import QAbstractItemView
from .headerview import QHeaderView
from .style import QStyle


class QTreeView(QAbstractItemView):
    """Present a hierarchy with branches, indentation and a horizontal header."""

    expanded = Signal(QModelIndex)
    collapsed = Signal(QModelIndex)

    def __init__(self, parent=None):
        self._tree_header = None
        self._aligning_header = False
        self._indentation = 20
        self._root_decorated = True
        self._expandable = True
        self._double_expand = True
        self._uniform_heights = False
        self._sorting = False
        self._animated = False
        self._all_focus = False
        self._expanded_items = {}
        self._hidden_items = {}
        self._spanned_items = {}
        self._tree_runs = []
        self._run_starts = []
        self._parent_runs = {}
        self._tree_size = 0
        super().__init__(parent)
        self._selection_behavior = self.SelectRows
        type(self).setHeader(self, QHeaderView(Qt.Horizontal, self))

    def header(self):
        """Return the horizontal header."""
        return self._tree_header

    def setHeader(self, header):
        """Replace the header used for the tree's columns."""
        if not isinstance(header, QHeaderView) or type(header).orientation(header) != Qt.Horizontal:
            raise ValueError("a tree requires a horizontal header")
        if header is self._tree_header:
            return
        if self._tree_header is not None:
            self._tree_header.geometriesChanged.disconnect(self._header_geometry_changed)
            self._tree_header.sortIndicatorChanged.disconnect(self._sort_indicator_changed)
            self._tree_header.hide()
            self._tree_header.deleteLater()
        self._tree_header = header
        type(header).setParent(header, self)
        _virtual(header, "setModel")(type(self).model(self))
        _virtual(header, "setRootIndex")(type(self).rootIndex(self))
        type(header).setSectionsClickable(header, True)
        type(header).setStretchLastSection(header, True)
        type(header).setSortIndicatorShown(header, self._sorting)
        _signal(header, "geometriesChanged").connect(self._header_geometry_changed)
        _signal(header, "sortIndicatorChanged").connect(self._sort_indicator_changed)
        type(header).show(header)
        self._header_geometry_changed()

    def setModel(self, model):
        """Install a model and reset tree-specific item visibility."""
        if model is type(self).model(self):
            return
        self._expanded_items.clear()
        self._hidden_items.clear()
        self._spanned_items.clear()
        if self._tree_header is not None:
            _virtual(self._tree_header, "setModel")(model)
        super().setModel(model)
        if self._sorting and model is not None:
            self._sort_indicator_changed(type(self).header(self).sortIndicatorSection(), type(self).header(self).sortIndicatorOrder())

    def setRootIndex(self, index):
        """Use the children of the given index as the outline's roots."""
        super().setRootIndex(index)
        if self._tree_header is not None:
            _virtual(self._tree_header, "setRootIndex")(type(self).rootIndex(self))

    def setHeaderHidden(self, hide):
        """Show or hide the tree header."""
        self._tree_header.setVisible(not hide)
        self._header_geometry_changed()

    def isHeaderHidden(self):
        """Return whether the tree header is explicitly hidden."""
        return self._tree_header.isHidden()

    def _header_geometry_changed(self):
        if self._destroying or self._tree_header is None or self._aligning_header:
            return
        self._aligning_header = True
        try:
            top = 0 if type(self._tree_header).isHidden(self._tree_header) else _virtual(self._tree_header, "sizeHint")().height()
            type(self).setViewportMargins(self, 0, top, 0, 0)
            self._position_content()
            _class_method(type(self).viewport(self), "update")()
        finally:
            self._aligning_header = False

    def _position_content(self):
        super()._position_content()
        if self._tree_header is not None:
            rect = _class_method(type(self).viewport(self), "geometry")()
            type(self._tree_header).setGeometry(self._tree_header, rect.x(), type(self).contentsRect(self).y(), rect.width(), type(self).viewportMargins(self).top())
            type(self._tree_header).setOffset(self._tree_header, self._offsets(rect.width())[0])

    def scrollContentsBy(self, dx, dy):
        """Keep the header's horizontal offset aligned with the outline."""
        super().scrollContentsBy(dx, dy)
        if self._tree_header is not None:
            self._tree_header.setOffset(self._offsets(_class_method(type(self).viewport(self), "width")())[0])

    def _layout_columns(self, width):
        header = self._tree_header
        if header is None:
            return super()._layout_columns(width)
        geometry = header._section_geometry(width)
        return [(type(header).logicalIndex(header, slot), geometry.pos(slot), geometry.size(slot))
                for slot in range(geometry.count) if geometry.size(slot)]

    def columnWidth(self, column):
        """Return a column's current width."""
        return type(self).header(self).sectionSize(column)

    def setColumnWidth(self, column, width):
        """Set a column's width."""
        _class_method(type(self).header(self), "resizeSection")(column, width)

    def columnAt(self, x):
        """Return the logical column at a viewport x-coordinate."""
        return type(self).header(self).logicalIndexAt(x)

    def columnViewportPosition(self, column):
        """Return a column's x-coordinate in the viewport."""
        return type(self).header(self).sectionViewportPosition(column)

    def isColumnHidden(self, column):
        """Return whether the current header hides the given column."""
        return type(self).header(self).isSectionHidden(column)

    def setColumnHidden(self, column, hidden):
        """Change the visibility of one logical column."""
        type(self).header(self).setSectionHidden(column, hidden)

    def hideColumn(self, column):
        """Hide one logical column."""
        type(self).setColumnHidden(self, column, True)

    def showColumn(self, column):
        """Make the logical column visible again."""
        type(self).setColumnHidden(self, column, False)

    def indexAbove(self, index):
        """Return the index in the same column one visible row above."""
        return self._adjacent_index(index, -1)

    def indexBelow(self, index):
        """Return the index in the same column one visible row below."""
        return self._adjacent_index(index, 1)

    def _adjacent_index(self, index, step):
        slot = self._slot(index)
        if slot < 0 or not 0 <= slot + step < self._row_count():
            return QModelIndex()
        row, parent, _ = self._row_info(slot + step)
        return _virtual(self._model, "index")(row, index.column(), parent)

    def rowHeight(self, index):
        """Return the current visual height of the row containing an index."""
        slot = self._slot(index)
        return self._row_height(slot, _class_method(type(self).viewport(self), "width")()) if slot >= 0 else 0

    def indexRowSizeHint(self, index):
        """Return the largest delegated size hint in an index's row."""
        if not index.isValid() or index.model() is not self._model:
            return -1
        parent = index.parent()
        return max((type(self).sizeHintForIndex(self, _virtual(self._model, "index")(index.row(), col, parent)).height()
                    for col in range(_virtual(self._model, "columnCount")(parent))), default=0)

    def _header_content_size(self, orientation, section):
        model = type(self).model(self)
        if model is None or orientation != Qt.Horizontal:
            return 0
        width = 0
        option = self._style_option()
        for slot in range(min(self._tree_size, 1000)):
            row, parent, depth = self._row_info(slot)
            index = _virtual(model, "index")(row, section, parent)
            delegate = type(self).itemDelegate(self, index)
            if index.isValid() and delegate is not None:
                indentation = self._indentation * (depth + self._root_decorated) if section == 0 else 0
                width = max(width, indentation + delegate.sizeHint(option, index).width())
        return width

    def resizeColumnToContents(self, column):
        """Resize a column to the header and sampled visible cells."""
        header = type(self).header(self)
        if 0 <= column < header.count():
            header.resizeSection(column, header.sectionSizeFromContents(column).width())

    def _model_structure(self, *args):
        for name in ("_expanded_items", "_hidden_items", "_spanned_items"):
            tracker = getattr(self, name)
            setattr(self, name, {QModelIndex(value): value for value in tracker.values() if value.isValid()})
        self._rebuild_tree()

    def _rebuild_tree(self):
        self._tree_runs.clear()
        self._run_starts.clear()
        self._parent_runs.clear()
        self._tree_size = 0
        model = type(self).model(self)
        if model is not None:
            toggles = {}
            for index in self._expanded_items:
                toggles.setdefault(index.parent(), {})[index.row()] = index
            for index in self._hidden_items:
                toggles.setdefault(index.parent(), {})[index.row()] = None
            root = type(self).rootIndex(self)

            def ranges(parent, depth):
                start = 0
                count = _virtual(model, "rowCount")(parent)
                for row, child in sorted(toggles.get(parent, {}).items()):
                    if row >= count:
                        break
                    if child is not None:
                        yield parent, depth, start, row + 1
                        yield child, depth + 1, None, None
                    elif row > start:
                        yield parent, depth, start, row
                    start = row + 1
                if start < count:
                    yield parent, depth, start, count

            pending = [iter(ranges(root, 0))]
            while pending:
                branch = next(pending[-1], None)
                if branch is None:
                    pending.pop()
                    continue
                parent, depth, first, end = branch
                if first is None:
                    pending.append(iter(ranges(parent, depth)))
                    continue
                self._parent_runs.setdefault(parent, []).append((first, end, self._tree_size))
                self._run_starts.append(self._tree_size)
                self._tree_runs.append(branch)
                self._tree_size += end - first
        self._invalidate_items()

    def _row_count(self):
        return self._tree_size

    def _row_info(self, slot):
        run = bisect_right(self._run_starts, slot) - 1
        parent, depth, first, _ = self._tree_runs[run]
        return first + slot - self._run_starts[run], parent, depth

    def _slot(self, index):
        if not index.isValid() or index.model() is not type(self).model(self):
            return -1
        runs = self._parent_runs.get(index.parent(), ())
        position = bisect_right(runs, (index.row(), float("inf"), float("inf"))) - 1
        if position >= 0:
            first, end, slot = runs[position]
            if index.row() < end:
                return slot + index.row() - first
        return -1

    indentation, setIndentation = view_property("indentation", "_indentation", lambda x: max(0, int(x)), "_invalidate_items")
    rootIsDecorated, setRootIsDecorated = view_property("rootIsDecorated", "_root_decorated", bool, "_invalidate_items")
    itemsExpandable, setItemsExpandable = view_property("itemsExpandable", "_expandable", bool)
    expandsOnDoubleClick, setExpandsOnDoubleClick = view_property("expandsOnDoubleClick", "_double_expand", bool)
    uniformRowHeights, setUniformRowHeights = view_property("uniformRowHeights", "_uniform_heights", bool)
    allColumnsShowFocus, setAllColumnsShowFocus = view_property("allColumnsShowFocus", "_all_focus", bool, "_invalidate_items")
    isAnimated, setAnimated = view_property("isAnimated", "_animated", bool)

    def resetIndentation(self):
        """Restore the Kestrel indentation of 20 pixels."""
        type(self).setIndentation(self, 20)

    def _branch_index(self, index):
        return index.siblingAtColumn(0) if index.isValid() and index.column() != 0 else index

    def isExpanded(self, index):
        """Return whether a branch is expanded."""
        return self._branch_index(index) in self._expanded_items

    def setExpanded(self, index, expanded):
        """Set an individual branch's expansion state."""
        index = self._branch_index(index)
        model = type(self).model(self)
        if model is None or index.model() is not model:
            return
        was_expanded = index in self._expanded_items
        if bool(expanded) == was_expanded:
            return
        if expanded:
            if _virtual(model, "canFetchMore")(index):
                _virtual(model, "fetchMore")(index)
            if not _virtual(model, "hasChildren")(index):
                return
            self._expanded_items[index] = QPersistentModelIndex(index)
            signal = _signal(self, 'expanded')
        else:
            del self._expanded_items[index]
            signal = _signal(self, 'collapsed')
        self._rebuild_tree()
        if _Accessible._active:
            self._accessible_expansions((index,))
        signal.emit(index)

    def _accessible_expansions(self, indexes):
        iface = getattr(self, "_a11y_item_adapter", None)
        if iface is not None:
            changed = set(indexes)
            for index, cell in list(iface._items.items()):
                if index in changed:
                    _a11y.state(cell, expanded=True, collapsed=True)
        _a11y.event(self, _Accessible.ObjectReorder)

    def expand(self, index):
        """Reveal an item's children."""
        type(self).setExpanded(self, index, True)

    def collapse(self, index):
        """Hide an item's descendants."""
        type(self).setExpanded(self, index, False)

    def expandAll(self):
        """Expand already available branches without fetching more rows."""
        self._expand_depth(None)

    def expandToDepth(self, depth):
        """Expand the branches from the root through the supplied depth."""
        if depth >= 0:
            self._expand_depth(depth)

    def expandRecursively(self, index, depth=-1):
        """Expand a branch and its descendants up to the requested relative depth."""
        if index.isValid() and index.model() is self._model:
            index = self._branch_index(index)
            type(self).setExpanded(self, index, True)
            if depth:
                self._expand_depth(None if depth < 0 else depth - 1, index)

    def _expand_depth(self, depth, root=None):
        model = type(self).model(self)
        if model is None:
            return
        root = type(self).rootIndex(self) if root is None else root
        pending = [(root, 0)]
        expanded = self._expanded_items
        newly = []
        while pending:
            parent, level = pending.pop()
            for row in range(_virtual(model, "rowCount")(parent)):
                index = _virtual(model, "index")(row, 0, parent)
                if _virtual(model, "hasChildren")(index):
                    if index not in expanded:
                        expanded[index] = QPersistentModelIndex(index)
                        newly.append(index)
                    if depth is None or level < depth:
                        pending.append((index, level + 1))
        self._rebuild_tree()
        if _Accessible._active and newly:
            self._accessible_expansions(newly)
        for index in newly:
            _signal(self, "expanded").emit(index)

    def collapseAll(self):
        """Collapse all expanded branches."""
        previous = list(self._expanded_items)
        self._expanded_items.clear()
        self._rebuild_tree()
        if _Accessible._active and previous:
            self._accessible_expansions(previous)
        for index in previous:
            _signal(self, "collapsed").emit(index)

    def setRowHidden(self, row, parent, hide):
        """Show or hide a row under the given parent."""
        if type(self).model(self) is None:
            return
        index = _virtual(type(self).model(self), "index")(row, 0, parent)
        if index.isValid() and bool(hide) != (index in self._hidden_items):
            if hide:
                self._hidden_items[index] = QPersistentModelIndex(index)
            else:
                del self._hidden_items[index]
            self._rebuild_tree()

    def isRowHidden(self, row, parent):
        """Return whether a row under the given parent is explicitly hidden."""
        return type(self).model(self) is not None and _virtual(type(self).model(self), "index")(row, 0, parent) in self._hidden_items

    def setFirstColumnSpanned(self, row, parent, span):
        """Make the first column cover the full width of a row."""
        if type(self).model(self) is None:
            return
        index = _virtual(type(self).model(self), "index")(row, 0, parent)
        if index.isValid():
            if span:
                self._spanned_items[index] = QPersistentModelIndex(index)
            else:
                self._spanned_items.pop(index, None)
            self._invalidate_items()

    def isFirstColumnSpanned(self, row, parent):
        """Return whether the first cell spans across the row."""
        return type(self).model(self) is not None and _virtual(type(self).model(self), "index")(row, 0, parent) in self._spanned_items

    def _column_rects(self, slot, width):
        if self._spanned_items:
            row, parent, _ = self._row_info(slot)
            if type(self).isFirstColumnSpanned(self, row, parent):
                return [(0, 0, max(width, self._content_width(width)))]
        return self._layout_columns(width)

    def _cell_has_focus(self, index, current):
        return index == current or (self._all_focus and index.row() == current.row()
                                    and index.parent() == current.parent())

    def visualRect(self, index):
        """Return the viewport rectangle for the item, excluding its branch gutter."""
        rect = super().visualRect(index)
        if rect.isEmpty():
            return rect
        slot = self._slot(index)
        return self._item_rect(rect, index, self._row_info(slot)[2])

    def _event_option(self, index):
        return self._style_option(_virtual(self, "visualRect")(index))

    def _item_rect(self, rect, index, depth):
        if index.column() != 0:
            return rect
        indent = self._indentation * (depth + self._root_decorated)
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            return rect.adjusted(0, 0, -indent, 0)
        return rect.adjusted(indent, 0, 0, 0)

    def _branch_rect(self, rect, depth):
        indent = self._indentation * (depth + self._root_decorated - 1)
        space = max(0, (self._indentation - 10) // 2)
        left = (rect.right() - indent - space - 9 if type(self).layoutDirection(self) == Qt.RightToLeft
                else rect.x() + indent + space)
        return QRect(left, rect.y(), 10, rect.height())

    def _branch_cell(self, rect, depth):
        narrow = self._branch_rect(rect, depth)
        width = self._indentation
        return QRect(narrow.x() - max(0, (width - narrow.width()) // 2), narrow.y(), width, narrow.height())

    def _branch_state(self, index, state, children):
        model = type(self).model(self)
        flags = state | QStyle.State_Item
        if children:
            flags |= QStyle.State_Children
        if index in self._expanded_items:
            flags |= QStyle.State_Open
        if index.row() + 1 < _virtual(model, "rowCount")(index.parent()):
            flags |= QStyle.State_Sibling
        return flags

    def _before_cell(self, painter, option, index, rect, depth):
        if index.column() != 0 or not (depth or self._root_decorated):
            return
        model = type(self).model(self)
        children = _virtual(model, "hasChildren")(index) or _virtual(model, "canFetchMore")(index)
        styled = self._qss_context is not None and "branch" in self._qss_context.plan.groups
        if not children and not styled:
            return
        branch = self._branch_rect(rect, depth)
        state = option.state
        if styled:
            cell = self._branch_cell(rect, depth)
            pos, width = cell.x(), cell.width()
            siblings = False
            for level in range(depth, -1, -1):
                if not level and not self._root_decorated:
                    break
                option.rect = QRect(pos, branch.y(), width, branch.height())
                option.state = state
                if level == depth:
                    option.state = self._branch_state(index, state, children)
                elif siblings:
                    option.state |= QStyle.State_Sibling
                type(self).style(self).drawPrimitive(QStyle.PE_IndicatorBranch, option, painter, self)
                index = index.parent()
                siblings = index.isValid() and index.row() + 1 < _virtual(model, "rowCount")(index.parent())
                pos += width if type(self).layoutDirection(self) == Qt.RightToLeft else -width
        else:
            option.rect = QRect(branch.x(), branch.y() + (branch.height() - 10) // 2, 10, 10)
            if index in self._expanded_items:
                option.state |= QStyle.State_Open
            _virtual(type(self).style(self), "drawPrimitive")(QStyle.PE_IndicatorBranch, option, painter, self)
        option.state = state

    def _on_branch(self, index, position):
        if not self._expandable:
            return False
        first = self._branch_index(index)
        model = type(self).model(self)
        if not (_virtual(model, "hasChildren")(first) or _virtual(model, "canFetchMore")(first)):
            return False
        if index.column() == 0:
            slot = self._slot(index)
            depth = self._row_info(slot)[2]
            if depth or self._root_decorated:
                row = super().visualRect(index)
                hit = self._branch_rect(row, depth).adjusted(-4, 0, 4, 0)
                if self._qss_context is not None and "branch" in self._qss_context.plan.groups:
                    option = self._style_option(self._branch_cell(row, depth))
                    option.state = self._branch_state(index, option.state, True)
                    hit = type(self).style(self).subElementRect(QStyle.SE_TreeViewDisclosureItem, option, self)
                return hit.contains(position)
        return False

    def _branch_input(self, index, event):
        if not self._on_branch(index, event.pos()):
            return False
        type(self).setExpanded(self, index, not type(self).isExpanded(self, index))
        return True

    def _pointer_press(self, event, double=False):
        if double and event.button() == Qt.LeftButton:
            index = _virtual(self, "indexAt")(event.pos())
            if index.isValid() and self._on_branch(index, event.pos()):
                # The first press already toggled the branch.
                self._pressed = QPersistentModelIndex()
                return True
        if double and self._expandable and self._double_expand and event.button() == Qt.LeftButton:
            if index.isValid():
                first = self._branch_index(index)
                if _virtual(type(self).model(self), "hasChildren")(first) or _virtual(type(self).model(self), "canFetchMore")(first):
                    modifiers = event.modifiers()
                    self._interact(index, modifiers, pointer=True)
                    type(self).setExpanded(self, first, not type(self).isExpanded(self, first))
                    _signal(self, "doubleClicked").emit(index)
                    if not self._try_edit(index, self.DoubleClicked):
                        _signal(self, "activated").emit(index)
                    self._pressed = QPersistentModelIndex()
                    return True
        return super()._pointer_press(event, double)

    def _navigation_index(self, key, modifiers):
        index = type(self).currentIndex(self)
        if index.isValid() and self._expandable and key in (Qt.Key_Plus, Qt.Key_Minus):
            type(self).setExpanded(self, index, key == Qt.Key_Plus)
            return index
        if index.isValid() and key in (Qt.Key_Left, Qt.Key_Right):
            forward = (key == Qt.Key_Right) != (type(self).layoutDirection(self) == Qt.RightToLeft)
            branch = self._branch_index(index)
            if forward:
                if not type(self).isExpanded(self, branch) and self._expandable and (
                        _virtual(type(self).model(self), "hasChildren")(branch) or _virtual(type(self).model(self), "canFetchMore")(branch)):
                    type(self).expand(self, branch)
                    return index
                if type(self).isExpanded(self, branch):
                    return _virtual(type(self).model(self), "index")(0, index.column(), branch)
            else:
                if type(self).isExpanded(self, branch) and self._expandable:
                    type(self).collapse(self, branch)
                    return index
                if index.parent().isValid() and index.parent() != type(self).rootIndex(self):
                    return index.parent()
        return super()._navigation_index(key, modifiers)

    def isSortingEnabled(self):
        """Return whether selecting a header sorts the model."""
        return self._sorting

    def setSortingEnabled(self, enabled):
        """Apply the current header sort and enable further header sorting."""
        enabled = bool(enabled)
        if enabled != self._sorting:
            self._sorting = enabled
            _class_method(type(self).header(self), "setSortIndicatorShown")(enabled)
            if enabled:
                self._sort_indicator_changed(_class_method(type(self).header(self), "sortIndicatorSection")(), _class_method(type(self).header(self), "sortIndicatorOrder")())

    def _sort_indicator_changed(self, column, order):
        if self._sorting and type(self).model(self) is not None:
            _virtual(type(self).model(self), "sort")(column, order)

    def sortByColumn(self, column, order=None):
        """Sort the model by a logical column and update its header."""
        header = type(self).header(self)
        if order is None:
            order = header.sortIndicatorOrder()
        before = type(header).sortIndicatorSection(header), type(header).sortIndicatorOrder(header)
        type(header).setSortIndicator(header, column, order)
        if type(self).model(self) is not None and (not self._sorting or before == (column, order)):
            _virtual(type(self).model(self), "sort")(column, order)

    def scrollTo(self, index, hint=QAbstractItemView.EnsureVisible):
        """Expand ancestors as needed to reveal an item."""
        if self._expandable and index.isValid() and index.model() is type(self).model(self) and self._slot(index) < 0:
            parents = []
            parent = index.parent()
            root = type(self).rootIndex(self)
            while parent.isValid() and parent != root:
                parents.append(parent)
                parent = parent.parent()
            if parent == root:
                for ancestor in reversed(parents):
                    type(self).expand(self, ancestor)
        super().scrollTo(index, hint)
