"""Exercise image storage and verify painter output with headless readback."""

import base64
import io
import math
import sys
from time import perf_counter

import pytest
import skia

from kestrelui.core import QLine, QLineF, QPoint, QPointF, QRect, QRectF, QSize, Qt
from kestrelui.gui import (
    QBitmap, QBrush, QColor, QConicalGradient, QFont, QFontMetrics, QIcon, QImage, QLinearGradient, QPaintDevice,
    QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient, QRegion,
    QTransform, _SkiaCanvasDevice,
)


_FORMATS = [
    (QImage.Format_RGB32, 32, (33, 49, 77, 255)),
    (QImage.Format_ARGB32, 32, (33, 49, 77, 201)),
    (QImage.Format_ARGB32_Premultiplied, 32, (33, 49, 77, 201)),
    (QImage.Format_RGB888, 24, (33, 49, 77, 255)),
    (QImage.Format_RGBA8888, 32, (33, 49, 77, 201)),
    (QImage.Format_RGBA8888_Premultiplied, 32, (33, 49, 77, 201)),
    (QImage.Format_Grayscale8, 8, (47, 47, 47, 255)),
]


@pytest.mark.parametrize("format,depth,expected", _FORMATS)
def test_image_buffer_formats(format, depth, expected):
    image = QImage(QSize(3, 4), format)
    assert (image.size(), image.rect(), image.format(), image.depth()) == (QSize(3, 4), QRect(0, 0, 3, 4), format, depth)
    assert image.bytesPerLine() == ((3 * depth + 31) // 32) * 4
    assert len(image.bits()) == 4 * image.bytesPerLine()
    assert image.constBits().readonly
    image.fill(QColor(33, 49, 77, 201))
    assert image.pixelColor(1, 1).getRgb() == pytest.approx(expected, abs=1)
    image.setPixelColor(QPoint(1, 2), QColor(Qt.black))
    assert image.pixelColor(1, 2) == QColor(Qt.black)
    assert image.pixel(0, 0) != image.pixel(1, 2)


@pytest.mark.parametrize("format,depth,expected", _FORMATS)
def test_painter_supports_each_truecolor_and_grayscale_format(format, depth, expected):
    image = QImage(7, 8, format)
    image.fill(Qt.white)
    with QPainter(image) as painter:
        assert isinstance(painter.device(), QPaintDevice)
        painter.fillRect(1, 1, 3, 4, Qt.black)
        assert image.pixelColor(3, 4) == QColor(Qt.black)
    assert image.pixelColor(1, 1) == QColor(Qt.black)
    assert image.pixelColor(4, 4) == QColor(Qt.white)


@pytest.mark.parametrize("format,order", [
    (QImage.Format_ARGB32, "BGRA" if sys.byteorder == "little" else "ARGB"),
    (QImage.Format_RGBA8888, "RGBA"),
    (QImage.Format_RGB888, "RGB"),
    (QImage.Format_Grayscale8, "R"),
])
def test_bytes_constructor_and_writeable_bits(format, order):
    mapping = dict(R=12, G=34, B=56, A=78)
    stride = len(order)*2 + 7
    data = bytearray(stride*3)
    baseline = bytes(mapping[c] for c in order)
    data[stride:stride+len(order)] = baseline
    image = QImage(data, 2, 3, stride, format)
    assert image.bytesPerLine() == stride
    assert image.pixelColor(0, 1).red() == 12
    image.bits()[stride + order.index("R")] = 90
    assert image.pixelColor(0, 1).red() == 90
    assert image.pixelColor(0, 0).red() == 0
    copied = QImage(image)
    image.setPixelColor(0, 1, QColor(Qt.black))
    assert copied.pixelColor(0, 1).red() == 90


@pytest.mark.parametrize("straight,premul", [
    (QImage.Format_ARGB32, QImage.Format_ARGB32_Premultiplied),
    (QImage.Format_RGBA8888, QImage.Format_RGBA8888_Premultiplied),
])
@pytest.mark.parametrize("color", [(89, 110, 200, 255), (128, 64, 200, 128), (29, 13, 18, 187), (0, 0, 0, 0)])
def test_premultiplication_round_trip(straight, premul, color):
    image = QImage(2, 2, straight)
    image.fill(QColor(*color))
    image.setDevicePixelRatio(2)
    pre = image.convertToFormat(premul)
    a = color[3]
    r, g, b = ((channel*a + 127)//255 for channel in color[:3])
    assert pre.pixel(0, 0) == QColor(r, g, b, a).rgba()
    back = pre.convertToFormat(straight)
    assert back.pixelColor(0, 0).getRgb() == pytest.approx(color, abs=1)
    assert back.devicePixelRatio() == 2


@pytest.mark.parametrize("format", ["PNG", "JPEG", "WEBP", "BMP"])
def test_image_codec_io(format, tmp_path):
    image = QImage(17, 9, QImage.Format_ARGB32)
    color = QColor(23, 64, 115, 123 if format == "PNG" else 255)
    image.fill(color)
    if format == "PNG":
        image.setPixelColor(0, 0, QColor(37, 85, 90, 0))
        image.setPixelColor(1, 2, QColor(10, 111, 211, 180))
    buffer = io.BytesIO()
    assert image.save(buffer, format, 100)
    file = tmp_path / ("image." + format.lower())
    assert image.save(file, quality=100)
    for loaded in (QImage.fromData(buffer.getvalue(), format), QImage(file)):
        assert loaded.size() == image.size()
        if format in ("PNG", "BMP"):
            assert [loaded.pixel(x, y) for y in range(9) for x in range(17)] == [
                image.pixel(x, y) for y in range(9) for x in range(17)]
        else:
            assert loaded.pixelColor(1, 1).getRgb() == pytest.approx(color.getRgb(), abs=3)


def test_reads_a_gif_palette():
    gif = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==")
    image = QImage.fromData(gif, "GIF")
    assert image.size() == QSize(1, 1)
    assert image.format() == QImage.Format_Indexed8
    assert image.pixel(0, 0) == 0xFFFFFFFF
    assert image.colorCount() == 1


def test_reads_a_one_bit_png():
    # Grayscale PNG with one white and one black pixel.
    import struct
    import zlib

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data)))

    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 1, 0, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(b"\x00\x80"))
    data += chunk(b"IEND", b"")
    image = QImage.fromData(data, "PNG")
    assert image.format() == QImage.Format_Mono and image.depth() == 1
    assert image.pixelColor(0, 0) == QColor(Qt.white)
    assert image.pixelColor(1, 0) == QColor(Qt.black)
    assert image.mirrored(True, False).pixelColor(0, 0) == QColor(Qt.black)


