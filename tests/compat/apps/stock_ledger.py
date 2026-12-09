"""Filter and sort a stock ledger without copying the underlying records."""

import argparse
import sys

from PyQt5.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QLabel, QLineEdit, QTableView, QVBoxLayout, QWidget,
)


class Ledger(QAbstractTableModel):
    columns = ("Material", "On hand", "Bin")
    records = [("Copper wire", 18, "A03"), ("Steel pin", 3, "F08"),
               ("Copper foil", 7, "B02"), ("Paper tape", 107, "C12")]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.records)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        value = self.records[index.row()][index.column()]
        if role == Qt.DisplayRole:
            return value
        if role == Qt.TextAlignmentRole and index.column() == 1:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            return self.columns[section]
        return super().headerData(section, orientation, role)


class StockWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Stock ledger")
        self.resize(490, 300)
        layout = QVBoxLayout(self)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Find a material or bin")
        self.filter.setClearButtonEnabled(True)
        layout.addWidget(self.filter)
        self.model = Ledger(self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)
        layout.addWidget(self.table)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        self.filter.textChanged.connect(self.refilter)
        self.refilter("")

    def refilter(self, text):
        self.proxy.setFilterFixedString(text)
        self.summary.setText(f"{self.proxy.rowCount()} of {self.model.rowCount()} records")


def build_window():
    return StockWindow()


def exercise(window):
    QTest.keyClicks(window.filter, "COPPER")
    assert window.summary.text() == "2 of 4 records"
    assert window.proxy.index(0, 0).data() == "Copper foil"
    header = window.table.horizontalHeader()
    from PyQt5.QtCore import QPoint
    center = QPoint(header.sectionViewportPosition(1) + header.sectionSize(1) // 2,
                    header.height() // 2)
    QTest.mouseClick(header.viewport(), Qt.LeftButton, pos=center)
    quantities = [window.proxy.index(row, 1).data() for row in range(2)]
    assert set(quantities) == {7, 18}
    assert window.proxy.sortColumn() == 1
    window.filter.clear()
    assert window.proxy.rowCount() == 4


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
