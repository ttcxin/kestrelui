"""SVG rendering and recording tests with original inline artwork."""

from io import BytesIO
from itertools import product
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from kestrelui import gui
from kestrelui.QtCore import QBuffer, QRectF, QSize, Qt
from kestrelui.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPainterPath, QPixmap
from kestrelui.QtSvg import QGraphicsSvgItem, QSvgGenerator, QSvgRenderer, QSvgWidget
from kestrelui.QtWidgets import QGraphicsScene
from kestrelui.port import _scan
from kestrelui.test import QSignalSpy, grabWindow, offscreen


SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" width="32" height="24" viewBox="0 0 32 24">
<rect id="box" x="2" y="3" width="11" height="8" fill="#d5204d"/>
<circle id="dot" cx="21" cy="10" r="5" fill="#41a566"/>
<path id="triangle" d="M 6 22 L 16 14 L 28 22 Z" fill="#2c62dd"/>
</svg>"""


def _draw(painter):
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#d5204d"))
    painter.drawRect(QRectF(2, 3, 11, 8))
    painter.setBrush(QColor("#41a566"))
    painter.drawEllipse(QRectF(16, 5, 10, 10))
    painter.setBrush(QColor("#2c62dd"))
    path = QPainterPath()
    path.moveTo(6, 22)
    path.lineTo(16, 14)
    path.lineTo(28, 22)
    path.closeSubpath()
    painter.drawPath(path)


def _raster(draw, width, height, dpr):
    image = QImage(width * dpr, height * dpr, QImage.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    with QPainter(image) as painter:
        draw(painter)
    return image


def _pixel_difference(first, second):
    assert first.size() == second.size()
    difference = np.abs(first._rgba().astype(int) - second._rgba().astype(int))
    return np.mean(np.any(difference > 8, axis=2))


@pytest.mark.parametrize("dpr,scale", tuple(product((1, 2), (1, 2, 3))))
def test_svg_raster_matches_direct_painting(dpr, scale):
    renderer = QSvgRenderer(SVG)
    size = 32 * scale, 24 * scale

    def svg(painter):
        renderer.render(painter, QRectF(0, 0, *size))

    def direct(painter):
        painter.scale(scale, scale)
        _draw(painter)

    assert renderer.isValid()
    assert renderer.defaultSize() == QSize(32, 24)
    first, second = (_raster(draw, *size, dpr) for draw in (svg, direct))
    assert _pixel_difference(first, second) < .02


@pytest.mark.parametrize("source", ("file", "bytes"))
@pytest.mark.parametrize("element,bounds,color", [
    ("box", QRectF(2, 3, 11, 8), "#d5204d"),
    ("dot", QRectF(16, 5, 10, 10), "#41a566"),
    ("triangle", QRectF(6, 14, 22, 8), "#2c62dd"),
])
def test_svg_render_element(tmp_path, source, element, bounds, color):
    path = tmp_path / "art.svg"
    path.write_bytes(SVG)
    renderer = QSvgRenderer()
    changes = QSignalSpy(renderer.repaintNeeded)
    assert renderer.load(path if source == "file" else SVG)
    assert len(changes) == 1 and renderer.elementExists(element)
    measured = renderer.boundsOnElement(element)
    assert measured.getRect() == pytest.approx(bounds.getRect(), abs=.13)
    assert not renderer.elementExists("missing")
    result = _raster(lambda p: renderer.render(p, element, QRectF(3, 3, 24, 14)), 32, 24, 2)
    assert result.pixelColor(27, 19) == QColor(color)
    assert result.pixelColor(0, 0).alpha() == 0


@pytest.mark.parametrize("dpr,size", tuple(product((1, 2, 3), (8, 16, 24, 64))))
def test_svg_icon_renders_at_physical_size(tmp_path, dpr, size):
    path = tmp_path / "art.svg"
    path.write_bytes(SVG)
    icon = QIcon(path)
    logical = QSize(size, size * 3 // 4)
    pixmap = icon.pixmap(logical, devicePixelRatio=dpr)
    assert pixmap.devicePixelRatio() == dpr
    expected = _raster(QSvgRenderer(SVG).render, logical.width(), logical.height(), dpr)
    np.testing.assert_array_equal(pixmap.toImage()._rgba(), expected._rgba())
    for use in (QImage(path, size=logical, devicePixelRatio=dpr),
                QPixmap(path, size=logical, devicePixelRatio=dpr).toImage()):
        np.testing.assert_array_equal(use._rgba(), expected._rgba())
    assert QImageReader.imageFormat(path) == b"svg"


@pytest.mark.parametrize("dpr,sink,scale", tuple(product((1, 2), ("file", "bytes", "buffer"), (1, 2))))
def test_svg_generator_roundtrip(tmp_path, dpr, sink, scale):
    generator = QSvgGenerator()
    generator.setTitle("Kestrel & Sky")
    generator.setDescription("Rectangles < circles")
    generator.setSize(QSize(32, 24))
    generator.setViewBox(QRectF(0, 0, 32, 24))
    generator.setResolution(120)
    if sink == "file":
        output = tmp_path / "recording.svg"
        generator.setFileName(output)
    else:
        output = BytesIO() if sink == "bytes" else QBuffer()
        generator.setOutputDevice(output)
    with QPainter(generator) as painter:
        assert painter.isActive() and generator.paintingActive()
        _draw(painter)
    assert not generator.paintingActive()
    output = (output.read_bytes() if sink == "file" else output.getvalue()
              if sink == "bytes" else bytes(output.data()))
    root = ET.fromstring(output)
    assert root.find("{*}title").text == generator.title()
    assert root.find("{*}desc").text == generator.description()
    assert generator.resolution() == 120
    expected = _raster(lambda p: (p.scale(scale, scale), _draw(p)), 32 * scale, 24 * scale, dpr)
    image = _raster(QSvgRenderer(output).render, 32 * scale, 24 * scale, dpr)
    assert _pixel_difference(image, expected) < .02


@pytest.mark.parametrize("dpr,element", tuple(product((1, 2), ("box", "dot", ""))))
def test_svg_widget_and_graphics_item(dpr, element):
    with offscreen(dpr) as app:
        widget = QSvgWidget()
        widget.load(SVG)
        assert widget.sizeHint() == QSize(32, 24)
        widget.resize(64, 48)
        widget.show()
        app.processEvents()
        assert grabWindow(widget).pixelColor(10 * dpr, 10 * dpr) == QColor("#d5204d")
        scene = QGraphicsScene()
        item = QGraphicsSvgItem()
        scene.addItem(item)
        item.setSharedRenderer(widget.renderer())
        item.setElementId(element)
        item.setMaximumCacheSize(QSize(32, 48))
        assert item.maximumCacheSize() == QSize(32, 48)
        rect = item.boundingRect()
        width = {"box": 11, "dot": 10, "": 32}[element]
        assert rect.x() == 0 and rect.width() == width
        image = _raster(lambda p: scene.render(p, QRectF(0, 0, 32, 24), rect), 32, 24, dpr)
        assert np.any(image._rgba()[..., 3] > 0)


@pytest.mark.parametrize("source", (b"", b"not xml", b"<svg>", b"<other/>", b'<!DOCTYPE svg><svg/>'))
def test_bad_svg_replaces_document(source):
    renderer = QSvgRenderer(SVG)
    assert renderer.isValid()
    assert not renderer.load(source)
    assert not renderer.isValid()
    assert not renderer.elementExists("box")
    assert renderer.defaultSize().isEmpty()


def test_render_view_box_and_painter_state():
    renderer = QSvgRenderer(SVG)
    renderer.setViewBox(QRectF(2, 3, 11, 8))
    assert renderer.viewBoxF() == QRectF(2, 3, 11, 8)

    def draw(painter):
        painter.translate(3, 2)
        previous = painter.transform()
        renderer.render(painter, QRectF(0, 0, 19, 13))
        assert painter.transform() == previous
        painter.fillRect(20, 15, 1, 1, QColor("blue"))

    image = _raster(draw, 32, 24, 1)
    assert image.pixelColor(3, 2) == QColor("#d5204d")
    assert image.pixelColor(23, 17) == QColor("blue")
    assert image.pixelColor(2, 2).alpha() == 0
    assert not renderer.animated()


def test_svg_exports_and_scanner():
    import ast

    for cls in (QGraphicsSvgItem, QSvgGenerator, QSvgRenderer, QSvgWidget):
        assert getattr(gui, cls.__name__) is cls
    source = "from PyQt5.QtSvg import QSvgRenderer\nfrom PyQt5 import QtSvg\nQtSvg.QSvgWidget()"
    rewrites, missing, _ = _scan(ast.parse(source))
    assert not missing
    assert "from kestrelui.QtSvg import QSvgRenderer" in rewrites[1]
    assert "from kestrelui import QtSvg" in rewrites[2]


@pytest.mark.parametrize("title", ("", "Empty drawing"))
def test_svg_generator_empty(title):
    generator = QSvgGenerator()
    generator.setTitle(title)
    output = BytesIO()
    generator.setOutputDevice(output)
    with QPainter(generator):
        pass
    renderer = QSvgRenderer(output.getvalue())
    assert renderer.isValid()
    root = ET.fromstring(output.getvalue())
    assert (root.findtext("{*}title") or "") == title


def test_svg_painter_opacity_and_pixmap_load(tmp_path):
    path = tmp_path / "source.svg"
    path.write_bytes(SVG)
    size = QSize(16, 12)
    pixmap = QPixmap()
    assert pixmap.load(path, size=size, devicePixelRatio=2)
    assert pixmap.size() == QSize(32, 24) and pixmap.devicePixelRatio() == 2
    assert pixmap.loadFromData(SVG, size=size, devicePixelRatio=3)
    assert pixmap.size() == QSize(48, 36) and pixmap.devicePixelRatio() == 3
    renderer = QSvgRenderer(SVG)

    def draw(painter):
        painter.setOpacity(.5)
        renderer.render(painter)
        painter.setOpacity(1.)
        painter.fillRect(0, 0, 1, 1, Qt.green)

    image = _raster(draw, 32, 24, 1)
    assert image.pixelColor(4, 5).alpha() in (127, 128)
    assert image.pixelColor(0, 0) == QColor(Qt.green)


@pytest.mark.parametrize("offset", ((100, 50), (-10, -20), (0, 0)))
def test_svg_generator_with_different_view_box_size(offset):
    generator = QSvgGenerator()
    generator.setSize(QSize(60, 40))
    generator.setViewBox(QRectF(*offset, 30, 20))
    output = BytesIO()
    generator.setOutputDevice(output)
    with QPainter(generator) as painter:
        painter.fillRect(offset[0] + 5, offset[1] + 4, 12, 8, Qt.red)
    renderer = QSvgRenderer(output.getvalue())
    assert renderer.defaultSize() == QSize(60, 40)
    image = _raster(renderer.render, 60, 40, 1)
    assert image.pixelColor(11, 9) == QColor(Qt.red)
    assert image.pixelColor(9, 7).alpha() == 0
