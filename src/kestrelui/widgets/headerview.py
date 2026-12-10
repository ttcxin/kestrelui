"""Sparse section geometry, interaction and state for view headers."""

from bisect import bisect_left, bisect_right
from enum import IntEnum
import json

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import QEvent, QPoint, QRect, QSize, Qt, Signal
from kestrelui.gui import QIcon, QPainter

from ._views_properties import view_property
from .abstractitemview import QAbstractItemView
from .style import KestrelStyle as _KestrelStyle
from .style import QStyle, QStyleOptionHeader
from .style.kestrel._views import HEADER_BASELINE


class _SectionGeometry:
    """Keep default-sized sections implicit, even for very large models."""

    __slots__ = ("count", "default", "slots", "adjustment", "sizes", "hidden")

    def __init__(self, count, default, overrides):
        self.count, self.default = count, default
        self.slots = sorted(overrides)
        self.adjustment = [0]
        self.sizes = overrides
        self.hidden = sorted(slot for slot, size in overrides.items() if size == 0)
        for slot in self.slots:
            self.adjustment.append(self.adjustment[-1] + overrides[slot] - default)

    def size(self, slot):
        return self.sizes.get(slot, self.default) if 0 <= slot < self.count else 0

    def pos(self, slot):
        return slot * self.default + self.adjustment[bisect_left(self.slots, slot)]

    def at(self, point):
        if point < 0 or point >= self.pos(self.count):
            return -1
        if not self.slots:
            return point // self.default
        lo, hi = 0, self.count
        while lo < hi:
            mid = (lo + hi) // 2
            if self.pos(mid + 1) <= point:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def visible(self, slot):
        return slot - bisect_left(self.hidden, slot)

    def slot(self, visible):
        if not self.hidden:
            return visible
        lo, hi = visible, visible + len(self.hidden)
        while lo < hi:
            mid = (lo + hi) // 2
            if mid - bisect_right(self.hidden, mid) < visible:
                lo = mid + 1
            else:
                hi = mid
        return lo


