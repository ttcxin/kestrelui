"""Stroke styles and pen state."""

import math

from kestrelui.core import Qt
from kestrelui.core.geometry import _round

from .brush import QBrush
from .path import _CAPS, _DASHES, _JOINS, _stroke_paint


class QPen:
    """A stroke brush, width, cap, join and dash pattern."""

    _value_fields = ("_brush", "_width", "_style", "_cap", "_join", "_miter", "_cosmetic",
                     "_dashes", "_offset")
    __slots__ = (*_value_fields, "__dict__")

    def swap(self, other):
        """Exchange stroke settings with another pen."""
        for name in self._value_fields:
            first, second = getattr(self, name), getattr(other, name)
            setattr(self, name, second)
            setattr(other, name, first)

    def __init__(self, value=None, width=1., style=Qt.SolidLine, cap=Qt.SquareCap, join=Qt.BevelJoin):
        if isinstance(value, QPen):
            for attr in QPen._value_fields:
                setattr(self, attr, getattr(value, attr))
            self._brush = QBrush(value._brush)
            return
        self._width, self._style, self._cap, self._join = 1., Qt.SolidLine, Qt.SquareCap, Qt.BevelJoin
        self._miter, self._cosmetic, self._dashes, self._offset = 2., False, (), 0.
        if value is None or isinstance(value, Qt.PenStyle):
            self._brush = QBrush(Qt.black)
        else:
            self._brush = QBrush(value)
        if isinstance(value, Qt.PenStyle):
            self.setStyle(value)
        elif value is not None:
            self.setWidthF(width)
            self.setStyle(style)
            self.setCapStyle(cap)
            self.setJoinStyle(join)

    def brush(self):
        """Return a copy of the stroke brush."""
        return QBrush(self._brush)

    def setBrush(self, brush):
        """Replace the stroke brush."""
        self._brush = QBrush(brush)

    def color(self):
        """Return a copy of the stroke colour."""
        return self._brush.color()

    def setColor(self, color):
        """Replace the stroke brush with a solid colour."""
        self._brush = QBrush(color)

    def width(self):
        """Return the stroke width rounded to an integer."""
        return _round(self._width)

    def widthF(self):
        """Return the stroke width as a float."""
        return self._width

    def setWidth(self, width):
        """Set the width, with zero selecting a one-pixel cosmetic stroke."""
        self.setWidthF(width)

    def setWidthF(self, width):
        """Set the floating-point stroke width."""
        if math.isfinite(width) and width >= 0:
            self._width = float(width)

    def style(self):
        """Return the line style."""
        return self._style

    def setStyle(self, style):
        """Set a line style and select its predefined dash intervals."""
        style = Qt.PenStyle(style)
        if style != self._style:
            self._style = style
            self._offset = 0.
            self._dashes = _DASHES.get(style, ())

    def dashPattern(self):
        """Return the dash and gap lengths in units of pen width."""
        return list(self._dashes)

    def setDashPattern(self, pattern):
        """Set alternating dash and gap lengths and select custom dashing."""
        values = tuple(float(value) for value in pattern)
        if values and all(math.isfinite(value) and value > 0 for value in values):
            self._style = Qt.CustomDashLine
            self._dashes = values if len(values) % 2 == 0 else values * 2

    def dashOffset(self):
        """Return the distance into the dash pattern where the stroke starts."""
        return self._offset

    def setDashOffset(self, offset):
        """Set the phase of the dash pattern."""
        if math.isfinite(offset) and self._dashes:
            self._style = Qt.CustomDashLine
            self._offset = float(offset)

    def capStyle(self):
        """Return the shape of open stroke ends."""
        return self._cap

    def setCapStyle(self, style):
        """Set the shape of open stroke ends."""
        if style in _CAPS:
            self._cap = Qt.PenCapStyle(style)

    def joinStyle(self):
        """Return the shape of stroke corners."""
        return self._join

    def setJoinStyle(self, style):
        """Set the shape of stroke corners."""
        if style in _JOINS:
            self._join = Qt.PenJoinStyle(style)

    def miterLimit(self):
        """Return the miter limit measured in stroke widths."""
        return self._miter

    def setMiterLimit(self, limit):
        """Set the maximum distance a miter may extend."""
        if math.isfinite(limit) and limit >= 0:
            self._miter = float(limit)

    def isCosmetic(self):
        """Return whether the width is measured in device pixels."""
        return self._cosmetic or self._width == 0.

    def setCosmetic(self, cosmetic):
        """Choose whether the transform scales the pen's width."""
        self._cosmetic = bool(cosmetic)

    def isSolid(self):
        """Return whether the stroke is a continuous solid line."""
        return self._style == Qt.SolidLine

    def _paint(self, *, dashed=True):
        return _stroke_paint(self._width or 1., self._cap, self._join, self._miter,
                             self._dashes if dashed else (), self._offset, miter_in_widths=self._join != Qt.SvgMiterJoin)

    def __eq__(self, other):
        if not isinstance(other, QPen):
            return NotImplemented
        return all(getattr(self, attr) == getattr(other, attr) for attr in QPen._value_fields)
