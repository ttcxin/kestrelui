"""Play a GIF beside an SVG preview and export the current frame."""

from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
from struct import pack
from sys import argv

from kestrelui.QtCore import QByteArray, Qt, QTimer
from kestrelui.QtGui import QImageWriter, QMovie
from kestrelui.QtSvg import QSvgWidget
from kestrelui.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)


DEMO_SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160" viewBox="0 0 240 160">
<rect width="240" height="160" rx="12" fill="#172a47"/>
<circle cx="165" cy="55" r="28" fill="#fbc483"/>
<path d="M0 130 L65 64 L129 128 L172 94 L240 145 V160 H0 Z" fill="#628dc8"/>
<path d="M0 144 L48 111 L92 138 L144 112 L240 155 V160 H0 Z" fill="#345887"/>
</svg>"""


def demo_gif():
    """Generate a looping four-frame GIF for the initial preview."""
    width, height = 24, 16
    palette = bytes.fromhex("172a477aabf2ffc187ecf2fa")
    gif = bytearray(b"GIF89a" + pack("<HHBBB", width, height, 0x81, 0, 0) + palette)
    gif.extend(b"!\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")
    for center in (4, 9, 14, 19):
        codes = []
        for y in range(height):
            for x in range(width):
                if (x - center) ** 2 + (y - 7) ** 2 <= 16:
                    color = 2
                else:
                    color = int(y >= 12)
                codes.extend((4, color))
        codes.append(5)
        bits = sum(code << (3 * index) for index, code in enumerate(codes))
        data = bits.to_bytes((len(codes) * 3 + 7) // 8, "little")
        gif.extend(b"!\xf9\x04\x04\x14\x00\x00\x00," + pack("<HHHHB", 0, 0, width, height, 0))
        gif.append(2)
        for offset in range(0, len(data), 255):
            block = data[offset:offset + 255]
            gif.append(len(block))
            gif.extend(block)
        gif.append(0)
    return bytes(gif) + b";"


class MediaViewer(QWidget):
    """Display a movie and SVG with playback and frame export controls."""

    def __init__(self, gif=None, svg=None):
        super().__init__()
        self.setWindowTitle("Media Viewer")
        self.resize(572, 292)
        self.movie = QMovie(self)
        self.preview = QLabel()
        self.preview.setScaledContents(True)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(240, 160)
        self.preview.setMovie(self.movie)
        self.svg = QSvgWidget()
        self.svg.setMinimumSize(240, 160)
        self.svg.load(svg if svg else DEMO_SVG)
        self.play = QPushButton("Play")
        self.play.clicked.connect(self.togglePlayback)
        self.movie.stateChanged.connect(self._playback_changed)
        self.speed = QSpinBox()
        self.speed.setRange(25, 400)
        self.speed.setValue(100)
        self.speed.setSingleStep(25)
        self.speed.setSuffix("%")
        self.speed.valueChanged.connect(self.movie.setSpeed)
        self.save = QPushButton("Save Frame…")
        self.save.clicked.connect(self.saveFrame)
        self.movie.frameChanged.connect(self._frame_changed)
        self.save.setEnabled(False)
        open_gif = QPushButton("Open GIF…")
        open_gif.clicked.connect(self.openGif)
        open_svg = QPushButton("Open SVG…")
        open_svg.clicked.connect(self.openSvg)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        for button in (open_gif, open_svg):
            toolbar.addWidget(button)
        toolbar.addStretch()
        toolbar.addWidget(self.save)
        layout.addLayout(toolbar)

        previews = QHBoxLayout()
        previews.setSpacing(8)
        previews.addWidget(self.preview, 1)
        previews.addWidget(self.svg, 1)
        layout.addLayout(previews, 1)

        playback = QHBoxLayout()
        playback.setSpacing(8)
        speed_label = QLabel("&Speed")
        speed_label.setBuddy(self.speed)
        for control in (self.play, speed_label, self.speed):
            playback.addWidget(control)
        playback.addStretch()
        layout.addLayout(playback)

        if gif:
            self.movie.setFileName(gif)
        else:
            self.movie.setDevice(BytesIO(demo_gif()))
            self.movie.setFormat(QByteArray(b"gif"))
        self.movie.start()

    def _frame_changed(self, number):
        self.save.setEnabled(True)

    def _playback_changed(self, state):
        self.play.setText("Pause" if state == QMovie.Running else "Play")

    def togglePlayback(self):
        """Pause the running movie or start and resume playback."""
        if self.movie.state() == QMovie.Running:
            self.movie.setPaused(True)
        else:
            self.movie.start()

    def openGif(self):
        """Choose and play an animated GIF file."""
        filename, _ = QFileDialog.getOpenFileName(self, "Open GIF", "", "GIF images (*.gif)")
        if filename:
            self.save.setEnabled(False)
            self.movie.setFileName(filename)
            self.movie.setFormat(b"")
            if self.movie.isValid():
                self.movie.start()
            else:
                QMessageBox.warning(self, "Open GIF", self.movie.lastErrorString())

    def openSvg(self):
        """Choose a static SVG file for the vector preview."""
        filename, _ = QFileDialog.getOpenFileName(self, "Open SVG", "", "SVG images (*.svg)")
        if filename:
            self.svg.load(filename)
            if not self.svg.renderer().isValid():
                QMessageBox.warning(self, "Open SVG", "The SVG file could not be loaded.")

    def saveFrame(self):
        """Choose a filename and save the displayed movie frame as PNG."""
        filename, _ = QFileDialog.getSaveFileName(self, "Save Frame", "frame.png", "PNG images (*.png)")
        if filename:
            path = Path(filename)
            if path.suffix.lower() != ".png":
                path = path.with_suffix(".png")
            writer = QImageWriter(path, b"png")
            if not writer.write(self.movie.currentImage()):
                QMessageBox.warning(self, "Save Frame", writer.errorString())


def main():
    """Open the media viewer, optionally returning after a fixed number of timer ticks."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--gif", type=Path)
    parser.add_argument("--svg", type=Path)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(argv)
    window = MediaViewer(options.gif, options.svg)
    window.show()
    if options.frames > 0:
        timer = QTimer(window)
        remaining = options.frames

        def tick():
            nonlocal remaining
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(tick)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
