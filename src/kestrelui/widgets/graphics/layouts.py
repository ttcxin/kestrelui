"""Graphics widgets, embedded widgets, and floating-point scene layouts."""

from dataclasses import dataclass
from itertools import count as _count

from kestrelui.core._dispatch import _signal, _virtual
from kestrelui.core import QCoreApplication as _QCoreApplication
from kestrelui.core import QEvent, QObject, QPoint, QPointF, QRect as _QRect, QRectF, QSizeF, Qt, Signal
from kestrelui.gui import QFont as _QFont, QKeySequence as _QKeySequence, QPalette as _QPalette
from kestrelui.gui.events import QActionEvent as _QActionEvent, QCloseEvent as _QCloseEvent, QEnterEvent, QFocusEvent, QMouseEvent

from .._layoutengine import ItemSpec, distribute
from ..sizepolicy import QSizePolicy
from ..widget import QWidget
from .effects import _paint_with_opacity
from .events import QGraphicsSceneMoveEvent, QGraphicsSceneResizeEvent
from .item import QGraphicsObject


_MAX_SIZE = 16777215
_HINTS = (Qt.MinimumSize, Qt.PreferredSize, Qt.MaximumSize)
_MOUSE = {
    QEvent.GraphicsSceneMousePress: QEvent.MouseButtonPress,
    QEvent.GraphicsSceneMouseRelease: QEvent.MouseButtonRelease,
    QEvent.GraphicsSceneMouseDoubleClick: QEvent.MouseButtonDblClick,
    QEvent.GraphicsSceneMouseMove: QEvent.MouseMove,
}


def _size(args):
    return QSizeF(*args)


def _margined(rect, margins):
    left, top, right, bottom = margins
    return rect.adjusted(left, top, -right, -bottom)


def _dimensions(size):
    return size.width(), size.height()


def _measure(item, axis, stretch=0):
    sizes = tuple(_dimensions(item.effectiveSizeHint(hint))[axis] for hint in _HINTS)
    policy = item.sizePolicy()
    p = (policy.horizontalPolicy(), policy.verticalPolicy())[axis]
    stretch = stretch or (policy.horizontalStretch(), policy.verticalStretch())[axis]
    low, preferred, high = sizes
    if not p & QSizePolicy.ShrinkFlag:
        low = preferred
    if not p & QSizePolicy.GrowFlag:
        high = preferred
    return ItemSpec(low, preferred, high, stretch, bool(p & QSizePolicy.GrowFlag),
                    bool(p & QSizePolicy.ExpandFlag), bool(p & QSizePolicy.ShrinkFlag))


def _distribute(specs, extent, spacing):
    # Reuse the widget allocator with subpixel units for floating geometry.
    factor = 1024
    integer_specs = [
        ItemSpec(round(spec.minimum * factor), round(spec.hint * factor),
                 round(spec.maximum * factor), spec.stretch, spec.grow, spec.expand, spec.shrink)
        for spec in specs
    ]
    return [(start / factor, size / factor) for start, size in
            distribute(integer_specs, round(extent * factor), round(spacing * factor))]


def _aligned(item, rect, alignment):
    w, h = rect.width(), rect.height()
    dx = dy = 0.
    hp, vp = _measure(item, 0), _measure(item, 1)
    if alignment & Qt.AlignHorizontal_Mask:
        w = min(w, hp.hint)
    if alignment & Qt.AlignVertical_Mask:
        h = min(h, vp.hint)
    w = min(hp.maximum, max(hp.minimum, w))
    h = min(vp.maximum, max(vp.minimum, h))
    if alignment & Qt.AlignRight:
        dx = rect.width() - w
    elif alignment & Qt.AlignHCenter:
        dx = (rect.width() - w) / 2
    if alignment & Qt.AlignBottom:
        dy = rect.height() - h
    elif alignment & Qt.AlignVCenter:
        dy = (rect.height() - h) / 2
    return QRectF(rect.x() + dx, rect.y() + dy, w, h)


class QGraphicsLayoutItem:
    """Participate in a Graphics View layout with floating-point sizes."""

    def __init__(self, parent=None, isLayout=False):
        self._parent_layout_item = parent
        self._is_layout = bool(isLayout)
        self._layout_owned = False
        self._layout_graphics_item = None
        self._layout_geometry = QRectF()
        self._layout_policy = QSizePolicy()
        self._layout_hints = {}
        self._hint_cache = {}

    def isLayout(self):
        """Return whether this layout item is itself a layout."""
        return self._is_layout

    def ownedByLayout(self):
        """Return whether the parent layout owns this item."""
        return self._layout_owned

    def setOwnedByLayout(self, owned):
        """Set the ownership flag used when removing layout items."""
        self._layout_owned = bool(owned)

    def parentLayoutItem(self):
        """Return the layout or graphics widget that manages this item."""
        return self._parent_layout_item

    def setParentLayoutItem(self, parent):
        """Set the layout-item parent."""
        self._parent_layout_item = parent

    def graphicsItem(self):
        """Return the graphics item represented by this layout item."""
        return self._layout_graphics_item

    def setGraphicsItem(self, item):
        """Associate this layout item with a graphics item."""
        self._layout_graphics_item = item

    def sizePolicy(self):
        """Return a copy of the layout's sizing policy for this item."""
        return QSizePolicy(self._layout_policy)

    def setSizePolicy(self, *args):
        """Set this item's sizing policy on both axes."""
        self._layout_policy = QSizePolicy(*args)
        _virtual(self, "updateGeometry")()

    def sizeHint(self, which, constraint=None):
        """Return an unmodified size hint for subclasses to specialize."""
        if which == Qt.MaximumSize:
            return QSizeF(_MAX_SIZE, _MAX_SIZE)
        return QSizeF(0, 0)

    def effectiveSizeHint(self, which, constraint=None):
        """Return a constrained size after resolving explicit and virtual hints."""
        constraint = QSizeF() if constraint is None else QSizeF(constraint)

        def resolve(hint, fallback):
            raw = _virtual(self, "sizeHint")(hint, constraint)
            explicit = self._layout_hints.get(hint, QSizeF())
            return tuple(value if value >= 0 else result if result >= 0 else fallback
                         for value, result in zip(_dimensions(explicit), _dimensions(raw)))

        if which not in _HINTS:
            return QSizeF(_virtual(self, "sizeHint")(which, constraint))
        key = _dimensions(constraint)
        if key not in self._hint_cache:
            raw = [resolve(hint, fallback) for hint, fallback in zip(_HINTS, (0, 0, _MAX_SIZE))]
            explicit = [_dimensions(self._layout_hints.get(hint, QSizeF())) for hint in _HINTS]
            resolved = []
            for (lo, pref, hi), (user_min, user_pref, user_max) in zip(zip(*raw), zip(*explicit)):
                if user_max >= 0:
                    lo = min(lo, user_max)
                if user_min >= 0:
                    hi = max(lo, hi)
                if user_pref >= 0:
                    if user_min < 0:
                        lo = min(lo, pref)
                    if user_max < 0:
                        hi = max(hi, pref)
                hi = max(lo, hi)
                resolved.append((lo, min(hi, max(lo, pref)), hi))
            # Keep the last constraint only. A continuously resizing view
            # should not accumulate a cache entry for every pixel width.
            self._hint_cache = {key: tuple(zip(*resolved))}
        chosen = self._hint_cache[key][int(which)]
        return QSizeF(*(limit if limit >= 0 else value
                        for limit, value in zip(_dimensions(constraint), chosen)))

    def _set_hint(self, hint, *args):
        size = _size(args)
        if self._layout_hints.get(hint) != size:
            self._layout_hints[hint] = size
            _virtual(self, "updateGeometry")()

    def setMinimumSize(self, *args):
        """Set the explicit minimum size."""
        self._set_hint(Qt.MinimumSize, *args)

    def setPreferredSize(self, *args):
        """Set the explicit preferred size."""
        self._set_hint(Qt.PreferredSize, *args)

    def setMaximumSize(self, *args):
        """Set the explicit maximum size."""
        self._set_hint(Qt.MaximumSize, *args)

    def minimumSize(self):
        """Return the resolved minimum size."""
        return type(self).effectiveSizeHint(self, Qt.MinimumSize)

    def preferredSize(self):
        """Return the resolved preferred size."""
        return type(self).effectiveSizeHint(self, Qt.PreferredSize)

    def maximumSize(self):
        """Return the resolved maximum size."""
        return type(self).effectiveSizeHint(self, Qt.MaximumSize)

    def updateGeometry(self):
        """Invalidate the parent layout after a size-hint change."""
        self._hint_cache.clear()
        parent = self._parent_layout_item
        if parent is not None:
            parent.invalidate() if parent.isLayout() else parent.updateGeometry()

    def setGeometry(self, rect):
        """Record the rectangle allocated by the parent layout."""
        rect = QRectF(rect)
        size = rect.size().expandedTo(type(self).minimumSize(self)).boundedTo(type(self).maximumSize(self))
        self._layout_geometry = QRectF(rect.topLeft(), size)

    def geometry(self):
        """Return the rectangle allocated by the parent."""
        return QRectF(self._layout_geometry)

    def getContentsMargins(self):
        """Return the four layout item margins as a tuple."""
        return 0., 0., 0., 0.

    def contentsRect(self):
        """Return the allocated rectangle after excluding margins."""
        return _margined(type(self).geometry(self), type(self).getContentsMargins(self))


