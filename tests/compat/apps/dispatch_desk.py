"""Track outgoing jobs in a main window with docked notes and shortcuts."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QAction, QApplication, QDockWidget, QLabel, QLineEdit, QListWidget, QMainWindow,
    QPlainTextEdit, QVBoxLayout, QWidget,
)


class DispatchDesk(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dispatch desk")
        self.resize(640, 400)
        center = QWidget()
        layout = QVBoxLayout(center)
        layout.addWidget(QLabel("Outgoing jobs"))
        self.input = QLineEdit()
        self.input.setPlaceholderText("Enter a shipment reference")
        self.queue = QListWidget()
        for label in ("Repack shipment 271", "Print North route manifest"):
            self.queue.addItem(label)
        layout.addWidget(self.input)
        layout.addWidget(self.queue)
        self.setCentralWidget(center)

        self.dock = QDockWidget("Shift notes", self)
        self.dock.setObjectName("shiftNotes")
        self.notes = QPlainTextEdit("Courier cutoff: 16:30")
        self.dock.setWidget(self.notes)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock)

        self.add_job = QAction("&Queue job", self)
        self.add_job.setShortcut(QKeySequence("Ctrl+Return"))
        self.add_job.setStatusTip("Add the typed reference to the dispatch queue")
        self.add_job.triggered.connect(self.enqueue)
        self.complete_job = QAction("&Complete job", self)
        self.complete_job.triggered.connect(self.complete)
        menu = self.menuBar().addMenu("&Dispatch")
        menu.addAction(self.add_job)
        menu.addAction(self.complete_job)
        self.menuBar().addMenu("&View").addAction(self.dock.toggleViewAction())
        tools = self.addToolBar("Jobs")
        tools.setObjectName("jobsToolBar")
        tools.addAction(self.add_job)
        tools.addAction(self.complete_job)
        self.statusBar().showMessage("Desk ready")

    def enqueue(self):
        reference = self.input.text().strip()
        if reference:
            self.queue.addItem(reference)
            self.input.clear()
            self.statusBar().showMessage(f"Queued {reference}")

    def complete(self):
        row = self.queue.currentRow()
        if row >= 0:
            job = self.queue.takeItem(row)
            self.statusBar().showMessage(f"Completed {job.text()}")


def build_window():
    return DispatchDesk()


def exercise(window):
    window.input.setFocus()
    QTest.keyClicks(window.input, "Depot 12")
    QTest.keyClick(window.input, Qt.Key_Return, Qt.ControlModifier)
    assert window.queue.count() == 3
    assert window.statusBar().currentMessage() == "Queued Depot 12"
    window.queue.setCurrentRow(2)
    window.complete_job.trigger()
    assert window.queue.count() == 2
    assert window.statusBar().currentMessage() == "Completed Depot 12"
    window.dock.toggleViewAction().trigger()
    assert window.dock.isHidden()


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
