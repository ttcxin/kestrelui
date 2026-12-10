"""Drag a note from the list to the receiving panel."""

from PyQt6.QtCore import QMimeData, QTimer, Qt
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QListWidget, QWidget

from _demo import show


class Notes(QListWidget):
    def startDrag(self, actions):
        mime = QMimeData()
        mime.setText(self.currentItem().text())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class DropPanel(QLabel):
    def __init__(self):
        super().__init__("Drop a note here")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAcceptDrops(True)
        self.setStyleSheet("background-color:#25604f; color:#ffffff; border-radius:6px")

    def dragEnterEvent(self, event):
        if event.mimeData().hasText():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.setText(f"{event.mimeData().text()}\nReceived at {event.position().toPoint().x()} px")
        event.acceptProposedAction()


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    layout = QHBoxLayout(window)
    notes = Notes()
    notes.addItems(["Check supplies", "Label samples", "Call the lab"])
    notes.setDragEnabled(True)
    layout.addWidget(notes)
    layout.addWidget(DropPanel(), 1)
    raise SystemExit(show(app, window, QTimer, "Dispatch notes"))
