"""Layout items and shared size and alignment calculations."""

from contextlib import contextmanager
from contextvars import ContextVar

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QRect, QSize, Qt

from .._layoutengine import ItemSpec, distribute
from ..sizepolicy import QSizePolicy

MAX_SIZE = 16777215
AXES = (Qt.Horizontal, Qt.Vertical)
ALIGN_MASKS = (Qt.AlignHorizontal_Mask, Qt.AlignVertical_Mask)
_HORIZONTAL_MASK, _VERTICAL_MASK = map(int, ALIGN_MASKS)
_RIGHT, _BOTTOM = int(Qt.AlignRight), int(Qt.AlignBottom)
_HCENTER, _VCENTER = int(Qt.AlignHCenter), int(Qt.AlignVCenter)
_axis_measurements = ContextVar("kestrelui_axis_measurements", default=None)
_measurement_generation = 0


@contextmanager
def _measurement_pass(stable=None):
    """Share measurements within a pass and reuse width-independent host measurements."""
    measurements = _axis_measurements.get()
    owns_scope = measurements is None or (stable is not None and stable is not measurements[1])
    token = _axis_measurements.set(({}, stable)) if owns_scope else None
    try:
        yield
    finally:
        if token is not None:
            _axis_measurements.reset(token)


def _clear_axis_measurements():
    global _measurement_generation

    measurements = _axis_measurements.get()
    if measurements is not None:
        _measurement_generation += 1
        transient, stable = measurements
        transient.clear()
        if stable is not None:
            stable.clear()


def _dimension(size, axis):
    return size.width() if axis == 0 else size.height()


def _bounded(value, minimum, maximum):
    return min(maximum, max(minimum, value))


def _offset(free, alignment, axis):
    if int(alignment) & (_RIGHT if axis == 0 else _BOTTOM):
        return max(0, free)
    if int(alignment) & (_HCENTER if axis == 0 else _VCENTER):
        return max(0, free) // 2
    return 0


def _layout_measurement(key, calculate, *args):
    measurements = _axis_measurements.get()
    if measurements is None:
        return calculate(*args)
    transient, stable = measurements
    cache = transient if stable is None else stable
    try:
        return cache[key]
    except KeyError:
        generation = _measurement_generation
        result = calculate(*args)
        if generation == _measurement_generation:
            cache[key] = result
        return result


def _axis_spec(item, axis, stretch=0, width=None):
    measurements = _axis_measurements.get()
    if measurements is None:
        with _measurement_pass():
            return _axis_spec(item, axis, stretch, width)
    transient, stable = measurements
    if width is not None and not _layout_measurement(
        (id(item), "height-dependent"), _virtual(item, 'hasHeightForWidth')
    ):
        width = None
    cache = stable if width is None and stable is not None else transient
    key = (id(item), axis, stretch, width)
    try:
        return cache[key]
    except KeyError:
        generation = _measurement_generation
        result = _compute_axis_spec(item, axis, stretch, width)
        if generation == _measurement_generation:
            cache[key] = result
        return result


def _compute_axis_spec(item, axis, stretch, width):
    if isinstance(item, (QWidgetItem, QSpacerItem)):
        spec = item._spec(axis, width)
        if not stretch:
            return spec
        return ItemSpec(spec.minimum, spec.hint, spec.maximum, stretch,
                        spec.grow, spec.expand, spec.shrink)
    minimum = max(0, _dimension(_virtual(item, "minimumSize")(), axis))
    maximum = max(minimum, _dimension(_virtual(item, "maximumSize")(), axis))
    hint = _dimension(_virtual(item, "sizeHint")(), axis)
    if axis == 1 and width is not None and _virtual(item, "hasHeightForWidth")():
        minimum_height = _virtual(item, "minimumHeightForWidth")(width)
        if minimum_height >= 0:
            minimum = minimum_height
        requested = _virtual(item, "heightForWidth")(width)
        if requested >= 0:
            hint = requested
        maximum = max(minimum, hint, maximum)
    return ItemSpec(minimum, _bounded(hint, minimum, maximum), maximum, stretch,
                    maximum > hint, bool(_virtual(item, "expandingDirections")() & AXES[axis]))


def _content_width(item, available):
    spec = _axis_spec(item, 0)
    if int(type(item).alignment(item)) & _HORIZONTAL_MASK:
        available = min(available, spec.hint)
    return _bounded(available, spec.minimum, spec.maximum)


