"""Integer pixel regions backed by Skia's run-length region type."""

from enum import IntEnum

import skia

from kestrelui.core import QPoint, QRect, Qt

from ._geometry import _from_rect, _sk_irect, _sk_rect
from .polygon import QPolygon


class QRegion:
    """A set of integer pixels with rectangle-based iteration."""

    __slots__ = ("_region",)

    def swap(self, other):
        """Exchange the covered pixels with another region."""
        self._region, other._region = other._region, self._region

    class RegionType(IntEnum):
        """Select a rectangular or elliptical source shape."""

        Rectangle, Ellipse = range(2)

    Rectangle, Ellipse = RegionType

    def __init__(self, *args):
        if len(args) == 1 and isinstance(args[0], QRect):
            self._region = skia.Region(_sk_irect(args[0])) if not args[0].isEmpty() else skia.Region()
            return
        self._region = skia.Region()
        if not args:
            return
        first, *rest = args
        if isinstance(first, QRegion):
            self._region.setRegion(first._region)
        elif isinstance(first, QPolygon):
            path = first._as_path()
            path.setFillRule(rest[0] if rest else Qt.OddEvenFill)
            self._region = self._from_path(path._path)._region
        else:
            if isinstance(first, QRect):
                rect, kind = first, rest[0] if rest else self.Rectangle
            else:
                rect, kind = QRect(*args[:4]), args[4] if len(args) == 5 else self.Rectangle
            if not rect.isEmpty():
                if kind == self.Ellipse:
                    self._region = self._from_path(skia.Path.Oval(_sk_rect(rect)))._region
                else:
                    self._region.setRect(_sk_irect(rect))

    @classmethod
    def _from_path(cls, path):
        result = cls()
        bounds = path.getBounds().roundOut()
        result._region.setPath(path, skia.Region(bounds))
        return result

    def _boundary(self):
        path = skia.Path()
        self._region.getBoundaryPath(path)
        return path

    def isEmpty(self):
        """Return whether this region contains any pixels."""
        return self._region.isEmpty()

    isNull = isEmpty

    def boundingRect(self):
        """Return the rectangle enclosing all included pixels."""
        return _from_rect(self._region.getBounds(), True)

    def rects(self):
        """Return the nonoverlapping rectangular runs of the region."""
        return [_from_rect(rect, True) for rect in self._region.iterator()]

    def rectCount(self):
        """Return the number of rectangles in the region."""
        return self._region.computeRegionComplexity()

    def setRects(self, rects):
        """Replace the region with the union of the given rectangles."""
        self._region.setRects([_sk_irect(rect) for rect in rects if not rect.isEmpty()])

    def contains(self, value):
        """Test whether a point is inside or a rectangle overlaps this region."""
        if isinstance(value, QPoint):
            return self._region.contains(value.x(), value.y())
        return self._region.intersects(_sk_irect(value))

    def intersects(self, other):
        """Test whether a rectangle or region overlaps this region."""
        return self._region.intersects(other._region if isinstance(other, QRegion) else _sk_irect(other))

    def _operate(self, other, op):
        result = QRegion()
        result._region.op(self._region, other._region if isinstance(other, QRegion) else _sk_irect(other), op)
        return result

    def _add_damage(self, region):
        self._region.op(region._region, skia.Region.kUnion_Op)

    def _clip_damage(self, rect):
        self._region.op(_sk_irect(rect), skia.Region.kIntersect_Op)

    def united(self, other):
        """Return the pixels in either operand."""
        return self._operate(other, skia.Region.kUnion_Op)

    def intersected(self, other):
        """Return the pixels common to both operands."""
        return self._operate(other, skia.Region.kIntersect_Op)

    def subtracted(self, other):
        """Return this region with the other operand removed."""
        return self._operate(other, skia.Region.kDifference_Op)

    def xored(self, other):
        """Return pixels belonging to exactly one operand."""
        return self._operate(other, skia.Region.kXOR_Op)

    __or__ = __add__ = united
    __and__ = intersected
    __sub__ = subtracted
    __xor__ = xored

    def translate(self, dx, dy=None):
        """Move this region by an integer displacement."""
        if dy is None:
            dx, dy = dx.x(), dx.y()
        self._region = self._region.translate(dx, dy)

    def translated(self, dx, dy=None):
        """Return a translated copy of this region."""
        if dy is None:
            dx, dy = dx.x(), dx.y()
        result = QRegion.__new__(QRegion)
        result._region = self._region.translate(dx, dy)
        return result

    def __eq__(self, other):
        if not isinstance(other, QRegion):
            return NotImplemented
        return self.rects() == other.rects()

    def __bool__(self):
        return not self.isEmpty()
