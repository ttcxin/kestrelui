"""Apply ink, typeface, and a custom title through non-native dialogs."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QPalette
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QColorDialog, QFontDialog, QInputDialog, QLabel, QPushButton, QVBoxLayout, QWidget,
)


class Window(QWidget):
    """Format a workshop label using asynchronous dialog responses."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Label workshop")
        self.sample = QLabel("Dispatch")
        self.color_button = QPushButton("Ink")
        self.font_button = QPushButton("Typeface")
        self.title_button = QPushButton("Title")
        self.color_dialog = QColorDialog(QColor("black"), self)
        self.color_dialog.setOption(QColorDialog.DontUseNativeDialog)
        self.font_dialog = QFontDialog(QFont("Sans Serif", 12), self)
        self.font_dialog.setOption(QFontDialog.DontUseNativeDialog)
        self.title_dialog = QInputDialog(self)
        self.title_dialog.setLabelText("Printed title")
        self.title_dialog.setTextValue(self.sample.text())
        self.color_button.clicked.connect(self.color_dialog.show)
        self.font_button.clicked.connect(self.font_dialog.show)
        self.title_button.clicked.connect(self.title_dialog.show)
        self.color_dialog.colorSelected.connect(self.apply_color)
        self.font_dialog.fontSelected.connect(self.sample.setFont)
        self.title_dialog.textValueSelected.connect(self.sample.setText)
        layout = QVBoxLayout(self)
        for widget in (self.sample, self.color_button, self.font_button, self.title_button):
            layout.addWidget(widget)

    def apply_color(self, color):
        palette = self.sample.palette()
        palette.setColor(QPalette.WindowText, color)
        self.sample.setPalette(palette)


def exercise(window):
    """Open each dialog through the toolbar and check its accepted value."""
    QTest.mouseClick(window.color_button, Qt.LeftButton)
    assert window.color_dialog.isVisible()
    window.color_dialog.setCurrentColor(QColor("#236586"))
    window.color_dialog.accept()
    assert window.sample.palette().color(QPalette.WindowText) == QColor("#236586")
    QTest.mouseClick(window.font_button, Qt.LeftButton)
    assert window.font_dialog.isVisible()
    font = window.font_dialog.currentFont()
    font.setPointSize(16)
    window.font_dialog.setCurrentFont(font)
    window.font_dialog.accept()
    assert window.sample.font().pointSize() == 16
    QTest.mouseClick(window.title_button, Qt.LeftButton)
    assert window.title_dialog.isVisible()
    window.title_dialog.setTextValue("Freight only")
    window.title_dialog.accept()
    assert window.sample.text() == "Freight only"
    window.title_dialog.setIntRange(1, 50)
    window.title_dialog.setIntValue(10)
    window.title_dialog.setInputMode(QInputDialog.IntInput)
    batches = []
    window.title_dialog.intValueSelected.connect(batches.append)
    QTest.mouseClick(window.title_button, Qt.LeftButton)
    window.title_dialog.setIntValue(12)
    window.title_dialog.accept()
    assert batches == [12]


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
