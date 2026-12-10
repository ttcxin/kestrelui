"""Raster paint-device interfaces."""

import math
from enum import IntEnum

from kestrelui.core._dispatch import _virtual


class QPaintDevice:
    """Base class for targets that can supply a canvas to a painter."""

    __slots__ = ("_painting", "_engine")
    _engine_type = 10

    class PaintDeviceMetric(IntEnum):
        """Identify geometry, resolution and color metrics exposed by a device."""

        (PdmWidth, PdmHeight, PdmWidthMM, PdmHeightMM, PdmNumColors, PdmDepth, PdmDpiX, PdmDpiY,
         PdmPhysicalDpiX, PdmPhysicalDpiY, PdmDevicePixelRatio, PdmDevicePixelRatioScaled) = range(1, 13)

    locals().update(PaintDeviceMetric.__members__)

    def __init__(self):
        self._painting = False
        self._engine = None

    def paintEngine(self):
        """Return the backend engine associated with the paint device."""
        from .paintengine import _KestrelPaintEngine

        if self._engine is None:
            self._engine = _KestrelPaintEngine(self, self._engine_type)
        return self._engine

    def paintingActive(self):
        """Return whether a painter currently owns the device."""
        return self._painting

    def width(self):
        """Return the device width in pixels."""
        raise NotImplementedError

    def height(self):
        """Return the device height in pixels."""
        raise NotImplementedError

    def devicePixelRatio(self):
        """Return the ratio of physical pixels to logical units."""
        return 1.

    def devicePixelRatioF(self):
        """Return the device-pixel ratio as a float."""
        return float(type(self).devicePixelRatio(self))

    @staticmethod
    def devicePixelRatioFScale():
        """Return the fixed-point scale for the fractional device ratio metric."""
        return 65536.

    def metric(self, metric):
        """Read a measurement, using logical 96 dpi for generic raster devices."""
        if metric == self.PdmWidth:
            return type(self).width(self)
        if metric == self.PdmHeight:
            return type(self).height(self)
        if metric == self.PdmWidthMM:
            return math.floor(type(self).width(self) * 25.4 / 96 + .5)
        if metric == self.PdmHeightMM:
            return math.floor(type(self).height(self) * 25.4 / 96 + .5)
        if metric == self.PdmDepth:
            return 32
        if metric in (self.PdmDpiX, self.PdmDpiY, self.PdmPhysicalDpiX, self.PdmPhysicalDpiY):
            return 96
        if metric == self.PdmDevicePixelRatio:
            return int(type(self).devicePixelRatio(self))
        if metric == self.PdmDevicePixelRatioScaled:
            return math.floor(type(self).devicePixelRatio(self) * type(self).devicePixelRatioFScale() + .5)
        return 0

    def depth(self):
        """Return the number of bits per pixel."""
        return _virtual(self, "metric")(self.PdmDepth)

    def colorCount(self):
        """Return the number of palette colors reported by this device."""
        return _virtual(self, "metric")(self.PdmNumColors)

    def widthMM(self):
        """Return the device width in whole millimeters."""
        return _virtual(self, "metric")(self.PdmWidthMM)

    def heightMM(self):
        """Return the device height in whole millimeters."""
        return _virtual(self, "metric")(self.PdmHeightMM)

    def logicalDpiX(self):
        """Return the horizontal layout resolution in dots per inch."""
        return _virtual(self, "metric")(self.PdmDpiX)

    def logicalDpiY(self):
        """Return the vertical layout resolution in dots per inch."""
        return _virtual(self, "metric")(self.PdmDpiY)

    def physicalDpiX(self):
        """Return the horizontal physical resolution in dots per inch."""
        return _virtual(self, "metric")(self.PdmPhysicalDpiX)

    def physicalDpiY(self):
        """Return the vertical physical resolution in dots per inch."""
        return _virtual(self, "metric")(self.PdmPhysicalDpiY)

    def _begin_paint(self):
        raise NotImplementedError

    def _end_paint(self):
        pass


class _SkiaCanvasDevice(QPaintDevice):
    """Wrap a caller-owned canvas and its physical backing-store dimensions."""

    __slots__ = ("_canvas", "_width", "_height", "_dpr")

    def __init__(self, canvas, width, height, dpr=1.):
        super().__init__()
        if not math.isfinite(dpr) or dpr <= 0:
            raise ValueError("device-pixel ratio must be positive and finite")
        self._canvas, self._width, self._height, self._dpr = canvas, width, height, dpr

    def width(self):
        """Return the physical width of the backing store."""
        return self._width

    def height(self):
        """Return the physical height of the backing store."""
        return self._height

    def devicePixelRatio(self):
        """Return the backing store's physical-to-logical ratio."""
        return self._dpr

    def _begin_paint(self):
        return self._canvas
