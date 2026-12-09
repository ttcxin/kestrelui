"""Raster paint-device interfaces."""

import math


class QPaintDevice:
    """Base class for targets that can supply a canvas to a painter."""

    __slots__ = ("_painting", "_engine")
    _engine_type = 10

    def __init__(self):
        self._painting = False
        self._engine = None

    def paintEngine(self):
        """Return the backend engine associated with the paint device."""
        from .paintengine import _KitePaintEngine

        if self._engine is None:
            self._engine = _KitePaintEngine(self, self._engine_type)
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
        return float(self.devicePixelRatio())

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
