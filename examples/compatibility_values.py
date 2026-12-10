"""Show CBOR, resolved text, image profiles, custom icons and directory browsing."""

import argparse
from pathlib import Path

from kestrelui.QtCore import QCborValue, QFileSelector, QRegularExpression, QPointF, Qt, QTimer, QVariant, qInfo
from kestrelui.QtGui import QColor, QColorSpace, QFont, QIcon, QIconEngine, QImage, QPainter, QPalette, QPicture, QPixmap, QTextLayout
from kestrelui.QtWidgets import QApplication, QDirModel, QLabel, QToolBox, QTreeView


class PreviewIcon(QIconEngine):
    """Draw the preview page's colored tile icon."""

    def paint(self, painter, rect, mode, state):
        """Draw a square with two offset color swatches."""
        painter.fillRect(rect.adjusted(1, 1, -1, -1), QColor("#164a7c"))
        painter.fillRect(rect.adjusted(4, 4, -4, -4), QColor("#5abcdb"))


def _preview(palette):
    picture = QPicture()
    swatch = QImage(52, 32, QImage.Format_RGB32)
    swatch.fill(QColor("#f25539"))
    swatch.setColorSpace(QColorSpace(QColorSpace.SRgb))
    converted = swatch.convertedToColorSpace(QColorSpace(QColorSpace.DisplayP3))
    font = QFont()
    font.setPixelSize(14)
    title = QTextLayout("Skia color profiles", font)
    title.beginLayout()
    title.createLine()
    title.endLayout()
    with QPainter(picture) as painter:
        painter.setPen(palette.color(QPalette.WindowText))
        for run in title.glyphRuns():
            painter.drawGlyphRun(QPointF(10, 8), run)
        painter.drawImage(10, 36, swatch)
        painter.drawImage(72, 36, converted)
        painter.drawText(10, 87, "sRGB")
        painter.drawText(72, 87, "Display P3")
    pixmap = QPixmap(280, 108)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        picture.play(painter)
    label = QLabel()
    label.setPixmap(pixmap)
    return label


def main():
    """Open a small demonstration, with an optional finite offscreen run."""
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--frames", type=int)
    options = args.parse_args()
    app = QApplication([])
    selector = QFileSelector()
    path = Path(selector.select(Path(__file__).resolve()))
    expression = QRegularExpression(r"(?<word>\p{L}+)")
    words = [match.captured("word") for match in expression.globalMatch(path.stem)]
    payload = QCborValue.fromVariant(QVariant({"example": path.name, "parts": words}))
    qInfo(QCborValue.fromCbor(payload.toCbor(canonical=True)).toDiagnosticNotation())
    box = QToolBox()
    box.setWindowTitle("Kestrel compatibility values")
    box.resize(480, 320)
    box.addItem(_preview(app.palette()), QIcon(PreviewIcon()), "Color and text")
    tree = QTreeView()
    model = QDirModel(tree)
    tree.setModel(model)
    tree.setRootIndex(model.index(str(path.parent)))
    box.addItem(tree, "Example files")
    box.show()
    if options.frames is not None:
        QTimer.singleShot(max(1, options.frames) * 16, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
