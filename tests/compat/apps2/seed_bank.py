"""Browse and verify lazily loaded collections of seed samples."""

from PyQt5.QtCore import QAbstractItemModel, QModelIndex, QPersistentModelIndex, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QPushButton, QTreeView, QVBoxLayout, QWidget


class Plot:
    """Retain identity while the view visits, moves, or reorders samples."""

    def __init__(self, label, parent=None, pending=()):
        self.label = label
        self.parent = parent
        self.children = []
        self.pending = pending
        self.state = Qt.Unchecked


class Collection(QAbstractItemModel):
    """Expose a branch whose check state is derived from its samples."""

    def __init__(self, parent):
        super().__init__(parent)
        self.root = Plot("")
        self.plot = Plot("Hillside", self.root, ("Juniper", "Maple", "Pine"))
        self.root.children.append(self.plot)

    def node(self, index):
        return index.internalPointer() if index.isValid() else self.root

    def index(self, row, column, parent=QModelIndex()):
        node = self.node(parent)
        if column == 0 and 0 <= row < len(node.children):
            return self.createIndex(row, column, node.children[row])
        return QModelIndex()

    def parent(self, index):
        node = self.node(index).parent
        if node is None or node is self.root:
            return QModelIndex()
        return self.createIndex(node.parent.children.index(node), 0, node)

    def rowCount(self, parent=QModelIndex()):
        return len(self.node(parent).children)

    def columnCount(self, parent=QModelIndex()):
        return 1

    def hasChildren(self, parent=QModelIndex()):
        node = self.node(parent)
        return bool(node.children or node.pending)

    def canFetchMore(self, parent):
        return bool(self.node(parent).pending)

    def fetchMore(self, parent):
        node = self.node(parent)
        if not node.pending:
            return
        pending, node.pending = node.pending, ()
        start = len(node.children)
        self.beginInsertRows(parent, start, start + len(pending) - 1)
        node.children.extend(Plot(name, node) for name in pending)
        self.endInsertRows()

    def flags(self, index):
        if index.isValid():
            return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable
        return Qt.NoItemFlags

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        node = self.node(index)
        if role == Qt.DisplayRole:
            return node.label
        if role == Qt.CheckStateRole:
            states = {child.state for child in node.children}
            return Qt.PartiallyChecked if len(states) > 1 else next(iter(states), node.state)

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.CheckStateRole:
            return False
        node = self.node(index)
        node.state = value
        for row, child in enumerate(node.children):
            child.state = value
            changed = self.index(row, 0, index)
            self.dataChanged.emit(changed, changed, [role])
        self.dataChanged.emit(index, index, [role])
        parent = self.parent(index)
        if parent.isValid():
            self.dataChanged.emit(parent, parent, [role])
        return True

    def reverse(self):
        branch = self.index(0, 0)
        self.layoutAboutToBeChanged.emit()
        old = self.persistentIndexList()
        nodes = [self.node(index) for index in old]
        self.plot.children.reverse()
        self.changePersistentIndexList(
            old, [branch if node is self.plot else self.index(self.plot.children.index(node), 0, branch)
                  for node in nodes],
        )
        self.layoutChanged.emit()


class Window(QWidget):
    """Show verification state and allow reversing the sample presentation."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Seed bank")
        self.model = Collection(self)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.reverse = QPushButton("Reverse samples")
        self.reverse.clicked.connect(self.model.reverse)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Verify each sample with Space"))
        layout.addWidget(self.tree)
        layout.addWidget(self.reverse)


def exercise(window):
    """Expand the unloaded branch and preserve a sample across layoutChanged."""
    branch = window.model.index(0, 0)
    window.tree.setCurrentIndex(branch)
    QTest.keyClick(window.tree, Qt.Key_Plus)
    assert window.model.rowCount(branch) == 3
    sample = window.model.index(0, 0, branch)
    persistent = QPersistentModelIndex(sample)
    window.tree.setCurrentIndex(sample)
    QTest.keyClick(window.tree, Qt.Key_Space)
    assert branch.data(Qt.CheckStateRole) == Qt.PartiallyChecked
    QTest.mouseClick(window.reverse, Qt.LeftButton)
    assert persistent.row() == 2
    assert persistent.data() == "Juniper"
    assert persistent.data(Qt.CheckStateRole) == Qt.Checked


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
