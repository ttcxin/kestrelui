"""Serialize a text document or fragment to a file or writable device."""

from os import fsdecode
from pathlib import Path

from kestrelui.core import QByteArray, QFile, QIODevice

from .textcursor import QTextDocumentFragment
from .textdocument import QTextDocument


_FORMATS = {
    "txt": "toPlainText", "text": "toPlainText", "plaintext": "toPlainText",
    "htm": "toHtml", "html": "toHtml",
    "md": "toMarkdown", "markdown": "toMarkdown",
}


class QTextDocumentWriter:
    """Write UTF-8 plain text, HTML or Markdown using document serialization."""

    def __init__(self, device=None, format=b"", *, fileName=None):
        if fileName is not None:
            if device is not None:
                raise TypeError("specify a device or a file name")
            device = fileName
        self._format = QByteArray()
        self._device = None
        self._file_name = ""
        self.setFormat(format)
        if device is not None:
            if hasattr(device, "write"):
                self.setDevice(device)
            else:
                self.setFileName(device)

    def device(self):
        """Return the current output device."""
        return self._device

    def setDevice(self, device):
        """Use the supplied binary output device."""
        self._device = device
        self._file_name = ""

    def fileName(self):
        """Return the destination file name when it is a file."""
        if isinstance(self._device, QFile):
            return self._device.fileName()
        return self._file_name

    def setFileName(self, fileName):
        """Use a file as the destination."""
        self._file_name = fsdecode(fileName)
        self._device = QFile(self._file_name)

    def format(self):
        """Return the explicitly requested format identifier."""
        return QByteArray(self._format)

    def setFormat(self, format):
        """Set a format identifier or an empty value to infer from the file name."""
        self._format = QByteArray(format.encode("ascii") if isinstance(format, str) else format)

    @staticmethod
    def supportedDocumentFormats():
        """Return the identifiers of the supported serializations."""
        return [QByteArray(value) for value in (b"HTML", b"markdown", b"plaintext")]

    def write(self, document):
        """Write a document or fragment and report whether all bytes were written."""
        if not isinstance(document, (QTextDocument, QTextDocumentFragment)) or self._device is None:
            return False
        name = bytes(self._format).decode("ascii", errors="replace").lower()
        if not name:
            name = Path(self.fileName()).suffix.removeprefix(".").lower()
        serializer = _FORMATS.get(name)
        if serializer is None:
            return False
        data = getattr(document, serializer)().encode("utf-8")
        device = self._device
        opened = False
        try:
            if isinstance(device, QIODevice):
                if device.isOpen():
                    if not device.isWritable():
                        return False
                elif not device.open(QIODevice.WriteOnly | QIODevice.Truncate):
                    return False
                else:
                    opened = True
            offset = 0
            while offset < len(data):
                written = device.write(data[offset:])
                if written is None:
                    return True
                if written <= 0 or written > len(data) - offset:
                    return False
                offset += written
            return True
        except (OSError, ValueError):
            return False
        finally:
            if opened:
                device.close()
