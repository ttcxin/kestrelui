"""Paint devices, profile conversion, raw glyphs, and native-event values."""

import io

import numpy as np
import pytest
import skia

from kestrelui.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt
from kestrelui.QtGui import (
    QColor, QColorSpace, QColorTransform, QFont, QGlyphRun, QIcon, QIconDragEvent,
    QIconEngine, QImage, QNativeGestureEvent, QOffscreenSurface, QPaintDevice, QPaintEngine,
    QPainter, QPen, QPicture, QPictureIO, QPixelFormat, QPixmap, QRawFont, QSessionManager,
    QTabletEvent, QTextItem, QTextLayout,
)
from kestrelui.QtPrintSupport import QPrinter
from kestrelui.QtSvg import QSvgGenerator
from kestrelui.test import offscreen


@pytest.mark.parametrize("space", list(QColorSpace.NamedColorSpace))
def test_named_icc_round_trip_and_validity(space):
    profile = QColorSpace(space)
    assert profile.isValid() and profile.gamma() > 0
    icc = profile.iccProfile()
    assert bytes(icc)[36:40] == b"acsp"
    assert QColorSpace.fromIccProfile(icc) == profile
    assert not QColorSpace.fromIccProfile(icc[:128]).isValid()


@pytest.mark.parametrize("source", [QColorSpace.SRgb, QColorSpace.SRgbLinear, QColorSpace.AdobeRgb])
@pytest.mark.parametrize("target", [QColorSpace.SRgb, QColorSpace.DisplayP3, QColorSpace.ProPhotoRgb])
@pytest.mark.parametrize("color", ["red", "#1cac66", "#5910f2", "#8043a1c4"])
def test_skia_pixel_conversion_and_color_transform_agree(source, target, color):
    src, dst = QColorSpace(source), QColorSpace(target)
    color = QColor(color)
    transform = src.transformationToColorSpace(dst)
    image = QImage(2, 2, QImage.Format_RGBA8888)
    image.fill(color)
    image.setColorSpace(src)
    converted = image.convertedToColorSpace(dst)
    assert image.pixelColor(1, 1) == color
    assert converted.colorSpace() == dst
    assert converted.pixelColor(1, 1) == transform.map(color)
    assert converted.pixel(1, 1) == transform.map(color.rgba())
    pixels = np.array([[color.getRgb()]], dtype=np.uint8)
    expected = skia.Image.fromarray(pixels, skia.kRGBA_8888_ColorType,
                                    skia.kUnpremul_AlphaType, src._space).toarray(
        colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType, colorSpace=dst._space)
    assert converted.pixelColor(0, 0).getRgb() == tuple(expected[0, 0])
    assert transform.isIdentity() == (source == target)


@pytest.mark.parametrize("format", [QImage.Format_RGB32, QImage.Format_ARGB32_Premultiplied,
                                    QImage.Format_RGBA8888, QImage.Format_RGB888])
def test_image_keeps_color_space_across_operations(format):
    image = QImage(4, 4, format)
    image.fill(QColor("red"))
    source = QColorSpace(QColorSpace.SRgb)
    target = QColorSpace(QColorSpace.DisplayP3)
    image.setColorSpace(source)
    image.convertToColorSpace(target)
    assert image.pixelColor(0, 0).getRgb() == (234, 51, 35, 255)
    assert image.copy(QRect(1, 1, 2, 2)).colorSpace() == target
    assert image.scaled(12, 12).colorSpace() == target
    assert image.convertToFormat(QImage.Format_RGBA8888).colorSpace() == target
    sink = io.BytesIO()
    assert image.save(sink, "PNG")
    unpacked = QImage.fromData(sink.getvalue())
    assert unpacked.colorSpace() == target
    assert unpacked.pixelColor(0, 0) == image.pixelColor(0, 0)


@pytest.mark.parametrize("format", list(QImage.Format))
def test_pixel_format_describes_allocated_images(format):
    image = QImage(4, 4, format)
    info = image.pixelFormat()
    assert info == QImage.toPixelFormat(format)
    assert info.bitsPerPixel() == image.depth()
    allocated = {
        QImage.Format_Mono, QImage.Format_MonoLSB, QImage.Format_Indexed8, QImage.Format_RGB32, QImage.Format_ARGB32,
        QImage.Format_ARGB32_Premultiplied, QImage.Format_RGB888, QImage.Format_RGBX8888,
        QImage.Format_RGBA8888, QImage.Format_RGBA8888_Premultiplied, QImage.Format_Grayscale8,
    }
    assert image.isNull() == (format not in allocated)
    assert QImage.toImageFormat(info) == (format if format in allocated else QImage.Format_Invalid)
    if image.hasAlphaChannel():
        assert info.alphaUsage() == QPixelFormat.UsesAlpha
        assert info.alphaSize() == 8


