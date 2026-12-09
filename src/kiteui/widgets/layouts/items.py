"""Layout items and shared size and alignment calculations."""

from contextlib import contextmanager
from contextvars import ContextVar

from kiteui.core import QRect, QSize, Qt

from .._layoutengine import ItemSpec, distribute
from ..sizepolicy import QSizePolicy

MAX_SIZE = 16777215
AXES = (Qt.Horizontal, Qt.Vertical)
ALIGN_MASKS = (Qt.AlignHorizontal_Mask, Qt.AlignVertical_Mask)
_axis_measurements = ContextVar("kiteui_axis_measurements", default=None)


@contextmanager
def _measurement_pass():
    """Reuse axis measurements within one synchronous layout pass."""
    measurements = _axis_measurements.get()
    token = _axis_measurements.set({}) if measurements is None else None
    try:
        yield
    finally:
        if token is not None:
            _axis_measurements.reset(token)


def _clear_axis_measurements():
    measurements = _axis_measurements.get()
    if measurements is not None:
        measurements.clear()


def _dimension(size, axis):
    return size.width() if axis == 0 else size.height()


def _bounded(value, minimum, maximum):
    return min(maximum, max(minimum, value))


def _offset(free, alignment, axis):
    if alignment & (Qt.AlignRight if axis == 0 else Qt.AlignBottom):
        return max(0, free)
    if alignment & (Qt.AlignHCenter if axis == 0 else Qt.AlignVCenter):
        return max(0, free) // 2
    return 0


def _axis_spec(item, axis, stretch=0, width=None):
    # A nested layout may ask for the same axis while reporting its minimum,
    # preferred, and maximum sizes. Share the result only for this sizing pass.
    measurements = _axis_measurements.get()
    token = None
    if measurements is None:
        measurements = {}
        token = _axis_measurements.set(measurements)
    try:
        if width is not None and type(item) is QWidgetItem and not item._widget.hasHeightForWidth():
            width = None
        key = (id(item), axis, stretch, width)
        if key not in measurements:
            measurements[key] = _compute_axis_spec(item, axis, stretch, width)
        return measurements[key]
    finally:
        if token is not None:
            _axis_measurements.reset(token)


def _compute_axis_spec(item, axis, stretch, width):
    if isinstance(item, (QWidgetItem, QSpacerItem)):
        spec = item._spec(axis, width)
        if not stretch:
            return spec
        return ItemSpec(spec.minimum, spec.hint, spec.maximum, stretch,
                        spec.grow, spec.expand, spec.shrink)
    minimum = max(0, _dimension(item.minimumSize(), axis))
    maximum = max(minimum, _dimension(item.maximumSize(), axis))
    hint = _dimension(item.sizeHint(), axis)
    if axis == 1 and width is not None and item.hasHeightForWidth():
        minimum_height = item.minimumHeightForWidth(width)
        if minimum_height >= 0:
            minimum = minimum_height
        requested = item.heightForWidth(width)
        if requested >= 0:
            hint = requested
        maximum = max(minimum, hint, maximum)
    return ItemSpec(minimum, _bounded(hint, minimum, maximum), maximum, stretch,
                    maximum > hint, bool(item.expandingDirections() & AXES[axis]))


def _content_width(item, available):
    spec = _axis_spec(item, 0)
    if item.alignment() & ALIGN_MASKS[0]:
        available = min(available, spec.hint)
    return _bounded(available, spec.minimum, spec.maximum)


def _fit_rect(item, rect):
    width = _content_width(item, rect.width())
    vertical = _axis_spec(item, 1, width=width)
    alignment = item.alignment()
    height = rect.height()
    if alignment & ALIGN_MASKS[1]:
        height = min(height, vertical.hint)
    height = _bounded(height, vertical.minimum, vertical.maximum)
    return QRect(rect.x() + _offset(rect.width() - width, alignment & ALIGN_MASKS[0] or Qt.AlignHCenter, 0),
                 rect.y() + _offset(rect.height() - height, alignment & ALIGN_MASKS[1] or Qt.AlignVCenter, 1),
                 width, height)