def _size_components():
    for label, hint in zip(("Minimum", "Preferred", "Maximum"), _HINTS):
        for axis, suffix in enumerate(("Width", "Height")):
            getter = label.lower() + suffix
            setter = "set" + label + suffix

            def get(self, which=hint, component=axis):
                return _dimensions(self.effectiveSizeHint(which))[component]

            def set_(self, value, which=hint, component=axis):
                size = list(_dimensions(self._layout_hints.get(which, QSizeF())))
                size[component] = value
                self._set_hint(which, *size)

            get.__doc__ = f"Return the effective {label.lower()} {suffix.lower()}."
            set_.__doc__ = f"Set the explicit {label.lower()} {suffix.lower()}."
            setattr(QGraphicsLayoutItem, getter, get)
            setattr(QGraphicsLayoutItem, setter, set_)


_size_components()


class QGraphicsLayout(QGraphicsLayoutItem):
    """Base class for arranging graphics layout items."""

    def __init__(self, parent=None):
        super().__init__(None, True)
        self._layout_policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._margins = (0., 0., 0., 0.)
        self._activated = False
        if parent is not None and not parent.isLayout():
            parent.setLayout(self)
        else:
            type(self).setParentLayoutItem(self, parent)

    def setContentsMargins(self, left, top, right, bottom):
        """Reserve layout margins along each edge."""
        self._margins = tuple(max(0., float(value)) for value in (left, top, right, bottom))
        _virtual(self, "invalidate")()

    def getContentsMargins(self):
        """Return left, top, right, and bottom layout margins."""
        return self._margins

    def count(self):
        """Return the number of managed items."""
        raise NotImplementedError

    def itemAt(self, index):
        """Return a managed item by index or None."""
        raise NotImplementedError

    def removeAt(self, index):
        """Remove the indexed item from this layout."""
        raise NotImplementedError

    def invalidate(self):
        """Mark this layout dirty and arrange it on the next activation."""
        self._activated = False
        _virtual(self, "updateGeometry")()

    def isActivated(self):
        """Return whether geometry has been calculated since invalidation."""
        return self._activated

    def activate(self):
        """Recalculate geometry if it was invalidated."""
        if not self._activated:
            parent = type(self).parentLayoutItem(self)
            rect = parent.contentsRect() if parent is not None and not parent.isLayout() else type(self).geometry(self)
            _virtual(self, "setGeometry")(rect)

    def setGeometry(self, rect):
        """Apply the layout's allocated rectangle and arrange its contents."""
        super().setGeometry(rect)
        self._activated = True
        self._arrange(type(self).contentsRect(self))

    def _arrange(self, rect):
        pass

    def _owner_widget(self):
        parent = type(self).parentLayoutItem(self)
        while parent is not None and parent.isLayout():
            parent = parent.parentLayoutItem()
        return parent

    def _reparent_children(self):
        owner = self._owner_widget()
        if owner is None:
            return
        for index in range(_virtual(self, "count")()):
            item = _virtual(self, "itemAt")(index)
            if item.isLayout():
                item._reparent_children()
            elif item.graphicsItem() is not None:
                item.graphicsItem().setParentItem(owner)

    def addChildLayoutItem(self, item):
        """Transfer a child from its previous layout and adopt its graphics item."""
        current = item.parentLayoutItem()
        if current is not None and current is not self and current.isLayout():
            for index in range(current.count()):
                if current.itemAt(index) is item:
                    current.removeAt(index)
                    break
        item.setParentLayoutItem(self)
        if item.isLayout():
            item._reparent_children()
        elif item.graphicsItem() is not None and self._owner_widget() is not None:
            item.graphicsItem().setParentItem(self._owner_widget())


@dataclass
class _LinearEntry:
    item: object
    stretch: int = 0
    spacing: float | None = None
    alignment: Qt.Alignment = Qt.Alignment(0)


class QGraphicsLinearLayout(QGraphicsLayout):
    """Arrange items along one axis with stretch, spacing, and alignment."""

    def __init__(self, orientation=Qt.Horizontal, parent=None):
        if isinstance(orientation, QGraphicsLayoutItem) or orientation is None:
            parent, orientation = orientation, Qt.Horizontal
        self._entries = []
        self._orientation = Qt.Orientation(orientation)
        self._spacing = 8.
        super().__init__(parent)

    def orientation(self):
        """Return the direction in which the items are laid out."""
        return self._orientation

    def setOrientation(self, orientation):
        """Change the layout's direction."""
        self._orientation = Qt.Orientation(orientation)
        _virtual(self, "invalidate")()

    def count(self):
        """Return the number of managed items, excluding stretch gaps."""
        return sum(entry.item is not None for entry in self._entries)

    def itemAt(self, index):
        """Return a managed item by insertion index."""
        items = [entry.item for entry in self._entries if entry.item is not None]
        return items[index] if 0 <= index < len(items) else None

    def _entry(self, item):
        return next((entry for entry in self._entries if entry.item is item), None)

    def addItem(self, item):
        """Append a layout item."""
        type(self).insertItem(self, -1, item)

    def insertItem(self, index, item):
        """Insert a layout item before the indexed entry; a negative index appends."""
        if item is self:
            return
        if self._entry(item) is not None:
            type(self).removeItem(self, item)
        type(self).addChildLayoutItem(self, item)
        self._entries.insert(len(self._entries) if index < 0 else index, _LinearEntry(item))
        _virtual(self, "invalidate")()

    def addStretch(self, stretch=1):
        """Append a flexible gap with the given stretch weight."""
        type(self).insertStretch(self, -1, stretch)

    def insertStretch(self, index, stretch=1):
        """Insert a flexible gap at the given position."""
        self._entries.insert(len(self._entries) if index < 0 else index,
                             _LinearEntry(None, max(0, int(stretch))))
        _virtual(self, "invalidate")()

    def removeItem(self, item):
        """Remove the item without deleting it."""
        entry = self._entry(item)
        if entry is not None:
            self._entries.remove(entry)
            item.setParentLayoutItem(None)
            _virtual(self, "invalidate")()

    def removeAt(self, index):
        """Remove the managed item at the given index."""
        item = _virtual(self, "itemAt")(index)
        if item is not None:
            type(self).removeItem(self, item)

    def spacing(self):
        """Return the default gap between neighboring entries."""
        return self._spacing

    def setSpacing(self, spacing):
        """Set the default gap in logical pixels."""
        self._spacing = 8. if spacing < 0 else float(spacing)
        _virtual(self, "invalidate")()

    def itemSpacing(self, index):
        """Return the gap following an entry."""
        entry = self._entries[index] if 0 <= index < len(self._entries) else None
        return self._spacing if entry is None or entry.spacing is None else entry.spacing

    def setItemSpacing(self, index, spacing):
        """Override the gap following an entry."""
        if 0 <= index < len(self._entries):
            self._entries[index].spacing = None if spacing < 0 else float(spacing)
            _virtual(self, "invalidate")()

    def stretchFactor(self, item):
        """Return the item's explicit stretch weight."""
        entry = self._entry(item)
        return entry.stretch if entry is not None else 0

    def setStretchFactor(self, item, stretch):
        """Set the item's weight when distributing extra space."""
        entry = self._entry(item)
        if entry is not None:
            entry.stretch = max(0, int(stretch))
            _virtual(self, "invalidate")()

    def alignment(self, item):
        """Return the item's alignment in its allocated cell."""
        entry = self._entry(item)
        return entry.alignment if entry is not None else Qt.Alignment(0)

    def setAlignment(self, item, alignment):
        """Set the item's alignment in its allocated cell."""
        entry = self._entry(item)
        if entry is not None:
            entry.alignment = Qt.Alignment(alignment)
            _virtual(self, "invalidate")()

    def _gaps(self):
        return [type(self).itemSpacing(self, index) if first.item is not None and second.item is not None else 0
                for index, (first, second) in enumerate(zip(self._entries, self._entries[1:]))]

    def sizeHint(self, which, constraint=None):
        """Combine the measured sizes and gaps on the layout's primary axis."""
        index = int(which)
        if which not in _HINTS:
            return super().sizeHint(which, constraint)
        axis = int(self._orientation == Qt.Vertical)
        measure = ("minimum", "hint", "maximum")[index]
        specs = [(entry.item, _measure(entry.item, axis, entry.stretch)) for entry in self._entries
                 if entry.item is not None]
        primary = sum(getattr(spec, measure) for _, spec in specs) + sum(self._gaps())
        cross = [getattr(_measure(item, 1 - axis), measure) for item, _ in specs]
        secondary = max(cross, default=_MAX_SIZE if which == Qt.MaximumSize else 0)
        if which == Qt.MaximumSize and (not self._entries or any(entry.item is None for entry in self._entries)):
            primary = _MAX_SIZE
        w, h = (primary, secondary) if axis == 0 else (secondary, primary)
        l, t, r, b = self._margins
        return QSizeF(min(_MAX_SIZE, w + l + r), min(_MAX_SIZE, h + t + b))

    def _arrange(self, rect):
        axis = int(self._orientation == Qt.Vertical)
        specs = [_measure(entry.item, axis, entry.stretch) if entry.item is not None
                 else ItemSpec(0, 0, _MAX_SIZE, entry.stretch, True, True)
                 for entry in self._entries]
        gaps = self._gaps()
        total = (rect.width(), rect.height())[axis] - sum(gaps)
        offset = 0.
        for index, (entry, (start, length)) in enumerate(zip(self._entries, _distribute(specs, total, 0))):
            if entry.item is not None:
                slot = (QRectF(rect.x() + start + offset, rect.y(), length, rect.height()) if axis == 0 else
                        QRectF(rect.x(), rect.y() + start + offset, rect.width(), length))
                entry.item.setGeometry(_aligned(entry.item, slot, entry.alignment))
            if index < len(gaps):
                offset += gaps[index]