class QHeaderView(QAbstractItemView):
    """Draw and manage horizontal or vertical sections of a model."""

    class ResizeMode(IntEnum):
        """Choose how a section obtains its size."""

        Interactive, Stretch, Fixed, ResizeToContents = range(4)
        Custom = 2

    locals().update(ResizeMode.__members__)
    Custom = Fixed

    sectionResized = Signal(int, int, int)
    sectionMoved = Signal(int, int, int)
    sectionClicked = Signal(int)
    sectionPressed = Signal(int)
    sectionEntered = Signal(int)
    sectionDoubleClicked = Signal(int)
    sectionHandleDoubleClicked = Signal(int)
    sortIndicatorChanged = Signal(int, Qt.SortOrder)
    sectionCountChanged = Signal(int, int)
    geometriesChanged = Signal()

    def __init__(self, orientation, parent=None):
        self._orientation = Qt.Orientation(orientation)
        self._default_size = 100 if orientation == Qt.Horizontal else 28
        self._minimum_size = 16
        self._sizes = {}
        self._modes = {}
        self._mode = self.Interactive
        self._order = None
        self._inverse = None
        self._hidden_sections = set()
        self._stretch_last = False
        self._movable = False
        self._first_movable = True
        self._default_alignment = None
        self._clickable = False
        self._highlight = False
        self._indicator_shown = False
        self._sort_section = 0
        self._sort_order = Qt.DescendingOrder
        self._offset = 0
        self._section_cache = {}
        self._maximum_size = 1048575
        self._resize_precision = 1000
        self._cascade_resize = False
        self._known_count = 0
        self._hot = -1
        self._down = -1
        self._drag_section = -1
        self._drag_start = 0
        self._drag_size = 0
        self._dragged = False
        self._header_links = []
        self._pending_structure = []
        super().__init__(parent)
        type(self).setFrameStyle(self, self.NoFrame)
        type(self).setHorizontalScrollBarPolicy(self, Qt.ScrollBarAlwaysOff)
        type(self).setVerticalScrollBarPolicy(self, Qt.ScrollBarAlwaysOff)
        type(self).setFocusPolicy(self, Qt.NoFocus)


    def maximumSectionSize(self):
        """Return the maximum size of a non-stretch section."""
        return self._maximum_size

    def setMaximumSectionSize(self, size):
        """Limit section sizes, or reset the limit by passing minus one."""
        if size == -1:
            size = 1048575
        if 0 <= size <= 1048575 and size != self._maximum_size:
            self._maximum_size = int(size)
            self._minimum_size = min(self._minimum_size, self._maximum_size)
            self._sections_changed()

    def resizeContentsPrecision(self):
        """Return the number of cells sampled for content-based sizing."""
        return self._resize_precision

    def setResizeContentsPrecision(self, precision):
        """Limit content sampling, with minus one selecting all rows."""
        if precision >= -1 and precision != self._resize_precision:
            self._resize_precision = int(precision)
            self._sections_changed()

    def cascadingSectionResizes(self):
        """Return whether shrinking a section also shrinks succeeding sections."""
        return self._cascade_resize

    def setCascadingSectionResizes(self, enabled):
        """Enable shrinking adjacent interactive sections at the minimum size."""
        self._cascade_resize = bool(enabled)

    def resizeSections(self, mode=None):
        """Recompute section geometry using the supplied temporary resize mode."""
        if mode is None:
            self._sections_changed()
            return
        mode = self.ResizeMode(mode)
        prior, modes = self._mode, self._modes
        self._mode, self._modes = mode, {}
        self._section_cache.clear()
        try:
            geometry = self._section_geometry()
            sizes = {section: geometry.size(type(self).visualIndex(self, section)) for section in range(type(self).count(self))
                     if not type(self).isSectionHidden(self, section)}
        finally:
            self._mode, self._modes = prior, modes
            self._section_cache.clear()
        for section, size in sizes.items():
            type(self).resizeSection(self, section, size)

    def initialize(self):
        """Initialize section state from the active model."""
        type(self).initializeSections(self)

    def initializeSections(self, *args):
        """Initialize model section counts and invalidate cached geometry."""
        if len(args) not in (0, 2):
            raise TypeError("expected no range or a start and end section")
        self._model_structure()

    def headerDataChanged(self, orientation, first, last):
        """Update section measurements for changed labels on this header's axis."""
        if self._orientation == orientation:
            self._sections_changed()

    def sectionsAboutToBeRemoved(self, parent, logicalFirst, logicalLast):
        """Track the range about to be removed so section metadata can shift."""
        self._sections_removing(parent, logicalFirst, logicalLast)

    def sectionsInserted(self, parent, logicalFirst, logicalLast):
        """Apply the model's newly inserted section range."""
        self._model_structure(parent, logicalFirst, logicalLast)

    def updateGeometries(self):
        """Invalidate section geometry and reposition the viewport."""
        super().updateGeometries()
        self._sections_changed()

    def orientation(self):
        """Return the direction in which sections are arranged."""
        return self._orientation

    def count(self):
        """Return the number of logical sections."""
        if self._model is None:
            return 0
        count = _virtual(self._model, 'columnCount') if self._orientation == Qt.Horizontal else _virtual(self._model, 'rowCount')
        return count(type(self).rootIndex(self))

    def setModel(self, model):
        """Set the source of section labels and counts."""
        if model is type(self).model(self):
            return
        for signal, connection in self._header_links:
            if connection:
                signal.disconnect(connection)
        self._header_links.clear()
        self._pending_structure.clear()
        super().setModel(model)
        if model is not None:
            axis = "columns" if self._orientation == Qt.Horizontal else "rows"
            for signal, slot in ((_signal(model, "headerDataChanged"), _class_method(self, "headerDataChanged")),
                                 (getattr(model, axis + "AboutToBeInserted"), self._sections_inserting),
                                 (getattr(model, axis + "AboutToBeRemoved"), _class_method(self, "sectionsAboutToBeRemoved"))):
                self._header_links.append((signal, signal.connect(slot)))

    def _sections_inserting(self, parent, first, last):
        self._pending_structure.append((parent, first, last, 1))

    def _sections_removing(self, parent, first, last):
        self._pending_structure.append((parent, first, last, -1))

    def _shift_sections(self, first, last, delta):
        def moved(logical):
            if delta < 0 and first <= logical <= last:
                return -1
            return logical + delta if logical >= first else logical

        self._sizes = {key: size for logical, size in self._sizes.items() if (key := moved(logical)) >= 0}
        self._modes = {key: mode for logical, mode in self._modes.items() if (key := moved(logical)) >= 0}
        self._hidden_sections = {key for logical in self._hidden_sections if (key := moved(logical)) >= 0}
        if self._order is not None:
            order = [key for logical in self._order if (key := moved(logical)) >= 0]
            if delta > 0:
                position = next((i for i, logical in enumerate(order) if logical == first + delta), len(order))
                order[position:position] = range(first, last + 1)
            self._order = order
            self._number()
        if self._sort_section >= 0:
            self._sort_section = moved(self._sort_section)

    def _header_data_changed(self, orientation, first, last):
        if self._orientation == orientation:
            self._sections_changed()

    def _model_structure(self, *args):
        count = type(self).count(self)
        adjusted = False
        if len(args) == 3 and self._pending_structure and self._pending_structure[-1][:3] == args:
            parent, first, last, direction = self._pending_structure.pop()
            if parent == type(self).rootIndex(self):
                self._shift_sections(first, last, (last - first + 1) * direction)
                adjusted = True
        if count != self._known_count:
            old, self._known_count = self._known_count, count
            self._hidden_sections = {i for i in self._hidden_sections if i < count}
            self._sizes = {i: size for i, size in self._sizes.items() if i < count}
            self._modes = {i: mode for i, mode in self._modes.items() if i < count}
            if self._order is not None and not adjusted:
                self._order = [i for i in self._order if i < count] + list(range(old, count))
                self._number()
            _signal(self, "sectionCountChanged").emit(old, count)
        self._sections_changed()

    def _view_length(self):
        return _class_method(type(self).viewport(self), "width")() if self._orientation == Qt.Horizontal else _class_method(type(self).viewport(self), "height")()

    def _section_geometry(self, length=None):
        if length is None:
            length = self._view_length()
        count = type(self).count(self)
        key = count, length
        if key in self._section_cache:
            return self._section_cache[key]
        default = min(self._maximum_size, max(self._minimum_size, self._default_size))
        overrides = {type(self).visualIndex(self, i): min(self._maximum_size, max(self._minimum_size, size)) for i, size in self._sizes.items()}
        overrides.update((type(self).visualIndex(self, i), 0) for i in self._hidden_sections)
        overrides.pop(-1, None)
        stretch = []
        if self._mode in (self.Stretch, self.ResizeToContents):
            special = range(count)
        else:
            special = self._modes
        for logical in special:
            if logical in self._hidden_sections or not 0 <= logical < count:
                continue
            mode = type(self).sectionResizeMode(self, logical)
            slot = type(self).visualIndex(self, logical)
            if mode == self.Stretch:
                stretch.append(slot)
            elif mode == self.ResizeToContents:
                overrides[slot] = max(self._minimum_size, _virtual(self, "sectionSizeFromContents")(logical).width()
                                      if self._orientation == Qt.Horizontal else
                                      _virtual(self, "sectionSizeFromContents")(logical).height())
        last = count - 1
        while last >= 0 and type(self).logicalIndex(self, last) in self._hidden_sections:
            last -= 1
        if self._stretch_last and last >= 0 and last not in stretch:
            total = count * default + sum(size - default for size in overrides.values())
            overrides[last] = max(overrides.get(last, default), overrides.get(last, default) + length - total)
        if stretch:
            total = count * default + sum(size - default for size in overrides.values())
            fixed = total - sum(overrides.get(slot, default) for slot in stretch)
            target, extra = divmod(max(0, length - fixed), len(stretch))
            for i, slot in enumerate(sorted(stretch)):
                overrides[slot] = max(self._minimum_size, target + (i < extra))
        geometry = _SectionGeometry(count, default, overrides)
        if len(self._section_cache) >= 8:
            self._section_cache.clear()
        self._section_cache[key] = geometry
        return geometry

    def _sections_changed(self):
        if self._destroying:
            return
        self._section_cache.clear()
        _class_method(type(self).viewport(self), "update")()
        _signal(self, "geometriesChanged").emit()

    def _content_ranges(self, size):
        return (0, 0), (0, 0)

    def _apply_viewport_size(self, size):
        pass

    def resizeEvent(self, event):
        """Recompute stretch geometry for the new header length."""
        super().resizeEvent(event)
        if hasattr(self, "_viewport"):
            self._section_cache.clear()
            _class_method(type(self).viewport(self), "update")()

    def showEvent(self, event):
        """Notify the owning view when the header reserves space."""
        super().showEvent(event)
        _signal(self, "geometriesChanged").emit()

    def hideEvent(self, event):
        """Notify the owning view when the header no longer reserves space."""
        super().hideEvent(event)
        _signal(self, "geometriesChanged").emit()

    def sizeHint(self):
        """Return the standard header height and a compact vertical width."""
        natural = QSize(44, 30) if self._orientation == Qt.Vertical else QSize(100, 30)
        if self._qss_context is not None:
            from .style.kestrel._qss_parts import dimensions

            return dimensions(self, self._qss_rule("section"), natural)
        return natural

    def length(self):
        """Return the sum of visible section sizes."""
        geometry = self._section_geometry()
        return geometry.pos(geometry.count)

    def defaultSectionSize(self):
        """Return the default section size."""
        return self._default_size

    def setDefaultSectionSize(self, size):
        """Set the size of sections without individual overrides."""
        size = max(1, int(size))
        if size != self._default_size:
            self._default_size = size
            self._sections_changed()

    def resetDefaultSectionSize(self):
        """Restore the orientation's default section size."""
        type(self).setDefaultSectionSize(self, 100 if self._orientation == Qt.Horizontal else 28)

    def minimumSectionSize(self):
        """Return the minimum non-hidden section size."""
        return self._minimum_size

    def setMinimumSectionSize(self, size):
        """Set the minimum size for visible sections."""
        size = 16 if size == -1 else max(1, int(size))
        if size != self._minimum_size:
            self._minimum_size = size
            self._maximum_size = max(size, self._maximum_size)
            self._sections_changed()

    def sectionSize(self, logicalIndex):
        """Return the current size of a logical section."""
        return self._section_geometry().size(type(self).visualIndex(self, logicalIndex))

    def resizeSection(self, logicalIndex, size):
        """Resize a logical section and report the new effective size."""
        if type(self).visualIndex(self, logicalIndex) < 0:
            return
        old = type(self).sectionSize(self, logicalIndex)
        size = min(self._maximum_size, max(self._minimum_size, int(size)))
        if self._sizes.get(logicalIndex) == size:
            return
        self._sizes[logicalIndex] = size
        self._sections_changed()
        new = type(self).sectionSize(self, logicalIndex)
        if old != new:
            _signal(self, "sectionResized").emit(logicalIndex, old, new)

    def setSectionResizeMode(self, *args):
        """Set the resize mode for all sections or for a logical section."""
        if len(args) == 1:
            self._mode = self.ResizeMode(args[0])
            self._modes.clear()
        elif len(args) == 2:
            section, mode = args
            if section < 0:
                return
            self._modes[section] = self.ResizeMode(mode)
        else:
            raise TypeError("setSectionResizeMode expects a mode or section and mode")
        self._sections_changed()

    def sectionResizeMode(self, logicalIndex):
        """Return the resize mode applying to a logical section."""
        return self._modes.get(logicalIndex, self._mode)

    def sectionSizeFromContents(self, logicalIndex):
        """Measure the header label and any available cell size hints."""
        model = self._model
        text = _virtual(model, "headerData")(logicalIndex, self._orientation) if model is not None else None
        label = type(self).fontMetrics(self).horizontalAdvance("" if text is None else str(text)) + 24
        view = type(self).parentWidget(self)
        content = getattr(view, "_header_content_size", None)
        measured = content(self._orientation, logicalIndex) if content else 0
        natural = (QSize(max(label, measured), 30) if self._orientation == Qt.Horizontal else
                   QSize(label, max(28, measured)))
        if self._qss_context is not None:
            from .style.kestrel._qss_parts import dimensions

            return dimensions(self, self._qss_rule("section"), natural)
        return natural

    stretchLastSection, setStretchLastSection = view_property("stretchLastSection", "_stretch_last", bool, "_sections_changed")
    sectionsMovable, setSectionsMovable = view_property("sectionsMovable", "_movable", bool)
    isFirstSectionMovable, setFirstSectionMovable = view_property(
        "isFirstSectionMovable", "_first_movable", bool)
    sectionsClickable, setSectionsClickable = view_property("sectionsClickable", "_clickable", bool)
    highlightSections, setHighlightSections = view_property("highlightSections", "_highlight", bool, "_sections_changed")
    isSortIndicatorShown, setSortIndicatorShown = view_property(
        "isSortIndicatorShown", "_indicator_shown", bool, "_sections_changed")

    def _number(self):
        self._inverse = {key: pos for pos, key in enumerate(self._order)} if self._order is not None else None

    def visualIndex(self, logicalIndex):
        """Return the current visual position of a logical section."""
        if 0 <= logicalIndex < type(self).count(self):
            return logicalIndex if self._inverse is None else self._inverse.get(logicalIndex, -1)
        return -1

    def logicalIndex(self, visualIndex):
        """Return the logical section at a visual position."""
        if 0 <= visualIndex < type(self).count(self):
            return visualIndex if self._order is None else self._order[visualIndex]
        return -1

    def moveSection(self, from_, to):
        """Move a section between visual positions without changing logical indexes."""
        if not (0 <= from_ < type(self).count(self) and 0 <= to < type(self).count(self)) or from_ == to:
            return
        if self._order is None:
            self._order = list(range(type(self).count(self)))
        logical = self._order.pop(from_)
        self._order.insert(to, logical)
        self._number()
        self._sections_changed()
        _signal(self, "sectionMoved").emit(logical, from_, to)

    def swapSections(self, first, second):
        """Exchange the sections at two visual positions."""
        if first == second or not (0 <= first < type(self).count(self) and 0 <= second < type(self).count(self)):
            return
        if self._order is None:
            self._order = list(range(type(self).count(self)))
        a, b = self._order[first], self._order[second]
        self._order[first], self._order[second] = b, a
        self._number()
        self._sections_changed()
        _signal(self, "sectionMoved").emit(a, first, second)
        _signal(self, "sectionMoved").emit(b, second, first)

    def defaultAlignment(self):
        """Return the alignment used for header labels without a model role."""
        return self._default_alignment if self._default_alignment is not None else Qt.AlignCenter

    def setDefaultAlignment(self, alignment):
        """Set the default header label alignment and repaint the viewport."""
        self._default_alignment = Qt.AlignmentFlag(alignment)
        _class_method(type(self).viewport(self), "update")()

    def stretchSectionCount(self):
        """Return the number of sections configured for stretch resizing."""
        return sum(type(self).sectionResizeMode(self, section) == self.Stretch for section in range(type(self).count(self)))

    def sectionSizeHint(self, section):
        """Return the preferred extent of a visible section."""
        if not 0 <= section < type(self).count(self) or type(self).isSectionHidden(self, section):
            return 0 if 0 <= section < type(self).count(self) else -1
        size = type(self).sectionSizeFromContents(self, section)
        extent = size.width() if self._orientation == Qt.Horizontal else size.height()
        return max(self._minimum_size, extent)

    def updateSection(self, logicalIndex):
        """Schedule a repaint of an individual header section."""
        pos, extent = type(self).sectionViewportPosition(self, logicalIndex), type(self).sectionSize(self, logicalIndex)
        if extent:
            viewport = type(self).viewport(self)
            rect = (QRect(pos, 0, extent, type(viewport).height(viewport)) if self._orientation == Qt.Horizontal
                    else QRect(0, pos, type(viewport).width(viewport), extent))
            type(viewport).update(viewport, rect)

    def sectionsMoved(self):
        """Return whether any section is in a different visual position."""
        return self._order is not None and any(i != logical for i, logical in enumerate(self._order))

    def setSectionHidden(self, logicalIndex, hide):
        """Show or hide a logical section."""
        if 0 <= logicalIndex < type(self).count(self) and bool(hide) != (logicalIndex in self._hidden_sections):
            if hide:
                self._hidden_sections.add(logicalIndex)
            else:
                self._hidden_sections.discard(logicalIndex)
            self._sections_changed()

    def hideSection(self, logicalIndex):
        """Hide the given logical section."""
        type(self).setSectionHidden(self, logicalIndex, True)

    def showSection(self, logicalIndex):
        """Show the given logical section."""
        type(self).setSectionHidden(self, logicalIndex, False)

    def isSectionHidden(self, logicalIndex):
        """Return whether the section is explicitly hidden."""
        return logicalIndex in self._hidden_sections

    def hiddenSectionCount(self):
        """Return the number of hidden sections."""
        return len(self._hidden_sections)

    def sectionsHidden(self):
        """Return whether there are hidden sections."""
        return bool(self._hidden_sections)

    def sectionPosition(self, logicalIndex):
        """Return the section's position in the header contents."""
        slot = type(self).visualIndex(self, logicalIndex)
        return self._section_geometry().pos(slot) if slot >= 0 and logicalIndex not in self._hidden_sections else -1

    def sectionViewportPosition(self, logicalIndex):
        """Return the visible coordinate of a section after scrolling."""
        position = type(self).sectionPosition(self, logicalIndex)
        if position < 0:
            return -1
        position -= self._offset
        if self._orientation == Qt.Horizontal and type(self).layoutDirection(self) == Qt.RightToLeft:
            return self._view_length() - position - type(self).sectionSize(self, logicalIndex)
        return position

    def _point(self, args):
        if len(args) == 2:
            args = (QPoint(*args),)
        value = args[0]
        if isinstance(value, QPoint):
            value = value.x() if self._orientation == Qt.Horizontal else value.y()
        if self._orientation == Qt.Horizontal and type(self).layoutDirection(self) == Qt.RightToLeft:
            value = _class_method(type(self).viewport(self), "width")() - value - 1
        return value

    def visualIndexAt(self, *position):
        """Find the visual section at the given viewport coordinate."""
        return self._section_geometry().at(self._point(position) + self._offset)

    def logicalIndexAt(self, *position):
        """Find the logical section at the given viewport coordinate."""
        return type(self).logicalIndex(self, type(self).visualIndexAt(self, *position))

    def offset(self):
        """Return the pixel offset from the first section."""
        return self._offset

    def setOffset(self, offset):
        """Set the pixel offset for header scrolling."""
        self._set_offset(offset, True)

    def _set_offset(self, offset, repaint):
        if self._offset != offset:
            self._offset = offset
            if repaint:
                _class_method(type(self).viewport(self), "update")()

    def setOffsetToSectionPosition(self, visualSectionNumber):
        """Align a section's start to the header viewport."""
        type(self).setOffset(self, self._section_geometry().pos(visualSectionNumber))

    def setOffsetToLastSection(self):
        """Align the end of the last section with the viewport."""
        type(self).setOffset(self, max(0, type(self).length(self) - self._view_length()))

    def sortIndicatorSection(self):
        """Return the logical section receiving the sort indicator."""
        return self._sort_section

    def sortIndicatorOrder(self):
        """Return the indicated sort direction."""
        return self._sort_order

    def setSortIndicator(self, logicalIndex, order):
        """Position the sort indicator and notify on a change."""
        order = Qt.SortOrder(order)
        if (self._sort_section, self._sort_order) != (logicalIndex, order):
            self._sort_section, self._sort_order = logicalIndex, order
            _class_method(type(self).viewport(self), "update")()
            _signal(self, "sortIndicatorChanged").emit(logicalIndex, order)

    def saveState(self):
        """Serialize the section order, sizes, modes, visibility and sort state."""
        state = [1, int(self._orientation), type(self).count(self), self._default_size, self._minimum_size,
                 self._sizes, self._modes, int(self._mode), self._order, sorted(self._hidden_sections),
                 self._stretch_last, self._sort_section, int(self._sort_order), self._indicator_shown,
                 self._movable, self._clickable, self._highlight]
        return b"KHV" + json.dumps(state, separators=(",", ":")).encode("ascii")

    def restoreState(self, state):
        """Restore a compatible saved state, rejecting invalid input atomically."""
        try:
            state = bytes(state)
            if not state.startswith(b"KHV"):
                return False
            (version, orientation, count, default, minimum, sizes, modes, mode, order,
             hidden, stretch, section, sort, shown, movable, clickable, highlight) = json.loads(state[3:])
            if version != 1 or orientation != self._orientation or count != type(self).count(self):
                return False
            if order is not None and sorted(order) != list(range(count)):
                return False
            sizes = {int(key): int(value) for key, value in sizes.items()}
            modes = {int(key): self.ResizeMode(value) for key, value in modes.items()}
            hidden = set(hidden)
            mode, sort = self.ResizeMode(mode), Qt.SortOrder(sort)
            if (not isinstance(default, int) or not isinstance(minimum, int) or default < 1 or minimum < 1
                    or not isinstance(section, int) or any(not 0 <= key < count for key in sizes.keys() | hidden)
                    or any(value < 1 for value in sizes.values())):
                return False
        except (TypeError, ValueError, AttributeError, OverflowError):
            return False
        self._default_size, self._minimum_size = default, minimum
        self._sizes, self._modes, self._mode, self._order, self._hidden_sections = sizes, modes, mode, order, hidden
        self._stretch_last, self._indicator_shown = bool(stretch), bool(shown)
        self._movable, self._clickable, self._highlight = bool(movable), bool(clickable), bool(highlight)
        self._number()
        self._sections_changed()
        type(self).setSortIndicator(self, section, sort)
        return True

    def _edge(self, point):
        geometry = self._section_geometry()
        coordinate = self._point((point,)) + self._offset
        slot = geometry.at(coordinate - 3)
        if slot >= 0 and abs(geometry.pos(slot + 1) - coordinate) <= 3:
            logical = type(self).logicalIndex(self, slot)
            if type(self).sectionResizeMode(self, logical) == self.Interactive:
                return logical
        return -1

    def viewportEvent(self, event):
        """Paint and handle header-local pointer interactions."""
        kind = event.type()
        if kind == QEvent.Paint:
            self._paint_header(event)
            return True
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self._down = type(self).logicalIndexAt(self, event.pos())
            self._drag_section = self._edge(event.pos())
            self._drag_start = self._point((event.pos(),))
            self._drag_size = type(self).sectionSize(self, self._drag_section)
            self._dragged = False
            if self._clickable and self._down >= 0 and self._drag_section < 0:
                _signal(self, "sectionPressed").emit(self._down)
            _class_method(type(self).viewport(self), "update")()
            return True
        if kind == QEvent.MouseMove:
            index = type(self).logicalIndexAt(self, event.pos())
            if index != self._hot:
                self._hot = index
                if index >= 0:
                    _signal(self, "sectionEntered").emit(index)
            delta = self._point((event.pos(),)) - self._drag_start
            if event.buttons() & Qt.LeftButton:
                if self._drag_section >= 0:
                    size = self._drag_size + delta
                    type(self).resizeSection(self, self._drag_section, size)
                    if self._cascade_resize and size < self._minimum_size:
                        slot = type(self).visualIndex(self, self._drag_section) + 1
                        if slot < type(self).count(self):
                            section = type(self).logicalIndex(self, slot)
                            type(self).resizeSection(self, section, type(self).sectionSize(self, section) + size - self._minimum_size)
                    self._dragged |= delta != 0
                elif (self._movable and self._down >= 0 and index >= 0 and abs(delta) >= 8
                      and (self._first_movable or self._down and index)):
                    type(self).moveSection(self, type(self).visualIndex(self, self._down), type(self).visualIndex(self, index))
                    self._dragged = True
            _class_method(type(self).viewport(self), "update")()
            return True
        if kind == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            index = type(self).logicalIndexAt(self, event.pos())
            if self._clickable and index >= 0 and index == self._down and not self._dragged and self._drag_section < 0:
                if self._indicator_shown:
                    if index == self._sort_section:
                        order = Qt.AscendingOrder if self._sort_order == Qt.DescendingOrder else Qt.DescendingOrder
                    else:
                        order = _virtual(self._model, "headerData")(index, self._orientation, Qt.InitialSortOrderRole)
                        order = Qt.AscendingOrder if order is None else order
                    type(self).setSortIndicator(self, index, order)
                _signal(self, "sectionClicked").emit(index)
            self._down = self._drag_section = -1
            _class_method(type(self).viewport(self), "update")()
            return True
        if kind == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
            edge = self._edge(event.pos())
            index = type(self).logicalIndexAt(self, event.pos())
            if edge >= 0:
                _signal(self, "sectionHandleDoubleClicked").emit(edge)
                hint = _virtual(self, "sectionSizeFromContents")(edge)
                type(self).resizeSection(self, edge, hint.width() if self._orientation == Qt.Horizontal else hint.height())
            elif index >= 0 and self._clickable:
                _signal(self, "sectionDoubleClicked").emit(index)
            return True
        if kind == QEvent.Leave:
            self._hot = -1
            _class_method(type(self).viewport(self), "update")()
        return QAbstractItemView.viewportEvent(self, event)

    def initStyleOption(self, option):
        """Populate the common style fields for this header's sections."""
        option.initFrom(self)
        option.orientation = self._orientation

    def paintSection(self, painter, rect, logicalIndex):
        """Paint a visible section using its model data and view state."""
        self._paint_section(painter, rect, logicalIndex)

    def _paint_section(self, painter, rect, logicalIndex, option=None):
        if not rect.isValid() or not 0 <= logicalIndex < type(self).count(self):
            return
        if option is None:
            option = QStyleOptionHeader()
        type(self).initStyleOption(self, option)
        option.rect = rect
        logical = logicalIndex
        slot = type(self).visualIndex(self, logical)
        geometry = self._section_geometry()
        straight = self._orientation == Qt.Horizontal
        first_visible = geometry.slot(0)
        last_visible = geometry.slot(geometry.visible(geometry.count) - 1)
        option.section = logical
        text = _virtual(self._model, "headerData")(logical, self._orientation)
        option.text = "" if text is None else str(text)
        icon = _virtual(self._model, "headerData")(logical, self._orientation, Qt.DecorationRole)
        option.icon = icon if isinstance(icon, QIcon) else QIcon()
        align = _virtual(self._model, "headerData")(logical, self._orientation, Qt.TextAlignmentRole)
        option.textAlignment = (Qt.AlignLeft if self._default_alignment is None else self._default_alignment
                                ) if align is None else Qt.AlignmentFlag(align)
        option.sortIndicator = option.SortIndicator.None_
        if self._indicator_shown and logical == self._sort_section:
            option.sortIndicator = (option.SortIndicator.SortUp if self._sort_order == Qt.AscendingOrder
                                    else option.SortIndicator.SortDown)
        option.position = (option.SectionPosition.OnlyOneSection if first_visible == last_visible else
                           option.SectionPosition.Beginning if slot == first_visible else
                           option.SectionPosition.End if slot == last_visible else
                           option.SectionPosition.Middle)
        option.selectedPosition = option.SelectedPosition.NotAdjacent
        option.state &= QStyle.State_Enabled
        if _virtual(self._model, "headerData")(logical, self._orientation, Qt.CheckStateRole) == Qt.Checked:
            option.state |= QStyle.State_On
        if self._hot == logical:
            option.state |= QStyle.State_MouseOver
        if self._down == logical:
            option.state |= QStyle.State_Sunken
        view = type(self).parentWidget(self)
        selection = type(view).selectionModel(view) if isinstance(view, QAbstractItemView) else None
        if self._highlight and selection is not None:
            intersects = _class_method(selection, 'columnIntersectsSelection') if straight else _class_method(selection, 'rowIntersectsSelection')
            if intersects(logical, type(self).rootIndex(self)):
                option.state |= QStyle.State_Selected
            visible = geometry.visible(slot)
            previous = (slot != first_visible and
                        intersects(type(self).logicalIndex(self, geometry.slot(visible - 1)), type(self).rootIndex(self)))
            following = (slot != last_visible and
                         intersects(type(self).logicalIndex(self, geometry.slot(visible + 1)), type(self).rootIndex(self)))
            option.selectedPosition = option.SelectedPosition(int(following) + 2 * int(previous))
        _virtual(type(self).style(self), "drawControl")(QStyle.CE_Header, option, painter, self)

    def _paint_header(self, event):
        option = QStyleOptionHeader()
        type(self).initStyleOption(self, option)
        straight = self._orientation == Qt.Horizontal
        viewport = type(self).viewport(self)
        rect = type(viewport).rect(viewport)
        geometry = self._section_geometry()
        # A custom style or paintSection override may retain the supplied values.
        style = type(self).style(self)
        attributes = vars(self)
        reuse_section = (type(self) is QHeaderView and "paintSection" not in attributes
                         and "initStyleOption" not in attributes and type(style) is _KestrelStyle
                         and "drawControl" not in vars(style))
        section_option = QStyleOptionHeader() if reuse_section else None
        with QPainter(viewport) as painter:
            option.rect = event.rect()
            _virtual(type(self).style(self), "drawControl")(QStyle.CE_HeaderEmptyArea, option, painter, self)
            damage = option.rect
            if straight and type(self).layoutDirection(self) == Qt.RightToLeft:
                damage = self._rtl_rect(damage, rect.width())
            first = damage.left() if straight else damage.top()
            slot = geometry.at(max(0, first + self._offset))
            if slot >= 0:
                while slot < geometry.count:
                    start, size = geometry.pos(slot) - self._offset, geometry.size(slot)
                    if start >= (rect.width() if straight else rect.height()):
                        break
                    if size:
                        logical = type(self).logicalIndex(self, slot)
                        option.rect = (self._rtl_rect(QRect(start, 0, size, rect.height()), rect.width())
                                       if straight else QRect(0, start, rect.width(), size))
                        if section_option is None:
                            _virtual(self, "paintSection")(painter, option.rect, logical)
                        else:
                            self._paint_section(painter, option.rect, logical, section_option)
                    slot += 1
            if straight:
                option.rect = rect
                _virtual(type(self).style(self), "drawPrimitive")(HEADER_BASELINE, option, painter, self)
