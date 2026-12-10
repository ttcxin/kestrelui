"""Encoded image and movie tests using generated raster fixtures."""

from io import BytesIO
from itertools import product
from struct import pack
from zlib import crc32

import numpy as np
import pytest

from kestrelui.QtCore import QBuffer, QRect, QSize, Qt
from kestrelui.QtGui import QColor, QImage, QImageIOHandler, QImageReader, QImageWriter, QMovie
from kestrelui.QtWidgets import QLabel
from kestrelui.test import QSignalSpy, grabWindow, offscreen


GIF_COLORS = ("#d82c34", "#21ae55", "#2859cd")
DELAYS = (60, 100, 140)


def _gif(width=6, height=4, repeat=1, frames=None):
    palette = bytes.fromhex("d82c3421ae552859cd000000")
    data = b"GIF89a" + pack("<HHBBB", width, height, 0x81, 0, 0) + palette
    if repeat is not None:
        data += b"!\xff\x0bNETSCAPE2.0\x03\x01" + pack("<H", repeat) + b"\x00"
    if frames is None:
        frames = [(0, 0, width, height, color, delay, 1) for color, delay in enumerate(DELAYS)]
    for x, y, w, h, color, delay, disposal in frames:
        data += b"!\xf9\x04" + pack("<BHB", disposal << 2, delay // 10, 0) + b"\0"
        data += b"," + pack("<HHHHB", x, y, w, h, 0)
        codes = [4, color] * (w * h) + [5]
        encoded = sum(code << (3 * index) for index, code in enumerate(codes))
        payload = encoded.to_bytes((len(codes) * 3 + 7) // 8, "little")
        data += b"\x02" + b"".join(bytes([len(payload[index:index+255])]) + payload[index:index+255]
                                   for index in range(0, len(payload), 255)) + b"\0"
    return data + b";"


def _image(w=12, h=8, alpha=255):
    image = QImage(w, h, QImage.Format_ARGB32)
    image.fill(QColor(217, 35, 29, alpha))
    for y in range(h // 2):
        for x in range(w // 2):
            image.setPixelColor(x, y, QColor(20, 50, 192, alpha))
    return image


@pytest.mark.parametrize("format,size,quality,alpha", tuple(product(
    (b"jpg", b"jpeg", b"png", b"webp"), ((12, 8), (3, 17), (1, 1)), (-1, 35, 100), (90, 255))))
def test_writer_roundtrip(format, size, quality, alpha):
    image = _image(*size, alpha)
    output = QBuffer()
    writer = QImageWriter(output, format)
    writer.setQuality(quality)
    assert writer.write(image), writer.errorString()
    source = QBuffer(output.data())
    reader = QImageReader(source, format)
    assert reader.canRead(), reader.errorString()
    assert source.pos() == 0
    decoded = reader.read()
    assert decoded.size() == image.size()
    assert not reader.canRead()
    assert source.pos() == len(output.data())
    if format == b"png":
        np.testing.assert_array_equal(decoded._rgba(), image._rgba())


@pytest.mark.parametrize("orientation", range(1, 9))
@pytest.mark.parametrize("transform", (False, True))
@pytest.mark.parametrize("size", ((32, 16), (16, 32), (24, 24)))
def test_jpeg_exif(orientation, transform, size):
    stream = BytesIO()
    assert QImageWriter(stream, b"jpeg").write(_image(*size))
    tiff = b"II" + pack("<HI", 42, 8) + pack("<H", 1)
    tiff += pack("<HHIHHI", 0x112, 3, 1, orientation, 0, 0)
    exif = b"Exif\0\0" + tiff
    raw = stream.getvalue()
    data = raw[:2] + b"\xff\xe1" + pack(">H", len(exif) + 2) + exif + raw[2:]
    reader = QImageReader(BytesIO(data))
    reader.setAutoTransform(transform)
    reference = QImage.fromData(raw)._rgba()
    expected = {
        1: lambda a: a, 2: np.fliplr, 3: lambda a: np.rot90(a, 2), 4: np.flipud,
        5: lambda a: a.transpose(1, 0, 2), 6: lambda a: np.rot90(a, -1),
        7: lambda a: np.rot90(a, 2).transpose(1, 0, 2), 8: np.rot90,
    }[orientation](reference) if transform else reference
    assert reader.size() == QSize(*size)
    np.testing.assert_array_equal(reader.read()._rgba(), expected)


@pytest.mark.parametrize("crop,scaled,final", tuple(product(
    (QRect(), QRect(1, 2, 7, 4), QRect(-3, -1, 8, 6)),
    (QSize(), QSize(16, 10), QSize(2, 2), QSize(3, 9)), (QRect(), QRect(1, 1, 3, 2)))))
def test_reader_geometry(crop, scaled, final):
    image = _image(alpha=195)
    stream = BytesIO()
    image.save(stream, "png")
    reader = QImageReader(BytesIO(stream.getvalue()))
    reader.setClipRect(crop)
    reader.setScaledSize(scaled)
    reader.setScaledClipRect(final)
    expected = image.copy(crop) if not crop.isNull() else image
    if not scaled.isEmpty():
        expected = expected.scaled(scaled, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if not final.isNull():
        expected = expected.copy(final)
    np.testing.assert_array_equal(reader.read()._rgba(), expected._rgba())


@pytest.mark.parametrize("text", ("A", "A & B", "déjà vu", "  untrimmed  ", ""))
def test_png_metadata(tmp_path, text):
    path = tmp_path / "metadata.png"
    writer = QImageWriter(path)
    writer.setText("Description", text)
    assert writer.write(_image())
    reader = QImageReader(path)
    assert reader.textKeys() == ["Description"]
    assert reader.text("Description") == text
    assert reader.text("Missing") == ""
    assert QImageReader.imageFormat(path) == b"png"


@pytest.mark.parametrize("repeat,sequence", tuple(product(
    (None, 0, 1, 4), ((0, 1, 2), (2, 0, 1), (1, 2, 0), (1, 1, 1)))))
def test_gif_frames_and_seeking(repeat, sequence):
    reader = QImageReader(QBuffer(_gif(repeat=repeat)))
    assert reader.imageCount() == 3
    assert reader.loopCount() == (0 if repeat is None else -1 if repeat == 0 else repeat)
    assert reader.currentImageNumber() == -1
    assert reader.supportsAnimation()
    for index in sequence:
        assert reader.jumpToImage(index)
        image = reader.read()
        assert reader.currentImageNumber() == index
        assert reader.nextImageDelay() == DELAYS[index]
        assert image.pixelColor(0, 0) == QColor(GIF_COLORS[index])
    assert not reader.jumpToImage(3)


@pytest.mark.parametrize("disposal", (1, 2, 3))
@pytest.mark.parametrize("seek_order", ((0, 1, 2), (2, 1, 0), (1, 0, 2), (0, 2, 1)))
def test_partial_gif_frames(disposal, seek_order):
    frames = [(0, 0, 6, 4, 0, 60, 1), (1, 1, 2, 2, 1, 100, disposal),
              (3, 1, 2, 2, 2, 140, 1)]
    reader = QImageReader(BytesIO(_gif(frames=frames)))
    seen = {}
    for index in seek_order:
        assert reader.jumpToImage(index)
        image = reader.read()
        assert not image.isNull(), reader.errorString()
        seen[index] = image
    assert seen[0].pixelColor(1, 1) == QColor(GIF_COLORS[0])
    assert seen[1].pixelColor(1, 1) == QColor(GIF_COLORS[1])
    assert seen[2].pixelColor(3, 1) == QColor(GIF_COLORS[2])
    if disposal == 2:
        assert seen[2].pixelColor(1, 1).alpha() == 0
    else:
        assert seen[2].pixelColor(1, 1) == QColor(GIF_COLORS[1 if disposal == 1 else 0])


def _png_chunk(tag, payload):
    return pack(">I", len(payload)) + tag + payload + pack(">I", crc32(tag + payload))


def _apng():
    from zlib import compress

    data = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0))
    data += _png_chunk(b"acTL", pack(">II", 3, 2))
    for i, (name, delay) in enumerate(zip(GIF_COLORS, DELAYS)):
        color = bytes((*QColor(name).getRgb()[:3], 255))
        data += _png_chunk(b"fcTL", pack(">IIIIIHHBB", max(0, i * 2 - 1), 2, 2, 0, 0, delay, 1000, 0, 0))
        pixels = compress((b"\0" + color * 2) * 2)
        data += _png_chunk(b"fdAT", pack(">I", i * 2) + pixels) if i else _png_chunk(b"IDAT", pixels)
    return data + _png_chunk(b"IEND", b"")


def _webp_chunk(tag, payload):
    return tag + pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)


def _webp():
    extended_header = bytes((2, 0, 0, 0, 1, 0, 0, 1, 0, 0))
    data = _webp_chunk(b"VP8X", extended_header) + _webp_chunk(b"ANIM", pack("<IH", 0, 2))
    for name, delay in zip(GIF_COLORS, DELAYS):
        image = QImage(2, 2, QImage.Format_RGB32)
        image.fill(QColor(name))
        stream = BytesIO()
        assert QImageWriter(stream, b"webp").write(image)
        header = bytes(6) + b"\x01\0\0" * 2 + delay.to_bytes(3, "little") + b"\x02"
        data += _webp_chunk(b"ANMF", header + stream.getvalue()[12:])
    return b"RIFF" + pack("<I", len(data) + 4) + b"WEBP" + data


@pytest.mark.parametrize("source", (_apng, _webp))
def test_other_animated_codecs(source):
    reader = QImageReader(BytesIO(source()))
    assert reader.imageCount() == 3
    assert reader.loopCount() == 1
    for index, delay in enumerate(DELAYS):
        image = reader.read()
        assert image.size() == QSize(2, 2)
        assert reader.nextImageDelay() == delay
        expected = QColor(GIF_COLORS[index])
        assert max(abs(a - b) for a, b in zip(expected.getRgb(), image.pixelColor(0, 0).getRgb())) <= 4


class Clock:
    def __init__(self):
        self.time = 0.

    def __call__(self):
        return self.time

    def step(self, app, milliseconds):
        self.time += milliseconds / 1000
        app.processEvents()


@pytest.mark.parametrize("speed,cache,repeat,dpr", tuple(product(
    (50, 100, 200), (QMovie.CacheNone, QMovie.CacheAll), (None, 0, 1), (1, 2))))
def test_movie_timer_and_label(speed, cache, repeat, dpr, monkeypatch):
    monkeypatch.setenv("KESTRELUI_NO_ANIMATIONS", "1")
    clock = Clock()
    with offscreen(dpr, clock=clock) as app:
        label = QLabel()
        label.resize(30, 20)
        label.setScaledContents(True)
        label.show()
        movie = QMovie(QBuffer(_gif(repeat=repeat)))
        label.setMovie(movie)
        frames = QSignalSpy(movie.frameChanged)
        states = QSignalSpy(movie.stateChanged)
        resize = QSignalSpy(movie.resized)
        finished = QSignalSpy(movie.finished)
        started = QSignalSpy(movie.started)
        movie.setCacheMode(cache)
        movie.setSpeed(speed)
        movie.start()
        assert len(started) == len(resize) == 1
        assert frames[0] == [0]
        assert movie.nextFrameDelay() == DELAYS[0] * 100 // speed
        app.processEvents()
        assert grabWindow(label).pixelColor(dpr * 15, dpr * 10) == QColor(GIF_COLORS[0])
        movie.setPaused(True)
        clock.step(app, 1000)
        assert list(frames) == [[0]]
        movie.setPaused(False)
        count = 3 if repeat is None else 6
        for offset in range(1, count):
            clock.step(app, movie.nextFrameDelay() + 1)
            assert movie.currentFrameNumber() == offset % 3
            assert grabWindow(label).pixelColor(dpr * 15, dpr * 10) == QColor(GIF_COLORS[offset % 3])
        assert list(frames) == [[i % 3] for i in range(count)]
        clock.step(app, movie.nextFrameDelay() + 1)
        if repeat == 0:
            assert not finished
            assert movie.state() == QMovie.Running and movie.currentFrameNumber() == 0
        else:
            assert len(finished) == 1
            assert list(states) == [[QMovie.Running], [QMovie.Paused], [QMovie.Running], [QMovie.NotRunning]]


def test_image_errors_and_handler(tmp_path):
    reader = QImageReader(tmp_path / "not-found")
    assert not reader.canRead()
    assert reader.error() == reader.FileNotFoundError
    reader.setDevice(BytesIO(b"unknown data"))
    assert reader.read().isNull()
    assert reader.error() == reader.UnsupportedFormatError
    reader.setDevice(BytesIO(_gif()))
    reader.setAutoDetectImageFormat(False)
    assert not reader.canRead()
    reader.setFormat(b"gif")
    assert reader.canRead()
    with pytest.raises(TypeError):
        QImageIOHandler()
    error = QImageWriter(BytesIO(), b"bmp")
    assert not error.write(_image())
    assert error.error() == error.UnsupportedFormatError


def test_label_replaces_movie_contents():
    with offscreen():
        label = QLabel("original")
        movie = QMovie(BytesIO(_gif()))
        label.setMovie(movie)
        assert label.movie() is movie and label.text() == ""
        assert movie.jumpToNextFrame()
        label.setText("replacement")
        assert movie.jumpToNextFrame()
        assert label.movie() is None and label.text() == "replacement"
        label.setMovie(movie)
        label.setPixmap(movie.currentPixmap())
        assert label.movie() is None and not label.pixmap().isNull()


def test_qbytearray_formats_and_data():
    from kestrelui.QtCore import QByteArray

    output = QBuffer()
    writer = QImageWriter(output, QByteArray(b"png"))
    assert writer.write(_image())
    assert QImage.fromData(output.data(), QByteArray(b"png")).size() == QSize(12, 8)
    movie = QMovie(BytesIO(_gif()), QByteArray(b"gif"))
    assert movie.format() == b"gif" and movie.frameCount() == 3


def test_media_viewer_user_controls_export_frame(tmp_path, monkeypatch):
    from pathlib import Path
    from runpy import run_path

    from kestrelui.QtCore import QPoint
    from kestrelui.QtWidgets import QFileDialog
    from kestrelui.test import QTest

    script = Path(__file__).resolve().parents[3] / "examples" / "media_viewer.py"
    Viewer = run_path(str(script))["MediaViewer"]
    output = tmp_path / "frame"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(output), "PNG images"))
    with offscreen() as app:
        window = Viewer()
        window.show()
        app.processEvents()
        assert window.movie.isValid()
        assert window.svg.renderer().isValid()
        QTest.mouseClick(window.play, Qt.LeftButton, pos=window.play.rect().center())
        assert window.movie.state() == QMovie.Paused
        QTest.keyClick(window.play, Qt.Key_Tab)
        QTest.keyClick(window.speed, Qt.Key_Up)
        assert window.movie.speed() == 125
        QTest.mouseClick(window.save, Qt.LeftButton, pos=QPoint(14, 14))
        image = QImageReader(output.with_suffix(".png")).read()
        np.testing.assert_array_equal(image._rgba(), window.movie.currentImage()._rgba())
        QTest.mouseClick(window.play, Qt.LeftButton, pos=window.play.rect().center())
        assert window.movie.state() == QMovie.Running
