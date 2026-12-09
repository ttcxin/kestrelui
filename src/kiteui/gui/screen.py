"""Logical desktop display information."""

from kiteui.core import QObject, QRect, Signal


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

    def devicePixelRatio(self):
        """Return physical pixels per logical pixel."""
        return self._info.dpr

    def logicalDotsPerInch(self):
        """Return the logical desktop DPI."""
        return 96 * self.devicePixelRatio()

    def physicalDotsPerInch(self):
        """Return the platform scale expressed relative to a 96 DPI display."""
        return 96 * self.devicePixelRatio()

    def _replace_info(self, info):
        old_dpr = self.devicePixelRatio()
        self._info = info
        if info.dpr != old_dpr:
            self.logicalDotsPerInchChanged.emit(self.logicalDotsPerInch())
            self.physicalDotsPerInchChanged.emit(self.physicalDotsPerInch())

    def refreshRate(self):
        """Return the nominal refresh rate in hertz."""
        return self._info.refresh_rate

    def name(self):
        """Return the display name."""
        return self._info.name
