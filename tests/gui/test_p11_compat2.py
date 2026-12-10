"""Check physical icon variants and standalone offscreen display scaling."""

import pytest

from kestrelui.QtCore import QSize
from kestrelui.QtGui import QIcon, QPixmap
from kestrelui.platform import createPlatform


@pytest.mark.parametrize("density", [1.5, 2, 3])
def test_icon_reports_all_added_raster_sizes(density):
    size = 24
    icon = QIcon(QPixmap(size, size))
    dense = QPixmap(int(size * density), int(size * density))
    dense.setDevicePixelRatio(density)
    icon.addPixmap(dense)
    assert icon.availableSizes() == [QSize(size, size), dense.size()]


@pytest.mark.parametrize("scale", [1.25, 1.5, 2, 2.5])
def test_offscreen_uses_qt_scale_factor(monkeypatch, scale):
    monkeypatch.setenv("QT_SCALE_FACTOR", str(scale))
    platform = createPlatform("offscreen")
    try:
        assert platform.screens()[0].dpr == scale
    finally:
        platform.shutdown()
