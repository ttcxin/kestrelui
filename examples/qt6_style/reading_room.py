"""A reading queue with a shared menu and toolbar action."""

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QApplication, QListWidget, QMainWindow

from _demo import show


def main():
    app = QApplication([])
    window = QMainWindow()
    queue = QListWidget()
    queue.addItems(["The cloud atlas", "A note on coastal plants", "Maps of the night sky"])
    window.setCentralWidget(queue)
    archive = QAction(QIcon(), "Archive selection", window)
    archive.triggered.connect(lambda: queue.takeItem(queue.currentRow()))
    window.menuBar().addMenu("&Reading").addAction(archive)
    window.addToolBar("Reading").addAction(archive)
    window.statusBar().showMessage("3 unread")
    return show(app, window, QTimer, "Reading room")


if __name__ == "__main__":
    raise SystemExit(main())