def test_grayscale_png_preserves_format_and_sample_values():
    image = QImage(4, 4, QImage.Format_Grayscale8)
    image.fill(67)
    stream = io.BytesIO()
    assert image.save(stream, "PNG")
    decoded = QImage.fromData(stream.getvalue())
    assert decoded.format() == image.format()
    assert decoded.pixelColor(0, 0).getRgb() == (67, 67, 67, 255)


def test_invalid_and_failed_load(tmp_path):
    assert QImage(0, 7, QImage.Format_ARGB32).isNull()
    image = QImage(3, 2, QImage.Format_ARGB32)
    assert not image.load(tmp_path / "absent.jpg")
    assert image.isNull() and image.format() == QImage.Format_Invalid
    assert not image.loadFromData(b"not image data")
    assert not image.save(io.BytesIO(), "PNG")


@pytest.mark.parametrize("aspect,expected", [
    (Qt.IgnoreAspectRatio, QSize(3, 3)), (Qt.KeepAspectRatio, QSize(3, 2)),
    (Qt.KeepAspectRatioByExpanding, QSize(6, 3)),
])
@pytest.mark.parametrize("sampling", [Qt.FastTransformation, Qt.SmoothTransformation])
def test_scaled_aspect_and_sampling(aspect, expected, sampling):
    image = QImage(8, 4, QImage.Format_ARGB32)
    image.fill(Qt.green)
    image.setDevicePixelRatio(1.25)
    scaled = image.scaled(QSize(3, 3), aspect, sampling)
    assert scaled.size() == expected
    assert scaled.devicePixelRatio() == 1.25
    assert scaled.pixelColor(0, 0) == QColor(Qt.green)
    assert image.scaledToHeight(12, sampling).size() == QSize(24, 12)
    assert image.scaledToWidth(12, sampling).size() == QSize(12, 6)


