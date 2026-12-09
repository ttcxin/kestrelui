"""Copy a shipping address and confirm the result with an inline notice."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)


class AddressCard(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shipping address")
        self.resize(450, 330)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.fields = [QLineEdit(value) for value in ("Riley Park", "28 Canal Road", "Wilmington")]
        for label, field in zip(("Recipient", "Street", "City"), self.fields):
            form.addRow(label, field)
            field.textChanged.connect(self.refresh)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.copy_button = QPushButton("&Copy address")
        self.paste_button = QPushButton("&Paste from clipboard")
        self.copy_button.clicked.connect(self.copy_address)
        self.paste_button.clicked.connect(self.paste_address)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.paste_button)
        self.notice = QLabel()
        layout.addWidget(self.notice)
        self.dismiss = QTimer(self)
        self.dismiss.setSingleShot(True)
        self.dismiss.timeout.connect(self.notice.clear)
        self.refresh()

    def refresh(self):
        lines = [field.text().strip() for field in self.fields]
        self.copy_button.setEnabled(all(lines))
        self.preview.setPlainText("\n".join(lines))

    def notify(self, message):
        self.notice.setText(message)
        self.dismiss.start(2400)

    def copy_address(self):
        QApplication.clipboard().setText(self.preview.toPlainText())
        self.notify("Address copied")

    def paste_address(self):
        lines = QApplication.clipboard().text().splitlines()
        if len(lines) != 3 or not all(line.strip() for line in lines):
            self.notify("Clipboard must contain three address lines")
            return
        for field, line in zip(self.fields, lines):
            field.setText(line.strip())
        self.notify("Address received from clipboard")


def build_window():
    return AddressCard()


def exercise(window):
    QTest.mouseClick(window.copy_button, Qt.LeftButton)
    assert QApplication.clipboard().text() == "Riley Park\n28 Canal Road\nWilmington"
    assert window.notice.text() == "Address copied"
    QApplication.clipboard().setText("Morgan West\n4 Birch Close\nFairview")
    QTest.mouseClick(window.paste_button, Qt.LeftButton)
    assert window.fields[0].text() == "Morgan West"
    assert window.notice.text() == "Address received from clipboard"
    assert window.preview.toPlainText().endswith("Fairview")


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
