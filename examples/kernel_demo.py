#!/usr/bin/env python3
"""Exercise widget geometry, painting, focus, and shortcuts in one window."""

from argparse import ArgumentParser
from sys import argv

from kestrelui.core import QRect, QTimer, Qt, delete
from kestrelui.gui import QFont, QPainter, QPalette, QPen
from kestrelui.widgets import (
    QApplication, QFrame, QHBoxLayout, QShortcut, QStyle, QStyleOptionFocusRect,
    QVBoxLayout, QWidget,
)


class Caption(QWidget):
    """Paint a title or status line using the application's font and palette."""

    def __init__(self, text, size, parent):
        super().__init__(parent)
        self._text = text
        font = QFont(self.font())
        font.setPixelSize(size)
        if size > 20:
            font.setWeight(QFont.DemiBold)
        self.setFont(font)
        self.setFixedHeight(size + 12)

    def setText(self, text):
        """Replace the text shown on the line."""
        self._text = text
        self.update()

    def paintEvent(self, event):
        """Draw the current text in the content rectangle."""
        with QPainter(self) as painter:
            painter.setPen(self.palette().color(QPalette.WindowText))
            painter.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self._text)


class Tile(QFrame):
    """Accept focus and display a running pointer and key count."""

    def __init__(self, title, parent):
        super().__init__(parent)
        self.title = title
        self.presses = 0
        self.last_key = ""
        self.setFrameShape(QFrame.StyledPanel)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(125, 108)

    def mousePressEvent(self, event):
        """Count presses, including a press that starts a drag."""
        self.presses += 1
        self.update()

    def keyPressEvent(self, event):
        """Display the printable text of the most recent key press."""
        if event.text().isprintable():
            self.last_key = event.text()
            self.update()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        """Paint the tile's frame, status, and keyboard focus outline."""
        with QPainter(self) as painter:
            self.drawFrame(painter)
            palette = self.palette()
            painter.setPen(QPen(palette.color(QPalette.WindowText)))
            area = self.rect().adjusted(12, 8, -12, -8)
            painter.drawText(QRect(area.x(), area.y(), area.width(), 28),
                             Qt.AlignLeft | Qt.AlignVCenter, self.title)
            painter.drawText(area.adjusted(0, 32, 0, 0), Qt.AlignLeft | Qt.AlignTop,
                             f"Presses  {self.presses}\nLast key  {self.last_key or '—'}")
            if self.hasFocus():
                option = QStyleOptionFocusRect()
                option.initFrom(self)
                option.rect = option.rect.adjusted(1, 1, -1, -1)
                self.style().drawPrimitive(QStyle.PE_FrameFocusRect, option, painter, self)


def main(args=None):
    """Run the kernel demo, optionally quitting after a fixed number of frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0, help="exit after this many timed frames")
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([argv[0]])
    try:
        window = QWidget()
        window.setWindowTitle("KestrelUI kernel")
        window.resize(496, 254)
        layout = QVBoxLayout(window)
        layout.addWidget(Caption("KestrelUI kernel", 25, window))
        layout.addWidget(Caption("Tab to focus a tile. Click or type to update it.", 13, window))
        row = QHBoxLayout()
        for title in ("Pointer", "Focus", "Keyboard"):
            row.addWidget(Tile(title, window))
        layout.addLayout(row)
        status = Caption("Ctrl+R resets the tiles", 13, window)
        layout.addWidget(status)

        def reset():
            for index in range(row.count()):
                tile = row.itemAt(index).widget()
                tile.presses = 0
                tile.last_key = ""
                tile.update()
            status.setText("Tiles reset")

        QShortcut("Ctrl+R", window, reset)
        if options.frames:
            timer = QTimer(window)
            timer.setInterval(16)
            rendered = 0

            def frame():
                nonlocal rendered
                rendered += 1
                status.setText(f"Frame {rendered} of {options.frames}")
                window.repaint()
                if rendered == options.frames:
                    timer.stop()
                    window.close()

            timer.timeout.connect(frame)
            timer.start()
        window.show()
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
