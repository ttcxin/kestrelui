"""Move items between two lists and drop files or text into a log."""

from argparse import ArgumentParser
from sys import argv

from kestrelui.core import QTimer, Qt, delete
from kestrelui.widgets import QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget, QVBoxLayout, QWidget


class DropLog(QListWidget):
    """List the files and text received through drag and drop."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        """Accept text and URI lists."""
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):
        """Keep hovering file and text drops in copy mode."""
        if (event.mimeData().hasUrls() or event.mimeData().hasText()) and event.possibleActions() & Qt.CopyAction:
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        """Add the received files and plain text to the log."""
        self.dragMoveEvent(event)
        if not event.isAccepted():
            return
        mime = event.mimeData()
        for url in mime.urls():
            self.addItem(url.toString() if hasattr(url, "toString") else str(url))
        if mime.hasFormat("text/plain"):
            self.addItem(mime.text())


def main(args=None):
    """Open the demo and optionally quit after the given frame interval."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([argv[0]])
    try:
        window = QWidget()
        window.setWindowTitle("Drag and drop")
        window.resize(580, 405)
        layout = QVBoxLayout(window)
        layout.addWidget(QLabel("Move items between the lists"))
        lists = QHBoxLayout()
        layout.addLayout(lists)
        for names in (("Sketches", "Reference", "Notes"), ("Review", "Archive")):
            view = QListWidget()
            view.addItems(names)
            view.setDragDropMode(view.DragDrop)
            view.setDefaultDropAction(Qt.MoveAction)
            lists.addWidget(view)
        layout.addWidget(QLabel("Select and drag text"))
        text = QLineEdit("Drag this text to the log")
        text.setDragEnabled(True)
        layout.addWidget(text)
        layout.addWidget(QLabel("Drop files or text here"))
        layout.addWidget(DropLog())
        window.show()
        if options.frames:
            QTimer.singleShot(options.frames * 16, app.quit)
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