def test_image_copy_and_mirror():
    image = QImage(6, 3, QImage.Format_RGB888)
    image.fill(Qt.red)
    image.setPixelColor(5, 2, Qt.green)
    crop = image.copy(4, 1, 3, 3)
    assert crop.pixelColor(1, 1) == QColor(Qt.green)
    assert crop.pixelColor(2, 2) == QColor(Qt.black)
    assert image.mirrored(True, True).pixelColor(0, 0) == QColor(Qt.green)
    assert image.mirrored().pixelColor(5, 0) == QColor(Qt.green)
    assert image.mirrored(True, False).pixelColor(0, 2) == QColor(Qt.green)


def _image(w=32, h=32):
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    return image


def _pixels(image):
    return {(x, y) for y in range(image.height()) for x in range(image.width())
            if image.pixel(x, y) >> 24}


def test_pixmap_value_and_bitmap():
    image = _image(3, 4)
    image.fill(Qt.red)
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(2)
    with QPainter(pixmap) as painter:
        painter.fillRect(0, 0, 1, 1, Qt.blue)
    assert image.pixelColor(1, 1) == QColor(Qt.red)
    assert pixmap.toImage().pixelColor(1, 1) == QColor(Qt.blue)
    assert pixmap.scaled(6, 8).devicePixelRatio() == 2
    bitmap = QBitmap(QSize(3, 4))
    assert bitmap.depth() == 1
    bitmap.fill(Qt.color1)
    assert bitmap.toImage().pixelIndex(1, 2) == 1
    bitmap.clear()
    assert bitmap.toImage().pixelIndex(1, 2) == 0


@pytest.mark.parametrize("size,color", [(8, Qt.red), (16, Qt.green), (24, Qt.blue), (32, Qt.blue)])
def test_icon_chooses_source_size(size, color):
    icon = QIcon()
    for dimension, value in ((8, Qt.red), (16, Qt.green), (24, Qt.blue)):
        pixmap = QPixmap(dimension, dimension)
        pixmap.fill(value)
        icon.addPixmap(pixmap)
    result = icon.pixmap(QSize(size, size))
    assert icon.availableSizes() == [QSize(n, n) for n in (8, 16, 24)]
    assert result.width() == min(size, 24)
    assert result.toImage().pixelColor(0, 0) == QColor(color)


def test_icon_dpr_disabled_state_and_theme(monkeypatch):
    icon = QIcon()
    for dpr in (1, 2):
        pixmap = QPixmap(8*dpr, 8*dpr)
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.red)
        icon.addPixmap(pixmap, QIcon.Normal, QIcon.On)
    result = icon.pixmap(QSize(8, 8), QIcon.Disabled, QIcon.On, devicePixelRatio=2)
    assert result.size() == QSize(16, 16) and result.devicePixelRatio() == 2
    r, g, b, a = result.toImage().pixelColor(5, 5).getRgb()
    assert r == g == b and a == 102
    assert QIcon.fromTheme("missing").isNull()
    monkeypatch.setattr(QIcon, "_themes", {})
    QIcon.registerTheme({"sample": icon})
    assert QIcon.hasThemeIcon("sample")
    assert QIcon.fromTheme("sample").name() == "sample"


