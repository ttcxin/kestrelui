"""MIME conversions and clipboard publication."""

from itertools import product

import pytest

from kestrelui.QtCore import QUrl

from kestrelui import QtCore, QtGui
from kestrelui.core import QMimeData
from kestrelui.gui import QColor, QImage
from kestrelui.test import QSignalSpy


from kestrelui.test import offscreen_fixture as offscreen

TEXTS = ("", "ascii", "naïve", "العربية", "日本語", "👩‍💻", "line\r\nbreak", "a\x00b",
         "e\u0301", "text & <tag>", " leading space", "tab\tending\n")


@pytest.mark.parametrize("value", TEXTS)
@pytest.mark.parametrize("mime_type", ["text/plain", "text/html"])
@pytest.mark.parametrize("raw", [False, True])
def test_text_representations(value, mime_type, raw):
    mime = QMimeData()
    put, get, has = ((mime.setText, mime.text, mime.hasText) if mime_type == "text/plain"
                     else (mime.setHtml, mime.html, mime.hasHtml))
    assert not has()
    if raw:
        mime.setData(mime_type, value.encode())
    else:
        put(value)
    assert has() and mime.hasFormat(mime_type)
    assert mime.formats() == [mime_type]
    assert get() == value
    assert bytes(mime.data(mime_type)) == value.encode()
    mime.removeFormat(mime_type)
    assert not has() and not mime.data(mime_type)


@pytest.mark.parametrize("address", ("file:///tmp/a%20b", "https://example.org/a?q=b#c",
                                    "file:///C:/Report.txt", "mailto:info@example.org",
                                    "https://example.org/%E6%97%A5", "ftp://example.org/f"))
@pytest.mark.parametrize("raw,count", list(product([False, True], [1, 2, 4])))
def test_uri_lists(address, raw, count):
    values = [address] * count
    mime = QMimeData()
    if raw:
        mime.setData("text/uri-list", ("# comment\r\n" + "\n".join(values)).encode())
    else:
        mime.setUrls(values)
        assert bytes(mime.data("text/uri-list")) == ((address + "\r\n") * count).encode()
    assert mime.hasUrls()
    assert [value.toString(QUrl.FullyEncoded) for value in mime.urls()] == values
    assert mime.text() == "\n".join(values)
    mime.setText("explicit")
    assert mime.text() == "explicit"
    mime.clear()
    assert mime.urls() == [] and mime.formats() == []


@pytest.mark.parametrize("channels", [(0, 0, 0, 0), (255, 255, 255, 255), (21, 40, 61, 129),
                                      (9, 80, 179, 220), (232, 10, 54, 255), (1, 2, 3, 4)])
@pytest.mark.parametrize("raw", [False, True])
def test_color_values(channels, raw):
    mime = QMimeData()
    color = QColor(*channels)
    wire = b"".join((channel * 257).to_bytes(2, "big") for channel in channels)
    if raw:
        mime.setData("application/x-color", wire)
    else:
        mime.setColorData(color)
    assert mime.hasColor() and mime.colorData() == color
    assert bytes(mime.data("application/x-color")) == wire
    clone = mime.colorData()
    clone.setAlpha((channels[3] + 1) % 256)
    assert mime.colorData() == color


@pytest.mark.parametrize("color", ["#c01020", "#107050", "#000000", "#ffffff", "#123456"])
@pytest.mark.parametrize("size", [(1, 1), (8, 6)])
@pytest.mark.parametrize("raw", [False, True])
def test_png_values(color, size, raw):
    image = QImage(*size, QImage.Format_ARGB32)
    image.fill(QColor(color))
    mime = QMimeData()
    mime.setImageData(image)
    if raw:
        encoded = bytes(mime.data("image/png"))
        assert encoded.startswith(b"\x89PNG\r\n\x1a\n")
        mime.setData("image/png", encoded)
    image.fill(QColor("magenta"))
    assert mime.hasImage()
    result = mime.imageData()
    assert (result.width(), result.height()) == size
    assert result.pixelColor(0, 0) == QColor(color)
    result.fill(QColor("magenta"))
    assert mime.imageData().pixelColor(0, 0) == QColor(color)


@pytest.mark.parametrize("mode_name", ["Clipboard", "Selection"])
@pytest.mark.parametrize("representation", ["plain", "rich", "urls", "opaque"])
@pytest.mark.parametrize("text", [" ", "Résumé", "👋"])
def test_clipboard_local_and_native(offscreen, mode_name, representation, text):
    clipboard = offscreen.clipboard()
    mode = getattr(clipboard.Mode, mode_name)
    changed = QSignalSpy(clipboard.changed)
    data_changed = QSignalSpy(clipboard.dataChanged)
    selection_changed = QSignalSpy(clipboard.selectionChanged)
    mime = QMimeData()
    if representation in ("plain", "rich"):
        mime.setText(text)
    if representation == "rich":
        mime.setHtml(f"<b>{text}</b>")
    elif representation == "urls":
        mime.setUrls(["file:///tmp/example"])
    elif representation == "opaque":
        mime.setData("application/example", text.encode())
    clipboard.setMimeData(mime, mode)
    offscreen.processEvents()
    assert clipboard.mimeData(mode) is mime
    assert changed == [[mode]]
    assert (len(data_changed), len(selection_changed)) == ((1, 0) if mode == clipboard.Clipboard else (0, 1))
    native = text if mode == clipboard.Clipboard and representation in ("plain", "rich") else ""
    assert offscreen._platform.clipboardText() == native
    clipboard.clear(mode)
    assert clipboard.mimeData(mode).formats() == []


def test_clipboard_invalidates_local_mime_on_native_change(offscreen):
    clipboard = offscreen.clipboard()
    mime = QMimeData()
    mime.setText("local")
    mime.setHtml("<p>local</p>")
    clipboard.setMimeData(mime)
    spy = QSignalSpy(clipboard.dataChanged)
    offscreen._platform.setClipboardText("external")
    assert clipboard.mimeData().text() == "external"
    offscreen.processEvents()
    assert spy == [[]]
    assert clipboard.mimeData().formats() == ["text/plain"]


def test_lazy_payload_and_exports():
    class Lazy(QMimeData):
        def formats(self):
            return super().formats() + ["text/plain", "application/example"]

        def retrieveData(self, mimeType, preferredType):
            if mimeType == "text/plain":
                assert preferredType in (bytes, str)
                return "delayed"
            if mimeType == "application/example":
                return memoryview(b"payload")
            return super().retrieveData(mimeType, preferredType)

    mime = Lazy()
    assert QtCore.QMimeData is QMimeData
    assert "QDrag" in QtGui.__all__
    assert mime.hasText() and mime.text() == "delayed"
    assert mime.data("text/plain") == b"delayed"
    assert mime.data("application/example") == b"payload"
    assert mime.imageData() is None and mime.colorData() is None
