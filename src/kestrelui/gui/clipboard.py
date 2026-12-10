"""Shared MIME clipboard with native text publication."""

from enum import IntEnum

from kestrelui.core._dispatch import _signal
from kestrelui.core import QMimeData, QObject, Signal
from kestrelui.core.mimedata import TEXT

from .image import QImage, QPixmap


class QClipboard(QObject):
    """Read and write clipboard and primary-selection MIME data."""

    class Mode(IntEnum):
        """Clipboard buffers addressable by callers."""
        Clipboard = 0
        Selection = 1
        FindBuffer = 2

    Clipboard, Selection, FindBuffer = Mode
    changed = Signal(Mode)
    dataChanged = Signal()
    selectionChanged = Signal()
    findBufferChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mime = {}
        self._native_text = {}

    def _reader(self, mode):
        platform = type(self).parent(self)._platform
        if mode == self.Clipboard:
            return platform.clipboardText
        if mode == self.Selection and getattr(platform, "supportsPrimarySelection", lambda: False)():
            return platform.primarySelectionText
        return None

    def _notify(self, mode):
        _signal(self, "changed").emit(mode)
        {self.Clipboard: _signal(self, "dataChanged"), self.Selection: _signal(self, "selectionChanged"),
         self.FindBuffer: _signal(self, 'findBufferChanged')}[mode].emit()

    def _native_changed(self):
        for mode in (self.Clipboard, self.Selection):
            read = self._reader(mode)
            if read is not None:
                value = read()
                if self._native_text.get(mode, "") != value:
                    self._native_text[mode] = value
                    self._mime.pop(mode, None)
                    self._notify(mode)

    def text(self, mode=Clipboard):
        """Return the plain text representation in the requested buffer."""
        return type(self).mimeData(self, mode).text()

    def setText(self, text, mode=Clipboard):
        """Replace a buffer with plain text."""
        mime = QMimeData()
        mime.setText(text)
        type(self).setMimeData(self, mime, mode)

    def image(self, mode=Clipboard):
        """Return a copy of the image in the requested buffer."""
        return type(self).mimeData(self, mode).imageData() or QImage()

    def pixmap(self, mode=Clipboard):
        """Convert the current buffer's image to a pixmap."""
        return QPixmap.fromImage(QClipboard.image(self, mode))

    def setImage(self, image, mode=Clipboard):
        """Replace a buffer with an image MIME payload."""
        mime = QMimeData()
        mime.setImageData(image)
        type(self).setMimeData(self, mime, mode)

    def setPixmap(self, pixmap, mode=Clipboard):
        """Replace a buffer with the pixels from a pixmap."""
        QClipboard.setImage(self, pixmap.toImage(), mode)

    def setMimeData(self, data, mode=Clipboard):
        """Retain the complete MIME payload and publish its plain text."""
        mode = self.Mode(mode)
        read = self._reader(mode)
        if read is not None:
            platform = type(self).parent(self)._platform
            write = platform.setClipboardText if mode == self.Clipboard else platform.setPrimarySelectionText
            write(data.text() if data.hasFormat(TEXT) else "")
            self._native_text[mode] = read()
        self._mime[mode] = data
        self._notify(mode)

    def mimeData(self, mode=Clipboard):
        """Return the current MIME payload for a buffer."""
        mode = self.Mode(mode)
        read = self._reader(mode)
        data = self._mime.get(mode)
        text = read() if read is not None else ""
        if data is not None and (read is None or self._native_text.get(mode, "") == text):
            return data
        mime = QMimeData()
        if text:
            mime.setText(text)
        return mime

    def clear(self, mode=Clipboard):
        """Empty the requested clipboard buffer."""
        type(self).setMimeData(self, QMimeData(), mode)

    def supportsSelection(self):
        """Return whether native or simulated primary selection is available."""
        platform = type(self).parent(self)._platform
        return platform.name == "offscreen" or self._reader(self.Selection) is not None

    def supportsFindBuffer(self):
        """Return whether the platform has a native search buffer."""
        return False