def test_icon_prefers_physical_resolution_and_discovers_dpr_files(tmp_path):
    image = _image(8, 8)
    image.fill(Qt.red)
    base = tmp_path / "icon.png"
    assert image.save(base)
    high = _image(16, 16)
    high.fill(Qt.blue)
    assert high.save(tmp_path / "icon@2x.png")
    icon = QIcon()
    icon.addFile(base)
    result = icon.pixmap(QSize(8, 8), devicePixelRatio=2)
    assert result.size() == QSize(16, 16)
    assert result.toImage().pixelColor(0, 0) == QColor(Qt.blue)
    assert icon.pixmap(QSize(8, 8)).toImage().pixelColor(0, 0) == QColor(Qt.red)


@pytest.mark.parametrize("shape,expected", [
    ("line", {(x, 0) for x in range(10)}),
    ("rect", {(x, y) for x in range(11) for y in range(11) if x in (0, 10) or y in (0, 10)}),
    ("fill", {(x, y) for x in range(10) for y in range(10)}),
    ("point", {(0, 0)}),
])
@pytest.mark.parametrize("width", [0, 1])
def test_exact_aliased_geometry(shape, expected, width):
    image = _image()
    with QPainter(image) as painter:
        painter.setPen(QPen(Qt.black, width))
        rect = QRect(0, 0, 10, 10)
        if shape == "line":
            painter.drawLine(0, 0, 9, 0)
        elif shape == "rect":
            painter.drawRect(rect)
        elif shape == "fill":
            painter.fillRect(rect, Qt.black)
        else:
            painter.drawPoint(QPoint())
    assert _pixels(image) == expected
    assert all(image.pixelColor(x, y).alpha() == 255 for x, y in expected)


@pytest.mark.parametrize("y,coverage", [(10, {9: 127, 10: 128}), (10.5, {10: 255})])
def test_antialiasing_preserves_mathematical_line_position(y, coverage):
    image = _image()
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(Qt.black, 1, Qt.SolidLine, Qt.FlatCap))
        painter.drawLine(QPointF(4, y), QPointF(20, y))
    assert _pixels(image) == {(x, row) for x in range(4, 20) for row in coverage}
    for row, alpha in coverage.items():
        assert image.pixelColor(10, row).alpha() == pytest.approx(alpha, abs=1)


@pytest.mark.parametrize("dpr", [1, 1.5, 2, 3])
def test_device_pixel_ratio_and_external_canvas_state(dpr):
    surface = skia.Surface(64, 64)
    canvas = surface.getCanvas()
    canvas.clear(0)
    canvas.translate(2, 3)
    initial = canvas.getSaveCount()
    device = _SkiaCanvasDevice(canvas, 64, 64, dpr)
    with QPainter(device) as painter:
        assert painter.window() == QRect(0, 0, math.ceil(64/dpr), math.ceil(64/dpr))
        painter.fillRect(0, 0, 10, 10, Qt.red)
    assert canvas.getSaveCount() == initial
    assert canvas.getTotalMatrix().getTranslateX() == 2
    assert canvas.getTotalMatrix().getTranslateY() == 3
    coords = {(x, y) for y, row in enumerate(surface.toarray()) for x, rgba in enumerate(row) if rgba[3]}
    assert coords == {(x, y) for x in range(2, 2+int(10*dpr)) for y in range(3, 3+int(10*dpr))}


@pytest.mark.parametrize("clip_kind", ["rect", "region", "path"])
def test_clip_replace_intersect_disable_and_restore(clip_kind):
    image = _image(16, 16)
    with QPainter(image) as painter:
        first = QRect(1, 1, 6, 6)
        if clip_kind == "path":
            path = QPainterPath()
            path.addRect(first)
            painter.setClipPath(path)
        elif clip_kind == "region":
            painter.setClipRegion(QRegion(first))
        else:
            painter.setClipRect(first)
        assert painter.hasClipping()
        assert painter.clipBoundingRect() == QRectF(first)
        painter.save()
        painter.setClipRect(3, 2, 6, 6, Qt.IntersectClip)
        painter.fillRect(image.rect(), Qt.red)
        painter.restore()
        assert painter.clipBoundingRect() == QRectF(first)
        painter.setClipping(False)
        assert not painter.hasClipping()
        painter.setClipping(True)
        painter.translate(5, 0)
        assert painter.clipBoundingRect().x() == -4
    assert _pixels(image) == {(x, y) for x in range(3, 7) for y in range(2, 7)}