class QLayoutItem:
    """A sized, optionally aligned element managed by a layout."""

    def __init__(self, alignment=Qt.AlignmentFlag(0)):
        self._alignment = Qt.AlignmentFlag(alignment)
        self._geometry = QRect()

    def sizeHint(self):
        """Return the preferred item size."""
        return QSize(0, 0)

    def minimumSize(self):
        """Return the smallest item size."""
        return QSize(0, 0)

    def maximumSize(self):
        """Return the largest item size."""
        return QSize(MAX_SIZE, MAX_SIZE)

    def expandingDirections(self):
        """Return the orientations in which the item requests extra space."""
        return Qt.Orientation(0)

    def setGeometry(self, rect):
        """Assign the rectangle occupied by the item."""
        self._geometry = QRect(rect)

    def geometry(self):
        """Return a copy of the assigned rectangle."""
        return QRect(self._geometry)

    def isEmpty(self):
        """Return whether the item should be excluded from placement."""
        return False

    def hasHeightForWidth(self):
        """Return whether the preferred height depends on width."""
        return False

    def heightForWidth(self, width):
        """Return a preferred height for width, or -1 if unavailable."""
        return -1

    def minimumHeightForWidth(self, width):
        """Return a minimum height for width, or -1 if unavailable."""
        return self.heightForWidth(width)

    def alignment(self):
        """Return the item's alignment flags."""
        return self._alignment

    def setAlignment(self, alignment):
        """Set the item's alignment flags."""
        self._alignment = Qt.AlignmentFlag(alignment)

    def widget(self):
        """Return the wrapped widget, if any."""
        return None

    def layout(self):
        """Return the represented layout, if any."""
        return None

    def spacerItem(self):
        """Return the represented spacer, if any."""
        return None

    def controlTypes(self):
        """Return the control categories represented by the item."""
        return QSizePolicy.DefaultType

    def invalidate(self):
        """Discard any cached item measurements."""


class QSpacerItem(QLayoutItem):
    """Configurable empty space that participates in size distribution."""

    def __init__(self, w, h, hPolicy=QSizePolicy.Minimum, vPolicy=QSizePolicy.Minimum):
        super().__init__()
        self.changeSize(w, h, hPolicy, vPolicy)

    def changeSize(self, w, h, hPolicy=QSizePolicy.Minimum, vPolicy=QSizePolicy.Minimum):
        """Change the dimensions and policies before invalidating the containing layout."""
        self._size = QSize(max(0, w), max(0, h))
        self._policy = QSizePolicy(hPolicy, vPolicy)

    def _spec(self, axis, width=None):
        policy = self._policy.horizontalPolicy() if axis == 0 else self._policy.verticalPolicy()
        hint = _dimension(self._size, axis)
        if policy & QSizePolicy.IgnoreFlag:
            hint = 0
        grow = bool(policy & QSizePolicy.GrowFlag)
        shrink = bool(policy & QSizePolicy.ShrinkFlag)
        return ItemSpec(0 if shrink else hint, hint, max(MAX_SIZE, hint) if grow else hint,
                        grow=grow, expand=bool(policy & QSizePolicy.ExpandFlag), shrink=shrink)

    def sizeHint(self):
        """Return the spacer's preferred size."""
        return QSize(*(self._spec(axis).hint for axis in range(2)))

    def minimumSize(self):
        """Return the minimum size allowed by the spacer's policies."""
        return QSize(*(self._spec(axis).minimum for axis in range(2)))

    def maximumSize(self):
        """Return the maximum size allowed by the spacer's policies."""
        return QSize(*(self._spec(axis).maximum for axis in range(2)))

    def expandingDirections(self):
        """Return the spacer's expanding orientations."""
        return self._policy.expandingDirections()

    def spacerItem(self):
        """Return this spacer."""
        return self


