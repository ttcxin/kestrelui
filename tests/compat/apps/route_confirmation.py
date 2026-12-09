"""Choose a destination with completion and confirm route changes."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QCompleter, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)


class RouteConfirmation(QWidget):
    depots = ["North Depot", "North Annex", "West Terminal", "Harbor Gate"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Route confirmation")
        self.resize(450, 245)
        self.active_route = "Harbor Gate"
        self.question = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Destination depot"))
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type a depot name")
        self.completer = QCompleter(self.depots, self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.input.setCompleter(self.completer)
        self.confirm_button = QPushButton("&Switch route")
        self.confirm_button.clicked.connect(self.confirm)
        self.status = QLabel()
        self.message = QLabel()
        for widget in (self.input, self.confirm_button, self.status, self.message):
            layout.addWidget(widget)
        self.refresh()

    def refresh(self):
        self.status.setText(f"Active: {self.active_route}")

    def confirm(self):
        typed = self.input.text().strip().casefold()
        destination = next((name for name in self.depots if name.casefold() == typed), None)
        if destination is None:
            self.message.setText("Select a depot from the address book.")
            return
        if destination == self.active_route:
            self.message.setText("This route is already active.")
            return
        self.question = QMessageBox(QMessageBox.Question, "Confirm routing",
                                    f"Switch outgoing jobs to {destination}?",
                                    QMessageBox.Yes | QMessageBox.No, self)
        self.question.setDefaultButton(QMessageBox.No)
        self.question.finished.connect(lambda result: self.apply(result, destination))
        self.question.open()

    def apply(self, result, destination):
        if result == QMessageBox.Yes:
            self.active_route = destination
        self.refresh()
        self.message.setText("Route updated" if result == QMessageBox.Yes else "Route unchanged")


def build_window():
    return RouteConfirmation()


def exercise(window):
    QTest.keyClicks(window.input, "West")
    assert window.completer.popup().isVisible()
    assert window.completer.completionModel().rowCount() == 1
    QTest.keyClick(window.input, Qt.Key_Down)
    QTest.keyClick(window.input, Qt.Key_Return)
    assert window.input.text() == "West Terminal"
    QTest.mouseClick(window.confirm_button, Qt.LeftButton)
    QTest.mouseClick(window.question.button(QMessageBox.No), Qt.LeftButton)
    assert window.status.text() == "Active: Harbor Gate"
    QTest.mouseClick(window.confirm_button, Qt.LeftButton)
    QTest.mouseClick(window.question.button(QMessageBox.Yes), Qt.LeftButton)
    assert window.status.text() == "Active: West Terminal"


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
