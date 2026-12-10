"""A horizontally scrolling series of list views over a tree."""

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QModelIndex, QRect, QSize, Qt, Signal

from .abstractitemview import QAbstractItemView
from .abstractscrollarea import QAbstractScrollArea
from .listview import QListView
from .style.kestrel._p7_widgets_b import COLUMN_BRANCH, COLUMN_DIVIDER
from .widget import QWidget


class _Column(QListView):
    _qss_class_name = "QListView"
    _qss_type_aliases = ("QColumnView",)

    def __init__(self, owner):
        super().__init__(owner.viewport())
        self.owner = owner
        self._connected = False
        type(self).setFrameShape(self, self.NoFrame)
        type(self).setEditTriggers(self, self.NoEditTriggers)

    def currentChanged(self, current, previous):
        super().currentChanged(current, previous)
        if self._connected and current.isValid():
            self.owner.setCurrentIndex(current)

    def keyPressEvent(self, event):
        if self.owner._move_column(self, event.key()):
            event.accept()
        else:
            super().keyPressEvent(event)

    def _item_rect(self, rect, index, depth):
        if _virtual(type(self).model(self), "hasChildren")(index):
            if type(self).layoutDirection(self) == Qt.RightToLeft:
                return rect.adjusted(20, 0, 0, 0)
            return rect.adjusted(0, 0, -20, 0)
        return rect

    def _before_cell(self, painter, option, index, rect, depth):
        if _virtual(type(self).model(self), "hasChildren")(index):
            x = rect.x() + 6 if option.direction == Qt.RightToLeft else rect.right() - 15
            option.rect = QRect(x, rect.y() + (rect.height() - 10) // 2, 10, 10)
            type(self).style(self).drawPrimitive(COLUMN_BRANCH, option, painter, self)


class _ColumnGrip(QWidget):
    def __init__(self, owner, column):
        super().__init__(owner.viewport())
        self.owner, self.column = owner, column
        self._drag = None
        type(self).setCursor(self, Qt.SizeHorCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            position = self.owner._columns.index(self.column)
            self._drag = event.globalPos().x(), self.owner._width(position)
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        if self._drag is None:
            event.ignore()
            return
        start, width = self._drag
        delta = event.globalPos().x() - start
        if self.owner.layoutDirection() == Qt.RightToLeft:
            delta = -delta
        widths = self.owner.columnWidths()
        widths[self.owner._columns.index(self.column)] = max(32, width + delta)
        widths.extend(self.owner._widths[len(widths):])
        self.owner.setColumnWidths(widths)
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag is not None:
            self._drag = None
            event.accept()
        else:
            event.ignore()


class QColumnView(QAbstractItemView):
    """Browse successive levels of a tree in side-by-side lists."""

    updatePreviewWidget = Signal(QModelIndex)

    def __init__(self, parent=None):
        self._columns = []
        self._widths = []
        self._grips = {}
        self._preview = None
        self._preview_index = QModelIndex()
        self._resize_grips = True
        self._syncing = False
        super().__init__(parent)
        type(self).setVerticalScrollBarPolicy(self, Qt.ScrollBarAlwaysOff)
        type(self).setHorizontalScrollMode(self, self.ScrollPerPixel)

    def sizeHint(self):
        """Prefer three columns of browsing space."""
        return QSize(600, 320)

    def setModel(self, model):
        """Replace the model and rebuild the first column."""
        if model is type(self).model(self):
            return
        self._truncate_columns(0)
        self._preview_index = QModelIndex()
        super().setModel(model)
        self._rebuild(QModelIndex())

    def setRootIndex(self, index):
        """Browse the children of an index as the first column."""
        if index.isValid() and index.model() is not type(self).model(self):
            return
        super().setRootIndex(index)
        if type(self).selectionModel(self) is not None:
            type(self).selectionModel(self).clear()
        self._rebuild(QModelIndex())

    def setPreviewWidget(self, widget):
        """Install a widget shown beside selected leaf items."""
        if widget is self._preview:
            return
        if self._preview is not None:
            self._preview.hide()
            self._preview.deleteLater()
        self._preview = widget
        if widget is not None:
            widget.setParent(type(self).viewport(self))
            widget.setVisible(self._preview_index.isValid())
        self._layout_viewport()

    def previewWidget(self):
        """Return the installed leaf preview widget."""
        return self._preview

    def setColumnWidths(self, list):
        """Set widths in logical pixels, using 200 px for later columns."""
        self._widths = [max(1, int(width)) for width in list]
        self._layout_viewport()

    def columnWidths(self):
        """Return the widths of visible columns, including a displayed preview."""
        return [self._width(i) for i in range(len(self._panes()))]

    def resizeGripsVisible(self):
        """Return whether column resize grips are enabled."""
        return self._resize_grips

    def setResizeGripsVisible(self, visible):
        """Enable or disable pointer resizing at column edges."""
        self._resize_grips = bool(visible)
        self._position_content()

    def createColumn(self, rootIndex):
        """Create a list column for the given parent index."""
        column = _Column(self)
        type(self).initializeColumn(self, column)
        column.setRootIndex(rootIndex)
        return column

    def initializeColumn(self, column):
        """Share the model and common display settings with a column."""
        column.setModel(type(self).model(self))
        column.setIconSize(type(self).iconSize(self))
        column.setTextElideMode(type(self).textElideMode(self))
        column.setAlternatingRowColors(type(self).alternatingRowColors(self))

    def _width(self, position):
        return self._widths[position] if position < len(self._widths) else 200

    def _panes(self):
        panes = list(self._columns)
        if self._preview is not None and self._preview_index.isValid():
            panes.append(self._preview)
        return panes

    def _truncate_columns(self, count):
        for column in self._columns[count:]:
            if isinstance(column, _Column):
                column._connected = False
            column.hide()
            column.setModel(None)
            column.deleteLater()
            grip = self._grips.pop(column)
            grip.hide()
            grip.deleteLater()
        del self._columns[count:]

    def _path(self, current):
        root = type(self).rootIndex(self)
        path = []
        while current.isValid() and current != root:
            path.append(current)
            current = current.parent()
        return list(reversed(path)) if current == root else []

    def _rebuild(self, current):
        if self._syncing:
            return
        self._syncing = True
        try:
            model = type(self).model(self)
            path = self._path(current)
            leaf = bool(path) and not _virtual(model, "hasChildren")(path[-1])
            roots = [type(self).rootIndex(self), *(path[:-1] if leaf else path)] if model is not None else []
            for i, root in enumerate(roots):
                if i < len(self._columns) and self._columns[i].rootIndex() != root:
                    self._truncate_columns(i)
                if i == len(self._columns):
                    if _virtual(model, "canFetchMore")(root):
                        _virtual(model, "fetchMore")(root)
                    column = type(self).createColumn(self, root)
                    self._columns.append(column)
                    self._grips[column] = _ColumnGrip(self, column)
                    if isinstance(column, _Column):
                        column._connected = True
                    else:
                        column.selectionModel().currentChanged.connect(self._child_current)
                        column.installEventFilter(self)
                    for name in ("clicked", "activated", "pressed", "doubleClicked", "entered"):
                        _signal(column, name).connect(_signal(self, name))
                    column.show()
                column = self._columns[i]
                if i < len(path) and column.currentIndex() != path[i]:
                    column.setCurrentIndex(path[i])
                elif i == len(path):
                    column.selectionModel().clear()
            self._truncate_columns(len(roots))
            previous = self._preview_index
            self._preview_index = QModelIndex(path[-1]) if leaf else QModelIndex()
            if self._preview_index.isValid() and self._preview_index != previous:
                _signal(self, "updatePreviewWidget").emit(self._preview_index)
            if self._preview is not None:
                self._preview.setVisible(self._preview_index.isValid())
            self._layout_viewport()
        finally:
            self._syncing = False

    def _child_current(self, current, previous):
        if current.isValid():
            type(self).setCurrentIndex(self, current)

    def setCurrentIndex(self, index):
        """Select an item and display its children or leaf preview."""
        if not self._syncing and (not index.isValid() or self._path(index)):
            super().setCurrentIndex(index)

    def currentChanged(self, current, previous):
        """Synchronize columns and reveal the newly available pane."""
        self._rebuild(current)
        if current.isValid():
            _virtual(self, "scrollTo")(current)

    def _model_structure(self, *args):
        if not self._destroying:
            self._rebuild(type(self).currentIndex(self))

    def _content_ranges(self, size):
        total = sum(self._width(i) for i in range(len(self._panes())))
        return (0, max(0, total - size.width())), (0, 0)

    def _apply_viewport_size(self, size):
        _class_method(type(self).horizontalScrollBar(self), "setPageStep")(size.width())
        _class_method(type(self).horizontalScrollBar(self), "setSingleStep")(32)

    def _position_content(self):
        x = -_class_method(type(self).horizontalScrollBar(self), "value")()
        viewport = type(self).viewport(self)
        for i, pane in enumerate(self._panes()):
            width = self._width(i)
            rect = self._rtl_rect(QRect(x, 0, width, viewport.height()), viewport.width())
            rtl = type(self).layoutDirection(self) == Qt.RightToLeft
            pane.setGeometry(rect.adjusted(1, 0, 0, 0) if rtl else rect.adjusted(0, 0, -1, 0))
            if pane in self._grips:
                grip = self._grips[pane]
                grip.setGeometry(rect.left() if rtl else rect.right() - 4, 0, 5, viewport.height())
                grip.setVisible(self._resize_grips)
                grip.raise_()
            x += width
        type(viewport).update(viewport)

    def scrollContentsBy(self, dx, dy):
        """Move all columns in response to horizontal scrolling."""
        self._position_content()

    def viewportEvent(self, event):
        """Paint the background between columns and route scrolling."""
        if event.type() == QEvent.Paint:
            from kestrelui.gui import QPainter

            with QPainter(type(self).viewport(self)) as painter:
                option = self._style_option(event.rect())
                _virtual(type(self).style(self), "drawPrimitive")(COLUMN_DIVIDER, option, painter, self)
            return True
        return QAbstractScrollArea.viewportEvent(self, event)

    def eventFilter(self, watched, event):
        """Handle Left and Right in custom columns."""
        if watched in self._columns and event.type() == QEvent.KeyPress:
            if self._move_column(watched, event.key()):
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def _move_column(self, column, key):
        right, left = Qt.Key_Right, Qt.Key_Left
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            right, left = left, right
        if key not in (left, right) or column not in self._columns:
            return False
        i = self._columns.index(column)
        j = i + (1 if key == right else -1)
        if 0 <= j < len(self._columns):
            other = self._columns[j]
            index = other.currentIndex()
            if not index.isValid():
                index = _virtual(type(self).model(self), "index")(0, 0, other.rootIndex())
            if index.isValid():
                type(self).setCurrentIndex(self, index)
                other.setFocus(Qt.TabFocusReason)
        return True

    def keyPressEvent(self, event):
        """Route initial navigation to the first or current list."""
        if self._columns:
            column = self._column_for(type(self).currentIndex(self)) or self._columns[0]
            if self._move_column(column, event.key()):
                event.accept()
                return
            if event.key() in (Qt.Key_Up, Qt.Key_Down):
                column.setFocus(Qt.TabFocusReason)
                target = column._navigation_index(event.key(), event.modifiers())
                if target is not None and target.isValid():
                    type(self).setCurrentIndex(self, target)
                event.accept()
                return
        event.ignore()

    def _column_for(self, index):
        if index.isValid():
            return next((column for column in self._columns if column.rootIndex() == index.parent()), None)
        return None

    def indexAt(self, point):
        """Return the item at a point in the column viewport."""
        for column in self._columns:
            local = _class_method(column.viewport(), "mapFrom")(type(self).viewport(self), point)
            if _class_method(column.viewport(), "rect")().contains(local):
                return column.indexAt(local)
        return QModelIndex()

    def visualRect(self, index):
        """Return an item's rectangle in the outer viewport."""
        column = self._column_for(index)
        if column is None:
            return QRect()
        offset = _class_method(column.viewport(), "mapTo")(type(self).viewport(self), _class_method(column.viewport(), "rect")().topLeft())
        return column.visualRect(index).translated(offset)

    def scrollTo(self, index, hint=QAbstractItemView.EnsureVisible):
        """Reveal an item vertically and its next pane horizontally."""
        column = self._column_for(index)
        if column is None:
            return
        column.scrollTo(index, hint)
        i = self._columns.index(column)
        width = _class_method(type(self).viewport(self), "width")()
        first = sum(self._width(j) for j in range(i))
        end = first + self._width(i)
        if i + 1 < len(self._panes()):
            end += self._width(i + 1)
        bar = type(self).horizontalScrollBar(self)
        if end > bar.value() + width:
            bar.setValue(end - width)
        elif first < bar.value():
            bar.setValue(first)
