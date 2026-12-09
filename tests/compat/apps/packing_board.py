"""Organize a shipment by dragging entries into the packed list."""

import argparse
import sys

from PyQt5.QtCore import QPoint, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QHBoxLayout, QLabel, QListWidget,
    QPushButton, QVBoxLayout, QWidget,
)


class PackingBoard(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Packing board")
        self.resize(530, 345)
        outer = QVBoxLayout(self)
        outer.addWidget(QLabel("Drag items between lists to update their packing status."))
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)
        self.status = QLabel()
        self.pending = self.add_column(columns, "To pack")
        self.packed = self.add_column(columns, "Packed")
        self.pending.addItems(["Tripod", "Lantern", "Spare cables"])
        self.packed.addItem("Field notebook")
        outer.addWidget(self.status)
        self.reset = QPushButton("&Return all to queue")
        self.reset.clicked.connect(self.reset_lists)
        outer.addWidget(self.reset)
        self.refresh()

    def add_column(self, columns, title):
        layout = QVBoxLayout()
        filters = QListWidget()
        filters.setDragEnabled(True)
        filters.viewport().setAcceptDrops(True)
        filters.setAcceptDrops(True)
        filters.setDropIndicatorShown(True)
        filters.setDragDropMode(QAbstractItemView.DragDrop)
        filters.setDefaultDropAction(Qt.MoveAction)
        filters.model().rowsInserted.connect(self.refresh)
        filters.model().rowsRemoved.connect(self.refresh)
        layout.addWidget(QLabel(title))
        layout.addWidget(filters)
        columns.addLayout(layout)
        return filters

    def refresh(self):
        self.status.setText(f"{self.packed.count()} packed · {self.pending.count()} to pack")

    def reset_lists(self):
        while self.packed.count():
            self.pending.addItem(self.packed.takeItem(0))


def build_window():
    return PackingBoard()


def exercise(window):
    source = window.pending.viewport()
    target = window.packed.viewport()
    start = window.pending.visualItemRect(window.pending.item(0)).center()
    drop = QPoint(target.width() // 2, target.height() - 18)

    def finish_drag():
        QTest.mouseMove(target, drop)
        QTest.mouseRelease(target, Qt.LeftButton, pos=drop)

    QTest.mousePress(source, Qt.LeftButton, pos=start)
    QTimer.singleShot(45, finish_drag)
    QTest.mouseMove(source, start + QPoint(0, QApplication.startDragDistance() + 3))
    QTest.qWait(60)
    assert window.pending.count() == 2 and window.packed.count() == 2
    assert window.packed.item(1).text() == "Tripod"
    assert window.status.text() == "2 packed · 2 to pack"
    QTest.mouseClick(window.reset, Qt.LeftButton)
    assert window.packed.count() == 0 and window.pending.count() == 4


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
