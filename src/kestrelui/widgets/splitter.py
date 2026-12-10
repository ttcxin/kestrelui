"""Resizable panes and the handles between them."""

from dataclasses import dataclass
from struct import Struct, error as StructError

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QPoint, QSize, Qt, Signal
from kestrelui.gui import QCursor

from ._layoutengine import _weighted_sizes
from ._ranges_track import axis_rect
from .frame import QFrame
from .layout import QWidgetItem
from .style import QStyle, QStyleOption, QStylePainter
from .widget import QWidget


_STATE_HEADER = Struct(">4sBBBII")
_STATE_SIZE = Struct(">I")
_STATE_MAGIC = b"KSP\x01"
_MAX_SIZE = 16777215


@dataclass
class _Pane:
    widget: QWidget
    handle: QWidget
    size: int = 0
    collapsed: bool = False
    collapsible: bool | None = None


class QSplitterHandle(QWidget):
    """Allow the user to resize panes adjacent to a splitter divider."""

    def __init__(self, orientation, parent):
        super().__init__(parent)
        self._orientation = None
        self._anchor = None
        self._position = None
        type(self).setOrientation(self, orientation)

    def orientation(self):
        """Return the splitter's main axis."""
        return self._orientation

    def setOrientation(self, orientation):
        """Update the handle cursor for a new splitter axis."""
        self._orientation = Qt.Orientation(orientation)
        cursor = Qt.SplitHCursor if self._orientation == Qt.Horizontal else Qt.SplitVCursor
        type(self).setCursor(self, QCursor(cursor))

    def splitter(self):
        """Return the splitter that owns the handle."""
        return type(self).parentWidget(self)

    def opaqueResize(self):
        """Return whether panes resize during the drag."""
        return _class_method(type(self).splitter(self), "opaqueResize")()

    def moveSplitter(self, pos):
        """Move this handle to the requested splitter coordinate."""
        splitter = type(self).splitter(self)
        type(splitter).moveSplitter(splitter, pos, type(splitter).indexOf(splitter, self))

    def closestLegalPosition(self, pos):
        """Return the closest allowed handle coordinate."""
        splitter = type(self).splitter(self)
        return splitter.closestLegalPosition(pos, splitter.indexOf(self))

    def _pointer(self, event):
        return type(self).splitter(self)._logical_axis(type(self).mapTo(self, type(self).splitter(self), event.pos()))

    def mousePressEvent(self, event):
        """Begin a divider drag and preserve the pointer offset."""
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        splitter = type(self).splitter(self)
        self._position = splitter._handle_position(type(splitter).indexOf(splitter, self))
        self._anchor = self._pointer(event) - self._position
        event.accept()

    def mouseDoubleClickEvent(self, event):
        """Treat the second press as a new divider drag."""
        _virtual(self, "mousePressEvent")(event)

    def mouseMoveEvent(self, event):
        """Resize panes or move the preview to the legal divider position."""
        if self._anchor is None:
            return super().mouseMoveEvent(event)
        position = self._pointer(event) - self._anchor
        if type(self).opaqueResize(self):
            type(self).moveSplitter(self, position)
        else:
            self._position = position
            type(self).splitter(self)._show_preview(type(self).closestLegalPosition(self, position))
        event.accept()

    def mouseReleaseEvent(self, event):
        """Commit a deferred move and remove the preview."""
        if self._anchor is None or event.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(event)
        pos = self._position
        self._anchor = self._position = None
        type(self).splitter(self)._show_preview(None)
        if not type(self).opaqueResize(self):
            type(self).moveSplitter(self, pos)
        event.accept()

    def event(self, event):
        """Discard an unfinished drag if input is interrupted."""
        kind = event.type()
        if getattr(self, "_anchor", None) is not None and (
                kind in (QEvent.Hide, QEvent.UngrabMouse) or kind == QEvent.EnabledChange and not type(self).isEnabled(self)):
            self._anchor = self._position = None
            type(self).splitter(self)._show_preview(None)
        return super().event(event)

    def sizeHint(self):
        """Return the style's desired divider width."""
        width = type(self).splitter(self).handleWidth()
        return QSize(width, width)

    def paintEvent(self, event):
        """Draw the divider using the active style."""
        option = QStyleOption()
        option.initFrom(self)
        if type(self).orientation(self) == Qt.Horizontal:
            option.state |= QStyle.State_Horizontal
        option.preview = False
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_Splitter, option)


