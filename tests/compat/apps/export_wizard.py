"""Walk through source selection, export options and confirmation."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)


class ExportWizard(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Export wizard")
        self.resize(450, 250)
        outer = QVBoxLayout(self)
        self.heading = QLabel()
        outer.addWidget(self.heading)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)

        source_page = QWidget()
        source_form = QFormLayout(source_page)
        self.source = QLineEdit()
        self.source.setPlaceholderText("Example: Summer survey")
        source_form.addRow("Dataset", self.source)
        self.pages.addWidget(source_page)

        options_page = QWidget()
        options = QFormLayout(options_page)
        self.format = QComboBox()
        self.format.addItems(["CSV", "JSON"])
        self.header = QCheckBox("Include headings")
        self.header.setChecked(True)
        options.addRow("Format", self.format)
        options.addRow(self.header)
        self.pages.addWidget(options_page)

        review_page = QWidget()
        review = QVBoxLayout(review_page)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        review.addWidget(self.summary)
        self.pages.addWidget(review_page)

        buttons = QHBoxLayout()
        outer.addLayout(buttons)
        self.back = QPushButton("&Back")
        self.next_button = QPushButton("&Next")
        buttons.addWidget(self.back)
        buttons.addStretch()
        buttons.addWidget(self.next_button)

        self.back.clicked.connect(self.previous_page)
        self.next_button.clicked.connect(self.advance)
        self.source.textChanged.connect(self.refresh)
        self.pages.currentChanged.connect(self.refresh)
        self.refresh()

    def previous_page(self):
        self.pages.setCurrentIndex(self.pages.currentIndex() - 1)

    def advance(self):
        index = self.pages.currentIndex()
        if index < 2:
            self.pages.setCurrentIndex(index + 1)
        else:
            self.summary.setText("Export configuration saved.")
            self.next_button.setEnabled(False)

    def refresh(self):
        index = self.pages.currentIndex()
        self.heading.setText(("Choose dataset", "Export format", "Review export")[index])
        self.back.setEnabled(index > 0)
        self.next_button.setEnabled(index > 0 or bool(self.source.text().strip()))
        self.next_button.setText("&Finish" if index == 2 else "&Next")
        if index == 2:
            suffix = "with headings" if self.header.isChecked() else "without headings"
            self.summary.setText(f"{self.source.text()} → {self.format.currentText()} {suffix}")


def build_window():
    return ExportWizard()


def exercise(window):
    assert not window.next_button.isEnabled()
    QTest.keyClicks(window.source, "Field notes")
    QTest.mouseClick(window.next_button, Qt.LeftButton)
    assert window.pages.currentIndex() == 1
    window.format.setCurrentText("JSON")
    QTest.mouseClick(window.next_button, Qt.LeftButton)
    assert window.summary.text() == "Field notes → JSON with headings"
    QTest.mouseClick(window.back, Qt.LeftButton)
    assert window.format.currentText() == "JSON"
    QTest.mouseClick(window.next_button, Qt.LeftButton)
    QTest.mouseClick(window.next_button, Qt.LeftButton)
    assert window.summary.text() == "Export configuration saved."


def main():
    """Launch the application or run its scripted smoke test."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = build_window()
    window.show()
    if options.frames:
        QTest.qWait(1)
        exercise(window)
        remaining = options.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                window.close()
                app.quit()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
