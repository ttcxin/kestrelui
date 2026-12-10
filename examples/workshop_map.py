"""Browse a virtual table of workstations and locate each one on a scene map."""

from argparse import ArgumentParser

from kestrelui.QtCore import QAbstractTableModel, QTimer, Qt
from kestrelui.QtGui import QPalette
from kestrelui.QtWidgets import (
    QApplication, QFormLayout, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QLineEdit, QTableView, QVBoxLayout, QWidget,
)


class Stations(QAbstractTableModel):
    """Generate workstation details on demand."""

    def rowCount(self, parent=None):
        """Return the number of workstations in the flat model."""
        return 0 if parent is not None and parent.isValid() else 10_000

    def columnCount(self, parent=None):
        """Return the number of workstation fields."""
        return 0 if parent is not None and parent.isValid() else 2

    def data(self, index, role=Qt.DisplayRole):
        """Return the station name or its grid position."""
        if not index.isValid() or role != Qt.DisplayRole:
            return None
        row = index.row()
        return f"Station {row + 1:05d}" if index.column() == 0 else f"{row % 100 + 1}, {row // 100 + 1}"

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Label the table columns."""
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return ("Station", "Grid cell")[section]
        return super().headerData(section, orientation, role)


def main():
    """Show the table and map, or exit after the requested number of frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = QWidget()
    window.setWindowTitle("Workshop map")
    columns = QHBoxLayout(window)
    left = QVBoxLayout()
    columns.addLayout(left)
    form = QFormLayout()
    left.addLayout(form)
    station = QLineEdit()
    station.setReadOnly(True)
    form.addRow("Selected station", station)

    table = QTableView()
    model = Stations(table)
    table.setModel(model)
    left.addWidget(table)
    view = QGraphicsView()
    scene = QGraphicsScene(view)
    scene.setSceneRect(0, 0, 2000, 2000)
    view.setScene(scene)
    columns.addWidget(view)
    brush = view.palette().brush(QPalette.Mid)
    highlight = view.palette().brush(QPalette.Highlight)
    cells = [
        scene.addRect(row % 100 * 20, row // 100 * 20, 16, 16, brush=brush)
        for row in range(model.rowCount())
    ]

    def locate(current, previous):
        if previous.isValid():
            cells[previous.row()].setBrush(brush)
        if current.isValid():
            station.setText(model.index(current.row(), 0).data())
            cell = cells[current.row()]
            cell.setBrush(highlight)
            view.centerOn(cell.sceneBoundingRect().center())

    table.selectionModel().currentChanged.connect(locate)
    window.resize(940, 580)
    window.show()
    table.setCurrentIndex(model.index(0, 0))

    if args.frames:
        frame = 0
        timer = QTimer(window)

        def advance():
            nonlocal frame
            table.setCurrentIndex(model.index(frame * 97 % model.rowCount(), 0))
            frame += 1
            if frame == args.frames:
                timer.stop()
                window.close()

        timer.timeout.connect(advance)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
