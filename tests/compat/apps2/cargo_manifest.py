"""Transfer containers between holds with a tree model's move protocol."""

from PyQt5.QtCore import QAbstractItemModel, QMimeData, QModelIndex, QPersistentModelIndex, QPoint, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAbstractItemView, QApplication, QPushButton, QTreeView, QVBoxLayout, QWidget


class Manifest(QAbstractItemModel):
    """Encode a container identity in MIME data and move it between holds."""

    MIME = "application/x-harbor-container"

    def __init__(self, parent):
        super().__init__(parent)
        self.holds = ["Fore", "Aft"]
        self.contents = [["BX-12", "PX-20"], ["TG-41"]]

    def index(self, row, column, parent=QModelIndex()):
        if column != 0 or not 0 <= row < self.rowCount(parent):
            return QModelIndex()
        return self.createIndex(row, column, 0 if not parent.isValid() else parent.row() + 1)

    def parent(self, index):
        if index.isValid() and index.internalId():
            return self.index(index.internalId() - 1, 0)
        return QModelIndex()

    def rowCount(self, parent=QModelIndex()):
        if not parent.isValid():
            return len(self.holds)
        if not parent.internalId():
            return len(self.contents[parent.row()])
        return 0

    def columnCount(self, parent=QModelIndex()):
        return 1

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.DisplayRole:
            group = index.internalId()
            return self.holds[index.row()] if not group else self.contents[group - 1][index.row()]

    def flags(self, index):
        if not index.isValid():
            return Qt.NoItemFlags
        behavior = Qt.ItemIsDragEnabled if index.internalId() else Qt.ItemIsDropEnabled
        return behavior | Qt.ItemIsSelectable | Qt.ItemIsEnabled

    def supportedDropActions(self):
        return Qt.MoveAction

    def mimeTypes(self):
        return [self.MIME]

    def mimeData(self, indexes):
        data = QMimeData()
        for index in indexes:
            if index.internalId():
                data.setData(self.MIME, index.data().encode())
                break
        return data

    def canDropMimeData(self, data, action, row, column, parent):
        return (action == Qt.MoveAction and parent.isValid() and not parent.internalId()
                and data.hasFormat(self.MIME))

    def dropMimeData(self, data, action, row, column, parent):
        if not self.canDropMimeData(data, action, row, column, parent):
            return False
        tag = bytes(data.data(self.MIME)).decode()
        target = self.contents[parent.row()]
        for group, source in enumerate(self.contents):
            if source is target or tag not in source:
                continue
            source_row = source.index(tag)
            target_row = len(target) if row < 0 else row
            if self.beginMoveRows(self.index(group, 0), source_row, source_row, parent, target_row):
                target.insert(target_row, source.pop(source_row))
                self.endMoveRows()
                return True
        return False


class Window(QWidget):
    """Allow a drop on either hold or an explicit transfer button."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Cargo manifest")
        self.manifest = Manifest(self)
        self.tree = QTreeView()
        self.tree.setModel(self.manifest)
        self.tree.setDragDropMode(QAbstractItemView.InternalMove)
        self.tree.expandAll()
        self.transfer = QPushButton("Transfer to aft")
        self.transfer.clicked.connect(self.move_aft)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tree)
        layout.addWidget(self.transfer)

    def move_aft(self):
        """Use the same payload and destination rules as an internal drop."""
        data = self.manifest.mimeData(self.tree.selectedIndexes())
        self.manifest.dropMimeData(data, Qt.MoveAction, -1, -1, self.manifest.index(1, 0))


def exercise(window):
    """Select a box and transfer it without losing its persistent index."""
    fore = window.manifest.index(0, 0)
    aft = window.manifest.index(1, 0)
    box = window.manifest.index(0, 0, fore)
    saved = QPersistentModelIndex(box)
    viewport = window.tree.viewport()
    start = window.tree.visualRect(box).center()
    target = window.tree.visualRect(aft).center()

    def drop():
        QTest.mouseMove(viewport, target)
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=target)

    QTest.mousePress(viewport, Qt.LeftButton, pos=start)
    QTimer.singleShot(40, drop)
    QTest.mouseMove(viewport, start + QPoint(QApplication.startDragDistance() + 3, 0))
    QTest.qWait(70)
    assert window.manifest.rowCount(fore) == 1
    assert window.manifest.rowCount(aft) == 2
    assert window.manifest.index(1, 0, aft).data() == "BX-12"
    assert saved.parent() == aft
    assert saved.row() == 1
    assert saved.data() == "BX-12"


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