@dataclass
class _GridEntry:
    item: QGraphicsLayoutItem
    row: int
    column: int
    rows: int
    columns: int
    alignment: Qt.Alignment


class QGraphicsGridLayout(QGraphicsLayout):
    """Arrange graphics items in rows and columns with optional spans."""

    def __init__(self, parent=None):
        self._entries = []
        self._spacing = [8., 8.]
        self._gaps = [{}, {}]
        self._tracks = [{}, {}]
        super().__init__(parent)

    def count(self):
        """Return the number of managed items."""
        return len(self._entries)

    def itemAt(self, *args):
        """Return an item by insertion index or grid cell."""
        if len(args) == 1:
            index = args[0]
            return self._entries[index].item if 0 <= index < len(self._entries) else None
        row, col = args
        return next((entry.item for entry in self._entries
                     if entry.row <= row < entry.row + entry.rows
                     and entry.column <= col < entry.column + entry.columns), None)

    def addItem(self, item, row, column, *args, alignment=Qt.Alignment(0), rowSpan=1, columnSpan=1):
        """Place an item at a cell with optional spans and alignment."""
        if len(args) >= 2:
            rowSpan, columnSpan = args[:2]
        if len(args) % 2:
            alignment = args[-1]
        if item is self or row < 0 or column < 0 or rowSpan < 1 or columnSpan < 1:
            return
        type(self).removeItem(self, item)
        type(self).addChildLayoutItem(self, item)
        self._entries.append(_GridEntry(item, row, column, rowSpan, columnSpan, Qt.Alignment(alignment)))
        _virtual(self, "invalidate")()

    def removeItem(self, item):
        """Remove an item without deleting it."""
        for index, entry in enumerate(self._entries):
            if item is entry.item:
                _virtual(self, "removeAt")(index)
                break

    def removeAt(self, index):
        """Remove an item using its insertion index."""
        if 0 <= index < len(self._entries):
            self._entries.pop(index).item.setParentLayoutItem(None)
            _virtual(self, "invalidate")()

    def _track_count(self, axis):
        indices = [entry.column + entry.columns if axis == 0 else entry.row + entry.rows
                   for entry in self._entries]
        return max([*indices, *(index + 1 for index in self._tracks[axis])], default=0)

    def rowCount(self):
        """Return the number of rows including cells covered by spans."""
        return self._track_count(1)

    def columnCount(self):
        """Return the number of columns including cells covered by spans."""
        return self._track_count(0)

    def setSpacing(self, spacing):
        """Set both the horizontal and vertical gap."""
        self._spacing = [float(spacing) if spacing >= 0 else 8.] * 2
        _virtual(self, "invalidate")()

    def horizontalSpacing(self):
        """Return default column spacing."""
        return self._spacing[0]

    def setHorizontalSpacing(self, spacing):
        """Set the default column spacing."""
        self._spacing[0] = float(spacing) if spacing >= 0 else 8.
        _virtual(self, "invalidate")()

    def verticalSpacing(self):
        """Return default row spacing."""
        return self._spacing[1]

    def setVerticalSpacing(self, spacing):
        """Set the default row spacing."""
        self._spacing[1] = float(spacing) if spacing >= 0 else 8.
        _virtual(self, "invalidate")()

    def alignment(self, item):
        """Return an item's explicit alignment."""
        return next((entry.alignment for entry in self._entries if entry.item is item), Qt.Alignment(0))

    def setAlignment(self, item, alignment):
        """Change the alignment of an item in its cells."""
        for entry in self._entries:
            if entry.item is item:
                entry.alignment = Qt.Alignment(alignment)
                _virtual(self, "invalidate")()
                break

    def _sizes(self, axis):
        count = self._track_count(axis)
        sizes = [[0., 0., 0., 0, False, False, False] for _ in range(count)]
        gaps = [self._gaps[axis].get(index, self._spacing[axis]) for index in range(max(0, count - 1))]
        span_for = (lambda entry: (entry.column, entry.columns)) if axis == 0 else (
            lambda entry: (entry.row, entry.rows))
        for entry in sorted(self._entries, key=lambda value: span_for(value)[1]):
            first, length = span_for(entry)
            spec = _measure(entry.item, axis)
            entries = sizes[first:first + length]
            if length == 1:
                for i, value in enumerate((spec.minimum, spec.hint, spec.maximum, spec.stretch,
                                           spec.grow, spec.expand, spec.shrink)):
                    entries[0][i] = max(entries[0][i], value)
            else:
                space = sum(gaps[first:first + length - 1])
                for i, value in enumerate((spec.minimum, spec.hint, spec.maximum)):
                    target = value - space
                    if target <= sum(track[i] for track in entries):
                        continue
                    if i < 2:
                        # A spanning label calls for more total space. Let the
                        # existing flexible tracks satisfy it while preserving
                        # narrow fixed tracks such as adjacent plot axes.
                        specs = [ItemSpec(track[i], track[i], max(track[i], track[2]),
                                          track[3], track[4], track[5]) for track in entries]
                        for track, (_, size) in zip(entries, _distribute(specs, target, 0)):
                            track[i] = max(track[i], size)
                    deficit = max(0., target - sum(track[i] for track in entries))
                    if deficit:
                        for track in entries:
                            track[i] = min(_MAX_SIZE, track[i] + deficit / length)
                for track in entries:
                    for i, value in enumerate((spec.stretch, spec.grow, spec.expand, spec.shrink), 3):
                        track[i] = max(track[i], value)
        for index, config in self._tracks[axis].items():
            track = sizes[index]
            for i, key in enumerate(("minimum", "preferred", "maximum", "stretch")):
                if key in config:
                    if key in ("minimum", "preferred"):
                        track[i] = max(track[i], config[key])
                    else:
                        track[i] = config[key]
            if track[2] == 0 and ("stretch" in config or "minimum" in config or "preferred" in config):
                track[2] = _MAX_SIZE if "maximum" not in config else config["maximum"]
            if track[3]:
                track[4] = True
        return [ItemSpec(row[0], max(row[0], min(max(row[0], row[2]), row[1])),
                         max(row[0], row[2]), *row[3:]) for row in sizes], gaps

    def sizeHint(self, which, constraint=None):
        """Return the sum of row and column sizes and their gaps."""
        if which not in _HINTS:
            return super().sizeHint(which, constraint)
        field = ("minimum", "hint", "maximum")[int(which)]
        axes = [(_MAX_SIZE if which == Qt.MaximumSize and not specs
                 else sum(getattr(track, field) for track in specs) + sum(gaps))
                for specs, gaps in (self._sizes(0), self._sizes(1))]
        l, t, r, b = self._margins
        return QSizeF(min(_MAX_SIZE, axes[0] + l + r), min(_MAX_SIZE, axes[1] + t + b))

    def _arrange(self, rect):
        axes = []
        for axis, length in enumerate((rect.width(), rect.height())):
            specs, gaps = self._sizes(axis)
            position = 0.
            coords = []
            for index, (start, extent) in enumerate(_distribute(specs, length - sum(gaps), 0)):
                coords.append((start + position, start + position + extent))
                if index < len(gaps):
                    position += gaps[index]
            axes.append(coords)
        x, y = axes
        for entry in self._entries:
            l, t = x[entry.column][0], y[entry.row][0]
            r = x[entry.column + entry.columns - 1][1]
            b = y[entry.row + entry.rows - 1][1]
            alignment = entry.alignment
            if not alignment & Qt.AlignHorizontal_Mask:
                alignment |= self._tracks[0].get(entry.column, {}).get("alignment", Qt.Alignment(0))
            if not alignment & Qt.AlignVertical_Mask:
                alignment |= self._tracks[1].get(entry.row, {}).get("alignment", Qt.Alignment(0))
            entry.item.setGeometry(_aligned(entry.item, QRectF(rect.x() + l, rect.y() + t, r-l, b-t), alignment))