def _fit_rect(item, rect):
    width = _content_width(item, rect.width())
    vertical = _axis_spec(item, 1, width=width)
    alignment = int(type(item).alignment(item))
    height = rect.height()
    if alignment & _VERTICAL_MASK:
        height = min(height, vertical.hint)
    height = _bounded(height, vertical.minimum, vertical.maximum)
    return QRect(rect.x() + _offset(rect.width() - width, alignment & _HORIZONTAL_MASK or _HCENTER, 0),
                 rect.y() + _offset(rect.height() - height, alignment & _VERTICAL_MASK or _VCENTER, 1),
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
        return _virtual(self, "heightForWidth")(width)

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
        type(self).changeSize(self, w, h, hPolicy, vPolicy)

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
        policy = type(widget).sizePolicy(widget)
        if axis == 0:
            flags, stretch = policy.horizontalPolicy(), policy.horizontalStretch()
        else:
            flags, stretch = policy.verticalPolicy(), policy.verticalStretch()
        grow = bool(flags & QSizePolicy.GrowFlag)
        expand = bool(flags & QSizePolicy.ExpandFlag)
        shrink = bool(flags & QSizePolicy.ShrinkFlag)
        ignore = flags & QSizePolicy.IgnoreFlag
        hint = max(0, _dimension(_virtual(widget, "sizeHint")(), axis))
        minimum_hint = max(0, _dimension(_virtual(widget, "minimumSizeHint")(), axis))
        explicit_minimum = max(0, _dimension(type(widget).minimumSize(widget), axis))
        maximum = max(0, _dimension(type(widget).maximumSize(widget), axis))
        if axis == 1 and width is not None and _virtual(widget, "hasHeightForWidth")():
            requested = _virtual(widget, "heightForWidth")(width)
            if requested >= 0:
                hint = minimum_hint = requested
        minimum = (minimum_hint if shrink else hint) if not ignore else 0
        app = getattr(widget, "_kestrel_app", None)
        strut = _dimension(app._global_strut, axis) if app is not None else 0
        minimum = min(max(explicit_minimum or minimum, strut), maximum)
        hint = _bounded(0 if ignore else max(hint, minimum_hint), minimum, maximum)
        if not grow:
            maximum = hint
        return ItemSpec(minimum, hint, maximum, stretch, grow, expand, shrink)

    def sizeHint(self):
        """Return the widget's effective preferred size."""
        if _virtual(self, "isEmpty")():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).hint for axis in range(2)))

    def minimumSize(self):
        """Return the widget's effective minimum size."""
        if _virtual(self, "isEmpty")():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).minimum for axis in range(2)))

    def maximumSize(self):
        """Return the widget's effective maximum size."""
        if _virtual(self, "isEmpty")():
            return QSize(0, 0)
        return QSize(*(self._spec(axis).maximum for axis in range(2)))

    def expandingDirections(self):
        """Return the widget's expanding axes that lack explicit alignment."""
        if _virtual(self, "isEmpty")():
            return Qt.Orientation(0)
        directions = type(self._widget).sizePolicy(self._widget).expandingDirections()
        for axis, mask in enumerate(ALIGN_MASKS):
            if type(self).alignment(self) & mask:
                directions &= ~AXES[axis]
        return directions

    def setGeometry(self, rect):
        """Fit the widget into its cell using its bounds and alignment."""
        if not _virtual(self, "isEmpty")():
            type(self._widget).setGeometry(self._widget, _fit_rect(self, rect))

    def geometry(self):
        """Return a copy of the widget's current rectangle."""
        return QRect(self._widget.geometry())

    def isEmpty(self):
        """Return whether the widget is hidden and its policy releases space."""
        widget = self._widget
        return type(widget).isHidden(widget) and not type(widget).sizePolicy(widget).retainSizeWhenHidden()

    def hasHeightForWidth(self):
        """Return whether the widget provides width-dependent heights."""
        return not _virtual(self, "isEmpty")() and _virtual(self._widget, "hasHeightForWidth")()

    def heightForWidth(self, width):
        """Return the widget's bounded preferred height at this width."""
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        return self._spec(1, _content_width(self, width)).hint

    def minimumHeightForWidth(self, width):
        """Return the widget's bounded minimum height at this width."""
        if not _virtual(self, "hasHeightForWidth")():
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
