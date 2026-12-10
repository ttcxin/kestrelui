"""Track editing commands through a shared undo stack."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QUndoCommand, QUndoStack
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QUndoView, QVBoxLayout, QWidget

from _demo import show


class Rename(QUndoCommand):
    def __init__(self, label, replacement):
        super().__init__(f"Name batch {replacement}")
        self.label = label
        self.before, self.after = label.text(), replacement

    def redo(self):
        self.label.setText(self.after)

    def undo(self):
        self.label.setText(self.before)


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    name = QLabel("Untitled")
    stack = QUndoStack(window)
    for item in ("Slate", "Indigo"):
        stack.push(Rename(name, item))
    layout.addWidget(name)
    layout.addWidget(QUndoView(stack))
    button = QPushButton("Undo rename")
    button.clicked.connect(stack.undo)
    layout.addWidget(button)
    raise SystemExit(show(app, window, QTimer, "Batch history"))