@pytest.mark.parametrize("mode", [
    "SourceOver", "Source", "Clear", "Destination", "DestinationOver", "SourceIn",
    "DestinationIn", "SourceOut", "DestinationOut", "SourceAtop", "DestinationAtop", "Xor",
    "Plus", "Multiply", "Screen", "Overlay", "Darken", "Lighten", "Difference",
])
def test_composition_modes(mode):
    # Opaque overlapping red and blue make the operators' expected colours exact.
    image = _image()
    image.fill(Qt.blue)
    with QPainter(image) as painter:
        value = getattr(QPainter, "CompositionMode_" + mode)
        painter.setCompositionMode(value)
        assert painter.compositionMode() == value
        painter.fillRect(2, 2, 1, 1, Qt.red)
    expected = {
        "SourceOver": Qt.red, "Source": Qt.red, "Clear": Qt.transparent, "Destination": Qt.blue,
        "DestinationOver": Qt.blue, "SourceIn": Qt.red, "DestinationIn": Qt.blue,
        "SourceOut": Qt.transparent, "DestinationOut": Qt.transparent, "SourceAtop": Qt.red,
        "DestinationAtop": Qt.blue, "Xor": Qt.transparent, "Plus": Qt.magenta,
        "Multiply": Qt.black, "Screen": Qt.magenta, "Overlay": Qt.blue, "Darken": Qt.black,
        "Lighten": Qt.magenta, "Difference": Qt.magenta,
    }
    assert image.pixelColor(2, 2) == QColor(expected[mode])
    assert image.pixelColor(2, 3) == QColor(Qt.blue)


@pytest.mark.parametrize("style", list(Qt.BrushStyle)[2:15])
def test_pattern_brushes_cover_part_of_each_tile(style):
    image = _image(16, 16)
    with QPainter(image) as painter:
        painter.fillRect(image.rect(), QBrush(Qt.red, style))
    painted = _pixels(image)
    tile = {(x, y) for x, y in painted if x < 8 and y < 8}
    assert 0 < len(tile) < 64
    assert len(painted) == len(tile)*4
    assert all(image.pixelColor(x, y) == QColor(Qt.red) for x, y in painted)


@pytest.mark.parametrize("spread,expected", [
    (QLinearGradient.PadSpread, "blue"), (QLinearGradient.RepeatSpread, "red"),
    (QLinearGradient.ReflectSpread, "blue"),
])
def test_linear_spread_raster(spread, expected):
    image = _image()
    gradient = QLinearGradient(0, 0, 8, 0)
    gradient.setColorAt(0, Qt.red)
    gradient.setColorAt(1, Qt.blue)
    gradient.setSpread(spread)
    with QPainter(image) as painter:
        painter.fillRect(image.rect(), QBrush(gradient))
    assert image.pixelColor(0, 3).red() > 225
    assert getattr(image.pixelColor(8, 3), expected)() > 225


def test_object_bounding_gradient_restarts_at_each_rectangle():
    image = _image()
    gradient = QLinearGradient(0, 0, 1, 0)
    gradient.setCoordinateMode(gradient.ObjectBoundingMode)
    gradient.setColorAt(0, Qt.red)
    gradient.setColorAt(1, Qt.blue)
    with QPainter(image) as painter:
        brush = QBrush(gradient)
        painter.fillRect(2, 4, 10, 10, brush)
        painter.fillRect(16, 17, 10, 10, brush)
    assert image.pixelColor(2, 6) == image.pixelColor(16, 20)
    assert image.pixelColor(2, 6).red() > 220
    assert image.pixelColor(11, 6).blue() > 220