def _grid_accessors():
    for axis, track, dimension in ((0, "Column", "Width"), (1, "Row", "Height")):
        for key, suffix, default in (
            ("minimum", "Minimum" + dimension, 0.),
            ("preferred", "Preferred" + dimension, 0.),
            ("maximum", "Maximum" + dimension, _MAX_SIZE),
            ("stretch", "StretchFactor", 0),
            ("alignment", "Alignment", Qt.Alignment(0)),
            ("spacing", "Spacing", None),
        ):
            def get(self, index, a=axis, name=key, fallback=default):
                if name == "spacing":
                    return self._gaps[a].get(index, self._spacing[a])
                return self._tracks[a].get(index, {}).get(name, fallback)

            def set_(self, index, value, a=axis, name=key):
                if index < 0:
                    return
                if name == "spacing":
                    self._gaps[a][index] = self._spacing[a] if value < 0 else float(value)
                else:
                    self._tracks[a].setdefault(index, {})[name] = value
                self.invalidate()

            get.__doc__ = f"Return the {track.lower()}'s {key} setting."
            set_.__doc__ = f"Set the {track.lower()}'s {key} setting."
            setattr(QGraphicsGridLayout, track.lower() + suffix, get)
            setattr(QGraphicsGridLayout, "set" + track + suffix, set_)

        def fixed(self, index, value, a=axis):
            self._tracks[a].setdefault(index, {}).update(minimum=value, preferred=value, maximum=value)
            self.invalidate()

        fixed.__doc__ = f"Set a fixed {dimension.lower()} for the {track.lower()}."
        setattr(QGraphicsGridLayout, "set" + track + "Fixed" + dimension, fixed)


_grid_accessors()


class QGraphicsAnchor(QObject):
    """Represent the spacing and sizing policy between two anchors."""

    def __init__(self, layout):
        super().__init__()
        self._layout = layout
        self._spacing = None
        self._policy = QSizePolicy.Fixed

    def spacing(self):
        """Return the explicit anchor gap or the layout default."""
        if self._spacing is not None:
            return self._spacing
        axis = self._layout._anchors[self][1] >= Qt.AnchorTop
        return self._layout._spacing[axis]

    def setSpacing(self, spacing):
        """Set the signed gap along the anchor's axis."""
        self._spacing = float(spacing)
        self._layout.invalidate()

    def unsetSpacing(self):
        """Restore the layout's default gap for this anchor."""
        self._spacing = None
        self._layout.invalidate()

    def sizePolicy(self):
        """Return the anchor's stored gap sizing policy."""
        return self._policy

    def setSizePolicy(self, policy):
        """Store the anchor's gap sizing policy."""
        self._policy = QSizePolicy.Policy(policy)
        self._layout.invalidate()


class QGraphicsAnchorLayout(QGraphicsLayout):
    """Position graphics items using simple same-axis edge or center anchors."""

    def __init__(self, parent=None):
        self._items = []
        self._anchors = {}
        self._spacing = [0., 0.]
        super().__init__(parent)

    def count(self):
        """Return the number of anchored members."""
        return len(self._items)

    def itemAt(self, index):
        """Return an anchored member by insertion index."""
        return self._items[index] if 0 <= index < len(self._items) else None

    def removeAt(self, index):
        """Remove the member and any anchors connected to it."""
        if 0 <= index < len(self._items):
            item = self._items.pop(index)
            item.setParentLayoutItem(None)
            for anchor, (first, _, second, _) in tuple(self._anchors.items()):
                if item is first or item is second:
                    del self._anchors[anchor]
                    anchor._destroy()
            _virtual(self, "invalidate")()

    def addAnchor(self, first, firstEdge, second, secondEdge):
        """Constrain a pair of edges or centers on the same axis."""
        if first is second or (firstEdge >= Qt.AnchorTop) != (secondEdge >= Qt.AnchorTop):
            return None
        existing = type(self).anchor(self, first, firstEdge, second, secondEdge)
        if existing is not None:
            return existing
        for item in (first, second):
            if item is not self and item not in self._items:
                type(self).addChildLayoutItem(self, item)
                self._items.append(item)
        anchor = QGraphicsAnchor(self)
        self._anchors[anchor] = first, firstEdge, second, secondEdge
        _virtual(self, "invalidate")()
        return anchor

    def anchor(self, first, firstEdge, second, secondEdge):
        """Look up an existing anchor between the supplied endpoints."""
        return next((anchor for anchor, endpoints in self._anchors.items()
                     if endpoints in ((first, firstEdge, second, secondEdge),
                                      (second, secondEdge, first, firstEdge))), None)

    def addAnchors(self, first, second, orientations=Qt.Horizontal | Qt.Vertical):
        """Constrain matching outside edges along the selected axes."""
        if orientations & Qt.Horizontal:
            for edge in (Qt.AnchorLeft, Qt.AnchorRight):
                type(self).addAnchor(self, first, edge, second, edge)
        if orientations & Qt.Vertical:
            for edge in (Qt.AnchorTop, Qt.AnchorBottom):
                type(self).addAnchor(self, first, edge, second, edge)

    def addCornerAnchors(self, first, firstCorner, second, secondCorner):
        """Constrain a pair of corners along both axes."""
        edges = ((Qt.AnchorLeft, Qt.AnchorTop), (Qt.AnchorRight, Qt.AnchorTop),
                 (Qt.AnchorLeft, Qt.AnchorBottom), (Qt.AnchorRight, Qt.AnchorBottom))
        for first_edge, second_edge in zip(edges[int(firstCorner)], edges[int(secondCorner)]):
            type(self).addAnchor(self, first, first_edge, second, second_edge)

    def setSpacing(self, spacing):
        """Set the default anchor spacing along both axes."""
        self._spacing = [float(spacing)] * 2
        _virtual(self, "invalidate")()

    def horizontalSpacing(self):
        """Return the default spacing of horizontal anchors."""
        return self._spacing[0]

    def setHorizontalSpacing(self, spacing):
        """Set the default spacing of horizontal anchors."""
        self._spacing[0] = float(spacing)
        _virtual(self, "invalidate")()

    def verticalSpacing(self):
        """Return the default spacing of vertical anchors."""
        return self._spacing[1]

    def setVerticalSpacing(self, spacing):
        """Set the default spacing of vertical anchors."""
        self._spacing[1] = float(spacing)
        _virtual(self, "invalidate")()

    def sizeHint(self, which, constraint=None):
        """Estimate layout size from anchored item sizes and layout margins."""
        if which == Qt.MaximumSize:
            return QSizeF(_MAX_SIZE, _MAX_SIZE)
        widths, heights = [0.], [0.]
        for item in self._items:
            size = item.effectiveSizeHint(which, constraint)
            widths.append(size.width())
            heights.append(size.height())
        l, t, r, b = self._margins
        return QSizeF(max(widths) + l + r, max(heights) + t + b)

    def _solve_axis(self, axis, length):
        count = len(self._items) * 2
        rows = {}

        def add(vector, result):
            for pivot, row in sorted(rows.items()):
                value = vector[pivot]
                if value:
                    vector = [coefficient - value * other for coefficient, other in zip(vector, row[:-1])]
                    result -= value * row[-1]
            pivot = next((i for i, value in enumerate(vector) if abs(value) > 1e-9), None)
            if pivot is not None:
                value = vector[pivot]
                rows[pivot] = [coefficient / value for coefficient in vector] + [result / value]

        def endpoint(item, edge, sign, vector):
            fraction = (int(edge) % 3) / 2
            if item is self:
                return sign * length * fraction
            index = self._items.index(item) * 2
            vector[index] += sign
            vector[index + 1] += sign * fraction
            return 0.

        for anchor, (first, a, second, b) in self._anchors.items():
            if (a >= Qt.AnchorTop) == bool(axis):
                vector = [0.] * count
                fixed = endpoint(second, b, 1, vector) + endpoint(first, a, -1, vector)
                spacing = anchor.spacing()
                if (second is self and int(b) % 3 == 0) or (first is self and int(a) % 3 == 2):
                    spacing = -spacing
                add(vector, spacing - fixed)
        for i, item in enumerate(self._items):
            vector = [0.] * count
            vector[i * 2 + 1] = 1.
            add(vector, _measure(item, axis).hint)
        for i in range(len(self._items)):
            vector = [0.] * count
            vector[i * 2] = 1.
            add(vector, 0.)
        values = [0.] * count
        for pivot, row in sorted(rows.items(), reverse=True):
            values[pivot] = row[-1] - sum(a * b for a, b in zip(row[pivot + 1:-1], values[pivot + 1:]))
        return values

    def _arrange(self, rect):
        x = self._solve_axis(0, rect.width())
        y = self._solve_axis(1, rect.height())
        for i, item in enumerate(self._items):
            index = i * 2
            item.setGeometry(QRectF(rect.x() + x[index], rect.y() + y[index],
                                    max(0, x[index+1]), max(0, y[index+1])))



_GRAPHICS_SHORTCUT_IDS = _count(1)
_GRAPHICS_CHANGE_EVENTS = {
    QEvent.ActivationChange, QEvent.EnabledChange, QEvent.FontChange, QEvent.LayoutDirectionChange,
    QEvent.PaletteChange, QEvent.StyleChange, QEvent.ContentsRectChange, QEvent.WindowTitleChange,
}
_GRAPHICS_WIDGET_EVENTS = {
    QEvent.Close: "closeEvent", QEvent.Show: "showEvent", QEvent.Hide: "hideEvent",
    QEvent.Polish: "polishEvent", QEvent.GrabMouse: "grabMouseEvent", QEvent.UngrabMouse: "ungrabMouseEvent",
    QEvent.GrabKeyboard: "grabKeyboardEvent", QEvent.UngrabKeyboard: "ungrabKeyboardEvent",
}

