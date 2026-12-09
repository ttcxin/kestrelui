"""Plain-text access to the platform clipboard."""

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

    def text(self):
        """Return the current clipboard text."""
        return self.parent()._platform.clipboardText()

    def setText(self, text):
        """Replace the current clipboard text."""
        self.parent()._platform.setClipboardText(str(text))

    def mimeData(self):
        """Return a snapshot of the clipboard's text MIME payload."""
        return _TextMimeData(self.text())
