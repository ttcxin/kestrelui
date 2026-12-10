"""Paired label and field rows with configurable wrapping and growth."""

from enum import IntEnum

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QObject, QRect, Qt, delete

from .._layoutengine import ItemSpec
from .base import _AxisSpacedLayout
from .items import (ALIGN_MASKS, MAX_SIZE, QLayoutItem, QWidgetItem, _axis_spec,
                    _bounded, _layout_measurement, _offset, _positions)


def _as_item(widget_or_layout):
    return widget_or_layout if isinstance(widget_or_layout, QLayoutItem) else QWidgetItem(widget_or_layout)



from collections import namedtuple as _namedtuple


_TakeRowResult = _namedtuple("TakeRowResult", "labelItem fieldItem")

class QFormLayout(_AxisSpacedLayout):
    """Arrange labels beside fields, with support for full-width and wrapped rows."""

    class FieldGrowthPolicy(IntEnum):
        """Control which field widths can exceed their preferred size."""

        FieldsStayAtSizeHint = 0
        ExpandingFieldsGrow = 1
        AllNonFixedFieldsGrow = 2

    class RowWrapPolicy(IntEnum):
        """Choose when a label appears above its field."""

        DontWrapRows = 0
        WrapLongRows = 1
        WrapAllRows = 2

    class ItemRole(IntEnum):
        """Identify the label, field, or full-width item of a row."""

        LabelRole = 0
        FieldRole = 1
        SpanningRole = 2

    @staticmethod
    def _labelFactory(text):
        from ..label import _form_label

        return _form_label(text)

    def __init__(self, parent=None):
        self._row_count = 0
        self._label_alignment = Qt.AlignLeft
        self._form_alignment = Qt.AlignLeft | Qt.AlignTop
        self._field_growth = self.AllNonFixedFieldsGrow
        self._row_wrap = self.DontWrapRows
        super().__init__(parent)

    def addRow(self, *args):
        """Append a label/field pair or a single full-width widget or layout."""
        type(self).insertRow(self, type(self).rowCount(self), *args)

    def insertRow(self, row, *args):
        """Insert a row and create a buddy label when given label text."""
        if len(args) == 1:
            items = [(self.SpanningRole, _as_item(args[0]))]
        else:
            label, field = args
            if isinstance(label, str):
                factory = type(self)._labelFactory
                if factory is None:
                    raise RuntimeError("QFormLayout requires a QLabel factory for string labels")
                label = factory(label)
                if not isinstance(field, QLayoutItem):
                    label.setBuddy(field)
            items = [(self.FieldRole, _as_item(field))]
            if label is not None:
                items.insert(0, (self.LabelRole, _as_item(label)))
        layouts = [_virtual(item, "layout")() for _, item in items if _virtual(item, "layout")() is not None]
        if len(set(layouts)) != len(layouts):
            raise ValueError("a form row cannot contain the same layout twice")
        for layout in layouts:
            self._check_child_layout(layout)
        row = self._row_count if row < 0 else min(row, self._row_count)
        for entry in self._entries:
            old_row, role = entry.data
            if old_row >= row:
                entry.data = old_row + 1, role
        self._row_count += 1
        for role, item in items:
            self._insert_form_item(row, role, item)

    def _insert_form_item(self, row, role, item):
        index = next((index for index, entry in enumerate(self._entries)
                      if entry.data > (row, role)), len(self._entries))
        self._insert_entry(index, item, (row, role))

    def addWidget(self, widget):
        """Append a full-width widget row."""
        type(self).addRow(self, widget)

    def addLayout(self, layout):
        """Append a full-width nested layout row."""
        type(self).addRow(self, layout)

    def addItem(self, item):
        """Append a full-width layout item row."""
        type(self).addRow(self, item)

    def rowCount(self):
        """Return the number of rows, including unfilled rows."""
        return self._row_count

    def itemAt(self, index, role=None):
        """Return an item by linear index or by row and role."""
        if role is None:
            return super().itemAt(index)
        for entry in self._entries:
            if entry.data == (index, role):
                return entry.item
        return None

    def setItem(self, row, role, item):
        """Fill an unoccupied slot, creating rows up to the requested index."""
        role = self.ItemRole(role)
        if row < 0 or _virtual(self, "itemAt")(row, role) is not None:
            return
        if role == self.SpanningRole:
            if _virtual(self, "itemAt")(row, self.LabelRole) or _virtual(self, "itemAt")(row, self.FieldRole):
                return
        elif _virtual(self, "itemAt")(row, self.SpanningRole):
            return
        if _virtual(item, "layout")() is not None:
            self._check_child_layout(_virtual(item, "layout")())
        self._row_count = max(self._row_count, row + 1)
        self._insert_form_item(row, role, item)

    def setWidget(self, row, role, widget):
        """Set a widget in an unoccupied form slot."""
        type(self).setItem(self, row, role, QWidgetItem(widget))

    def setLayout(self, row, role, layout):
        """Set a nested layout in an unoccupied form slot."""
        type(self).setItem(self, row, role, layout)

    def getItemPosition(self, index):
        """Return an item's row and role, or a row of -1."""
        if super().itemAt(index) is None:
            return -1, self.LabelRole
        return self._entries[index].data

    def getWidgetPosition(self, widget):
        """Return an immediate widget's row and role, or a row of -1."""
        return type(self).getItemPosition(self, _virtual(self, "indexOf")(widget))

    def getLayoutPosition(self, layout):
        """Return an immediate child layout's row and role, or a row of -1."""
        return type(self).getItemPosition(self, _virtual(self, "indexOf")(layout))

    def labelForField(self, field):
        """Return the label widget for a field widget or layout, if present."""
        row, role = type(self).getItemPosition(self, _virtual(self, "indexOf")(field))
        label = _virtual(self, "itemAt")(row, self.LabelRole) if role == self.FieldRole else None
        return label.widget() if label is not None else None

    TakeRowResult = _TakeRowResult

    def removeRow(self, target):
        """Remove and destroy the contents of a row."""
        for item in type(self).takeRow(self, target):
            if item is not None:
                self._delete_row_item(item)

    def takeRow(self, target):
        """Remove a row and return its layout items with their contents intact."""
        row = target if isinstance(target, int) else type(self).getItemPosition(self, _virtual(self, "indexOf")(target))[0]
        if not 0 <= row < self._row_count:
            return self.TakeRowResult(None, None)
        removed = [(index, entry.data[1]) for index, entry in enumerate(self._entries) if entry.data[0] == row]
        items = {role: _virtual(self, "takeAt")(index) for index, role in reversed(removed)}
        self._row_count -= 1
        for entry in self._entries:
            old_row, role = entry.data
            if old_row > row:
                entry.data = old_row - 1, role
        _virtual(self, "invalidate")()
        return self.TakeRowResult(items.get(self.LabelRole), items.get(self.FieldRole, items.get(self.SpanningRole)))

    @classmethod
    def _delete_row_item(cls, item):
        widget = _virtual(item, "widget")()
        layout = _virtual(item, "layout")()
        if layout is not None:
            while layout.count():
                cls._delete_row_item(layout.takeAt(layout.count() - 1))
            delete(layout)
        elif isinstance(widget, QObject):
            delete(widget)
        elif widget is not None:
            widget.setParent(None)

    def labelAlignment(self):
        """Return the alignment of labels within their column."""
        return self._label_alignment

    def setLabelAlignment(self, alignment):
        """Set the alignment of labels within their column."""
        self._label_alignment = Qt.AlignmentFlag(alignment)
        _virtual(self, "invalidate")()

    def formAlignment(self):
        """Return the alignment of the rows within the available rectangle."""
        return self._form_alignment

    def setFormAlignment(self, alignment):
        """Set the alignment of the rows within the available rectangle."""
        self._form_alignment = Qt.AlignmentFlag(alignment)
        _virtual(self, "invalidate")()

    def fieldGrowthPolicy(self):
        """Return the configured rule for field width growth."""
        return self._field_growth

    def setFieldGrowthPolicy(self, policy):
        """Choose which fields can grow wider than their preferred width."""
        self._field_growth = self.FieldGrowthPolicy(policy)
        _virtual(self, "invalidate")()

    def rowWrapPolicy(self):
        """Return the configured row wrapping policy."""
        return self._row_wrap

    def setRowWrapPolicy(self, policy):
        """Choose when label/field pairs wrap onto two lines."""
        self._row_wrap = self.RowWrapPolicy(policy)
        _virtual(self, "invalidate")()

    def _rows(self):
        return _layout_measurement((id(self), "rows"), self._collect_rows)

    def _collect_rows(self):
        by_row = {}
        for entry in self._entries:
            if not _virtual(entry.item, "isEmpty")():
                row, role = entry.data
                by_row.setdefault(row, {})[role] = entry.item
        return [(items.get(self.LabelRole), items.get(self.FieldRole, items.get(self.SpanningRole)))
                for items in by_row.values()]

    def _field_width(self, spec, available):
        if self._field_growth == self.FieldsStayAtSizeHint or (
            self._field_growth == self.ExpandingFieldsGrow and not (spec.expand or spec.stretch)
        ) or not spec.grow:
            available = min(available, spec.hint)
        return _bounded(available, spec.minimum, spec.maximum)

    def _measured_rows(self, rows):
        return _layout_measurement((id(self), "columns"), self._measure_rows, rows)

    @staticmethod
    def _measure_rows(rows):
        return [(label, field, _axis_spec(label, 0) if label is not None else None,
                 _axis_spec(field, 0) if field is not None else None) for label, field in rows]

    def _lines(self, rows, width):
        measured = self._measured_rows(rows)
        label_width = max((ls.hint for _, _, ls, fs in measured if ls and fs), default=0)
        gap = type(self).horizontalSpacing(self)
        wrap_all = self._row_wrap == self.WrapAllRows
        wrap_long = self._row_wrap == self.WrapLongRows

        def _wraps(ls, fs):
            return ls and fs and (wrap_all or (wrap_long and label_width + gap + fs.minimum > width))

        wrapped = [_wraps(ls, fs) for _, _, ls, fs in measured]
        paired = [(ls, fs) for (_, _, ls, fs), wrap in zip(measured, wrapped)
                  if ls and fs and not wrap]
        if paired:
            lower = max(ls.minimum for ls, _ in paired)
            preferred = max(ls.hint for ls, _ in paired)
            field_minimum = max(fs.minimum for _, fs in paired)
            label_width = _bounded(width - gap - field_minimum, lower, preferred)
        for (label, field, ls, fs), wrap in zip(measured, wrapped):
            if ls is not None:
                label_space = label_width if fs and not wrap else width
                lw = _bounded(min(label_space, ls.hint), ls.minimum, ls.maximum)
                label_cell = (label, _offset(label_space - lw, self._label_alignment, 0), lw, True)
            if fs is not None:
                field_x = label_width + gap if ls and not wrap else 0
                fw = self._field_width(fs, width - field_x)
                field_cell = (field, field_x, fw, False)
            if ls and fs and not wrap:
                yield [label_cell, field_cell]
            else:
                if ls:
                    yield [label_cell]
                if fs:
                    yield [field_cell]

    def _preferred_width(self, rows, attribute):
        labels = [_axis_spec(label, 0) for label, _ in rows if label is not None]
        shared_label = max((getattr(spec, attribute) for spec in labels), default=0)
        width = shared_label
        wrap = self._row_wrap == self.WrapAllRows or (
            attribute == "minimum" and self._row_wrap == self.WrapLongRows
        )
        for label, field in rows:
            if field is not None:
                spec = _axis_spec(field, 0)
                offset = shared_label + type(self).horizontalSpacing(self) if label is not None and not wrap else 0
                width = max(width, offset + getattr(spec, attribute))
        return width

    def _line_specs(self, lines, use_hfw=True):
        specs = []
        for line in lines:
            cells = [_axis_spec(item, 1, width=width if use_hfw else None)
                     for item, _, width, _ in line]
            hint = max(spec.hint for spec in cells)
            expand = any(spec.expand for spec in cells)
            stretch = max(spec.stretch for spec in cells)
            maximum = max(spec.maximum for spec in cells) if expand or stretch else hint
            specs.append(ItemSpec(max(spec.minimum for spec in cells), hint, maximum, stretch,
                                  expand, expand))
        return specs

    def _measure(self, attribute):
        rows = self._rows()
        width = self._preferred_width(rows, attribute)
        lines = list(self._lines(rows, width))
        specs = self._line_specs(lines, use_hfw=False)
        height = sum(getattr(spec, attribute) for spec in specs)
        return self._outer_size(width, height + max(0, len(lines) - 1) * type(self).verticalSpacing(self))

    def sizeHint(self):
        """Return the preferred size for the configured rows."""
        return self._measure("hint")

    def minimumSize(self):
        """Return the minimum size for the configured wrapping policy."""
        return self._measure("minimum")

    def hasHeightForWidth(self):
        """Return whether wrapping or a child makes height depend on width."""
        return (self._row_wrap == self.WrapLongRows and bool(self._rows())) or super().hasHeightForWidth()

    def _height_for_width(self, width, attribute):
        if not _virtual(self, "hasHeightForWidth")():
            return -1
        left, top, right, bottom = type(self).getContentsMargins(self)
        lines = self._plan(self._aligned_width(width) - left - right)
        height = sum(getattr(spec, attribute) for spec in self._line_specs(lines))
        return top + bottom + height + max(0, len(lines) - 1) * type(self).verticalSpacing(self)

    def heightForWidth(self, width):
        """Return the preferred height of rows after wrapping at this width."""
        return self._height_for_width(width, "hint")

    def minimumHeightForWidth(self, width):
        """Return the minimum height of rows after wrapping at this width."""
        return self._height_for_width(width, "minimum")

    def _width_capacity(self, rows):
        measured = self._measured_rows(rows)
        max_label = max((ls.hint for _, _, ls, _ in measured if ls is not None), default=0)
        gap = type(self).horizontalSpacing(self)
        capacity = max((self._field_width(fs, MAX_SIZE) + (
            max_label + gap if ls is not None and self._row_wrap != self.WrapAllRows else 0
        ) for _, _, ls, fs in measured if fs is not None), default=0)
        return max(max_label, capacity)

    def _plan(self, width):
        rows = self._rows()
        capacity = _layout_measurement((id(self), "capacity"), self._width_capacity, rows)
        group_width = min(max(0, width), capacity)
        lines = list(self._lines(rows, group_width))
        used = max((x + length for line in lines for _, x, length, _ in line), default=0)
        offset = _offset(width - used, self._form_alignment | type(self).alignment(self), 0)
        return [[(item, x + offset, length, label) for item, x, length, label in line]
                for line in lines]

    def _arrange(self, rect):
        lines = self._plan(rect.width())
        if self._row_wrap == self.WrapLongRows or _virtual(self, "hasHeightForWidth")():
            specs = self._line_specs(lines)
        else:
            specs = _layout_measurement((id(self), "line-specs"), self._line_specs, lines, False)
        positions = _positions(specs, rect.height(), type(self).verticalSpacing(self),
                               self._form_alignment | type(self).alignment(self), 1)
        for line, (y, height) in zip(lines, positions):
            for item, x, width, label in line:
                top, length = y, height
                if label and self._label_alignment & ALIGN_MASKS[1]:
                    vertical = _axis_spec(item, 1, width=width)
                    length = _bounded(min(height, vertical.hint), vertical.minimum, vertical.maximum)
                    top += _offset(height - length, self._label_alignment, 1)
                _virtual(item, "setGeometry")(QRect(rect.x() + x, rect.y() + top, width, length))


for _enum in (QFormLayout.FieldGrowthPolicy, QFormLayout.RowWrapPolicy, QFormLayout.ItemRole):
    for _name, _value in _enum.__members__.items():
        setattr(QFormLayout, _name, _value)