class QGraphicsWidget(QGraphicsObject, QGraphicsLayoutItem):
    """A sized graphics object that can own a graphics layout."""

    Type = 11
    geometryChanged = Signal()
    layoutChanged = Signal()

    def __init__(self, parent=None, wFlags=Qt.Widget):
        self._graphics_layout = None
        self._layout_request_pending = False
        self._widget_margins = (0., 0., 0., 0.)
        self._widget_size = QSizeF(0, 0)
        self._window_flags = self._normalized_window_flags(wFlags)
        self._window_title = ""
        self._frame_margins = None
        self._frame_drag = None
        self._frame_close_pressed = False
        self._widget_attributes = set()
        self._graphics_actions = []
        self._pending_shortcuts = {}
        self._tab_next = None
        self._widget_font = self._widget_palette = self._widget_style = self._widget_direction = None
        self._widget_focus_policy = Qt.NoFocus
        self._auto_fill = False
        self._polished_graphics = False
        QGraphicsLayoutItem.__init__(self)
        QGraphicsObject.__init__(self, parent)
        type(self).setGraphicsItem(self, self)
        if self._window_flags & Qt.Window:
            type(self).setFlag(self, self.ItemIsPanel)

    @staticmethod
    def _normalized_window_flags(flags):
        flags = Qt.WindowFlags(flags)
        kind = flags & Qt.WindowType_Mask
        decorators = (Qt.CustomizeWindowHint | Qt.FramelessWindowHint | Qt.WindowTitleHint
                      | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint
                      | Qt.WindowMaximizeButtonHint | Qt.WindowCloseButtonHint)
        if kind in (Qt.Window, Qt.Dialog, Qt.Tool) and not flags & decorators:
            flags |= Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowCloseButtonHint
            if kind == Qt.Window:
                flags |= Qt.WindowMinMaxButtonsHint
            elif kind == Qt.Dialog:
                flags |= Qt.WindowContextHelpButtonHint
        return flags

    def windowFlags(self):
        """Return the stored flags of this graphics widget."""
        return self._window_flags

    def setWindowFlags(self, flags):
        """Update window flags, panel participation, and frame geometry."""
        flags = self._normalized_window_flags(flags)
        if self._window_flags != flags:
            type(self).prepareGeometryChange(self)
            self._window_flags = flags
            type(self).setFlag(self, self.ItemIsPanel, bool(flags & Qt.Window))
            if self._scene is not None and self._scene.activePanel() is self and not type(self).isPanel(self):
                self._scene.setActivePanel(None)
            type(self).update(self)


    def windowType(self):
        """Return the window type without decoration hints."""
        return Qt.WindowType(self._window_flags & Qt.WindowType_Mask)

    def windowTitle(self):
        """Return the title shown in the graphics window's frame."""
        return self._window_title

    def setWindowTitle(self, title):
        """Change the window title and repaint the frame."""
        title = str(title)
        if title != self._window_title:
            self._window_title = title
            _virtual(self, "sceneEvent")(QEvent(QEvent.WindowTitleChange))
            type(self).update(self)

    def isActiveWindow(self):
        """Return whether this widget's window is the active scene window."""
        return self._scene is not None and type(self).window(self) is not None and type(self).window(self) is self._scene.activeWindow()

    def getWindowFrameMargins(self):
        """Return left, top, right, and bottom frame margins."""
        if self._frame_margins is not None:
            return self._frame_margins
        if (not type(self).isWindow(self) or type(self).windowType(self) in (Qt.Popup, Qt.ToolTip)
                or self._window_flags & Qt.FramelessWindowHint):
            return (0., 0., 0., 0.)
        return (4., 25., 4., 4.)

    def setWindowFrameMargins(self, *args):
        """Set frame extents outside the graphics widget's content rectangle."""
        if len(args) == 1:
            margins = args[0]
            args = margins.left(), margins.top(), margins.right(), margins.bottom()
        left, top, right, bottom = map(float, args)
        type(self).prepareGeometryChange(self)
        self._frame_margins = left, top, right, bottom
        type(self).update(self)

    def unsetWindowFrameMargins(self):
        """Restore frame margins selected by the window flags."""
        if self._frame_margins is not None:
            type(self).prepareGeometryChange(self)
            self._frame_margins = None
            type(self).update(self)

    def windowFrameRect(self):
        """Return the entire window frame in local coordinates."""
        left, top, right, bottom = type(self).getWindowFrameMargins(self)
        return type(self).rect(self).adjusted(-left, -top, right, bottom)

    def windowFrameGeometry(self):
        """Return frame geometry in the parent's coordinate system."""
        return type(self).windowFrameRect(self).translated(self.pos())

    def windowFrameSectionAt(self, pos):
        """Identify the resize border or title area containing a local point."""
        frame = type(self).windowFrameRect(self)
        if not frame.contains(pos):
            return Qt.NoSection
        left, top, right, bottom = type(self).getWindowFrameMargins(self)
        border = max(left, right, bottom)
        x, y = pos.x(), pos.y()
        if y >= type(self).rect(self).bottom():
            return Qt.BottomLeftSection if x < 0 else Qt.BottomRightSection if x >= type(self).rect(self).right() else Qt.BottomSection
        if y <= frame.top() + border:
            return Qt.TopLeftSection if x < 0 else Qt.TopRightSection if x >= type(self).rect(self).right() else Qt.TopSection
        if x < 0:
            return Qt.LeftSection
        if x >= type(self).rect(self).right():
            return Qt.RightSection
        return Qt.TitleBarArea if y < 0 and top else Qt.NoSection

    def initStyleOption(self, option):
        """Initialize a style option using the widget's palette, geometry and state."""
        from ..style import QStyle

        option.rect = type(self).rect(self).toAlignedRect()
        option.direction = type(self).layoutDirection(self)
        option.palette = type(self).palette(self)
        option.state = QStyle.State_Enabled if type(self).isEnabled(self) else QStyle.State_None
        if type(self).hasFocus(self):
            option.state |= QStyle.State_HasFocus
        if type(self).isActiveWindow(self):
            option.state |= QStyle.State_Active
        from kestrelui.gui import QFontMetrics
        option.fontMetrics = QFontMetrics(type(self).font(self))

    def paintWindowFrame(self, painter, option, widget=None):
        """Paint the title and frame around a decorated graphics window."""
        from ..style.kestrel._graphics import _draw_window_frame

        _draw_window_frame(painter, option, self, getattr(option, "_frame_style_widget", None) or widget)

    def _frame_close_rect(self, direction):
        frame = type(self).windowFrameRect(self)
        title_height = -frame.top()
        if not self._window_flags & Qt.WindowCloseButtonHint or title_height < 8 or frame.width() < 24:
            return QRectF()
        side = min(24., title_height - 2, frame.width() - 8)
        x = frame.left() + 4 if direction == Qt.RightToLeft else frame.right() - side - 4
        return QRectF(x, frame.top() + (title_height - side) / 2, side, side)

    def windowFrameEvent(self, event):
        """Move a window from the title area or resize it from a frame edge."""
        kind = event.type()
        if kind == QEvent.GraphicsSceneMousePress and event.button() == Qt.LeftButton:
            section = type(self).windowFrameSectionAt(self, event.pos())
            if section == Qt.NoSection or type(self).rect(self).contains(event.pos()):
                return False
            if self._frame_close_rect(type(self).layoutDirection(self)).contains(event.pos()):
                self._frame_close_pressed = True
                type(self).update(self)
            else:
                self._frame_drag = section, event.scenePos(), type(self).geometry(self)
            if self._scene is not None:
                self._scene.setActiveWindow(self)
            event.accept()
            return True
        if self._frame_close_pressed:
            if kind == QEvent.GraphicsSceneMouseRelease and event.button() == Qt.LeftButton:
                self._frame_close_pressed = False
                type(self).update(self)
                if self._frame_close_rect(type(self).layoutDirection(self)).contains(event.pos()):
                    type(self).close(self)
            event.accept()
            return True
        if self._frame_drag is None:
            return False
        if kind == QEvent.GraphicsSceneMouseRelease:
            self._frame_drag = None
            event.accept()
            return True
        if kind != QEvent.GraphicsSceneMouseMove:
            return False
        section, initial, geometry = self._frame_drag
        parent = self._parent_item
        delta = event.scenePos() - initial if parent is None else (
            parent.mapFromScene(event.scenePos()) - parent.mapFromScene(initial))
        if section == Qt.TitleBarArea:
            type(self).setPos(self, geometry.topLeft() + delta)
        else:
            left = section in (Qt.LeftSection, Qt.TopLeftSection, Qt.BottomLeftSection)
            right = section in (Qt.RightSection, Qt.TopRightSection, Qt.BottomRightSection)
            top = section in (Qt.TopSection, Qt.TopLeftSection, Qt.TopRightSection)
            bottom = section in (Qt.BottomSection, Qt.BottomLeftSection, Qt.BottomRightSection)
            size = QSizeF(geometry.width() + (right - left) * delta.x(),
                          geometry.height() + (bottom - top) * delta.y())
            size = size.expandedTo(type(self).minimumSize(self)).boundedTo(type(self).maximumSize(self))
            origin = geometry.topLeft() + QPointF(geometry.width() - size.width() if left else 0,
                                                   geometry.height() - size.height() if top else 0)
            _virtual(self, "setGeometry")(QRectF(origin, size))
        event.accept()
        return True

    def focusPolicy(self):
        """Return the policy for keyboard and pointer focus."""
        return self._widget_focus_policy

    def setFocusPolicy(self, policy):
        """Set the focus policy and synchronize the focusable item flag."""
        self._widget_focus_policy = Qt.FocusPolicy(policy)
        type(self).setFlag(self, self.ItemIsFocusable, policy != Qt.NoFocus)

    def focusWidget(self):
        """Return the focused graphics widget in this widget's subtree."""
        item = type(self).focusItem(self)
        return item if item is not None and item.isWidget() else None

    def focusNextPrevChild(self, next):
        """Move focus to the next or preceding graphics widget."""
        return self._scene is not None and self._scene.focusNextPrevChild(next)

    @staticmethod
    def setTabOrder(first, second):
        """Arrange for the second widget to follow the first during tab traversal."""
        if first is not None and first is not second and (second is None or first._scene is second._scene):
            first._tab_next = second

    def font(self):
        """Return the explicit or inherited graphics-widget font."""
        from ..application import QApplication

        parent = type(self).parentWidget(self)
        inherited = (type(parent).font(parent) if parent is not None else
                     self._scene.font() if self._scene is not None else QApplication.font())
        return _QFont(self._widget_font or inherited)

    def setFont(self, font):
        """Set this widget's font and notify descendants that inherit it."""
        self._widget_font = _QFont(font)
        self._graphics_change(QEvent.FontChange)

    def palette(self):
        """Return the explicit or inherited graphics-widget palette."""
        from ..application import QApplication

        parent = type(self).parentWidget(self)
        inherited = (type(parent).palette(parent) if parent is not None else
                     self._scene.palette() if self._scene is not None else QApplication.palette())
        return _QPalette(self._widget_palette or inherited)

    def setPalette(self, palette):
        """Set this widget's palette and notify descendants that inherit it."""
        self._widget_palette = _QPalette(palette)
        self._graphics_change(QEvent.PaletteChange)

    def style(self):
        """Return this widget's explicit style or the graphics scene's style."""
        from ..application import QApplication

        return self._widget_style or (self._scene.style() if self._scene is not None else QApplication.style())

    def setStyle(self, style):
        """Set the style used to paint this graphics widget."""
        if style is not self._widget_style:
            self._widget_style = style
            _virtual(self, "sceneEvent")(QEvent(QEvent.StyleChange))

    def layoutDirection(self):
        """Return the explicit or inherited graphics layout direction."""
        from ..application import QApplication

        if self._widget_direction is not None:
            return self._widget_direction
        parent = type(self).parentWidget(self)
        return type(parent).layoutDirection(parent) if parent is not None else QApplication.layoutDirection()

    def setLayoutDirection(self, direction):
        """Set a local layout direction, or restore inheritance for Auto."""
        direction = Qt.LayoutDirection(direction)
        if direction == Qt.LayoutDirectionAuto:
            type(self).unsetLayoutDirection(self)
        elif direction != self._widget_direction:
            self._widget_direction = direction
            self._widget_attributes.add(Qt.WA_SetLayoutDirection)
            self._graphics_change(QEvent.LayoutDirectionChange)

    def unsetLayoutDirection(self):
        """Discard a local layout direction and resume inheritance."""
        if self._widget_direction is not None:
            self._widget_direction = None
            self._widget_attributes.discard(Qt.WA_SetLayoutDirection)
            self._graphics_change(QEvent.LayoutDirectionChange)

    def _graphics_change(self, kind):
        for child in self._subtree():
            if child.isWidget():
                child.sceneEvent(QEvent(kind))

    def autoFillBackground(self):
        """Return whether the default painter fills the widget background."""
        return self._auto_fill

    def setAutoFillBackground(self, enabled):
        """Enable automatic painting with the palette's Window brush."""
        self._auto_fill = bool(enabled)
        type(self).update(self)

    def testAttribute(self, attribute):
        """Return whether the graphics-widget attribute is set."""
        return Qt.WidgetAttribute(attribute) in self._widget_attributes

    def setAttribute(self, attribute, on=True):
        """Set or clear a graphics-widget attribute."""
        attribute = Qt.WidgetAttribute(attribute)
        if on:
            self._widget_attributes.add(attribute)
        else:
            self._widget_attributes.discard(attribute)
        if attribute == Qt.WA_LayoutUsesWidgetRect:
            _virtual(self, "updateGeometry")()
        else:
            type(self).update(self)

    def actions(self):
        """Return associated actions in insertion order."""
        return list(self._graphics_actions)

    def addAction(self, action):
        """Associate an action at the end of the widget's action list."""
        type(self).insertAction(self, None, action)

    def addActions(self, actions):
        """Associate a sequence of actions."""
        type(self).insertActions(self, None, actions)

    def insertAction(self, before, action):
        """Insert an action before another action or append it."""
        if action is None or before is action:
            return
        if action in self._graphics_actions:
            type(self).removeAction(self, action)
        index = self._graphics_actions.index(before) if before in self._graphics_actions else len(self._graphics_actions)
        self._graphics_actions.insert(index, action)
        if self._scene is not None:
            self._scene._action_widgets[self] = None
        action._graphics_widgets[self] = None
        _virtual(self, "event")(_QActionEvent(QEvent.ActionAdded, action, before))

    def insertActions(self, before, actions):
        """Insert several actions in order at the given position."""
        for action in actions:
            type(self).insertAction(self, before, action)

    def removeAction(self, action):
        """Remove the association between an action and this widget."""
        if action in self._graphics_actions:
            self._graphics_actions.remove(action)
            if not self._graphics_actions and self._scene is not None:
                self._scene._action_widgets.pop(self, None)
            action._graphics_widgets.pop(self, None)
            _virtual(self, "event")(_QActionEvent(QEvent.ActionRemoved, action))

    def _matches_shortcut_context(self, context):
        focus = self._scene.focusItem()
        if context == Qt.WidgetShortcut:
            return focus is self
        if context == Qt.WidgetWithChildrenShortcut:
            return focus is self or focus is not None and type(self).isAncestorOf(self, focus)
        return context == Qt.ApplicationShortcut or type(self).panel(self) is self._scene.activePanel()

    def _shortcuts(self):
        return self._pending_shortcuts if self._scene is None else self._scene._shortcut_items

    def grabShortcut(self, sequence, context=Qt.WindowShortcut):
        """Register a shortcut and return its identifier."""
        key = _QKeySequence(sequence)
        if key.isEmpty():
            return 0
        shortcut_id = next(_GRAPHICS_SHORTCUT_IDS)
        self._shortcuts()[shortcut_id] = self, key, Qt.ShortcutContext(context), True, True
        return shortcut_id

    def releaseShortcut(self, id):
        """Remove a shortcut previously registered by this widget."""
        shortcuts = self._shortcuts()
        if id in shortcuts and shortcuts[id][0] is self:
            del shortcuts[id]

    def _set_shortcut_property(self, id, offset, enabled):
        shortcuts = self._shortcuts()
        entry = shortcuts.get(id)
        if entry is not None and entry[0] is self:
            shortcuts[id] = entry[:offset] + (bool(enabled),) + entry[offset + 1:]

    def setShortcutEnabled(self, id, enabled=True):
        """Enable or disable a registered shortcut."""
        self._set_shortcut_property(id, 3, enabled)

    def setShortcutAutoRepeat(self, id, enabled=True):
        """Choose whether repeated key presses activate this shortcut."""
        self._set_shortcut_property(id, 4, enabled)

    def close(self):
        """Send a close event and hide or delete the widget if accepted."""
        event = _QCloseEvent()
        _virtual(self, "sceneEvent")(event)
        if event.isAccepted():
            type(self).hide(self)
            if type(self).testAttribute(self, Qt.WA_DeleteOnClose):
                type(self).deleteLater(self)
        return event.isAccepted()

    def closeEvent(self, event):
        """Accept closing by default."""
        event.accept()

    def setVisible(self, visible):
        """Change visibility and send show or hide notifications."""
        previous = type(self).isVisible(self)
        super().setVisible(visible)
        current = type(self).isVisible(self)
        if current != previous:
            _virtual(self, "sceneEvent")(QEvent(QEvent.Show if current else QEvent.Hide))
            if self._scene is not None:
                self._scene._enforce_modal_panel()

    def showEvent(self, event):
        """Ensure initial style and layout setup when shown."""
        self._ensure_graphics_polished()
        event.accept()

    def hideEvent(self, event):
        """Cancel any frame interaction when hidden."""
        self._frame_drag = None
        self._frame_close_pressed = False
        event.accept()

    def grabMouseEvent(self, event):
        """Acknowledge the start of this widget's mouse grab."""
        event.accept()

    def ungrabMouseEvent(self, event):
        """Reset frame dragging after losing the mouse grab."""
        self._frame_drag = None
        if self._frame_close_pressed:
            self._frame_close_pressed = False
            type(self).update(self)
        event.accept()

    def grabKeyboardEvent(self, event):
        """Acknowledge keyboard capture for the widget."""
        event.accept()

    def ungrabKeyboardEvent(self, event):
        """Acknowledge loss of keyboard capture."""
        event.accept()

    def _ensure_graphics_polished(self):
        if not self._polished_graphics:
            self._polished_graphics = True
            _virtual(self, "sceneEvent")(QEvent(QEvent.Polish))

    def polishEvent(self):
        """Prepare geometry and schedule initial painting."""
        _virtual(self, "updateGeometry")()

    def changeEvent(self, event):
        """Refresh layout for style changes and repaint inherited properties."""
        if event.type() in (QEvent.FontChange, QEvent.LayoutDirectionChange, QEvent.StyleChange):
            _virtual(self, "updateGeometry")()
        else:
            type(self).update(self)

    def layout(self):
        """Return the graphics layout installed on this widget."""
        return self._graphics_layout

    def setLayout(self, layout):
        """Install a layout and parent its graphics items to this widget."""
        old = self._graphics_layout
        if old is layout:
            return
        if old is not None:
            old.setParentLayoutItem(None)
        self._graphics_layout = layout
        if layout is not None:
            layout.setParentLayoutItem(self)
            layout._reparent_children()
            layout.invalidate()
        _virtual(self, "updateGeometry")()
        _signal(self, "layoutChanged").emit()

    def updateGeometry(self):
        """Invalidate parent layouts and schedule internal layout activation."""
        super().updateGeometry()
        if self._graphics_layout is not None:
            self._graphics_layout._activated = False
            if not self._layout_request_pending:
                self._layout_request_pending = True
                _QCoreApplication.postEvent(self, QEvent(QEvent.LayoutRequest))
        type(self).update(self)

    def event(self, event):
        """Apply a pending layout request before scene painting."""
        if event.type() != QEvent.LayoutRequest:
            return super().event(event)
        try:
            if self._graphics_layout is not None and not self._graphics_layout.isActivated():
                size = self._widget_size
                if size.isEmpty():
                    size = type(self).preferredSize(self)
                _virtual(self, "setGeometry")(QRectF(self.pos(), size))
        finally:
            self._layout_request_pending = False
        return True

    def setContentsMargins(self, left, top, right, bottom):
        """Reserve space between the widget edge and its contents."""
        self._widget_margins = tuple(map(float, (left, top, right, bottom)))
        _virtual(self, "updateGeometry")()

    def getContentsMargins(self):
        """Return the four content margins."""
        return self._widget_margins

    def contentsRect(self):
        """Return the widget-local rectangle available to its layout."""
        return _margined(type(self).rect(self), self._widget_margins)

    def sizeHint(self, which, constraint=None):
        """Return a layout-derived size hint or the default empty-widget hint."""
        layout = self._graphics_layout
        if layout is None:
            if which == Qt.PreferredSize:
                return QSizeF(50, 50)
            return super().sizeHint(which, constraint)
        size = layout.effectiveSizeHint(which, constraint)
        l, t, r, b = self._widget_margins
        return QSizeF(size.width() + l + r, size.height() + t + b)

    def adjustSize(self):
        """Resize to this widget's preferred size."""
        type(self).resize(self, type(self).preferredSize(self))

    def size(self):
        """Return this graphics widget's current size."""
        return QSizeF(self._widget_size)

    def rect(self):
        """Return the graphics widget's rectangle in local coordinates."""
        return QRectF(QPointF(), self._widget_size)

    def boundingRect(self):
        """Return the bounds of the widget and its window frame."""
        return type(self).windowFrameRect(self)

    def shape(self):
        """Return the hit shape of the frame and client area."""
        from .item import _rect_path

        return _rect_path(type(self).windowFrameRect(self))

    def geometry(self):
        """Return this widget's position and size in parent coordinates."""
        return QRectF(self.pos(), self._widget_size)

    def setGeometry(self, *args):
        """Set position and size and activate the assigned layout."""
        rect = QRectF(*args)
        type(self).setPos(self, rect.topLeft())
        size = rect.size().expandedTo(type(self).minimumSize(self)).boundedTo(type(self).maximumSize(self))
        if self._widget_size != size:
            old, self._widget_size = self._widget_size, size
            type(self).prepareGeometryChange(self)
            event = QGraphicsSceneResizeEvent()
            event.setOldSize(old)
            event.setNewSize(size)
            _virtual(self, "sceneEvent")(event)
            _signal(self, "geometryChanged").emit()
        if self._graphics_layout is not None:
            self._graphics_layout.setGeometry(type(self).contentsRect(self))

    def setPos(self, *args):
        """Move the graphics widget and deliver a graphics move event."""
        old = self.pos()
        super().setPos(*args)
        if old != self.pos():
            event = QGraphicsSceneMoveEvent()
            event.setOldPos(old)
            event.setNewPos(self.pos())
            _virtual(self, "sceneEvent")(event)
            _signal(self, "geometryChanged").emit()

    def resize(self, *args):
        """Set the widget size while keeping its local position."""
        _virtual(self, "setGeometry")(QRectF(self.pos(), QSizeF(*args)))

    def paint(self, painter, option, widget=None):
        """Paint the optional background and activate a pending layout."""
        if not self._polished_graphics:
            _virtual(self, "showEvent")(QEvent(QEvent.Show))
            self._ensure_graphics_polished()
        if type(self).autoFillBackground(self):
            painter.fillRect(type(self).rect(self), type(self).palette(self).brush(_QPalette.Window))
        if self._graphics_layout is not None:
            self._graphics_layout.activate()

    def sceneEvent(self, event):
        """Deliver widget-specific events before regular scene interaction."""
        kind = event.type()
        if kind in _GRAPHICS_CHANGE_EVENTS or kind in (QEvent.WindowActivate, QEvent.WindowDeactivate):
            type(self).changeEvent(self, QEvent(QEvent.ActivationChange) if kind in (
                QEvent.WindowActivate, QEvent.WindowDeactivate) else event)
            return True
        handler = _GRAPHICS_WIDGET_EVENTS.get(kind)
        if handler is not None:
            callback = getattr(type(self), handler)
            if kind == QEvent.Polish:
                callback(self)
            else:
                callback(self, event)
            return True
        if kind == QEvent.Shortcut:
            return _virtual(self, "event")(event)
        if kind in _MOUSE and type(self).isWindow(self) and type(self).windowFrameEvent(self, event):
            return True
        if event.type() == QEvent.GraphicsSceneResize:
            _virtual(self, "resizeEvent")(event)
            return True
        if event.type() == QEvent.GraphicsSceneMove:
            _virtual(self, "moveEvent")(event)
            return True
        return super().sceneEvent(event)


    def _destroy(self):
        for action in type(self).actions(self):
            type(self).removeAction(self, action)
        super()._destroy()
        self._pending_shortcuts.clear()

    def resizeEvent(self, event):
        """Handle a change to the widget's size."""

    def moveEvent(self, event):
        """Handle a change to the widget's position."""


