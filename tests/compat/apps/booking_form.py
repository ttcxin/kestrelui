"""Collect a validated workshop reservation in a modal form."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QIntValidator
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget,
)


class Reservation(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Workshop reservation")
        self.setModal(True)
        self.resize(370, 185)
        self.name = QLineEdit()
        self.seats = QLineEdit()
        self.seats.setValidator(QIntValidator(1, 12, self.seats))
        self.seats.setPlaceholderText("1–12")
        self.feedback = QLabel("Enter a group name and seat count.")
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form = QFormLayout(self)
        form.addRow("&Group", self.name)
        form.addRow("&Seats", self.seats)
        form.addRow(self.feedback)
        form.addRow(self.buttons)
        self.name.textChanged.connect(self.validate)
        self.seats.textChanged.connect(self.validate)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.validate()

    def validate(self):
        enabled = bool(self.name.text().strip()) and self.seats.hasAcceptableInput()
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(enabled)
        self.feedback.setText("Ready to reserve" if enabled else "Enter a name and 1–12 seats.")

    def summary(self):
        return f"{self.name.text().strip()} reserved {self.seats.text()} seats"


class Planner(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Reservation planner")
        self.resize(390, 190)
        self.result = QLabel("No reservation")
        self.add = QPushButton("&New reservation")
        self.dialog = None
        self.add.clicked.connect(self.reserve)
        layout = QVBoxLayout(self)
        layout.addWidget(self.result)
        layout.addWidget(self.add)

    def reserve(self):
        self.dialog = Reservation(self)
        self.dialog.accepted.connect(self.confirm)
        self.dialog.open()

    def confirm(self):
        self.result.setText(self.dialog.summary())


def build_window():
    return Planner()


def exercise(window):
    QTest.mouseClick(window.add, Qt.LeftButton)
    assert window.dialog.isVisible()
    box = window.dialog.buttons
    assert not box.button(QDialogButtonBox.Ok).isEnabled()
    QTest.mouseClick(window.dialog.name, Qt.LeftButton)
    QTest.keyClicks(window.dialog.name, "Pottery")
    QTest.mouseClick(window.dialog.seats, Qt.LeftButton)
    QTest.keyClicks(window.dialog.seats, "19")
    assert not box.button(QDialogButtonBox.Ok).isEnabled()
    window.dialog.seats.selectAll()
    QTest.keyClicks(window.dialog.seats, "8")
    QTest.mouseClick(box.button(QDialogButtonBox.Ok), Qt.LeftButton)
    assert window.result.text() == "Pottery reserved 8 seats"
    assert not window.dialog.isVisible()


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