class _SampleIcon(QIconEngine):
    def __init__(self):
        self.calls = []

    def paint(self, painter, rect, mode, state):
        self.calls.append((QRect(rect), mode, state, painter.device().devicePixelRatio()))
        painter.fillRect(rect, QColor("blue" if state == QIcon.On else "red"))

    def clone(self):
        return _SampleIcon()

    def key(self):
        return "sample"

    def actualSize(self, size, mode, state):
        return size.boundedTo(QSize(24, 24))

    def availableSizes(self, mode, state):
        return [QSize(24, 24)]


@pytest.mark.parametrize("dpr", [1., 1.5, 2.])
@pytest.mark.parametrize("mode", list(QIcon.Mode))
@pytest.mark.parametrize("state", list(QIcon.State))
def test_icon_engine_receives_requested_mode_state_size_and_dpr(dpr, mode, state):
    engine = _SampleIcon()
    icon = QIcon(engine)
    size = QSize(16, 12)
    pixmap = icon.pixmap(size, mode, state, devicePixelRatio=dpr)
    assert pixmap.size() == QSize(round(16 * dpr), round(12 * dpr))
    assert pixmap.devicePixelRatio() == dpr
    assert engine.calls == [(QRect(0, 0, 16, 12), mode, state, dpr)]
    assert pixmap.toImage().pixelColor(0, 0) == QColor("blue" if state == QIcon.On else "red")
    assert icon.availableSizes(mode, state) == [QSize(24, 24)]
    assert icon.actualSize(QSize(30, 40), mode, state) == QSize(24, 24)
    clone = QIcon(icon)
    assert clone.pixmap(size).size() == size
    assert len(engine.calls) == 1


def test_icon_paint_aligns_within_rect():
    engine = _SampleIcon()
    image = QImage(80, 80, QImage.Format_RGBA8888)
    icon = QIcon(engine)
    with QPainter(image) as painter:
        icon.paint(painter, QRect(10, 20, 50, 40), Qt.AlignRight | Qt.AlignBottom, QIcon.Active, QIcon.On)
    assert engine.calls == [(QRect(36, 36, 24, 24), QIcon.Active, QIcon.On, 1.)]
    assert image.pixelColor(36, 36) == QColor("blue")
    assert image.pixelColor(35, 36).alpha() == 0


def _draw_sample(painter):
    painter.save()
    painter.setClipRect(QRect(0, 0, 70, 44))
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillRect(QRect(8, 8, 42, 29), QColor("#e23264"))
    painter.translate(20, 7)
    painter.setBrush(QColor("#ffb040"))
    painter.setPen(QColor("#182936"))
    painter.drawEllipse(QRect(1, 1, 37, 26))
    painter.drawText(QPoint(3, 22), "Kestrel")
    painter.restore()


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("with_load", [False, True])
@pytest.mark.parametrize("offset", [(0, 0), (7, 9)])
def test_picture_record_play_and_serialization_are_pixel_identical(dpr, with_load, offset):
    reference = QImage(100 * dpr, 65 * dpr, QImage.Format_ARGB32_Premultiplied)
    reference.setDevicePixelRatio(dpr)
    actual = QImage(reference)
    picture = QPicture()
    with QPainter(picture) as painter:
        assert picture.paintingActive() and painter.paintEngine().type() == QPaintEngine.User
        _draw_sample(painter)
    assert not picture.isNull() and picture.boundingRect().contains(QPoint(17, 17))
    assert picture.size() == len(picture.data()) and picture.data().startswith(b"KSTRPIC\x01")
    if with_load:
        stream = io.BytesIO()
        assert picture.save(stream)
        stream.seek(0)
        original = picture
        picture = QPicture()
        assert picture.load(stream) and picture.boundingRect() == original.boundingRect()
    with QPainter(reference) as painter:
        painter.translate(*offset)
        _draw_sample(painter)
    with QPainter(actual) as painter:
        painter.drawPicture(QPoint(*offset), picture)
    assert np.array_equal(actual._rgba(), reference._rgba())


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("sample", ["Kestrel", "xyz 123", "office", "السّلام", "אבג", "ab é字"])
def test_qtextlayout_glyph_runs_match_draw_text(sample, dpr):
    reference = QImage(180*dpr, 70*dpr, QImage.Format_ARGB32_Premultiplied)
    reference.setDevicePixelRatio(dpr)
    actual = QImage(reference)
    font = QFont()
    font.setPixelSize(20)
    layout = QTextLayout(sample, font)
    option = layout.textOption()
    option.setAlignment(Qt.AlignLeft | Qt.AlignAbsolute)
    layout.setTextOption(option)
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(160)
    layout.endLayout()
    runs = layout.glyphRuns()
    assert runs and all(run.rawFont().isValid() for run in runs)
    assert all(len(run.positions()) == len(run.glyphIndexes()) for run in runs)
    origin_x, baseline = 8, 46
    with QPainter(reference) as painter:
        painter.setFont(font)
        painter.drawText(QPointF(origin_x, baseline), sample)
    with QPainter(actual) as painter:
        for run in runs:
            painter.drawGlyphRun(QPointF(origin_x, baseline - line.ascent()), run)
    assert np.array_equal(actual._rgba(), reference._rgba())