def test_radial_focal_point_and_conical_orientation():
    image = _image()
    radial = QRadialGradient(8, 8, 7, 5.5, 8.5)
    conical = QConicalGradient(8, 24, 0)
    for gradient in (radial, conical):
        gradient.setColorAt(0, Qt.red)
        gradient.setColorAt(1, Qt.blue)
    with QPainter(image) as painter:
        painter.fillRect(0, 0, 16, 16, QBrush(radial))
        painter.fillRect(0, 16, 16, 16, QBrush(conical))
    assert image.pixelColor(5, 8) == QColor(Qt.red)
    assert image.pixelColor(15, 8) == QColor(Qt.blue)
    assert image.pixelColor(14, 23).red() > 230
    assert image.pixelColor(14, 24).blue() > 230


@pytest.mark.parametrize("shape", ["arc", "chord", "pie"])
def test_ellipse_angles_use_qt_orientation(shape):
    image = _image(100, 100)
    with QPainter(image) as painter:
        painter.setBrush(Qt.red)
        draw = getattr(painter, "draw" + shape.title())
        draw(QRectF(0, 0, 100, 100), 0, 90 * 16)
    points = _pixels(image)
    assert points and all(x >= 50 and y <= 50 for x, y in points)
    if shape == "pie":
        assert image.pixelColor(56, 43) == QColor(Qt.red)
    elif shape == "chord":
        assert image.pixelColor(56, 43).alpha() == 0


@pytest.mark.parametrize("overload", ["coordinates", "points", "integer_line", "float_line", "lines", "point_pairs"])
def test_line_overloads(overload):
    image = _image()
    with QPainter(image) as painter:
        if overload == "coordinates":
            painter.drawLine(2, 4, 9, 4)
        elif overload == "points":
            painter.drawLine(QPoint(2, 4), QPoint(9, 4))
        elif overload == "integer_line":
            painter.drawLine(QLine(2, 4, 9, 4))
        elif overload == "float_line":
            painter.drawLine(QLineF(2, 4, 9, 4))
        elif overload == "lines":
            painter.drawLines([QLine(2, 4, 9, 4)], 1)
        else:
            painter.drawLines([QPoint(2, 4), QPoint(9, 4)])
    assert _pixels(image) == {(x, 4) for x in range(2, 10)}


@pytest.mark.parametrize("draw", ["drawRect", "drawRects", "drawRoundedRect", "drawEllipse", "drawPolygon",
                                 "drawConvexPolygon", "drawPath", "fillPath", "strokePath", "drawPolyline"])
def test_shape_entrypoints(draw):
    image = _image()
    rect = QRect(4, 4, 12, 12)
    triangle = QPolygonF([QPointF(4, 4), QPointF(16, 4), QPointF(10, 16)])
    path = QPainterPath()
    path.addRect(rect)
    with QPainter(image) as painter:
        painter.setBrush(Qt.green)
        method = getattr(painter, draw)
        if draw == "drawRects":
            method([rect], 1)
        elif draw == "drawRoundedRect":
            method(rect, 45, 45, Qt.RelativeSize)
        elif draw == "drawEllipse":
            method(QPointF(10, 10), 6, 6)
        elif draw in ("drawPolygon", "drawConvexPolygon", "drawPolyline"):
            method(triangle)
        elif draw == "drawPath":
            method(path)
        elif draw == "fillPath":
            method(path, Qt.green)
        elif draw == "strokePath":
            method(path, Qt.red)
        else:
            method(rect)
    assert image.pixelColor(10, 9) == (QColor(Qt.transparent) if draw in ("strokePath", "drawPolyline")
                                       else QColor(Qt.green))
    if draw == "strokePath":
        assert image.pixelColor(8, 4) == QColor(Qt.red)
    if draw == "drawPolyline":
        assert image.pixelColor(8, 4) == QColor(Qt.black)
    assert image.pixelColor(3, 3).alpha() == 0