class _SplitPreview(QWidget):
    def __init__(self, splitter):
        super().__init__(splitter)
        type(self).setAttribute(self, Qt.WA_TransparentForMouseEvents)
        type(self).hide(self)

    def paintEvent(self, event):
        """Draw the prospective divider without moving adjacent panes."""
        option = QStyleOption()
        option.initFrom(self)
        if type(self).parentWidget(self).orientation() == Qt.Horizontal:
            option.state |= QStyle.State_Horizontal
        option.preview = True
        with QStylePainter(self) as painter:
            painter.drawControl(QStyle.CE_Splitter, option)


class QSplitter(QFrame):
    """Lay out panes along an axis with draggable dividers.

    Saved state begins with the four-byte KSP version 1 marker, then one
    byte each for orientation, global collapsibility and opaque resizing.
    Big-endian unsigned 32-bit fields encode an explicit handle width
    (all ones for the style default), pane count, and each pane's size.
    """

    splitterMoved = Signal(int, int)

    def __init__(self, orientation=Qt.Horizontal, parent=None):
        if orientation is None or not isinstance(orientation, int):
            if parent is not None:
                raise TypeError("parent supplied twice")
            orientation, parent = Qt.Horizontal, orientation
        super().__init__(parent)
        self._orientation = Qt.Orientation(orientation)
        self._panes = []
        self._pending_panes = {}
        self._collapsible = self._opaque = True
        self._handle_width = -1
        self._laying_panes = False
        self._sizes_configured = False
        self._preview = None

    def orientation(self):
        """Return the axis along which the panes are laid out."""
        return self._orientation

    def setOrientation(self, orientation):
        """Lay the panes out along another axis."""
        orientation = Qt.Orientation(orientation)
        if orientation != self._orientation:
            self._orientation = orientation
            for pane in self._panes:
                pane.handle.setOrientation(orientation)
                pane.size = self._preferred(pane)
            self._refresh(force=True)

    def addWidget(self, widget):
        """Append a pane."""
        type(self).insertWidget(self, type(self).count(self), widget)

    def insertWidget(self, index, widget):
        """Insert a pane or move an existing pane within the splitter."""
        if index < 0 or index > type(self).count(self):
            index = type(self).count(self)
        old = type(self).indexOf(self, widget)
        if old >= 0:
            self._panes.insert(index, self._panes.pop(old))
        else:
            self._validate_pane(widget)
            hidden = widget.isHidden() and widget.testAttribute(Qt.WA_WState_ExplicitShowHide)
            widget.setParent(self)
            self._pending_panes.pop(widget, None)
            handle = _virtual(self, "createHandle")()
            handle.hide()
            pane = _Pane(widget, handle)
            self._panes.insert(index, pane)
            pane.size = self._preferred(pane)
            widget.setVisible(not hidden)
            widget.installEventFilter(self)
            if not self._sizes_configured:
                for entry in self._panes:
                    entry.size = self._preferred(entry)
        self._refresh(force=True)

    def _validate_pane(self, widget):
        if not isinstance(widget, QWidget):
            raise TypeError("splitter panes must be widgets")
        if widget is self or widget.isAncestorOf(self) or type(self).indexOf(self, widget) >= 0:
            raise ValueError("invalid replacement splitter pane")

    def replaceWidget(self, index, widget):
        """Install a replacement and return the detached previous pane."""
        if not 0 <= index < type(self).count(self) or type(self).indexOf(self, widget) >= 0:
            return None
        self._validate_pane(widget)
        pane = self._panes[index]
        old = pane.widget
        shown = not old.isHidden()
        old.removeEventFilter(self)
        pane.widget = widget
        old.setParent(None)
        widget.setParent(self)
        self._pending_panes.pop(widget, None)
        widget.setVisible(shown)
        widget.installEventFilter(self)
        self._refresh(force=True)
        return old

    def _adopt_pending_panes(self):
        if self._pending_panes:
            panes, self._pending_panes = self._pending_panes, {}
            for widget in panes:
                if not widget._deleted and QWidget.parentWidget(widget) is self:
                    type(self).addWidget(self, widget)

    def count(self):
        """Return the number of panes."""
        self._adopt_pending_panes()
        return len(self._panes)

    def widget(self, index):
        """Return the pane at index or None."""
        return self._panes[index].widget if 0 <= index < type(self).count(self) else None

    def indexOf(self, widget):
        """Return the index of a pane or handle, or -1."""
        return next((i for i, pane in enumerate(self._panes)
                     if widget is pane.widget or widget is pane.handle), -1)

    def handle(self, index):
        """Return the handle preceding a pane, including the hidden first handle."""
        return self._panes[index].handle if 0 <= index < type(self).count(self) else None

    def createHandle(self):
        """Create the handle used for a new pane."""
        return QSplitterHandle(self._orientation, self)

    def handleWidth(self):
        """Return the configured divider width or the style default."""
        if self._handle_width >= 0:
            return self._handle_width
        return _virtual(type(self).style(self), "pixelMetric")(QStyle.PM_SplitterWidth, None, self) or 6

    def setHandleWidth(self, width):
        """Set the divider width, or use the style default with a negative value."""
        self._handle_width = max(-1, min(_MAX_SIZE, int(width)))
        self._refresh()

    def childrenCollapsible(self):
        """Return the global default for pane collapse."""
        return self._collapsible

    def setChildrenCollapsible(self, enabled):
        """Choose whether panes may collapse unless individually overridden."""
        self._collapsible = bool(enabled)
        self._refresh()

    def isCollapsible(self, index):
        """Return whether the specified pane can collapse."""
        if not 0 <= index < type(self).count(self):
            return False
        override = self._panes[index].collapsible
        return self._collapsible if override is None else override

    def setCollapsible(self, index, collapse):
        """Override collapsibility for one pane."""
        if 0 <= index < type(self).count(self):
            self._panes[index].collapsible = bool(collapse)
            self._refresh()

    def opaqueResize(self):
        """Return whether dragging immediately resizes panes."""
        return self._opaque

    def setOpaqueResize(self, opaque=True):
        """Choose immediate resizing or a divider preview during drags."""
        self._opaque = bool(opaque)

    def setStretchFactor(self, index, stretch):
        """Set how heavily a pane participates in resizing."""
        widget = type(self).widget(self, index)
        if widget is not None:
            policy = widget.sizePolicy()
            policy.setHorizontalStretch(stretch)
            policy.setVerticalStretch(stretch)
            widget.setSizePolicy(policy)

    def sizes(self):
        """Return the current size of every pane along the splitter axis."""
        return [0 if pane.widget.isHidden() else pane.size for pane in self._panes]

    def setSizes(self, sizes):
        """Set relative sizes, using zero to collapse eligible panes."""
        requests = list(sizes)
        self._sizes_configured = True
        for i, pane in enumerate(self._panes):
            pane.size = max(0, min(_MAX_SIZE, int(requests[i]))) if i < len(requests) else 0
            # A manually hidden child remains hidden when sizing is restored.
            if not pane.widget.isHidden() or pane.collapsed:
                pane.collapsed = pane.size == 0 and type(self).isCollapsible(self, i)
                if not pane.collapsed and pane.widget.isHidden():
                    self._set_pane_visible(pane, True)
        self._refresh(force=True)

    def _set_pane_visible(self, pane, show):
        previous = self._laying_panes
        self._laying_panes = True
        try:
            self._adopt_pending_panes()
            pane.widget._set_visible(show, explicit=False)
        finally:
            self._laying_panes = previous

    def _axis(self, size):
        return size.width() if self._orientation == Qt.Horizontal else size.height()

    def _bounds(self, pane):
        spec = QWidgetItem(pane.widget)._spec(int(self._orientation == Qt.Vertical))
        return spec.minimum, spec.maximum

    def _preferred(self, pane):
        return max(1, QWidgetItem(pane.widget)._spec(int(self._orientation == Qt.Vertical)).hint)

    def _pane_stretch(self, pane):
        policy = pane.widget.sizePolicy()
        return policy.horizontalStretch() if self._orientation == Qt.Horizontal else policy.verticalStretch()

    def _pane_ids(self):
        return [i for i, pane in enumerate(self._panes) if pane.collapsed or not pane.widget.isHidden()]

    def _area(self):
        return type(self).contentsRect(self)

    def _logical_axis(self, point):
        rect = self._area()
        if self._orientation == Qt.Vertical:
            return point.y() - rect.y()
        if type(self).layoutDirection(self) == Qt.RightToLeft:
            return rect.right() - point.x()
        return point.x() - rect.x()

    def _axis_rect(self, start, size):
        rect = self._area()
        horizontal = self._orientation == Qt.Horizontal
        breadth = rect.height() if horizontal else rect.width()
        if horizontal and type(self).layoutDirection(self) == Qt.RightToLeft:
            start = rect.width() - start - size
        return axis_rect(horizontal, start, 0, size, breadth).translated(rect.topLeft())

    def _allocate(self, indices, available, force):
        if not indices:
            return {}
        lower, upper, weights, stretch = {}, {}, {}, {}
        for i in indices:
            pane = self._panes[i]
            lower[i], upper[i] = self._bounds(pane)
            weights[i] = max(1, pane.size)
            stretch[i] = self._pane_stretch(pane)
        total = max(sum(lower.values()), min(available, sum(upper.values())))
        requests = {i: min(upper[i], max(lower[i], self._panes[i].size)) for i in indices}
        if force:
            return _weighted_sizes(total, indices, weights, lower, upper)
        delta = total - sum(requests.values())
        if not delta:
            return requests
        sign = 1 if delta > 0 else -1
        capacity = {i: upper[i] - requests[i] if sign > 0 else requests[i] - lower[i] for i in indices}
        zero = dict.fromkeys(indices, 0)
        stretched = [i for i in indices if stretch[i]]
        for group, priorities in ((stretched, stretch), (indices, weights)):
            eligible = [i for i in group if capacity[i]]
            amount = min(abs(delta), sum(capacity[i] for i in eligible))
            if amount:
                share = _weighted_sizes(amount, eligible, priorities, zero, capacity)
                for i, resize in share.items():
                    requests[i] += sign * resize
                    capacity[i] -= resize
                delta -= sign * amount
        return requests

    def _refresh(self, force=False):
        if self._laying_panes or self._destroying:
            return
        self._laying_panes = True
        try:
            ids = self._pane_ids()
            for i in ids:
                if self._panes[i].collapsed and not type(self).isCollapsible(self, i):
                    self._panes[i].collapsed = False
            active = [i for i in ids if not self._panes[i].collapsed]
            space = self._axis(self._area().size()) - max(0, len(ids) - 1) * type(self).handleWidth(self)
            allocated = self._allocate(active, space, force)
            for i in ids:
                self._panes[i].size = allocated.get(i, 0)
            self._place_panes(ids)
        finally:
            self._laying_panes = False
        type(self).updateGeometry(self)
        self._request_update()

    def _place_panes(self, ids):
        position = 0
        handle_width = type(self).handleWidth(self)
        used = set(ids)
        for i, pane in enumerate(self._panes):
            shown = i in used and i != ids[0]
            if shown:
                overlap = 2 if handle_width < 2 else 0
                pane.handle.setGeometry(self._axis_rect(position - overlap, handle_width + 2 * overlap))
                if overlap:
                    pane.handle.raise_()
                position += handle_width
            if pane.handle.isHidden() == shown:
                pane.handle.setVisible(shown)
            if i not in used:
                continue
            if pane.collapsed:
                if not pane.widget.isHidden():
                    self._set_pane_visible(pane, False)
            else:
                pane.widget.setGeometry(self._axis_rect(position, pane.size))
                if pane.widget.isHidden():
                    self._set_pane_visible(pane, True)
            position += pane.size

    def _handle_position(self, index):
        ids = self._pane_ids()
        if index not in ids:
            return 0
        before = ids[:ids.index(index)]
        return sum(self._panes[i].size for i in before) + len(before) * type(self).handleWidth(self)

    def _shrink(self, indices, distance, sizes, *, collapse):
        for i in indices:
            pane = self._panes[i]
            minimum, _ = self._bounds(pane)
            start = sizes[i]
            if not start:
                continue
            if collapse and type(self).isCollapsible(self, i) and (start - distance) * 2 < minimum:
                sizes[i] = 0
            else:
                sizes[i] = max(minimum, start - distance)
            distance = max(0, distance - (start - sizes[i]))
            if not distance:
                break

    def _plan_move(self, pos, index):
        ids = self._pane_ids()
        if index not in ids or index == ids[0]:
            return 0, {}
        current = self._handle_position(index)
        desired = int(pos) - current
        if not desired:
            return current, {}
        pivot = ids.index(index)
        left, right = list(reversed(ids[:pivot])), ids[pivot:]
        growing, shrinking = (left, right) if desired > 0 else (right, left)
        sizes = {i: self._panes[i].size for i in ids}
        capacity = sum(self._bounds(self._panes[i])[1] - sizes[i] for i in growing)
        distance = min(abs(desired), capacity)
        first = growing[0]
        if not sizes[first]:
            minimum = self._bounds(self._panes[first])[0]
            if distance * 2 < minimum:
                return current, {}
            distance = max(distance, minimum)
        initial = sum(sizes[i] for i in shrinking)
        self._shrink(shrinking, distance, sizes, collapse=True)
        moved = initial - sum(sizes[i] for i in shrinking)
        if moved > capacity:
            sizes = {i: self._panes[i].size for i in ids}
            self._shrink(shrinking, capacity, sizes, collapse=False)
            moved = initial - sum(sizes[i] for i in shrinking)
        extra = moved
        for i in growing:
            minimum, maximum = self._bounds(self._panes[i])
            increase = min(extra, maximum - sizes[i])
            if sizes[i] or increase >= minimum:
                sizes[i] += increase
                extra -= increase
            if not extra:
                break
        if extra:
            return current, {}
        return current + moved * (1 if desired > 0 else -1), sizes

    def closestLegalPosition(self, pos, index):
        """Return the position the given handle can reach."""
        return self._plan_move(pos, index)[0]

    def moveSplitter(self, pos, index):
        """Resize panes to move the handle to its nearest legal position."""
        old = self._handle_position(index)
        position, sizes = self._plan_move(pos, index)
        if not sizes or position == old:
            return
        self._sizes_configured = True
        for i, size in sizes.items():
            pane = self._panes[i]
            pane.size = size
            pane.collapsed = size == 0 and type(self).isCollapsible(self, i)
            if size and pane.widget.isHidden():
                self._set_pane_visible(pane, True)
        self._refresh()
        _signal(self, "splitterMoved").emit(self._handle_position(index), index)

    def _show_preview(self, pos):
        if pos is None:
            if self._preview is not None and not self._preview._deleted:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = _SplitPreview(self)
        size = max(2, type(self).handleWidth(self))
        self._preview.setGeometry(self._axis_rect(pos - size, size))
        self._preview.raise_()
        self._preview.show()

    def saveState(self):
        """Encode splitter settings and pane sizes in the versioned KSP format."""
        width = self._handle_width if self._handle_width >= 0 else 0xFFFFFFFF
        header = _STATE_HEADER.pack(_STATE_MAGIC, self._orientation, self._collapsible,
                                    self._opaque, width, type(self).count(self))
        return header + b"".join(_STATE_SIZE.pack(size) for size in type(self).sizes(self))

    def restoreState(self, state):
        """Restore a compatible KSP state, returning False for malformed data."""
        try:
            data = bytes(state)
            magic, axis, collapsible, opaque, width, count = _STATE_HEADER.unpack_from(data)
            if (magic != _STATE_MAGIC or axis not in (Qt.Horizontal, Qt.Vertical)
                    or collapsible not in (0, 1) or opaque not in (0, 1)
                    or (width > _MAX_SIZE and width != 0xFFFFFFFF)
                    or len(data) != _STATE_HEADER.size + count * _STATE_SIZE.size):
                return False
            sizes = [value for value, in _STATE_SIZE.iter_unpack(data[_STATE_HEADER.size:])]
            if any(value > _MAX_SIZE for value in sizes):
                return False
        except (TypeError, ValueError, OverflowError, StructError):
            return False
        self._orientation = Qt.Orientation(axis)
        self._collapsible = bool(collapsible)
        self._opaque = bool(opaque)
        self._handle_width = -1 if width == 0xFFFFFFFF else width
        for pane in self._panes:
            pane.handle.setOrientation(self._orientation)
        type(self).setSizes(self, sizes)
        return True

    def _hint(self, minimum):
        self._adopt_pending_panes()
        ids = self._pane_ids()
        hints = []
        for i in ids:
            item = QWidgetItem(self._panes[i].widget)
            hints.append(item.minimumSize() if minimum else item.sizeHint())
        horizontal = self._orientation == Qt.Horizontal
        along = sum(self._axis(hint) for hint in hints) + type(self).handleWidth(self) * max(0, len(ids) - 1)
        across = max((hint.height() if horizontal else hint.width() for hint in hints), default=0)
        size = QSize(along, across) if horizontal else QSize(across, along)
        margins = type(self).contentsMargins(self)
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def sizeHint(self):
        """Return the preferred combined pane and divider size."""
        return self._hint(False)

    def minimumSizeHint(self):
        """Return the combined minimum sizes of the panes and dividers."""
        return self._hint(True)

    def refresh(self):
        """Recalculate pane geometry."""
        self._refresh()

    def resizeEvent(self, event):
        """Reallocate space to panes on resize."""
        self._refresh()
        super().resizeEvent(event)

    def showEvent(self, event):
        """Arrange panes when the splitter becomes visible."""
        self._refresh()
        super().showEvent(event)

    def event(self, event):
        """Reflow when pane metrics or the contents rectangle changes."""
        result = super().event(event)
        if hasattr(self, "_panes") and event.type() in (
                QEvent.LayoutDirectionChange, QEvent.ContentsRectChange, QEvent.LayoutRequest, QEvent.StyleChange):
            self._refresh()
        return result

    def eventFilter(self, watched, event):
        """Update the splitter when a pane's visibility or layout changes."""
        if event.type() in (QEvent.Show, QEvent.Hide, QEvent.LayoutRequest):
            self._refresh()
        return super().eventFilter(watched, event)

    def childEvent(self, event):
        """Adopt directly parented panes and remove handles for detached panes."""
        child = event.child()
        pending = self.__dict__.get("_pending_panes")
        if (event.added() and pending is not None and isinstance(child, QWidget)
                and not isinstance(child, (QSplitterHandle, _SplitPreview))
                and not QWidget.isWindow(child)):
            pending[child] = None
            self._layoutChanged()
        if event.removed() and pending is not None and not self._destroying:
            pending.pop(child, None)
            index = type(self).indexOf(self, child)
            if index >= 0 and self._panes[index].widget is child:
                pane = self._panes.pop(index)
                if not child._deleted:
                    child.removeEventFilter(self)
                pane.handle.hide()
                pane.handle.deleteLater()
                self._refresh()
        super().childEvent(event)
