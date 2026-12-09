"""Arrange stage cues with undoable edits and an animated preview marker."""

import argparse
import sys

from PyQt5.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton,
    QUndoCommand, QUndoStack, QVBoxLayout, QWidget,
)


class AddCue(QUndoCommand):
    def __init__(self, view, name):
        super().__init__(f"Add {name}")
        self.view = view
        self.name = name
        self.row = view.count()

    def redo(self):
        self.view.insertItem(self.row, self.name)

    def undo(self):
        self.view.takeItem(self.row)


class CueHistory(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cue history")
        self.resize(500, 360)
        layout = QVBoxLayout(self)
        self.cues = QListWidget()
        self.cues.addItems(("House lights", "Opening music"))
        layout.addWidget(self.cues)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Enter a cue")
        layout.addWidget(self.name)
        tools = QHBoxLayout()
        layout.addLayout(tools)
        self.add = QPushButton("&Add cue")
        self.undo_button = QPushButton("&Undo")
        self.redo_button = QPushButton("&Redo")
        for button in (self.add, self.undo_button, self.redo_button):
            tools.addWidget(button)

        self.history = QUndoStack(self)
        self.undo_button.setEnabled(False)
        self.redo_button.setEnabled(False)
        self.history.canUndoChanged.connect(self.undo_button.setEnabled)
        self.history.canRedoChanged.connect(self.redo_button.setEnabled)
        self.add.clicked.connect(self.add_cue)
        self.undo_button.clicked.connect(self.history.undo)
        self.redo_button.clicked.connect(self.history.redo)

        self.track = QFrame()
        self.track.setFrameShape(QFrame.StyledPanel)
        self.track.setMinimumHeight(36)
        layout.addWidget(self.track)
        self.marker = QLabel("▶", self.track)
        self.marker.move(6, 8)
        self.animation = QPropertyAnimation(self.marker, b"pos", self)
        self.animation.setDuration(100)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.history.indexChanged.connect(self.preview)

    def add_cue(self):
        name = self.name.text().strip()
        if name:
            self.history.push(AddCue(self.cues, name))
            self.name.clear()

    def preview(self, index):
        self.animation.stop()
        self.animation.setStartValue(self.marker.pos())
        self.animation.setEndValue(QPoint(6 + 22 * min(index, 12), 8))
        self.animation.start()


def build_window():
    return CueHistory()


def exercise(window):
    QTest.mouseClick(window.name, Qt.LeftButton)
    QTest.keyClicks(window.name, "Curtain")
    QTest.mouseClick(window.add, Qt.LeftButton)
    assert window.cues.item(2).text() == "Curtain"
    for _ in range(100):
        if window.marker.pos() == QPoint(28, 8):
            break
        QTest.qWait(10)
    assert window.marker.pos() == QPoint(28, 8)
    QTest.mouseClick(window.undo_button, Qt.LeftButton)
    assert window.cues.count() == 2 and window.redo_button.isEnabled()
    QTest.mouseClick(window.redo_button, Qt.LeftButton)
    assert window.cues.item(2).text() == "Curtain"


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
