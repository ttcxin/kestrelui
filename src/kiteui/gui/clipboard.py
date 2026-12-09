"""Text access to the platform clipboard with in-process MIME retention."""

from kiteui.core import QObject, Signal


class _TextMimeData:
    def __init__(self, text):
        self._text = text

    def text(self):
        """Return the plain text payload."""
        return self._text

    def hasText(self):
        """Return whether the payload contains text."""
        return bool(self._text)

    def formats(self):
        """Return the available MIME types."""
        return ["text/plain"] if self.hasText() else []

    def hasFormat(self, mimeType):
        """Return whether the given MIME type is available."""
        return mimeType in self.formats()

    def data(self, mimeType):
        """Return the requested payload encoded as UTF-8."""
        return self._text.encode() if self.hasFormat(mimeType) else b""


class QClipboard(QObject):
    """Read and write text on the system clipboard."""

    dataChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mime = None

    def text(self):
        """Return the current clipboard text."""
        return self.parent()._platform.clipboardText()

    def setText(self, text):
        """Replace the current clipboard text."""
        self.parent()._platform.setClipboardText(str(text))
        self._mime = None

    def setMimeData(self, data):
        """Publish plain text to the platform and retain rich data in this application."""
        text = data.text() if data.hasText() else ""
        self.parent()._platform.setClipboardText(text)
        self._mime = (text, data)

    def mimeData(self):
        """Return the rich payload when this application owns the current text."""
        text = self.text()
        if self._mime is not None:
            expected, data = self._mime
            if text == expected:
                return data
            self._mime = None
        return _TextMimeData(text)
