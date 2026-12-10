"""Item-view drag initiation, drop geometry and row movement."""

from enum import IntEnum

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QAbstractItemModel, QModelIndex, QPersistentModelIndex, QRect, QTimer, Qt
from kestrelui.core.abstractitemmodel import _path
from kestrelui.gui import QDrag, QDragMoveEvent

from .style import QStyle


class _ViewDragDrop:
    class DropIndicatorPosition(IntEnum):
        """Describe the target of an item-view drop."""
        OnItem, AboveItem, BelowItem, OnViewport = range(4)

    OnItem, AboveItem, BelowItem, OnViewport = DropIndicatorPosition

    def _init_view_dragdrop(self):
        self._press_drag = None
        self._drop_indicator = None
        self._drop_pointer = None
        self._drop_scroll = QTimer(self)
        type(self._drop_scroll).setInterval(self._drop_scroll, 40)
        _signal(self._drop_scroll, "timeout").connect(self._scroll_for_drop)
        self._default_drop_action = Qt.IgnoreAction
        self._drop_overwrite = False
        self._show_drop = True
        self._auto_scroll_margin = 16

    def setDragDropMode(self, mode):
        """Configure which drag and drop operations the view allows."""
        mode = self._drag_drop_mode = self.DragDropMode(mode)
        type(self).setDragEnabled(self, mode in (self.DragOnly, self.DragDrop, self.InternalMove))
        type(self).setAcceptDrops(self, mode in (self.DropOnly, self.DragDrop, self.InternalMove))

    def setAcceptDrops(self, enabled):
        """Set drop acceptance on the view and its current viewport."""
        super().setAcceptDrops(enabled)
        _class_method(type(self).viewport(self), "setAcceptDrops")(enabled)

    def defaultDropAction(self):
        """Return the preferred action, or IgnoreAction for the normal default."""
        return self._default_drop_action

    def setDefaultDropAction(self, action):
        """Set the preferred action for drags originating in the view."""
        self._default_drop_action = Qt.DropAction(action)

    def showDropIndicator(self):
        """Return whether the destination indicator is painted."""
        return self._show_drop

    def setDropIndicatorShown(self, show):
        """Show or hide the destination indicator."""
        self._show_drop = bool(show)
        _class_method(type(self).viewport(self), "update")()

    def dragDropOverwriteMode(self):
        """Return whether an on-item drop can overwrite existing cells."""
        return self._drop_overwrite

    def setDragDropOverwriteMode(self, enabled):
        """Choose whether on-item drops overwrite cells."""
        self._drop_overwrite = bool(enabled)

    def autoScrollMargin(self):
        """Return the logical edge distance that activates drag scrolling."""
        return self._auto_scroll_margin

    def setAutoScrollMargin(self, margin):
        """Set the logical edge distance that activates drag scrolling."""
        self._auto_scroll_margin = max(0, int(margin))

    def dropIndicatorPosition(self):
        """Return the position of the current drop indicator."""
        return self._drop_indicator[0] if self._drop_indicator is not None else self.OnViewport

    def _maybe_start_drag(self, event):
        if (not type(self).dragEnabled(self) or self._press_drag is None
                or (event.pos() - self._press_drag).manhattanLength() < self._kestrel_app.startDragDistance()
                or not self._pressed.flags() & Qt.ItemIsDragEnabled):
            return False
        self._press_drag = None
        self._pressed = QPersistentModelIndex()
        self._set_hover(QModelIndex(), notify=False)
        _virtual(self, "startDrag")(_virtual(self._model, "supportedDragActions")())
        return True

    def startDrag(self, supportedActions):
        """Start a drag with the selected indexes and reconcile a completed move."""
        model = self._model
        if model is None:
            return
        indexes = [index for index in _virtual(self, "selectedIndexes")() if index.flags() & Qt.ItemIsDragEnabled]
        if not indexes:
            return
        rows = {(_path(index.parent()), index.row()): index for index in indexes}
        tracked = [QPersistentModelIndex(rows[key]) for key in sorted(rows)]
        # A selected parent carries its subtree with it.
        selected_paths = {_path(index) for index in tracked}
        tracked = [index for index in tracked if all(_path(index)[:i] not in selected_paths
                                                    for i in range(1, len(_path(index))))]
        tracked_keys = {(_path(index.parent()), index.row()) for index in tracked}
        indexes = [index for index in indexes if (_path(index.parent()), index.row()) in tracked_keys]
        mime = _virtual(model, "mimeData")(indexes)
        if mime is None:
            return
        moving_cells = type(self).dragDropOverwriteMode(self) and type(self).selectionBehavior(self) == self.SelectItems
        cells = [QPersistentModelIndex(index) for index in indexes] if moving_cells else []
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag._item_rows = tracked
        drag._item_model = model
        drag._rows_moved = False
        actions = Qt.MoveAction & supportedActions if type(self).dragDropMode(self) == self.InternalMove else supportedActions
        preferred = type(self).defaultDropAction(self)
        if preferred == Qt.IgnoreAction:
            preferred = Qt.MoveAction if type(self).dragDropMode(self) == self.InternalMove else Qt.CopyAction
        try:
            action = drag.exec(actions, preferred)
            if action == Qt.MoveAction and not drag._rows_moved and not model._deleted:
                if moving_cells:
                    for cell in cells:
                        if cell.isValid():
                            index = QModelIndex(cell)
                            _virtual(model, "setItemData")(index, dict.fromkeys(_virtual(model, "itemData")(index)))
                else:
                    for index in reversed(tracked):
                        if index.isValid():
                            type(model).removeRow(model, index.row(), index.parent())
        finally:
            drag.deleteLater()

    def _drop_location(self, point):
        index = _virtual(self, "indexAt")(point)
        model, root = self._model, type(self).rootIndex(self)
        if not index.isValid():
            return self.OnViewport, QRect(), _virtual(model, "rowCount")(root), 0, root
        rect = _virtual(self, "visualRect")(index)
        margin = max(2, min(5, rect.height() // 4))
        if point.y() < rect.top() + margin:
            position = self.AboveItem
        elif point.y() > rect.bottom() - margin:
            position = self.BelowItem
        elif index.flags() & Qt.ItemIsDropEnabled:
            if type(self).dragDropOverwriteMode(self):
                return self.OnItem, rect, -1, -1, index
            if index.column() == 0 and _virtual(model, "columnCount")(index) > 0:
                return self.OnItem, rect, _virtual(model, "rowCount")(index), 0, index
            position = self.AboveItem if point.y() < rect.center().y() else self.BelowItem
        else:
            position = self.AboveItem if point.y() < rect.center().y() else self.BelowItem
        row = index.row() + (position == self.BelowItem)
        return position, rect, row, 0, index.parent()

    def _drop_offer(self, event, point):
        model = self._model
        if model is None or not type(self).acceptDrops(self) or not _class_method(type(self).viewport(self), "rect")().contains(point):
            return None
        action = event.proposedAction()
        drag_session = self._kestrel_app._drag_session
        drag = drag_session.drag if drag_session is not None and event.source() is not None else None
        move_rows = (drag is not None and getattr(drag, "_item_model", None) is model
                     and action == Qt.MoveAction)
        if type(self).dragDropMode(self) == self.InternalMove and (not move_rows or event.source() is not self):
            return None
        move_rows = move_rows and type(model).moveRows is not QAbstractItemModel.moveRows
        position, rect, row, column, parent = self._drop_location(point)
        if move_rows and row < 0:
            row, column, parent = parent.row(), 0, parent.parent()
        if action == Qt.IgnoreAction or not _virtual(model, "flags")(parent) & Qt.ItemIsDropEnabled:
            return None
        if move_rows:
            rows = drag._item_rows
            path = _path(parent)
            if not rows or any(not index.isValid() or path[:len(_path(index))] == _path(index)
                               for index in rows):
                return None
        elif not _virtual(model, "canDropMimeData")(event.mimeData(), action, row, column, parent):
            return None
        return position, rect, row, column, parent, drag, move_rows

    def _drop_point(self, event):
        if getattr(event, "_receiver", None) is type(self).viewport(self):
            return event.pos()
        return _class_method(type(self).viewport(self), "mapFrom")(self, event.pos())

    def dragEnterEvent(self, event):
        """Accept item data over an eligible model destination."""
        _virtual(self, "dragMoveEvent")(event)

    def dragMoveEvent(self, event):
        """Update the item indicator and arm edge scrolling if appropriate."""
        point = self._drop_point(event)
        offer = self._drop_offer(event, point)
        self._update_drop_indicator(offer[:2] if offer is not None else None)
        self._drop_pointer = point if offer is not None else None
        if type(self).hasAutoScroll(self) and self._drop_pointer is not None and self._scroll_directions(point) != (0, 0):
            if not self._drop_scroll.isActive():
                self._drop_scroll.start()
        else:
            self._drop_scroll.stop()
        event.setAccepted(offer is not None)

    def dragLeaveEvent(self, event):
        """Clear drop feedback and stop edge scrolling."""
        self._drop_scroll.stop()
        self._drop_pointer = None
        self._update_drop_indicator(None)

    def dropEvent(self, event):
        """Insert item data or move selected rows within the same model."""
        offer = self._drop_offer(event, self._drop_point(event))
        _virtual(self, "dragLeaveEvent")(event)
        if offer is None:
            event.ignore()
            return
        _, _, row, column, parent, drag, move_rows = offer
        if move_rows:
            accepted = self._move_drop_rows(drag._item_rows, row, parent)
            drag._rows_moved = accepted
        else:
            drop = _virtual(self._model, 'dropMimeData')
            if drag is not None and getattr(drag, "_item_model", None) is self._model:
                # A custom MIME handler may move the original rows in place.
                # In that case startDrag must not remove them a second time.
                moved = _signal(self._model, 'rowsMoved')
                connection = moved.connect(lambda: setattr(drag, "_rows_moved", True))
                try:
                    accepted = drop(event.mimeData(), event.proposedAction(), row, column, parent)
                finally:
                    moved.disconnect(connection)
            else:
                accepted = drop(event.mimeData(), event.proposedAction(), row, column, parent)
        if accepted:
            event.acceptProposedAction()
        else:
            event.ignore()

    def _move_drop_rows(self, rows, row, parent):
        model = self._model
        anchor = QPersistentModelIndex(_virtual(model, "index")(row, 0, parent))
        parent_ref = QPersistentModelIndex(parent)
        accepted = False
        for source in reversed(rows):
            destination = QModelIndex(parent_ref)
            row = anchor.row() if anchor.isValid() else _virtual(model, "rowCount")(destination)
            current = source.row()
            if source.parent() == destination and row in (current, current + 1):
                accepted = True
            elif _virtual(model, "moveRows")(source.parent(), current, 1, destination, row):
                accepted = True
            else:
                break
            anchor = QPersistentModelIndex(_virtual(model, "index")(source.row(), 0, source.parent()))
        return accepted

    def _scroll_directions(self, point):
        margin = type(self).autoScrollMargin(self)

        def direction(coordinate, length):
            if coordinate < margin and coordinate < length / 2:
                return -1
            return int(coordinate >= length - margin)

        return direction(point.x(), _class_method(type(self).viewport(self), "width")()), direction(point.y(), _class_method(type(self).viewport(self), "height")())

    def _scroll_for_drop(self):
        point = self._drop_pointer
        session = self._kestrel_app._drag_session
        if point is None or session is None or not type(self).hasAutoScroll(self):
            self._drop_scroll.stop()
            return
        changed = False
        for bar, direction in zip((type(self).horizontalScrollBar(self), type(self).verticalScrollBar(self)),
                                  self._scroll_directions(point)):
            previous = bar.value()
            bar.setValue(previous + direction * max(1, bar.singleStep()))
            changed |= previous != bar.value()
        if changed and self._model is not None:
            offer = self._drop_offer(session._event(QDragMoveEvent), point)
            self._update_drop_indicator(offer[:2] if offer is not None else None)

    def _update_drop_indicator(self, indicator):
        if indicator != self._drop_indicator:
            self._drop_indicator = indicator
            _class_method(type(self).viewport(self), "update")()

    def _paint_drop_indicator(self, painter, option):
        if self._show_drop and self._drop_indicator is not None:
            option.dropPosition, option.rect = self._drop_indicator
            type(self).style(self).drawPrimitive(QStyle.PE_IndicatorItemViewItemDrop, option, painter, self)