@pytest.mark.parametrize("char", list("AemZn05é"))
@pytest.mark.parametrize("pixels", [13, 24])
def test_raw_font_glyph_metrics_paths_and_coverage(char, pixels):
    font = QFont()
    font.setPixelSize(pixels)
    raw = QRawFont.fromFont(font)
    assert raw.isValid() and raw.familyName() and raw.styleName()
    assert raw.pixelSize() == pixels
    assert raw.supportsCharacter(char) and raw.supportsCharacter(ord(char))
    assert raw.unitsPerEm() > 0 and raw.ascent() > raw.descent() > 0 and raw.xHeight() > 0
    glyph, = raw.glyphIndexesForString(char)
    advance, = raw.advancesForGlyphIndexes([glyph])
    layout = QTextLayout(char, font)
    assert advance.x() == layout.maximumWidth()
    assert raw.fontTable("head").size() >= 54
    assert not raw.pathForGlyph(glyph).isEmpty()
    assert not raw.boundingRect(glyph).isEmpty()
    mask = raw.alphaMapForGlyph(glyph)
    assert mask.format() == QImage.Format_Grayscale8 and np.max(mask._rgba()[..., 0]) > 0


def test_glyph_range_includes_split_ligatures():
    layout = QTextLayout("office")
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    full, = layout.glyphRuns()
    subset, = layout.glyphRuns(2, 1)
    assert set(subset.glyphIndexes()) <= set(full.glyphIndexes())
    assert len(subset.glyphIndexes()) < len(full.glyphIndexes())


def test_engine_capabilities_and_custom_text_state():
    for device, backend in ((QImage(2, 2, QImage.Format_ARGB32), QPaintEngine.Raster),
                            (QSvgGenerator(), QPaintEngine.SVG), (QPrinter(), QPaintEngine.Pdf)):
        engine = device.paintEngine()
        assert engine.type() == backend and engine.paintDevice() is device
        assert engine.hasFeature(QPaintEngine.PainterPaths) and not engine.hasFeature(QPaintEngine.RasterOpModes)
    class Engine(QPaintEngine):
        def __init__(self):
            super().__init__()
            self.texts = []

        def type(self):
            return self.User

        def begin(self, pdev):
            return True

        def end(self):
            return True

        def updateState(self, state):
            self.state_received = state

        def drawTextItem(self, pos, text):
            self.texts.append((pos, text))

    class Device(QPaintDevice):
        def __init__(self):
            super().__init__()
            self.engine = Engine()

        def width(self):
            return 100

        def height(self):
            return 100

        def paintEngine(self):
            return self.engine

    device = Device()
    with QPainter(device) as painter:
        assert painter.paintEngine() is device.engine and device.engine.isActive()
        assert device.engine.painter() is painter
        painter.setPen(QColor("red"))
        painter.setOpacity(.5)
        painter.drawText(QPoint(3, 10), "Hi")
        pos, text = device.engine.texts[0]
        assert pos == QPointF(3, 10) and isinstance(text, QTextItem)
        assert text.text() == "Hi" and text.width() > 0 and text.ascent() > 0
        assert device.engine.state_received.opacity() == .5
        assert device.engine.state_received.pen().color() == QColor("red")
    assert not device.engine.isActive() and device.engine.painter() is None


@pytest.mark.parametrize("gesture", list(Qt.NativeGestureType))
def test_constructed_native_gesture_values(gesture):
    event = QNativeGestureEvent(gesture, None, QPointF(1.5, 2), QPointF(3, 4), QPointF(5, 6), .25, 1, 0)
    assert event.type() == QEvent.NativeGesture and event.gestureType() == gesture
    assert event.localPos() == QPointF(1.5, 2) and event.windowPos() == QPointF(3, 4)
    assert event.globalPos() == QPoint(5, 6) and event.value() == .25


