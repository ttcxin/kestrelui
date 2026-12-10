"""Typed and byte-oriented MIME payloads shared by clipboard and drag and drop."""

from io import BytesIO

from .object import QObject


TEXT = "text/plain"
HTML = "text/html"
URLS = "text/uri-list"
IMAGE = "image/png"
COLOR = "application/x-color"


def _url(value):
    from .url import QUrl as _QUrl

    return value if isinstance(value, _QUrl) else _QUrl(str(value))


def _url_text(value):
    # text/uri-list carries encoded URLs (RFC 2483).
    from .url import QUrl as _QUrl

    return value.toString(_QUrl.FullyEncoded) if isinstance(value, _QUrl) else str(value)


class QMimeData(QObject):
    """Hold multiple representations of data, indexed by MIME type."""

    def __init__(self):
        super().__init__()
        self._formats = {}

    def formats(self):
        """Return the MIME types in insertion order."""
        return list(self._formats)

    def hasFormat(self, mimeType):
        """Return whether this payload advertises the given format."""
        return mimeType in type(self).formats(self)

    def retrieveData(self, mimeType, preferredType):
        """Return the stored value, or let subclasses supply it lazily."""
        return self._formats.get(mimeType)

    def data(self, mimeType):
        """Return the requested MIME representation as bytes."""
        value = type(self).retrieveData(self, mimeType, bytes)
        if value is None:
            result = b""
        elif isinstance(value, str):
            result = value.encode()
        elif mimeType == URLS and isinstance(value, (list, tuple)):
            result = "".join(_url_text(url) + "\r\n" for url in value).encode()
        elif mimeType == IMAGE and hasattr(value, "save"):
            buffer = BytesIO()
            value.save(buffer, "PNG")
            result = buffer.getvalue()
        elif mimeType == COLOR and hasattr(value, "getRgb"):
            result = b"".join((channel * 257).to_bytes(2, "big") for channel in value.getRgb())
        else:
            result = bytes(value)
        from kestrelui import core
        return getattr(core, "QByteArray", bytes)(result)

    def setData(self, mimeType, data):
        """Store a byte-oriented representation of the given type."""
        self._formats[str(mimeType)] = bytes(data)

    def _string(self, mimeType):
        value = type(self).retrieveData(self, mimeType, str)
        return value if isinstance(value, str) else bytes(value or b"").decode(errors="replace")

    def text(self):
        """Return plain text, falling back to displayable URI-list text."""
        if type(self).hasFormat(self, TEXT):
            return self._string(TEXT)
        return "\n".join(_url_text(url) for url in type(self).urls(self))

    def setText(self, text):
        """Store plain text."""
        self._formats[TEXT] = str(text)

    def hasText(self):
        """Return whether plain text or a URI-list text fallback is available."""
        return type(self).hasFormat(self, TEXT) or type(self).hasUrls(self)

    def html(self):
        """Return the HTML representation."""
        return self._string(HTML)

    def setHtml(self, html):
        """Store HTML markup."""
        self._formats[HTML] = str(html)

    def hasHtml(self):
        """Return whether HTML is available."""
        return type(self).hasFormat(self, HTML)

    def urls(self):
        """Return the URLs as QUrl values."""
        value = type(self).retrieveData(self, URLS, list)
        if isinstance(value, (list, tuple)):
            return [_url(url) for url in value]
        if value is None:
            return []
        text = value if isinstance(value, str) else bytes(value).decode(errors="replace")
        return [_url(line) for line in text.splitlines() if line and not line.startswith("#")]

    def setUrls(self, urls):
        """Store an ordered list of URLs."""
        self._formats[URLS] = tuple(_url_text(url) for url in urls)

    def hasUrls(self):
        """Return whether a URI list is available."""
        return type(self).hasFormat(self, URLS)

    def imageData(self):
        """Return a copy of the image, or None when unavailable."""
        from kestrelui.gui import QImage

        value = type(self).retrieveData(self, IMAGE, QImage)
        if isinstance(value, QImage):
            return QImage(value)
        if value is not None:
            result = QImage()
            if result.loadFromData(bytes(value)):
                return result
        return None

    def setImageData(self, image):
        """Store an image using the image/png representation."""
        from kestrelui.gui import QImage
        self._formats[IMAGE] = QImage(image)

    def hasImage(self):
        """Return whether an image is available."""
        return type(self).hasFormat(self, IMAGE)

    def colorData(self):
        """Return a copy of the color, or None when unavailable."""
        from kestrelui.gui import QColor

        value = type(self).retrieveData(self, COLOR, QColor)
        if isinstance(value, QColor):
            return QColor(value)
        if value is not None and len(value) == 8:
            return QColor(*(round(int.from_bytes(value[i:i+2], "big") / 257) for i in range(0, 8, 2)))
        return None

    def setColorData(self, color):
        """Store a color including its alpha channel."""
        from kestrelui.gui import QColor
        self._formats[COLOR] = QColor(color)

    def hasColor(self):
        """Return whether a color is available."""
        return type(self).hasFormat(self, COLOR)

    def removeFormat(self, mimeType):
        """Remove a MIME representation if present."""
        self._formats.pop(mimeType, None)

    def clear(self):
        """Remove all stored representations."""
        self._formats.clear()
