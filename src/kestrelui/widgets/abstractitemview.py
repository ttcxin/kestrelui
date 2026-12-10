"""A scroll-area viewport for large role-based models."""

from dataclasses import dataclass
from enum import IntEnum, IntFlag
from math import ceil
from time import monotonic

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import (
    QEasingCurve, QEvent, QItemSelection, QItemSelectionModel, QModelIndex, QPersistentModelIndex,
    QRect, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from kestrelui.core import animation as _animation
from kestrelui.core.abstractitemmodel import _ROOT
from kestrelui.gui import QPainter, QRegion
from kestrelui.gui.accessible import QAccessible as _Accessible
from kestrelui.gui.accessible import QAccessibleTableModelChangeEvent as _TableChange

from . import _accessible_notify as _a11y

from ._view_dragdrop import _ViewDragDrop
from ._view_rubberband import _ViewRubberBand
from ._views_properties import view_property
from .abstractscrollarea import QAbstractScrollArea
from .style import QStyle, QStyleOptionViewItem
from .style.kestrel._views import ITEM_VIEWPORT, item_palette
from .styleditemdelegate import QStyledItemDelegate


@dataclass
class _Editor:
    index: QPersistentModelIndex
    widget: object
    delegate: object
    persistent: bool
    receiver: object


class QAbstractItemView(_ViewDragDrop, QAbstractScrollArea):
    """Share selection, input, scrolling, and cell editing across item views."""

    class SelectionMode(IntEnum):
        """Control whether and how users select multiple items."""

        NoSelection, SingleSelection, MultiSelection, ExtendedSelection, ContiguousSelection = range(5)

    class SelectionBehavior(IntEnum):
        """Choose the axis affected by selection commands."""

        SelectItems, SelectRows, SelectColumns = range(3)

    class EditTrigger(IntFlag):
        """Choose the interactions that start editing."""

        NoEditTriggers = 0
        CurrentChanged = 1
        DoubleClicked = 2
        SelectedClicked = 4
        EditKeyPressed = 8
        AnyKeyPressed = 16
        AllEditTriggers = 31

    class ScrollMode(IntEnum):
        """Choose pixels or whole items as scrollbar units."""

        ScrollPerItem, ScrollPerPixel = range(2)

    class ScrollHint(IntEnum):
        """Choose where to position a scrolled-to item."""

        EnsureVisible, PositionAtTop, PositionAtBottom, PositionAtCenter = range(4)

    class DragDropMode(IntEnum):
        """Store the requested drag-and-drop support."""

        NoDragDrop, DragOnly, DropOnly, DragDrop, InternalMove = range(5)

    class CursorAction(IntEnum):
        """Describe a keyboard directive passed to the cursor movement virtual."""

        (MoveUp, MoveDown, MoveLeft, MoveRight, MoveHome, MoveEnd, MovePageUp,
         MovePageDown, MoveNext, MovePrevious) = range(10)

    locals().update(CursorAction.__members__)

    _cursor_keys = (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End,
                    Qt.Key_PageUp, Qt.Key_PageDown, Qt.Key_Tab, Qt.Key_Backtab)
    _key_actions = dict(zip(_cursor_keys, CursorAction))

    NoSelection, SingleSelection, MultiSelection, ExtendedSelection, ContiguousSelection = SelectionMode
    SelectItems, SelectRows, SelectColumns = SelectionBehavior
    EditTriggers = EditTrigger
    NoEditTriggers = EditTrigger.NoEditTriggers
    CurrentChanged, DoubleClicked, SelectedClicked, EditKeyPressed, AnyKeyPressed = EditTrigger
    AllEditTriggers = EditTrigger.AllEditTriggers
    ScrollPerItem, ScrollPerPixel = ScrollMode
    EnsureVisible, PositionAtTop, PositionAtBottom, PositionAtCenter = ScrollHint
    NoDragDrop, DragOnly, DropOnly, DragDrop, InternalMove = DragDropMode

    pressed = Signal(QModelIndex)
    clicked = Signal(QModelIndex)
    doubleClicked = Signal(QModelIndex)
    activated = Signal(QModelIndex)
    entered = Signal(QModelIndex)
    viewportEntered = Signal()
    iconSizeChanged = Signal(QSize)

    _row_height_default = 28

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model = None
        self._selection = None
        self._owns_selection = False
        self._model_links = []
        self._selection_links = []
        self._delegate_links = {}
        self._delegate = None
        self._row_delegates = {}
        self._column_delegates = {}
        self._view_root = QPersistentModelIndex()
        self._anchor = QPersistentModelIndex()
        self._pressed = QPersistentModelIndex()
        self._hovered = _ROOT
        self._previous_hover = _ROOT
        self._hover_fraction = 1.0
        self._hover_motion = QVariantAnimation(self)
        type(self._hover_motion).setStartValue(self._hover_motion, 0.0)
        type(self._hover_motion).setEndValue(self._hover_motion, 1.0)
        type(self._hover_motion).setDuration(self._hover_motion, 120)
        type(self._hover_motion).setEasingCurve(self._hover_motion, QEasingCurve.OutCubic)
        _signal(self._hover_motion, "valueChanged").connect(self._animate_hover)
        self._hover_blank = False
        self._drag_visited = set()
        self._rubber_selection = None
        self._was_selected = False
        self._extend_active = False
        self._selection_mode = self.SingleSelection
        self._selection_behavior = self.SelectItems
        self._edit_triggers = self.DoubleClicked | self.EditKeyPressed
        self._vscroll_mode = self.ScrollPerItem
        self._hscroll_mode = self.ScrollPerItem
        self._icon_size = QSize(16, 16)
        self._elide = Qt.ElideRight
        self._alternating = False
        self._auto_scroll = True
        self._tab_navigation = False
        self._drag_enabled = False
        self._drag_drop_mode = self.NoDragDrop
        self._init_view_dragdrop()
        self._editors = []
        self._widgets = []
        self._search_text = ""
        self._search_time = -1.0
        self._updating_editors = False
        self._view_state = self.NoState
        self._dirty_regions = QRegion()
        self._dirty_offset = (0, 0)
        self._delayed_layout = None
        self._paging = False
        self._fetching_rows = False
        self._page_frame_requested = False
        self._last_page_paint = float("-inf")
        self._page_timer = QTimer(self)
        type(self._page_timer).setSingleShot(self._page_timer, True)
        _signal(self._page_timer, "timeout").connect(self._request_page_frame)
        _virtual(self, "setupViewport")(type(self).viewport(self))
        _signal(type(self).horizontalScrollBar(self), "valueChanged").connect(type(self).horizontalScrollbarValueChanged.__get__(self))
        _signal(type(self).verticalScrollBar(self), "valueChanged").connect(type(self).verticalScrollbarValueChanged.__get__(self))
        _signal(type(self).horizontalScrollBar(self), "actionTriggered").connect(type(self).horizontalScrollbarAction.__get__(self))
        _signal(type(self).verticalScrollBar(self), "actionTriggered").connect(type(self).verticalScrollbarAction.__get__(self))
        type(self).setItemDelegate(self, QStyledItemDelegate(self))

    def setupViewport(self, viewport):
        """Enable hover observation and clip child editor focus rings."""
        type(viewport).setMouseTracking(viewport, True)
        type(viewport).setAcceptDrops(viewport, type(self).acceptDrops(self))
        viewport._clips_focus_ring = True

    def model(self):
        """Return the view's data model."""
        return self._model

    def setModel(self, model):
        """Install a model and an independent selection model."""
        if model is self._model:
            return
        self._finish_rubber_selection()
        for signal, connection in self._model_links:
            signal.disconnect(connection)
        self._model_links.clear()
        self._clear_cell_widgets()
        self._view_root = QPersistentModelIndex()
        self._anchor = QPersistentModelIndex()
        self._model = model
        self._set_selection(QItemSelectionModel(model, self) if model is not None else None, True)
        if model is not None:
            for name, slot in (
                ("rowsInserted", self._rows_inserted), ("rowsRemoved", self._rows_removed),
                ("rowsAboutToBeRemoved", _virtual(self, "rowsAboutToBeRemoved")),
                ("rowsMoved", self._model_reordered), ("columnsInserted", self._columns_inserted),
                ("columnsRemoved", self._columns_removed), ("columnsMoved", self._model_reordered),
                ("layoutChanged", self._model_reordered), ("modelReset", _virtual(self, "reset")),
                ("dataChanged", self._model_data), ("destroyed", self._model_destroyed),
            ):
                signal = _signal(model, name)
                self._model_links.append((signal, signal.connect(slot)))
        self._model_structure()
        iface = getattr(self, "_a11y_item_adapter", None)
        if iface is not None:
            iface._invalidate(reset=True)
        if _Accessible._active:
            _a11y.table_event(self, _TableChange.ModelReset)


    class State(IntEnum):
        """Identify the current view interaction mode."""

        NoState, DraggingState, DragSelectingState, EditingState, ExpandingState, CollapsingState, AnimatingState = range(7)

    locals().update(State.__members__)

    def state(self):
        """Return the interaction state, including transient editors."""
        return self._view_state

    def setState(self, state):
        """Set the current interaction state for a custom view."""
        self._view_state = self.State(state)

    def dirtyRegionOffset(self):
        """Return the translation applied to pending dirty pixels."""
        from kestrelui.core import QPoint

        return QPoint(*self._dirty_offset)

    def setDirtyRegion(self, region):
        """Accumulate viewport damage and request the associated repaint."""
        self._dirty_regions = self._dirty_regions.united(region)
        _class_method(type(self).viewport(self), "update")(region)

    def scrollDirtyRegion(self, dx, dy):
        """Translate pending damage after a viewport pixel scroll."""
        old_x, old_y = self._dirty_offset
        self._dirty_offset = old_x + dx, old_y + dy
        self._dirty_regions.translate(dx, dy)
        _class_method(type(self).viewport(self), "update")(self._dirty_regions)

    def scheduleDelayedItemsLayout(self):
        """Schedule one coalesced item layout for the next event turn."""
        if self._delayed_layout is None:
            timer = self._delayed_layout = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(self._run_delayed_layout)
        if not self._delayed_layout.isActive():
            self._delayed_layout.start(0)

    def _run_delayed_layout(self):
        _virtual(self, "updateGeometries")()
        _class_method(type(self).viewport(self), "update")()

    def executeDelayedItemsLayout(self):
        """Execute a pending item layout immediately."""
        if self._delayed_layout is not None and self._delayed_layout.isActive():
            self._delayed_layout.stop()
            self._run_delayed_layout()

    def horizontalScrollbarAction(self, action):
        """Refresh editor geometry when the horizontal scroll action changes."""
        self._position_cell_widgets()

    def verticalScrollbarAction(self, action):
        """Refresh editor geometry when the vertical scroll action changes."""
        self._position_cell_widgets()

    def horizontalScrollbarValueChanged(self, value):
        """Invalidate translated dirty pixels after horizontal scrolling."""
        if self._dirty_regions:
            _class_method(type(self).viewport(self), "update")(self._dirty_regions)

    def verticalScrollbarValueChanged(self, value):
        """Refresh damaged pixels and fetch another batch at the vertical end."""
        if self._dirty_regions:
            _class_method(type(self).viewport(self), "update")(self._dirty_regions)
        if value > 0 and value == _class_method(type(self).verticalScrollBar(self), "maximum")() and not self._fetching_rows:
            self._fetch_rows()

    def _fetch_rows(self, *, all_rows=False):
        model = self._model
        if model is None or self._fetching_rows:
            return
        self._fetching_rows = True
        try:
            parent = type(self).rootIndex(self)
            while type(model).canFetchMore(model, parent):
                type(model).fetchMore(model, parent)
                if not all_rows or model is not self._model:
                    break
        finally:
            self._fetching_rows = False

    def resetHorizontalScrollMode(self):
        """Restore the style default horizontal scrolling mode."""
        type(self).setHorizontalScrollMode(self, self.ScrollPerItem)

    def resetVerticalScrollMode(self):
        """Restore the style default vertical scrolling mode."""
        type(self).setVerticalScrollMode(self, self.ScrollPerItem)

    def rowsAboutToBeRemoved(self, parent, start, end):
        """Close editors associated with model rows about to be removed."""
        for entry in self._editors[:]:
            index = QModelIndex(entry.index)
            if index.parent() == parent and start <= index.row() <= end:
                self._remove_editor(entry)

    def editorDestroyed(self, editor):
        """Forget an editor destroyed by its owner."""
        self._editors[:] = [entry for entry in self._editors if entry.widget is not editor]
        if self._view_state == self.EditingState and not any(not entry.persistent for entry in self._editors):
            type(self).setState(self, self.NoState)

    def updateEditorData(self):
        """Refresh live editors from the model."""
        for entry in self._editors[:]:
            if entry.index.isValid():
                entry.delegate.setEditorData(entry.widget, QModelIndex(entry.index))

    def updateEditorGeometries(self):
        """Reposition indexed widgets and editors over their model cells."""
        self._position_cell_widgets()

    def updateGeometries(self):
        """Recompute viewport size and reposition child editors."""
        self._layout_viewport()
        self._position_cell_widgets()

    def selectionCommand(self, index, event=None):
        """Compute a selection update from the view mode and input modifiers."""
        sm = QItemSelectionModel
        if self._selection_mode == self.NoSelection or not index.isValid():
            return sm.NoUpdate
        modifiers = event.modifiers() if event is not None and hasattr(event, "modifiers") else Qt.NoModifier
        if self._selection_mode == self.MultiSelection:
            return self._scope(sm.Toggle if event is not None else sm.Select)
        if self._selection_mode == self.ExtendedSelection:
            if modifiers & Qt.ShiftModifier:
                return self._scope(sm.SelectCurrent)
            if modifiers & Qt.ControlModifier:
                return self._scope(sm.Toggle)
        return self._scope(sm.ClearAndSelect)

    def _model_destroyed(self, *args):
        if not self._destroying:
            _virtual(self, "setModel")(None)

    def _model_data(self, first, last, roles=None):
        if self._destroying:
            return
        _virtual(self, "dataChanged")(first, last, [] if roles is None else roles)

    def dataChanged(self, first, last, roles=()):
        """Invalidate affected rows when the model reports changed role data."""
        if self._editors:
            type(self).updateEditorData(self)
        if not roles or Qt.SizeHintRole in roles:
            self._data_geometry_changed()
        _class_method(type(self).viewport(self), "update")()
        if _Accessible._active:
            _a11y.table_event(self, _TableChange.DataChanged, first, last)

    def _data_geometry_changed(self):
        pass

    def _model_structure(self, *args):
        self._invalidate_items()

    def _model_reordered(self, *args):
        self._model_structure(*args)
        if _Accessible._active:
            _a11y.event(self, _Accessible.ObjectReorder)

    def _accessible_structure(self, change, axis, first, last):
        if _Accessible._active:
            _a11y.table_event(self, change, first, last, axis=axis)

    def _rows_inserted(self, parent, first, last):
        type(self).rowsInserted(self, parent, first, last)

    def rowsInserted(self, parent, first, last):
        """Refresh layout and accessibility after model rows are inserted."""
        self._model_structure(parent, first, last)
        self._accessible_structure(_TableChange.RowsInserted, "rows", first, last)

    def _rows_removed(self, parent, first, last):
        self._model_structure(parent, first, last)
        self._accessible_structure(_TableChange.RowsRemoved, "rows", first, last)

    def _columns_inserted(self, parent, first, last):
        self._model_structure(parent, first, last)
        self._accessible_structure(_TableChange.ColumnsInserted, "columns", first, last)

    def _columns_removed(self, parent, first, last):
        self._model_structure(parent, first, last)
        self._accessible_structure(_TableChange.ColumnsRemoved, "columns", first, last)

    def _invalidate_items(self):
        if self._destroying:
            return
        callback = type(self).updateGeometries
        if callback is QAbstractItemView.updateGeometries:
            self._layout_viewport()
        else:
            callback(self)
        _class_method(type(self).viewport(self), "update")()
        iface = getattr(self, "_a11y_item_adapter", None)
        if iface is not None:
            iface._invalidate()

    def reset(self):
        """Discard editors, item widgets, and scroll offsets after a model reset."""
        if self._destroying:
            return
        self._finish_rubber_selection()
        self._clear_cell_widgets()
        self._anchor = QPersistentModelIndex()
        self._hovered = _ROOT
        _class_method(type(self).horizontalScrollBar(self), "setValue")(0)
        _class_method(type(self).verticalScrollBar(self), "setValue")(0)
        self._model_structure()
        iface = getattr(self, "_a11y_item_adapter", None)
        if iface is not None:
            iface._invalidate(reset=True)
        if _Accessible._active:
            _a11y.table_event(self, _TableChange.ModelReset)

    def selectionModel(self):
        """Return the object controlling selection for this view."""
        return self._selection

    def setSelectionModel(self, selectionModel):
        """Share an existing selection model for the same data model."""
        if selectionModel is None or selectionModel.model() is not self._model:
            return
        self._set_selection(selectionModel, False)

    def _set_selection(self, selection, owned):
        self._finish_rubber_selection()
        if selection is self._selection:
            return
        for signal, connection in self._selection_links:
            signal.disconnect(connection)
        self._selection_links.clear()
        previous, previous_owned = self._selection, self._owns_selection
        self._selection, self._owns_selection = selection, owned
        if selection is not None:
            for signal, slot in ((_signal(selection, "currentChanged"), _virtual(self, "currentChanged")),
                                 (_signal(selection, "selectionChanged"), self._selection_did_change)):
                self._selection_links.append((signal, signal.connect(slot)))
        if previous is not None and previous_owned:
            type(previous).deleteLater(previous)

    def currentIndex(self):
        """Return the current item."""
        return type(self._selection).currentIndex(self._selection) if self._selection is not None else QModelIndex()

    def setCurrentIndex(self, index):
        """Set the current cell and apply the view's normal selection behavior."""
        if self._selection is None:
            return
        self._extend_active = False
        self._anchor = QPersistentModelIndex(index)
        command = self._scope(QItemSelectionModel.ClearAndSelect)
        if self._selection_mode == self.NoSelection or not index.isValid():
            command = QItemSelectionModel.NoUpdate
        _virtual(self._selection, "setCurrentIndex")(index, command)

    def clearSelection(self):
        """Deselect all items."""
        if self._selection is not None:
            type(self._selection).clearSelection(self._selection)

    def selectedIndexes(self):
        """Return the view's visible selected indexes."""
        return ([index for index in self._selection.selectedIndexes() if self._slot(index) >= 0
                 and any(index.column() == column for column, x, w in self._layout_columns(_class_method(type(self).viewport(self), "width")()))]
                if self._selection is not None else [])

    def selectAll(self):
        """Select all cells below the root when the mode allows multiple items."""
        if self._selection is None or self._selection_mode in (self.NoSelection, self.SingleSelection):
            return
        model, root = self._model, type(self).rootIndex(self)
        _virtual(self._selection, "select")(QItemSelection(_virtual(model, "index")(0, 0, root),
                                             _virtual(model, "index")(_virtual(model, "rowCount")(root) - 1,
                                                         _virtual(model, "columnCount")(root) - 1, root)),
                               QItemSelectionModel.ClearAndSelect)

    def setRootIndex(self, index):
        """Make the children of the given index the top-level view contents."""
        if not index.isValid() or index.model() is self._model:
            self._view_root = QPersistentModelIndex(index)
            self._model_structure()

    def rootIndex(self):
        """Return the parent of the top-level items shown by the view."""
        return QModelIndex(self._view_root)

    def itemDelegate(self, index=None):
        """Return the default delegate, or the delegate resolving a cell."""
        if index is None or not index.isValid():
            return self._delegate
        return self._row_delegates.get(index.row(), self._column_delegates.get(index.column(), self._delegate))

    def sizeHintForColumn(self, column):
        """Return the widest item hint in a column under the root index."""
        model, root = type(self).model(self), type(self).rootIndex(self)
        if model is None or not 0 <= column < _virtual(model, "columnCount")(root):
            return -1
        option = self._style_option()
        width = 0
        for row in range(_virtual(model, "rowCount")(root)):
            index = _virtual(model, "index")(row, column, root)
            widget = type(self).indexWidget(self, index)
            if widget is not None:
                width = max(width, widget.sizeHint().width())
            delegate = type(self).itemDelegate(self, index)
            if index.isValid() and delegate is not None:
                width = max(width, delegate.sizeHint(option, index).width())
        return width

    def sizeHintForIndex(self, index):
        """Return this item's delegated or embedded-widget size hint."""
        if not index.isValid() or index.model() is not self._model:
            return QSize()
        widget = type(self).indexWidget(self, index)
        if widget is not None:
            return _virtual(widget, "sizeHint")()
        delegate = type(self).itemDelegate(self, index)
        return _virtual(delegate, "sizeHint")(self._style_option(), index) if delegate is not None else QSize()

    def sizeHintForRow(self, row):
        """Return the largest item height in the requested row."""
        model, root = self._model, type(self).rootIndex(self)
        if model is None or not 0 <= row < _virtual(model, "rowCount")(root):
            return -1
        return max((type(self).sizeHintForIndex(self, _virtual(model, "index")(row, col, root)).height()
                    for col in range(_virtual(model, "columnCount")(root))), default=0)

    def setItemDelegate(self, delegate):
        """Install the default cell delegate."""
        self._delegate = delegate
        self._update_delegates()

    def itemDelegateForRow(self, row):
        """Return the override delegate for a row, if installed."""
        return self._row_delegates.get(row)

    def setItemDelegateForRow(self, row, delegate):
        """Set the row delegate, which takes precedence over the column delegate."""
        self._assign_delegate(self._row_delegates, row, delegate)

    def itemDelegateForColumn(self, column):
        """Return the override delegate for a column, if installed."""
        return self._column_delegates.get(column)

    def setItemDelegateForColumn(self, column, delegate):
        """Set the delegate for a column."""
        self._assign_delegate(self._column_delegates, column, delegate)

    def _assign_delegate(self, mapping, key, delegate):
        if delegate is None:
            mapping.pop(key, None)
        else:
            mapping[key] = delegate
        self._update_delegates()

    def _update_delegates(self):
        wanted = {self._delegate, *self._row_delegates.values(), *self._column_delegates.values()}
        wanted.discard(None)
        for stale in set(self._delegate_links) - wanted:
            for signal, connection in self._delegate_links.pop(stale):
                signal.disconnect(connection)
        for delegate in wanted - self._delegate_links.keys():
            self._delegate_links[delegate] = [(signal, signal.connect(slot)) for signal, slot in (
                (_signal(delegate, "commitData"), _virtual(self, "commitData")), (_signal(delegate, "closeEditor"), _virtual(self, "closeEditor")),
                (_signal(delegate, "sizeHintChanged"), self._size_hint_changed))]
        self._invalidate_items()

    def _size_hint_changed(self, *args):
        self._data_geometry_changed()
        self._invalidate_items()

    selectionMode, setSelectionMode = view_property("selectionMode", "_selection_mode", SelectionMode)
    selectionBehavior, setSelectionBehavior = view_property("selectionBehavior", "_selection_behavior", SelectionBehavior)
    editTriggers, setEditTriggers = view_property("editTriggers", "_edit_triggers", EditTrigger)
    textElideMode, setTextElideMode = view_property("textElideMode", "_elide", Qt.TextElideMode, "_invalidate_items")
    alternatingRowColors, setAlternatingRowColors = view_property(
        "alternatingRowColors", "_alternating", bool, "_invalidate_items")
    autoScroll, setAutoScroll = view_property("autoScroll", "_auto_scroll", bool)
    hasAutoScroll = autoScroll
    tabKeyNavigation, setTabKeyNavigation = view_property("tabKeyNavigation", "_tab_navigation", bool)
    dragEnabled, setDragEnabled = view_property("dragEnabled", "_drag_enabled", bool)
    dragDropMode, _ = view_property("dragDropMode", "_drag_drop_mode", DragDropMode)
    verticalScrollMode, setVerticalScrollMode = view_property(
        "verticalScrollMode", "_vscroll_mode", ScrollMode, "_invalidate_items")
    horizontalScrollMode, setHorizontalScrollMode = view_property(
        "horizontalScrollMode", "_hscroll_mode", ScrollMode, "_invalidate_items")

    def iconSize(self):
        """Return the nominal decoration size."""
        return QSize(self._icon_size)

    def setIconSize(self, size):
        """Set the nominal decoration size and notify on changes."""
        size = QSize(size)
        if size != self._icon_size:
            self._icon_size = size
            self._invalidate_items()
            _signal(self, "iconSizeChanged").emit(QSize(size))

    def _row_count(self):
        return _virtual(self._model, "rowCount")(type(self).rootIndex(self)) if self._model is not None else 0

    def _row_info(self, slot):
        return slot, type(self).rootIndex(self), 0

    def _slot(self, index):
        if index.isValid() and index.model() is self._model and index.parent() == self._view_root:
            return index.row()
        return -1

    def _row_y(self, slot, width):
        return slot * self._row_height_default

    def _y_slot(self, y, width):
        return y // self._row_height_default

    def _row_height(self, slot, width):
        return self._row_height_default

    def _layout_columns(self, width):
        count = _virtual(self._model, "columnCount")(type(self).rootIndex(self)) if self._model is not None else 0
        return [(column, column * 100, 100) for column in range(count)]

    def _content_width(self, width):
        return max((x + size for column, x, size in self._layout_columns(width)), default=0)

    def _vertical_limit(self, size):
        width, height = size.width(), size.height()
        count = self._row_count()
        overflow = max(0, self._row_y(count, width) - height)
        if self._vscroll_mode == self.ScrollPerPixel:
            return overflow, height
        slot = max(0, min(count - 1, self._y_slot(overflow, width)))
        if slot < count - 1 and self._row_y(slot, width) < overflow:
            slot += 1
        return slot, max(1, self._y_slot(height, width))

    def _horizontal_limit(self, size):
        width = size.width()
        overflow = max(0, self._content_width(width) - width)
        if self._hscroll_mode == self.ScrollPerPixel:
            return overflow, width
        columns = self._layout_columns(width)
        limit = next((slot for slot, (col, x, w) in enumerate(columns) if x >= overflow), len(columns) - 1)
        return max(0, limit), max(1, sum(1 for col, x, w in columns if x + w <= width))

    def _content_ranges(self, size):
        if getattr(self, "_model", None) is None:
            return (0, 0), (0, 0)
        return (0, self._horizontal_limit(size)[0]), (0, self._vertical_limit(size)[0])

    def _apply_viewport_size(self, size):
        if getattr(self, "_model", None) is not None:
            _class_method(type(self).horizontalScrollBar(self), "setPageStep")(self._horizontal_limit(size)[1])
            _class_method(type(self).verticalScrollBar(self), "setPageStep")(self._vertical_limit(size)[1])
            _class_method(type(self).horizontalScrollBar(self), "setSingleStep")(1 if self._hscroll_mode == self.ScrollPerItem else 16)
            _class_method(type(self).verticalScrollBar(self), "setSingleStep")(1 if self._vscroll_mode == self.ScrollPerItem else 16)

    def _offsets(self, width):
        x, y = _class_method(type(self).horizontalScrollBar(self), "value")(), _class_method(type(self).verticalScrollBar(self), "value")()
        if x and self._hscroll_mode == self.ScrollPerItem:
            columns = self._layout_columns(width)
            x = columns[min(x, len(columns) - 1)][1] if columns else 0
        if y and self._vscroll_mode == self.ScrollPerItem:
            y = self._row_y(y, width)
        return x, y

    def horizontalOffset(self):
        """Return the horizontal displacement in viewport pixels."""
        return self._offsets(_class_method(type(self).viewport(self), "width")())[0]

    def verticalOffset(self):
        """Return the vertical displacement in viewport pixels."""
        return self._offsets(_class_method(type(self).viewport(self), "width")())[1]

    def scrollToTop(self):
        """Scroll to the start of the vertical range."""
        bar = type(self).verticalScrollBar(self)
        bar.setValue(bar.minimum())

    def scrollToBottom(self):
        """Fetch pending rows and scroll to the end of the vertical range."""
        self._fetch_rows(all_rows=True)
        bar = type(self).verticalScrollBar(self)
        bar.setValue(bar.maximum())

    def isIndexHidden(self, index):
        """Return whether an item's row or column is absent from the layout."""
        return self._slot(index) < 0 or all(index.column() != column for column, _, _
                                          in self._layout_columns(_class_method(type(self).viewport(self), "width")()))

    def visualRegionForSelection(self, selection):
        """Return the region covered by selected items inside the viewport."""
        result = QRegion()
        viewport = _class_method(type(self).viewport(self), "rect")()
        for index in selection.indexes():
            result |= QRegion(_virtual(self, "visualRect")(index).intersected(viewport))
        return result

    def setSelection(self, rect, command):
        """Apply a selection command to items intersecting a viewport rectangle."""
        if self._model is None or self._selection is None:
            return
        selection = QItemSelection()
        width = _class_method(type(self).viewport(self), "width")()
        yoffset = self._offsets(width)[1]
        first = max(0, self._y_slot(rect.top() + yoffset, width))
        end = min(self._row_count(), self._y_slot(rect.bottom() + yoffset, width) + 1)
        columns = self._layout_columns(width)
        for slot in range(first, end):
            row, parent, _ = self._row_info(slot)
            for column, _, _ in columns:
                index = _virtual(self._model, "index")(row, column, parent)
                if index.isValid() and _virtual(self, "visualRect")(index).intersects(rect):
                    selection.select(index, index)
        self._selection.select(selection, self._scope(command))

    def _rtl_rect(self, rect, width):
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            return QRect(width - rect.right() - 1, rect.y(), rect.width(), rect.height())
        return rect

    def _column_rects(self, slot, width):
        return self._layout_columns(width)

    def _logical_cell_rect(self, slot, column, width):
        for col, x, size in self._column_rects(slot, width):
            if col == column:
                return QRect(x, self._row_y(slot, width), size, self._row_height(slot, width))
        return QRect()

    def visualRect(self, index):
        """Return a cell's viewport rectangle, or an empty rectangle if hidden."""
        slot = self._slot(index)
        if slot < 0:
            return QRect()
        width = _class_method(type(self).viewport(self), "width")()
        rect = self._logical_cell_rect(slot, index.column(), width)
        if rect.isEmpty():
            return rect
        x, y = self._offsets(width)
        return self._rtl_rect(rect.translated(-x, -y), width)

    def _index_at_contents(self, x, y, width):
        slot = self._y_slot(y, width)
        if not 0 <= slot < self._row_count():
            return QModelIndex()
        row, parent, _ = self._row_info(slot)
        for column, start, size in self._column_rects(slot, width):
            if start <= x < start + size:
                return _virtual(self._model, "index")(row, column, parent)
        return QModelIndex()

    def indexAt(self, point):
        """Find the cell under a viewport-local point."""
        if self._model is None or not _class_method(type(self).viewport(self), "rect")().contains(point):
            return QModelIndex()
        width = _class_method(type(self).viewport(self), "width")()
        x, y = self._offsets(width)
        px = width - point.x() - 1 if type(self).layoutDirection(self) == Qt.RightToLeft else point.x()
        return self._index_at_contents(px + x, point.y() + y, width)

    def scrollTo(self, index, hint=EnsureVisible):
        """Bring the requested cell into view and optionally align it vertically."""
        slot = self._slot(index)
        size = _class_method(type(self).viewport(self), "size")()
        if slot < 0:
            return
        rect = self._logical_cell_rect(slot, index.column(), size.width())
        if rect.isEmpty():
            return
        x, y = self._offsets(size.width())
        target = y
        if hint == self.PositionAtTop:
            target = rect.top()
        elif hint == self.PositionAtBottom:
            target = rect.bottom() + 1 - size.height()
        elif hint == self.PositionAtCenter:
            target = rect.center().y() - size.height() // 2
        elif rect.top() < y:
            target = rect.top()
        elif rect.bottom() >= y + size.height():
            target = max(rect.top() if rect.height() > size.height() else 0, rect.bottom() + 1 - size.height())
        if target != y:
            position = self._y_slot(max(0, target), size.width()) if self._vscroll_mode == self.ScrollPerItem else target
            if (self._vscroll_mode == self.ScrollPerItem and hint in (self.EnsureVisible, self.PositionAtBottom)
                    and target > y and self._row_y(position, size.width()) < target):
                position += 1
            _class_method(type(self).verticalScrollBar(self), "setValue")(position)
        if rect.left() < x or rect.right() >= x + size.width():
            target = rect.left() if rect.left() < x or rect.width() > size.width() else rect.right() + 1 - size.width()
            if self._hscroll_mode == self.ScrollPerItem:
                columns = self._layout_columns(size.width())
                target = min((i for i, (col, start, w) in enumerate(columns) if start >= target),
                             default=len(columns) - 1)
            type(self).horizontalScrollBar(self).setValue(target)

    def _position_content(self):
        self._position_cell_widgets()

    def scrollContentsBy(self, dx, dy):
        """Keep editor and index widget geometry in step with scrolling."""
        self._position_cell_widgets()
        self._request_item_repaint()

    def _request_item_repaint(self):
        if not self._paging:
            _class_method(type(self).viewport(self), "update")()
            return
        if self._page_frame_requested or self._page_timer.isActive():
            return
        # Coalesce consecutive paging keys into display frames, while applying
        # scrolling and selection synchronously for every key.
        remaining = 0.024 - (monotonic() - self._last_page_paint)
        if remaining > 0:
            self._page_timer.start(max(1, ceil(remaining * 1000)))
        else:
            self._request_page_frame()

    def _request_page_frame(self):
        self._page_frame_requested = _class_method(type(self).viewport(self), "isVisible")()
        _class_method(type(self).viewport(self), "update")()

    def _style_option(self, rect=None):
        option = QStyleOptionViewItem()
        option.initFrom(self)
        if rect is not None:
            option.rect = rect
        option.widget = self
        option.decorationSize = self._icon_size
        if self._qss_context is not None:
            decoration = self._qss_rule().get("show-decoration-selected")
            if decoration is not None:
                option.showDecorationSelected = decoration
                option._selection_text_only = not decoration
        option.textElideMode = self._elide
        option._base_item_font = type(self).font(self)
        option._base_item_metrics = option.fontMetrics
        option._item_colors = item_palette(option)
        return option

    def viewOptions(self):
        """Return the base style option for items in this view."""
        return self._style_option()

    def _item_rect(self, rect, index, depth):
        return rect

    def _event_option(self, index):
        slot = self._slot(index)
        depth = self._row_info(slot)[2] if slot >= 0 else 0
        return self._style_option(self._item_rect(_virtual(self, "visualRect")(index), index, depth))

    def _before_cell(self, painter, option, index, rect, depth):
        pass

    def _paint_extras(self, painter, option, damage):
        pass

    def _paint_slots(self, damage, xoffset, yoffset, width):
        first = max(0, self._y_slot(damage.top() + yoffset, width))
        last = min(self._row_count() - 1, self._y_slot(damage.bottom() + yoffset, width))
        return range(first, last + 1)

    def _full_row_backdrop(self):
        return True

    def _may_extend_cells(self):
        return False

    def _cell_has_focus(self, index, current):
        return index == current

    def _paint_items(self, event):
        viewport = type(self).viewport(self)
        damage = event.rect()
        with QPainter(viewport) as painter:
            option = self._style_option()
            option.rect = damage
            draw_primitive = _virtual(type(self).style(self), "drawPrimitive")
            draw_primitive(ITEM_VIEWPORT, option, painter, self)
            if self._model is None or not self._row_count():
                return
            model_index = _virtual(self._model, "index")
            option._view_reusable = True
            if self._qss_context is not None:
                option._qss_item_rules = {}
            width = type(viewport).width(viewport)
            xoffset, yoffset = self._offsets(width)
            slots = self._paint_slots(damage, xoffset, yoffset, width)
            selected = self._selection._effective() if self._selection is not None else []
            hover, leaving = self._hovered, self._previous_hover
            hover_parent, leaving_parent = hover.parent(), leaving.parent()
            focused, base = type(self).hasFocus(self), option.state & (QStyle.State_Enabled | QStyle.State_Active)
            current = type(self).currentIndex(self) if focused else _ROOT
            may_extend = self._may_extend_cells()
            features = QStyleOptionViewItem.ViewItemFeature
            full_rows = self._selection_behavior == self.SelectRows
            for slot in slots:
                row, parent, depth = self._row_info(slot)
                y = self._row_y(slot, width) - yoffset
                height = self._row_height(slot, width)
                if hover.isValid() and row == hover.row() and parent == hover_parent:
                    hover_amount = self._hover_fraction
                elif leaving.isValid() and row == leaving.row() and parent == leaving_parent:
                    hover_amount = 1 - self._hover_fraction
                else:
                    hover_amount = 0
                alternate = self._alternating and bool(slot % 2)
                selections = [(left, right) for _, grid, top, left, bottom, right in selected
                              if top <= row <= bottom and grid == parent]
                row_selected = full_rows and bool(selections)
                text_only = getattr(option, "_selection_text_only", False)
                if self._full_row_backdrop() and (row_selected and not text_only or hover_amount or alternate):
                    option.rect = QRect(0, y, width, height)
                    option._backdrop = (row_selected and not text_only, hover_amount, alternate,
                                        focused and row_selected and not text_only)
                    draw_primitive(QStyle.PE_PanelItemViewRow, option, painter, self)
                for column, x, size in self._column_rects(slot, width):
                    rect = self._rtl_rect(QRect(x - xoffset, y, size, height), width)
                    if not may_extend and not rect.intersects(damage):
                        continue
                    index = model_index(row, column, parent)
                    if not index.isValid():
                        continue
                    rect = self._paint_cell_rect(index, rect, width)
                    if may_extend and not rect.intersects(damage):
                        continue
                    is_selected = bool(selections) and any(left <= column <= right for left, right in selections)
                    if is_selected and not row_selected and not text_only and self._full_row_backdrop():
                        option.rect = rect
                        option._backdrop = (True, False, False, focused)
                        draw_primitive(QStyle.PE_PanelItemViewRow, option, painter, self)
                    option.state = base
                    if is_selected:
                        option.state |= QStyle.State_Selected
                    option._hover_amount = hover_amount
                    if hover_amount:
                        option.state |= QStyle.State_MouseOver
                    if focused and self._cell_has_focus(index, current):
                        option.state |= QStyle.State_HasFocus
                    option.features = features.WrapText if self._wrap_items() else features.None_
                    if alternate:
                        option.features |= features.Alternate
                    option._row_drawn = True
                    self._before_cell(painter, option, index, rect, depth)
                    option.rect = self._item_rect(rect, index, depth)
                    delegate = type(self).itemDelegate(self, index)
                    if delegate is not None:
                        _virtual(delegate, "paint")(painter, option, index)
            self._paint_extras(painter, option, damage)
            self._paint_drop_indicator(painter, option)

    def _paint_cell_rect(self, index, rect, width):
        return rect

    def _wrap_items(self):
        return False

    def _scope(self, command):
        if self._selection_behavior == self.SelectRows:
            return command | QItemSelectionModel.Rows
        if self._selection_behavior == self.SelectColumns:
            return command | QItemSelectionModel.Columns
        return command

    def _range(self, start, end):
        if start.parent() == end.parent():
            return QItemSelection(start, end)
        first, last = sorted((self._slot(start), self._slot(end)))
        result = QItemSelection()
        if first >= 0:
            for slot in slots:
                row, parent, _ = self._row_info(slot)
                item = _virtual(self._model, "index")(row, end.column(), parent)
                result.select(item, item)
        return result

    def _interact(self, index, modifiers, pointer=False, toggle=False, event=None):
        if self._selection is None or not index.isValid() or not index.flags() & Qt.ItemIsEnabled:
            return
        mode, sm = self._selection_mode, self._selection
        control = bool(modifiers & Qt.ControlModifier)
        shift = bool(modifiers & Qt.ShiftModifier)
        if mode in (self.ExtendedSelection, self.ContiguousSelection) and shift:
            anchor = QModelIndex(self._anchor)
            if not anchor.isValid():
                anchor = type(self).currentIndex(self)
            if not anchor.isValid():
                anchor = index
            if not self._extend_active:
                sm.select(QItemSelection(), sm.NoUpdate)
                self._extend_active = True
            self._anchor = QPersistentModelIndex(anchor)
            cmd = sm.SelectCurrent if mode == self.ExtendedSelection else sm.ClearAndSelect
            sm.select(self._range(anchor, index), self._scope(cmd))
            sm.setCurrentIndex(index, sm.NoUpdate)
            return
        self._extend_active = False
        self._anchor = QPersistentModelIndex(index)
        if mode == self.NoSelection:
            cmd = sm.NoUpdate
        elif mode == self.MultiSelection:
            cmd = sm.Toggle if pointer or toggle else sm.NoUpdate
        elif control:
            if mode == self.ExtendedSelection:
                cmd = sm.Toggle if pointer or toggle else sm.NoUpdate
            elif mode == self.SingleSelection and (pointer or toggle):
                cmd = sm.Deselect if sm.isSelected(index) else sm.ClearAndSelect
            else:
                cmd = sm.NoUpdate
        else:
            cmd = sm.ClearAndSelect
        if type(self).selectionCommand is not QAbstractItemView.selectionCommand:
            cmd = type(self).selectionCommand(self, index, event)
        else:
            cmd = self._scope(cmd) if cmd else cmd
        sm.setCurrentIndex(index, cmd)

    def _send_delegate_event(self, event, index):
        delegate = type(self).itemDelegate(self, index)
        if delegate is None or not index.isValid():
            return False
        if type(delegate) is QStyledItemDelegate and not index.flags() & Qt.ItemIsUserCheckable:
            return False
        return delegate.editorEvent(event, self._model, self._event_option(index), index)

    def _branch_input(self, index, event):
        return False

    def _pointer_press(self, event, double=False):
        if event.button() != Qt.LeftButton:
            return False
        index = _virtual(self, "indexAt")(event.pos())
        self._set_hover(index)
        if not index.isValid():
            if not double and self._selection is not None and type(self).selectionMode(self) in (self.ExtendedSelection, self.MultiSelection):
                self._finish_rubber_selection()
                self._rubber_selection = _ViewRubberBand(self, event)
                return True
            if not event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier):
                type(self).clearSelection(self)
            return False
        if not index.flags() & Qt.ItemIsEnabled:
            return False
        if self._branch_input(index, event):
            return True
        self._was_selected = self._selection.isSelected(index)
        self._pressed = QPersistentModelIndex(index)
        self._press_drag = event.pos()
        self._drag_visited = {index}
        self._defer_drag_selection = (type(self).dragEnabled(self) and self._was_selected and not double
                                      and not event.modifiers() and len(_virtual(self, "selectedIndexes")()) > 1)
        if not self._defer_drag_selection:
            self._interact(index, event.modifiers(), pointer=True, event=event)
        if double:
            _signal(self, "doubleClicked").emit(index)
            self._send_delegate_event(event, index)
            if not self._try_edit(index, self.DoubleClicked):
                _signal(self, "activated").emit(index)
            self._pressed = QPersistentModelIndex()
        else:
            _signal(self, "pressed").emit(index)
            self._send_delegate_event(event, index)
        return True

    def _finish_rubber_selection(self):
        gesture, self._rubber_selection = self._rubber_selection, None
        if gesture is not None:
            gesture.finish()

    def _pointer_release(self, event):
        if event.button() != Qt.LeftButton:
            return False
        index = _virtual(self, "indexAt")(event.pos())
        self._press_drag = None
        pressed = self._pressed
        self._pressed = QPersistentModelIndex()
        if index.isValid() and index == pressed:
            if self._defer_drag_selection:
                self._interact(index, event.modifiers(), pointer=True, event=event)
            checked = self._send_delegate_event(event, index)
            _signal(self, "clicked").emit(index)
            if not checked and self._was_selected and not event.modifiers():
                self._try_edit(index, self.SelectedClicked)
            if type(self).style(self).styleHint(QStyle.SH_ItemView_ActivateItemOnSingleClick, None, self):
                _signal(self, "activated").emit(index)
            return True
        return False

    def _update_hover_rows(self, *indexes):
        for cell in indexes:
            rect = _virtual(self, "visualRect")(cell)
            if not rect.isEmpty():
                _class_method(type(self).viewport(self), "update")(QRect(0, rect.y(), _class_method(type(self).viewport(self), "width")(), rect.height()))

    def _animate_hover(self, fraction):
        self._hover_fraction = fraction
        self._update_hover_rows(self._previous_hover, self._hovered)
        if fraction >= 1:
            self._previous_hover = _ROOT

    def _set_hover(self, index, notify=True):
        old = self._hovered
        if index == old and (index.isValid() or self._hover_blank):
            return
        self._hovered = index
        if not (old.isValid() and index.isValid() and old.row() == index.row() and old.parent() == index.parent()):
            self._update_hover_rows(self._previous_hover, old, index)
            self._previous_hover = old
            type(self._hover_motion).stop(self._hover_motion)
            if _animation._animations_enabled and self._kestrel_app.isEffectEnabled(Qt.UI_General):
                self._hover_fraction = 0.0
                self._hover_motion.start()
            else:
                self._animate_hover(1.0)
        if index.isValid():
            if notify and type(self).hasMouseTracking(self):
                _signal(self, "entered").emit(index)
            self._hover_blank = False
        else:
            if notify and not self._hover_blank:
                _signal(self, "viewportEntered").emit()
            self._hover_blank = notify

    def viewportEvent(self, event):
        """Dispatch viewport input and paint visible cells."""
        kind = event.type()
        if kind == QEvent.Paint:
            self._paint_items(event)
            if self._page_frame_requested:
                self._page_frame_requested = False
                self._last_page_paint = monotonic()
            return True
        if kind == QEvent.MouseButtonPress:
            return self._pointer_press(event)
        if kind == QEvent.MouseButtonDblClick:
            return self._pointer_press(event, True)
        if kind == QEvent.MouseButtonRelease:
            if self._rubber_selection is not None and event.button() == Qt.LeftButton:
                self._finish_rubber_selection()
                return True
            return self._pointer_release(event)
        if kind in (QEvent.Hide, QEvent.UngrabMouse):
            self._finish_rubber_selection()
        if kind == QEvent.MouseMove:
            if self._rubber_selection is not None and event.buttons() & Qt.LeftButton:
                self._rubber_selection.move(event.pos())
                return True
            index = _virtual(self, "indexAt")(event.pos())
            self._set_hover(index)
            if self._pressed.isValid() and event.buttons() & Qt.LeftButton:
                if self._maybe_start_drag(event):
                    return True
                if self._selection_mode in (self.ExtendedSelection, self.ContiguousSelection):
                    self._interact(index, event.modifiers() | Qt.ShiftModifier)
                elif self._selection_mode == self.MultiSelection and index.isValid() and index not in self._drag_visited:
                    self._drag_visited.add(index)
                    self._interact(index, event.modifiers(), pointer=True, event=event)
                if self._auto_scroll and not _class_method(type(self).viewport(self), "rect")().contains(event.pos()):
                    bar = type(self).verticalScrollBar(self)
                    bar.setValue(bar.value() + (-bar.singleStep() if event.pos().y() < 0 else bar.singleStep()))
            return True
        if kind == QEvent.Leave:
            self._set_hover(_ROOT, notify=False)
            self._hover_blank = False
        if kind == QEvent.ToolTip:
            index = _virtual(self, "indexAt")(event.pos())
            delegate = type(self).itemDelegate(self, index)
            if index.isValid() and delegate is not None:
                return delegate.helpEvent(event, self, self._event_option(index), index)
        return super().viewportEvent(event)

    def _navigation_index(self, key, modifiers):
        if key not in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp,
                       Qt.Key_PageDown, Qt.Key_Home, Qt.Key_End, Qt.Key_Tab, Qt.Key_Backtab):
            return QModelIndex()
        count = self._row_count()
        width = _class_method(type(self).viewport(self), "width")()
        columns = [column for column, x, w in self._layout_columns(width)]
        if count == 0 or not columns:
            return QModelIndex()
        current = type(self).currentIndex(self)
        slot = self._slot(current)
        column = columns.index(current.column()) if current.column() in columns else 0
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            if key == Qt.Key_Left:
                key = Qt.Key_Right
            elif key == Qt.Key_Right:
                key = Qt.Key_Left
        if slot < 0:
            slot = count - 1 if key in (Qt.Key_End, Qt.Key_Up, Qt.Key_PageUp) else 0
        elif key in (Qt.Key_Up, Qt.Key_Down, Qt.Key_PageUp, Qt.Key_PageDown):
            delta = type(self).verticalScrollBar(self).pageStep() if key in (Qt.Key_PageUp, Qt.Key_PageDown) else 1
            if self._vscroll_mode == self.ScrollPerPixel and delta != 1:
                delta = max(1, self._y_slot(delta, width))
            slot += delta if key in (Qt.Key_Down, Qt.Key_PageDown) else -delta
        elif key in (Qt.Key_Home, Qt.Key_End):
            slot = 0 if key == Qt.Key_Home else count - 1
            if modifiers & Qt.ControlModifier:
                column = 0 if key == Qt.Key_Home else len(columns) - 1
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Tab, Qt.Key_Backtab):
            column += 1 if key in (Qt.Key_Right, Qt.Key_Tab) else -1
            if key in (Qt.Key_Tab, Qt.Key_Backtab):
                shift, column = divmod(column, len(columns))
                slot += shift
        else:
            return QModelIndex()
        slot = max(0, min(count - 1, slot))
        column = columns[max(0, min(len(columns) - 1, column))]
        delta = -1 if key in (Qt.Key_Up, Qt.Key_PageUp, Qt.Key_End, Qt.Key_Backtab) else 1
        while 0 <= slot < count:
            row, parent, _ = self._row_info(slot)
            index = _virtual(self._model, "index")(row, column, parent)
            if index.isValid() and index.flags() & Qt.ItemIsEnabled:
                return index
            slot += delta
        return QModelIndex()

    def moveCursor(self, cursorAction, modifiers):
        """Find an enabled item for the requested movement directive."""
        action = self.CursorAction(cursorAction)
        return self._navigation_index(self._cursor_keys[action], modifiers)

    def event(self, event):
        """Consume Tab as cell navigation when enabled."""
        if (event.type() == QEvent.KeyPress and getattr(self, "_tab_navigation", False)
                and event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and not event.modifiers() & Qt.ControlModifier):
            _virtual(self, "keyPressEvent")(event)
            return event.isAccepted()
        return super().event(event)

    def keyPressEvent(self, event):
        """Navigate, select, search and edit the current item."""
        key, modifiers = event.key(), event.modifiers()
        current = type(self).currentIndex(self)
        if key == Qt.Key_A and modifiers & Qt.ControlModifier:
            type(self).selectAll(self)
        elif key in (Qt.Key_Enter, Qt.Key_Return) and current.isValid():
            _signal(self, "activated").emit(current)
        elif key == Qt.Key_F2 and self._try_edit(current, self.EditKeyPressed):
            pass
        elif key in (Qt.Key_Space, Qt.Key_Select) and current.isValid():
            if not self._send_delegate_event(event, current):
                self._interact(current, modifiers, toggle=True)
        else:
            action = self._key_actions.get(key)
            index = (type(self).moveCursor(self, action, modifiers) if action is not None
                     else self._navigation_index(key, modifiers))
            if index.isValid():
                self._paging = key in (Qt.Key_PageUp, Qt.Key_PageDown)
                try:
                    self._interact(index, modifiers)
                    _virtual(self, "scrollTo")(index)
                finally:
                    self._paging = False
            elif event.text() and event.text().isprintable() and not modifiers & (Qt.ControlModifier | Qt.AltModifier):
                if self._try_edit(current, self.AnyKeyPressed):
                    editor = self._find_editor(current)
                    if editor is not None:
                        self._kestrel_app.sendEvent(editor.receiver, event)
                else:
                    _virtual(self, "keyboardSearch")(event.text())
            else:
                super().keyPressEvent(event)
                return
        event.accept()

    def keyboardSearch(self, search):
        """Move to the next visible item with a matching text prefix."""
        if not search:
            self._search_text = ""
            return
        now = monotonic()
        if (now - self._search_time) * 1000 > self._kestrel_app.keyboardInputInterval():
            self._search_text = ""
        prefix = self._search_text + search
        cycle = bool(prefix and all(char.casefold() == prefix[0].casefold() for char in prefix))
        self._search_text, self._search_time = prefix, now
        if cycle:
            prefix = search
        prefix = prefix.casefold()
        count = self._row_count()
        if not count:
            return
        current = type(self).currentIndex(self)
        start = self._slot(current) + (1 if cycle or len(prefix) == len(search) else 0)
        columns = self._layout_columns(_class_method(type(self).viewport(self), "width")())
        if not columns:
            return
        column = current.column() if current.isValid() else columns[0][0]
        for step in range(count):
            row, parent, _ = self._row_info((start + step) % count)
            index = _virtual(self._model, "index")(row, column, parent)
            text = index.data()
            if text is not None and str(text).casefold().startswith(prefix) and index.flags() & Qt.ItemIsEnabled:
                type(self).setCurrentIndex(self, index)
                return

    def currentChanged(self, current, previous):
        """Reveal and repaint the current item and honor its edit trigger."""
        if current.isValid():
            _virtual(self, "scrollTo")(current)
            self._try_edit(current, self.CurrentChanged)
        self._request_item_repaint()

    def _selection_did_change(self, selected, deselected):
        if _Accessible._active and not self._destroying:
            _a11y.event(self, _Accessible.Selection)
            iface = getattr(self, "_a11y_item_adapter", None)
            if iface is not None:
                for cell in list(iface._items.values()):
                    if cell.isValid() and any(entry.contains(QModelIndex(cell.index))
                                              for entry in (*selected, *deselected)):
                        _a11y.state(cell, selected=True)
        _virtual(self, "selectionChanged")(selected, deselected)

    def selectionChanged(self, selected, deselected):
        """Invalidate selection painting when the effective selection changes."""
        self._request_item_repaint()

    def focusInEvent(self, event):
        """Update selection focus treatment."""
        super().focusInEvent(event)
        _class_method(type(self).viewport(self), "update")()

    def focusOutEvent(self, event):
        """Update selection focus treatment."""
        super().focusOutEvent(event)
        _class_method(type(self).viewport(self), "update")()

    def _find_editor(self, index):
        return next((entry for entry in self._editors if entry.index == index), None)

    def _try_edit(self, index, trigger):
        return bool(self._edit_triggers & trigger) and self._start_edit(index, False)

    def edit(self, index, trigger=None, event=None):
        """Open the cell's editor, honoring an optional edit trigger."""
        if trigger is not None:
            return self._try_edit(index, trigger)
        return self._start_edit(index, False)

    def _start_edit(self, index, persistent):
        if not index.isValid() or index.model() is not self._model:
            return False
        index = _virtual(self._model, "buddy")(index)
        flags = index.flags()
        if flags & (Qt.ItemIsEditable | Qt.ItemIsEnabled) != (Qt.ItemIsEditable | Qt.ItemIsEnabled):
            return False
        existing = self._find_editor(index)
        if existing is not None:
            if persistent:
                existing.persistent = True
            else:
                existing.receiver.setFocus()
            return True
        delegate = type(self).itemDelegate(self, index)
        if delegate is None:
            return False
        if not persistent:
            for entry in self._editors[:]:
                if not entry.persistent:
                    _virtual(self, "commitData")(entry.widget)
                    _virtual(self, "closeEditor")(entry.widget)
            _virtual(self, "scrollTo")(index)
        option = self._style_option(_virtual(self, "visualRect")(index))
        widget = delegate.createEditor(type(self).viewport(self), option, index)
        if widget is None:
            return False
        delegate.setEditorData(widget, index)
        receiver = widget.focusProxy() or widget
        entry = _Editor(QPersistentModelIndex(index), widget, delegate, persistent, receiver)
        self._editors.append(entry)
        widget.destroyed.connect(_virtual(self, "editorDestroyed"))
        if not persistent:
            type(self).setState(self, self.EditingState)
        widget.installEventFilter(self)
        if receiver is not widget:
            receiver.installEventFilter(self)
        self._position_cell_widgets()
        if not persistent:
            receiver.setFocus()
        return True

    def openPersistentEditor(self, index):
        """Open an editor that stays associated with a cell."""
        self._start_edit(index, True)

    def closePersistentEditor(self, index):
        """Remove the persistent editor for a cell."""
        entry = self._find_editor(index)
        if entry is not None and entry.persistent:
            self._remove_editor(entry)

    def isPersistentEditorOpen(self, index):
        """Return whether a cell has a persistent editor."""
        entry = self._find_editor(index)
        return entry is not None and entry.persistent

    def commitData(self, editor):
        """Commit an attached editor's value."""
        entry = next((entry for entry in self._editors if entry.widget is editor), None)
        if entry is not None and entry.index.isValid():
            entry.delegate.setModelData(editor, self._model, QModelIndex(entry.index))

    def closeEditor(self, editor, hint=QStyledItemDelegate.NoHint):
        """Close a nonpersistent editor and optionally advance editing."""
        entry = next((entry for entry in self._editors if entry.widget is editor), None)
        if entry is None or entry.persistent:
            return
        focused = editor.hasFocus() or entry.receiver.hasFocus()
        self._remove_editor(entry)
        if focused:
            type(self).setFocus(self)
        if hint in (QStyledItemDelegate.EditNextItem, QStyledItemDelegate.EditPreviousItem):
            key = Qt.Key_Tab if hint == QStyledItemDelegate.EditNextItem else Qt.Key_Backtab
            index = self._navigation_index(key, Qt.NoModifier)
            if index.isValid():
                type(self).setCurrentIndex(self, index)
                _virtual(self, "edit")(index)

    def _remove_editor(self, entry):
        self._editors.remove(entry)
        entry.widget.destroyed.disconnect(_virtual(self, "editorDestroyed"))
        if not entry.persistent:
            type(self).setState(self, self.NoState)
        entry.widget.removeEventFilter(self)
        if entry.receiver is not entry.widget:
            entry.receiver.removeEventFilter(self)
        entry.widget.hide()
        entry.delegate.destroyEditor(entry.widget, QModelIndex(entry.index))

    def setIndexWidget(self, index, widget):
        """Place a viewport-owned widget inside the cell."""
        if not index.isValid() or index.model() is not self._model:
            return
        old = type(self).indexWidget(self, index)
        if old is widget:
            return
        if old is not None:
            self._widgets = [(i, w) for i, w in self._widgets if w is not old]
            old.hide()
            old.deleteLater()
        if widget is not None:
            widget.setParent(type(self).viewport(self))
            self._widgets.append((QPersistentModelIndex(index), widget))
            self._position_cell_widgets()

    def indexWidget(self, index):
        """Return the widget attached to an index."""
        return next((widget for cell, widget in self._widgets if cell == index), None)

    def _clear_cell_widgets(self):
        for entry in self._editors[:]:
            self._remove_editor(entry)
        for index, widget in self._widgets:
            widget.hide()
            widget.deleteLater()
        self._widgets.clear()

    def _position_cell_widgets(self):
        if not hasattr(self, "_editors") or self._updating_editors:
            return
        self._updating_editors = True
        try:
            viewport = _class_method(type(self).viewport(self), "rect")()
            for entry in self._editors[:]:
                if not entry.index.isValid():
                    self._remove_editor(entry)
                    continue
                index = QModelIndex(entry.index)
                rect = _virtual(self, "visualRect")(index)
                if rect.intersects(viewport):
                    entry.delegate.updateEditorGeometry(entry.widget, self._style_option(rect), index)
                    type(entry.widget).show(entry.widget)
                else:
                    entry.widget.hide()
            for index, widget in self._widgets[:]:
                if not index.isValid():
                    self._widgets.remove((index, widget))
                    widget.hide()
                    widget.deleteLater()
                    continue
                rect = _virtual(self, "visualRect")(index)
                if rect.intersects(viewport):
                    widget.setGeometry(rect)
                    type(widget).show(widget)
                else:
                    widget.hide()
        finally:
            self._updating_editors = False

    def eventFilter(self, watched, event):
        """Commit or cancel an editor before its own key handling."""
        if event.type() in (QEvent.KeyPress, QEvent.ShortcutOverride):
            entry = next((e for e in self._editors if watched is e.receiver or watched is e.widget), None)
            key = event.key()
            if entry is not None and key in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab):
                if event.type() == QEvent.KeyPress:
                    if key != Qt.Key_Escape:
                        _signal(entry.delegate, "commitData").emit(entry.widget)
                    elif entry.persistent and entry.index.isValid():
                        entry.delegate.setEditorData(entry.widget, QModelIndex(entry.index))
                    hints = {Qt.Key_Tab: entry.delegate.EditNextItem, Qt.Key_Backtab: entry.delegate.EditPreviousItem}
                    _signal(entry.delegate, "closeEditor").emit(entry.widget, hints.get(key, entry.delegate.NoHint))
                event.accept()
                return True
        return super().eventFilter(watched, event)
