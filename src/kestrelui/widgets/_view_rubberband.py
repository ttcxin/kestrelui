"""Rectangular selection gesture shared by item-view viewports."""

from kestrelui.core._dispatch import _class_method, _virtual
from kestrelui.core import QItemSelection, QRect, Qt

from .rubberband import QRubberBand


class _ViewRubberBand:
    def __init__(self, view, event):
        self.view = view
        self.origin = event.pos()
        self.selection = view.selectionModel()
        self.modified = bool(event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier))
        self.toggle = bool(event.modifiers() & Qt.ControlModifier) or view.selectionMode() == view.MultiSelection
        self.preserve = self.modified or self.toggle
        self.band = None

    def move(self, point):
        view = self.view
        if self.band is None:
            if (point - self.origin).manhattanLength() < view._kestrel_app.startDragDistance():
                return
            self.band = QRubberBand(QRubberBand.Rectangle, view.viewport())
            # Commit the current selection once. Drag updates replace the active range.
            if self.preserve:
                self.selection.select(QItemSelection(), self.selection.NoUpdate)
        x, y = sorted((self.origin.x(), point.x())), sorted((self.origin.y(), point.y()))
        rect = QRect(x[0], y[0], x[1] - x[0] + 1, y[1] - y[0] + 1)
        self.band.setGeometry(rect)
        visible = getattr(type(view), "isSelectionRectVisible", None)
        if visible is None or visible(view):
            self.band.show()
        width = _class_method(view.viewport(), "width")()
        xoffset, yoffset = view._offsets(width)
        selected = QItemSelection()
        for slot in view._paint_slots(rect, xoffset, yoffset, width):
            row, parent, _ = view._row_info(slot)
            top = view._row_y(slot, width) - yoffset
            height = view._row_height(slot, width)
            for column, left, span in view._column_rects(slot, width):
                cell = view._rtl_rect(QRect(left - xoffset, top, span, height), width)
                if cell.intersects(rect):
                    index = _virtual(type(view).model(view), "index")(row, column, parent)
                    flags = index.flags()
                    if flags & Qt.ItemIsEnabled and flags & Qt.ItemIsSelectable:
                        selected.select(index, index)
        if self.preserve:
            command = self.selection.ToggleCurrent if self.toggle else self.selection.SelectCurrent
        else:
            command = self.selection.ClearAndSelect
        self.selection.select(selected, view._scope(command))

    def finish(self):
        if self.band is None:
            if not self.modified:
                self.selection.clearSelection()
        elif not self.band._deleted:
            self.band.hide()
            self.band.deleteLater()
            self.selection.select(QItemSelection(), self.selection.NoUpdate)
