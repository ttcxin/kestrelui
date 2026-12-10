"""Inspect the decoded text, MIME type, digest, and XML fields of a document."""

import argparse
from pathlib import Path
import sys

from kestrelui.QtCore import (
    QByteArray, QCryptographicHash, QDataStream, QIODevice, QMimeDatabase, QRegExp,
    QTextBoundaryFinder, QTextCodec, QTimer, QXmlStreamReader,
)
from kestrelui.QtWidgets import QApplication, QFormLayout, QLineEdit, QPlainTextEdit, QWidget

_SAMPLE = b'<?xml version="1.0"?>\n<catalog><title>Kestrel &amp; friends</title></catalog>\n'


def inspect(source, data):
    """Build the displayed metadata with the migrated core APIs."""
    mime = QMimeDatabase().mimeTypeForFileNameAndData(source, data)
    codec = QTextCodec.codecForName("UTF-8")
    text = codec.toUnicode(data)
    digest = bytes(QCryptographicHash.hash(data, QCryptographicHash.Sha256)).hex()

    reader = QXmlStreamReader(data)
    found = reader.readNextStartElement()
    root = reader.qualifiedName() if found else ""
    title = ""
    if found and reader.readNextStartElement():
        title = reader.readElementText(QXmlStreamReader.IncludeChildElements)

    finder = QTextBoundaryFinder(QTextBoundaryFinder.Word, title or text)
    words = 0
    while True:
        words += bool(finder.boundaryReasons() & finder.StartOfItem)
        if finder.toNextBoundary() < 0:
            break

    buffer = QByteArray()
    stream = QDataStream(buffer, QIODevice.WriteOnly)
    stream.writeQString(mime.name())
    stream.writeQByteArray(QByteArray(bytes.fromhex(digest)))
    stream.writeUInt32(words)
    replay = QDataStream(buffer)
    return text, {
        "MIME type": replay.readQString(),
        "SHA-256": bytes(replay.readQByteArray()).hex(),
        "Words": str(replay.readUInt32()),
        "XML root": root or "—",
        "First XML field": title or "—",
    }


def main():
    """Display the inspector and optionally exit after an offscreen frame budget."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    path = args.file
    data = path.read_bytes() if path is not None else _SAMPLE
    name = path.name if path is not None else "catalog.xml"
    text, fields = inspect(name, data)

    app = QApplication(sys.argv[:1])
    window = QWidget()
    window.setWindowTitle(f"Document inspector · {name}")
    layout = QFormLayout(window)
    for label, value in fields.items():
        edit = QLineEdit(value, window)
        edit.setReadOnly(True)
        layout.addRow(label, edit)
    preview = QPlainTextEdit(window)
    preview.setReadOnly(True)
    layout.addRow("Preview", preview)
    search = QLineEdit(window)
    search.setPlaceholderText("Filter preview lines using a regular expression")
    layout.addRow("Filter", search)

    def update(pattern):
        regexp = QRegExp(pattern)
        rows = text.splitlines()
        preview.setPlainText("\n".join(row for row in rows if regexp.indexIn(row) >= 0))

    search.textChanged.connect(update)
    update("")
    window.resize(720, 420)
    window.show()
    if args.frames > 0:
        frames = args.frames
        timer = QTimer(window)

        def tick():
            nonlocal frames
            frames -= 1
            if frames == 0:
                timer.stop()
                app.quit()

        timer.timeout.connect(tick)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
