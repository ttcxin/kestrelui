"""Place, select and remove rectangular stations on a floor plan."""

import argparse
import sys

from PyQt5.QtCore import QRectF, QTimer, Qt
from PyQt5.QtGui import QBrush, QColor, QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QAction, QApplication, QGraphicsItem, QGraphicsScene, QGraphicsView, QMainWindow,
)


class FloorPlan(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Workshop floor plan")
        self.resize(540, 390)
        self.scene = QGraphicsScene(self)
        self.scene.setSceneRect(QRectF(0, 0, 420, 250))
        self.view = QGraphicsView(self.scene)
        self.view.setDragMode(QGraphicsView.RubberBandDrag)
        self.setCentralWidget(self.view)
        self.next_station = 0
        actions = self.addToolBar("Stations")
        self.add_station = QAction("Add station", self)
        self.add_station.setShortcut(QKeySequence("Ctrl+N"))
        self.add_station.triggered.connect(self.place)
        self.remove_station = QAction("Remove selected", self)
        self.remove_station.setShortcut(QKeySequence("Delete"))
        self.remove_station.triggered.connect(self.remove)
        actions.addAction(self.add_station)
        actions.addAction(self.remove_station)
        self.scene.selectionChanged.connect(self.refresh)
        self.place()
        self.place()

    def place(self):
        colors = ("#77adc8", "#e5b76d", "#8dbb95")
        index = self.next_station
        rect = self.scene.addRect(0, 0, 98, 56)
        rect.setBrush(QBrush(QColor(colors[index % len(colors)])))
        rect.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable)
        rect.setPos(32 + (index % 3) * 125, 28 + (index // 3) * 80)
        rect.setToolTip(f"Station {index + 1}")
        self.next_station += 1
        self.refresh()

    def remove(self):
        for station in self.scene.selectedItems():
            self.scene.removeItem(station)
        self.refresh()

    def refresh(self):
        count = len(self.scene.items())
        selected = len(self.scene.selectedItems())
        self.remove_station.setEnabled(bool(selected))
        self.statusBar().showMessage(f"{count} stations · {selected} selected")


def build_window():
    return FloorPlan()


def exercise(window):
    viewport = window.view.viewport()
    QTest.keyClick(viewport, Qt.Key_N, Qt.ControlModifier)
    assert len(window.scene.items()) == 3
    station = window.scene.items()[0]
    start = window.view.mapFromScene(station.sceneBoundingRect().center())
    QTest.mouseClick(viewport, Qt.LeftButton, pos=start)
    assert window.scene.selectedItems() == [station]
    assert window.remove_station.isEnabled()
    QTest.keyClick(viewport, Qt.Key_Delete)
    assert len(window.scene.items()) == 2
    assert not window.remove_station.isEnabled()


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