class QGraphicsProxyWidget(QGraphicsWidget):
    """Paint and forward input to an embedded QWidget subtree."""

    Type = 12

    def __init__(self, parent=None, wFlags=Qt.Widget):
        self._widget = self._widget_focus = self._widget_grab = self._widget_hover = None
        self._syncing_widget = False
        super().__init__(parent, wFlags)
        type(self).setFlag(self, self.ItemIsFocusable)
        type(self).setAcceptHoverEvents(self, True)


    def createProxyForChildWidget(self, child):
        """Find or create a child proxy within this embedded QWidget tree."""
        if self._widget is None or child is self._widget or not self._widget.isAncestorOf(child):
            return None
        existing = child._graphics_proxy
        if existing is not None:
            return existing
        parent = child.parentWidget()
        parent_proxy = self if parent is self._widget else type(self).createProxyForChildWidget(self, parent)
        proxy = type(parent_proxy).newProxyWidget(parent_proxy, child)
        if proxy is not None:
            proxy._set_embedded_widget(child, allow_child=True)
            proxy.setPos(QPointF(child.pos()))
        return proxy

    def newProxyWidget(self, child):
        """Create the proxy instance used to embed an existing child widget."""
        return QGraphicsProxyWidget(self)

    def focusNextPrevChild(self, next):
        """Traverse embedded QWidget focus before leaving the proxy."""
        target = self._widget_focus
        if target is not None and _virtual(target, "focusNextPrevChild")(next):
            return True
        return super().focusNextPrevChild(next)

    def inputMethodQuery(self, query):
        """Ask the embedded focus widget and map its rectangle to proxy coordinates."""
        target = self._widget_focus or self._widget
        if target is None:
            return super().inputMethodQuery(query)
        result = _virtual(target, "inputMethodQuery")(query)
        if isinstance(result, (_QRect, QRectF)) and target is not self._widget:
            return QRectF(result).translated(QPointF(target.mapTo(self._widget, QPoint())))
        return result

    def showEvent(self, event):
        """Show the embedded QWidget when the proxy becomes visible."""
        if self._widget is not None:
            self._widget._hidden = False
            self._widget._set_tree_visible(True)
        super().showEvent(event)

    def hideEvent(self, event):
        """Hide the embedded QWidget when the proxy becomes hidden."""
        if self._widget is not None:
            self._widget._hidden = True
            self._widget._set_tree_visible(False)
        super().hideEvent(event)

    def grabMouseEvent(self, event):
        """Forward capture notification to the embedded pointer target."""
        self._forward_grab(event)

    def ungrabMouseEvent(self, event):
        """Forward the end of capture and clear embedded pointer state."""
        self._forward_grab(event)
        self._widget_grab = None
        super().ungrabMouseEvent(event)

    def _forward_grab(self, event):
        from ..application import QApplication

        target = self._widget_grab or self._widget
        if target is not None:
            QApplication.sendEvent(target, QEvent(event.type()))
        event.accept()

    def widget(self):
        """Return the currently embedded QWidget."""
        return self._widget

    def setWidget(self, widget):
        """Embed a parentless widget without creating a native window."""
        self._set_embedded_widget(widget)

    def _set_embedded_widget(self, widget, *, allow_child=False):
        if widget is self._widget:
            return
        if widget is not None and (not isinstance(widget, QWidget) or widget._graphics_proxy is not None
                                   or not allow_child and (type(widget).parentWidget(widget) is not None or type(widget).isVisible(widget))):
            raise ValueError("the embedded widget must be a hidden, unowned top-level QWidget")
        old = self._widget
        if old is not None:
            old.removeEventFilter(self)
            old._graphics_proxy = None
            old._set_tree_visible(False)
        self._widget = widget
        self._widget_focus = self._widget_grab = self._widget_hover = None
        if widget is not None:
            type(widget).ensurePolished(widget)
            if not widget._explicit_size:
                hint = _virtual(widget, "sizeHint")().expandedTo(type(widget).minimumSize(widget))
                if hint.width() > 0 and hint.height() > 0:
                    type(widget).resize(widget, hint)
            widget._graphics_proxy = self
            widget._hidden = not type(self).isVisible(self)
            widget._set_tree_visible(type(self).isVisible(self))
            type(widget).installEventFilter(widget, self)
            type(self).setEnabled(self, type(widget).isEnabled(widget))
            type(self).resize(self, QSizeF(type(widget).size(widget)))
        type(self).update(self)

    def _destroy(self):
        widget = self._widget
        if widget is not None and not widget._deleted and not widget._destroying:
            type(self).setWidget(self, None)
            widget._destroy()
        super()._destroy()

    def setVisible(self, visible):
        """Synchronize proxy and embedded widget visibility."""
        super().setVisible(visible)
        if self._widget is not None and not self._syncing_widget:
            self._widget._hidden = not bool(visible)
            self._widget._set_tree_visible(type(self).isVisible(self))

    def eventFilter(self, watched, event):
        """Synchronize embedded-widget changes to the proxy."""
        if watched is self._widget and not self._syncing_widget:
            kind = event.type()
            if kind in (QEvent.Resize, QEvent.Move, QEvent.Show, QEvent.Hide, QEvent.EnabledChange, QEvent.Destroy):
                self._syncing_widget = True
                try:
                    if kind == QEvent.Resize:
                        type(self).resize(self, QSizeF(watched.size()))
                    elif kind == QEvent.Move and isinstance(self._parent_item, QGraphicsProxyWidget):
                        type(self).setPos(self, QPointF(watched.pos()))
                    elif kind in (QEvent.Show, QEvent.Hide):
                        super().setVisible(kind == QEvent.Show)
                    elif kind == QEvent.EnabledChange:
                        type(self).setEnabled(self, watched.isEnabled())
                    elif kind == QEvent.Destroy:
                        self._widget = self._widget_focus = self._widget_grab = self._widget_hover = None
                finally:
                    self._syncing_widget = False
        return False

    def resizeEvent(self, event):
        """Resize the embedded widget after the proxy geometry changes."""
        if self._widget is not None and not self._syncing_widget:
            self._syncing_widget = True
            try:
                self._widget.resize(event.newSize().toSize())
            finally:
                self._syncing_widget = False

    def sizeHint(self, which, constraint=None):
        """Use the embedded widget's size hints."""
        if self._widget is None:
            return super().sizeHint(which, constraint)
        if which == Qt.MinimumSize:
            return QSizeF(_virtual(self._widget, "minimumSizeHint")().expandedTo(type(self._widget).minimumSize(self._widget)))
        if which == Qt.MaximumSize:
            return QSizeF(self._widget.maximumSize())
        return QSizeF(_virtual(self._widget, "sizeHint")().expandedTo(type(self._widget).minimumSize(self._widget)))

    def subWidgetRect(self, widget):
        """Return a contained widget's logical rectangle in proxy coordinates."""
        if self._widget is None or not (widget is self._widget or self._widget.isAncestorOf(widget)):
            return QRectF()
        return QRectF(QPointF(type(widget).mapTo(widget, self._widget, QPoint())), QSizeF(type(widget).size(widget)))

    def paint(self, painter, option, widget=None):
        """Render the embedded widget and its child controls."""
        super().paint(painter, option, widget)
        if self._widget is not None:
            _paint_with_opacity(painter, lambda target: self._widget.render(target, QPoint()))

    def _target_at(self, point):
        return self._widget.childAt(point) or self._widget

    def _focus_target(self, target, reason):
        old = self._widget_focus
        if target is old:
            return
        self._widget_focus = target
        if old is not None:
            old._send(QFocusEvent(QEvent.FocusOut, reason))
        if target is not None:
            target._send(QFocusEvent(QEvent.FocusIn, reason))
        type(self).setFlag(self, self.ItemAcceptsInputMethod,
                     bool(target is not None and target.testAttribute(Qt.WA_InputMethodEnabled)))
        if type(self).scene(self) is not None:
            for view in type(self).scene(self).views():
                view._sync_input_method()
        type(self).update(self)

    def _mouse(self, event):
        if self._widget is None or not self._widget.isEnabled():
            event.ignore()
            return
        kind = _MOUSE[event.type()]
        root = self._widget
        target = self._widget_grab or self._target_at(event.pos())
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
            type(self).setFocus(self, Qt.MouseFocusReason)
            focus = target
            while focus is not None and not focus.focusPolicy() & Qt.ClickFocus:
                focus = focus.parentWidget()
            if focus is not None:
                self._focus_target(focus, Qt.MouseFocusReason)
        event.ignore()
        while target is not None and target.isEnabled():
            local = target.mapFrom(root, event.pos())
            translated = QMouseEvent(kind, local, button=event.button(), buttons=event.buttons(),
                                     modifiers=event.modifiers(), windowPos=event.pos(),
                                     screenPos=QPointF(event.screenPos()), source=event.source())
            target._send(translated)
            if translated.isAccepted():
                event.accept()
                if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick):
                    self._widget_grab = target
                break
            target = target.parentWidget()
        if kind == QEvent.MouseButtonRelease and not event.buttons():
            self._widget_grab = None
        type(self).update(self)

    def mousePressEvent(self, event):
        """Forward a scene mouse press to the embedded widget."""
        self._mouse(event)

    def mouseMoveEvent(self, event):
        """Forward scene mouse movement to the embedded widget."""
        self._mouse(event)

    def mouseReleaseEvent(self, event):
        """Forward the scene mouse release to the embedded widget."""
        self._mouse(event)

    def mouseDoubleClickEvent(self, event):
        """Forward a scene double click to the embedded widget."""
        self._mouse(event)

    def hoverEnterEvent(self, event):
        """Deliver widget enter when the pointer reaches the proxy."""
        _virtual(self, "hoverMoveEvent")(event)

    def hoverMoveEvent(self, event):
        """Update hover state on the embedded widget under the pointer."""
        if self._widget is None:
            return
        target = self._target_at(event.pos())
        if target is not self._widget_hover:
            _virtual(self, "hoverLeaveEvent")(event)
            self._widget_hover = target
            target.setAttribute(Qt.WA_UnderMouse, True)
            target._send(QEnterEvent(target.mapFrom(self._widget, event.pos()), event.pos(), QPointF(event.screenPos())))
            type(self).update(self)

    def hoverLeaveEvent(self, event):
        """Deliver widget leave when the pointer exits its graphics proxy."""
        previous, self._widget_hover = self._widget_hover, None
        if previous is not None:
            previous.setAttribute(Qt.WA_UnderMouse, False)
            previous._send(QEvent(QEvent.Leave))
            type(self).update(self)

    def focusOutEvent(self, event):
        """Clear keyboard focus on the embedded widget."""
        self._focus_target(None, event.reason())
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        """Forward a key press to the embedded focus widget."""
        self._key(event)

    def keyReleaseEvent(self, event):
        """Forward a key release to the embedded focus widget."""
        self._key(event)

    def inputMethodEvent(self, event):
        """Forward input-method input to the embedded focus widget."""
        self._key(event)

    def _key(self, event):
        target = self._widget_focus or self._widget
        if target is not None and target.isEnabled():
            target._send(event)
            type(self).update(self)
        else:
            event.ignore()