@pytest.mark.parametrize("pointer", list(QTabletEvent.PointerType))
@pytest.mark.parametrize("kind", [QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease])
def test_tablet_event_fields(kind, pointer):
    event = QTabletEvent(kind, QPointF(1.5, 2), QPointF(5, 6), QTabletEvent.Stylus, pointer, .25, 1, 2,
                         .12, 9., 11, Qt.ShiftModifier, 15, Qt.LeftButton, Qt.LeftButton)
    assert event.type() == kind and event.pointerType() == pointer and event.device() == event.Stylus
    assert event.pos() == QPoint(2, 2) and event.globalPos() == QPoint(5, 6)
    assert (event.pressure(), event.xTilt(), event.yTilt(), event.tangentialPressure()) == (.25, 1, 2, .12)
    assert (event.rotation(), event.z(), event.uniqueId()) == (9., 11, 15)
    assert event.modifiers() == Qt.ShiftModifier
    assert event.button() == (Qt.NoButton if kind == QEvent.TabletMove else Qt.LeftButton)


def test_optional_platform_placeholders(monkeypatch):
    monkeypatch.setenv("KESTRELUI_OPENGL", "0")
    event = QIconDragEvent()
    assert event.isAccepted() and event.type() == QEvent.IconDrag
    with offscreen() as app:
        surface = QOffscreenSurface()
        surface.create()
        assert surface.screen() is app.primaryScreen() and not surface.isValid()
        surface.destroy()
        assert hasattr(app.commitDataRequest, "connect") and hasattr(app.saveStateRequest, "connect")
    with pytest.raises(TypeError):
        QSessionManager()
    with pytest.raises(NotImplementedError):
        QPictureIO()


@pytest.mark.parametrize("text", ["AV", "To", "Kestrel", "Hello"])
def test_kerned_raw_advances_match_nominal_shaping(text):
    font = QFont()
    raw = QRawFont.fromFont(font)
    advances = raw.advancesForGlyphIndexes(raw.glyphIndexesForString(text), QRawFont.KernedAdvances)
    assert sum(point.x() for point in advances) == QTextLayout(text, font).maximumWidth()


@pytest.mark.parametrize("use_file", [False, True])
def test_raw_font_loads_font_data(use_file):
    from pathlib import Path

    candidates = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    )
    font_path = next((path for path in candidates if path.is_file()), None)
    if font_path is None:
        pytest.skip("no local font fixture")
    raw = QRawFont()
    if use_file:
        raw.loadFromFile(font_path, 24., QFont.PreferFullHinting)
    else:
        raw.loadFromData(font_path.read_bytes(), 24., QFont.PreferFullHinting)
    assert raw.isValid() and raw.pixelSize() == 24. and raw.hintingPreference() == QFont.PreferFullHinting
    assert raw.supportsCharacter("A") and raw.fontTable(b"cmap")
    raw.setPixelSize(19.)
    assert raw.pixelSize() == 19.
    raw.loadFromData(b"not a font", 24.)
    assert not raw.isValid()


def test_picture_load_failure_preserves_current_recording(tmp_path):
    path = tmp_path / "test.kestrelpic"
    picture = QPicture()
    with QPainter(picture) as painter:
        painter.fillRect(QRect(3, 5, 8, 9), QColor("red"))
    assert picture.save(path)
    copy = QPicture()
    assert copy.load(path) and copy.boundingRect() == picture.boundingRect()
    snapshot = copy.data()
    path.write_bytes(b"KSTRPIC\x01" + b"\x00" * 20)
    assert not copy.load(path)
    assert copy.data() == snapshot


@pytest.mark.parametrize("serialized", [False, True])
def test_cosmetic_picture_lines_remain_thin_at_replay_scale(serialized):
    picture = QPicture()
    pen = QPen(QColor("red"))
    pen.setCosmetic(True)
    with QPainter(picture) as painter:
        painter.setPen(pen)
        painter.drawLine(3, 2, 3, 12)
        painter.drawLine(7, 2, 7, 12)
    if serialized:
        restored = QPicture()
        restored.setData(picture.data())
        picture = restored
    image = QImage(90, 36, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("black"))
    with QPainter(image) as painter:
        painter.scale(9, 2)
        painter.drawPicture(0, 0, picture)
    red = np.flatnonzero(image._rgba()[12, :, 0] > 127)
    assert red.tolist() == [27, 63]
