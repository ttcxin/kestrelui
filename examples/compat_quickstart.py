"""Run a PyQt5-style notes window with KestrelUI's opt-in import aliases."""

import argparse
import sys

from kestrelui.compat import install

install(qtpy=False)

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QAction, QApplication, QLineEdit, QListWidget, QMainWindow, QVBoxLayout, QWidget


def main():
    """Open a note queue and optionally quit after a bounded headless run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = QMainWindow()
    window.setWindowTitle("Note queue")
    window.resize(440, 260)
    panel = QWidget()
    layout = QVBoxLayout(panel)
    entry = QLineEdit()
    entry.setPlaceholderText("Write a note and press Ctrl+Return")
    notes = QListWidget()
    layout.addWidget(entry)
    layout.addWidget(notes)
    window.setCentralWidget(panel)

    def add_note():
        note = entry.text().strip()
        if note:
            notes.addItem(note)
            entry.clear()
            window.statusBar().showMessage(f"{notes.count()} notes")

    action = QAction("&Add note", window)
    action.setShortcut(QKeySequence("Ctrl+Return"))
    action.triggered.connect(add_note)
    window.menuBar().addMenu("&Notes").addAction(action)
    window.addToolBar("Notes").addAction(action)
    window.show()
    if options.frames:
        remaining = options.frames
        timer = QTimer(window)

        def tick():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                window.close()
                app.quit()

        timer.timeout.connect(tick)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