@pytest.mark.parametrize("operation", ["point", "coordinates", "source", "target", "tiled"])
@pytest.mark.parametrize("pixmap", [False, True])
def test_draw_image_pixmap_overloads(operation, pixmap):
    dest = _image(16, 16)
    src = _image(4, 4)
    src.fill(Qt.red)
    src.setDevicePixelRatio(2)
    if pixmap or operation == "tiled":
        src = QPixmap.fromImage(src)
    with QPainter(dest) as painter:
        draw = painter.drawPixmap if pixmap or operation == "tiled" else painter.drawImage
        if operation == "point":
            draw(QPointF(3, 4), src)
        elif operation == "coordinates":
            draw(3, 4, src)
        elif operation == "source":
            draw(QPoint(3, 4), src, QRect(0, 0, 2, 4))
        elif operation == "target":
            draw(QRectF(3, 4, 4, 8), src, QRectF(0, 0, 2, 4))
        else:
            painter.drawTiledPixmap(3, 4, 5, 6, src, 1, 1)
    w, h = {"point": (2, 2), "coordinates": (2, 2), "source": (1, 2),
            "target": (4, 8), "tiled": (5, 6)}[operation]
    assert _pixels(dest) == {(x, y) for x in range(3, 3+w) for y in range(4, 4+h)}


def test_painter_state_lifecycle_and_window_mapping():
    image = _image()
    p = QPainter()
    assert not p.isActive() and not p.end()
    assert not p.begin(QImage())
    assert p.begin(image) and image.paintingActive()
    assert not QPainter().begin(image)
    p.setWindow(10, 10, 8, 8)
    p.setViewport(2, 4, 16, 16)
    p.setBackground(Qt.red)
    p.save()
    p.setBackground(Qt.blue)
    p.setOpacity(.5)
    p.translate(1, 1)
    p.eraseRect(10, 10, 1, 1)
    p.restore()
    assert p.opacity() == 1
    assert p.transform().isIdentity()
    assert p.background() == QBrush(Qt.red)
    p.eraseRect(10, 10, 1, 1)
    assert p.end() and not image.paintingActive()
    assert image.pixelColor(2, 4) == QColor(Qt.red)
    assert image.pixelColor(4, 6).blue() == 255 and image.pixelColor(4, 6).alpha() == 128


def test_transformed_cosmetic_and_opaque_dashed_strokes():
    image = _image()
    with QPainter(image) as painter:
        painter.setTransform(QTransform().translate(2, 4).scale(2, 2))
        painter.setPen(QPen(Qt.red, 0))
        painter.drawLine(1, 1, 8, 1)
        painter.drawPoints([QPoint(1, 2), QPoint(8, 2)], 2)
        painter.setPen(QPen(Qt.black, 1, Qt.DashLine, Qt.FlatCap))
        painter.setBackground(Qt.white)
        painter.setBackgroundMode(Qt.OpaqueMode)
        painter.drawLine(1, 4, 12, 4)
    assert {y for x, y in _pixels(image) if y < 8} == {6}
    assert image.pixelColor(4, 8) == QColor(Qt.red)
    assert image.pixelColor(18, 8) == QColor(Qt.red)
    assert image.pixelColor(5, 12) == QColor(Qt.black)
    assert image.pixelColor(13, 12) == QColor(Qt.white)


def test_text_painter_defaults_without_a_device():
    painter = QPainter()
    assert painter.font() == QFont()
    assert isinstance(painter.fontMetrics(), QFontMetrics)
    assert painter.drawText(0, 0, "text") is None
    with pytest.raises(TypeError, match="QFont"):
        painter.setFont(None)


@pytest.mark.perf
def test_raster_performance_budget(perf_budget):
    image = _image(800, 600)
    color = QColor(Qt.red)
    with QPainter(image) as painter:
        start = perf_counter()
        for i in range(10_000):
            painter.fillRect(i % 790, i % 590, 10, 10, color)
        fills = perf_counter() - start
        painter.setRenderHint(QPainter.Antialiasing)
        start = perf_counter()
        for i in range(10_000):
            painter.drawLine(0, i % 600, 799, i % 600)
        lines = perf_counter() - start
    assert fills <= .4 * perf_budget, f"10,000 fills took {fills:.3f}s"
    assert lines <= .6 * perf_budget, f"10,000 lines took {lines:.3f}s"