class QWidgetItem(QLayoutItem):
    """Adapt the widget sizing and geometry protocol to a layout item."""

    def __init__(self, widget):
        super().__init__()
        self._widget = widget

    def _spec(self, axis, width=None):
        widget = self._widget
        policy = widget.sizePolicy()
        if axis == 0:
            flags, stretch = policy.horizontalPolicy(), policy.horizontalStretch()
        else:
            flags, stretch = policy.verticalPolicy(), policy.verticalStretch()
        grow = bool(flags & QSizePolicy.GrowFlag)
        expand = bool(flags & QSizePolicy.ExpandFlag)
        shrink = bool(flags & QSizePolicy.ShrinkFlag)
        ignore = flags & QSizePolicy.IgnoreFlag
        hint = max(0, _dimension(widget.sizeHint(), axis))
        minimum_hint = max(0, _dimension(widget.minimumSizeHint(), axis))
        explicit_minimum = max(0, _dimension(widget.minimumSize(), axis))
        maximum = max(0, _dimension(widget.maximumSize(), axis))
        if axis == 1 and width is not None and widget.hasHeightForWidth():
            requested = widget.heightForWidth(width)
            if requested >= 0:
                hint = minimum_hint = requested
        minimum = (minimum_hint if shrink else hint) if not ignore else 0
        minimum = min(explicit_minimum or minimum, maximum)
        hint = _bounded(0 if ignore else max(hint, minimum_hint), minimum, maximum)
        if not grow:
            maximum = hint
        return ItemSpec(minimum, hint, maximum, stretch, grow, expand, shrink)

    def sizeHint(self):
        """Return the widget's effective preferred size."""
        if self.isEmpty():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).hint for axis in range(2)))

    def minimumSize(self):
        """Return the widget's effective minimum size."""
        if self.isEmpty():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).minimum for axis in range(2)))

    def maximumSize(self):
        """Return the widget's effective maximum size."""
        if self.isEmpty():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).maximum for axis in range(2)))

    def expandingDirections(self):
        """Return the widget's expanding axes that lack explicit alignment."""
        if self.isEmpty():
            return Qt.Orientation(0)
        directions = self._widget.sizePolicy().expandingDirections()
        for axis, mask in enumerate(ALIGN_MASKS):
            if self.alignment() & mask:
                directions &= ~AXES[axis]
        return directions

    def setGeometry(self, rect):
        """Fit the widget into its cell using its bounds and alignment."""
        if not self.isEmpty():
            self._widget.setGeometry(_fit_rect(self, rect))

    def geometry(self):
        """Return a copy of the widget's current rectangle."""
        return QRect(self._widget.geometry())

    def isEmpty(self):
        """Return whether the widget is hidden and its policy releases space."""
        widget = self._widget
        return widget.isHidden() and not widget.sizePolicy().retainSizeWhenHidden()

    def hasHeightForWidth(self):
        """Return whether the widget provides width-dependent heights."""
        return not self.isEmpty() and self._widget.hasHeightForWidth()

    def heightForWidth(self, width):
        """Return the widget's bounded preferred height at this width."""
        if not self.hasHeightForWidth():
            return -1
        return self._spec(1, _content_width(self, width)).hint

    def minimumHeightForWidth(self, width):
        """Return the widget's bounded minimum height at this width."""
        if not self.hasHeightForWidth():
            return -1
        return self._spec(1, _content_width(self, width)).minimum

    def widget(self):
        """Return the wrapped widget."""
        return self._widget

    def controlTypes(self):
        """Return the widget's control category."""
        return self._widget.sizePolicy().controlType()


def _positions(specs, space, spacing, alignment, axis, reverse=False):
    result = distribute(specs, space, spacing)
    if not result:
        return []
    used = sum(result[-1])
    if reverse:
        result = [(used - start - size, size) for start, size in result]
    if reverse and not alignment & ALIGN_MASKS[axis]:
        offset = space - used
    else:
        offset = _offset(space - used, alignment, axis)
    return [(offset + start, size) for start, size in result]
