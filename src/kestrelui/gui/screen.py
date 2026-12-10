"""Logical desktop display information."""

import skia

from kestrelui.core._dispatch import _signal
from kestrelui.core import QObject, QRect, Signal

from .image import QImage, QPixmap


class QScreen(QObject):
    """Expose the platform's geometry and scaling for one display."""

    logicalDotsPerInchChanged = Signal(float)
    physicalDotsPerInchChanged = Signal(float)

    def __init__(self, info, parent=None):
        super().__init__(parent)
        self._info = info

    def geometry(self):
        """Return the full desktop rectangle occupied by the screen."""
        return QRect(*self._info.geometry)

    def availableGeometry(self):
        """Return the usable desktop rectangle."""
        return QRect(*self._info.available_geometry)

    def size(self):
        """Return the full display size in logical pixels."""
        return QScreen.geometry(self).size()

    def availableSize(self):
        """Return the usable display size in logical pixels."""
        return QScreen.availableGeometry(self).size()

    def grabWindow(self, window=0, x=0, y=0, width=-1, height=-1):
        """Capture a rectangle of a Kestrel window identified by its native ID."""
        from .window import QWindow

        app = type(self).parent(self)
        target = app._windows.get(int(window)) if app is not None else None
        if target is None:
            return QPixmap()
        if not isinstance(target, QWindow):
            return type(target).grab(target, QRect(x, y, width, height))
        if not target.isExposed() or target._handle is None:
            return QPixmap()
        dpr = target.devicePixelRatio()
        width = target.width() - x if width < 0 else width
        height = target.height() - y if height < 0 else height
        if min(width, height) <= 0:
            return QPixmap()
        snapshot = target._handle.backingStore().makeImageSnapshot()
        pixels = snapshot.toarray(colorType=skia.kRGBA_8888_ColorType,
                                  alphaType=skia.kUnpremul_AlphaType)
        image = QImage._from_rgba(pixels, QImage.Format_ARGB32, dpr)
        bounds = QRect(round(x * dpr), round(y * dpr),
                       round(width * dpr), round(height * dpr))
        return QPixmap.fromImage(image.copy(bounds))

    def devicePixelRatio(self):
        """Return physical pixels per logical pixel."""
        return self._info.dpr

    def logicalDotsPerInch(self):
        """Return the logical desktop DPI."""
        return 96 * type(self).devicePixelRatio(self)

    def physicalDotsPerInch(self):
        """Return the platform scale expressed relative to a 96 DPI display."""
        return 96 * type(self).devicePixelRatio(self)

    def logicalDotsPerInchX(self):
        """Return the logical horizontal resolution in dots per inch."""
        return QScreen.logicalDotsPerInch(self)

    def logicalDotsPerInchY(self):
        """Return the logical vertical resolution in dots per inch."""
        return QScreen.logicalDotsPerInch(self)

    def physicalDotsPerInchX(self):
        """Return the horizontal DPI estimated from the platform scale."""
        return QScreen.physicalDotsPerInch(self)

    def physicalDotsPerInchY(self):
        """Return the vertical DPI estimated from the platform scale."""
        return QScreen.physicalDotsPerInch(self)

    def _replace_info(self, info):
        old_dpr = type(self).devicePixelRatio(self)
        self._info = info
        if info.dpr != old_dpr:
            _signal(self, "logicalDotsPerInchChanged").emit(type(self).logicalDotsPerInch(self))
            _signal(self, "physicalDotsPerInchChanged").emit(type(self).physicalDotsPerInch(self))

    def refreshRate(self):
        """Return the nominal refresh rate in hertz."""
        return self._info.refresh_rate

    def name(self):
        """Return the display name."""
        return self._info.name
