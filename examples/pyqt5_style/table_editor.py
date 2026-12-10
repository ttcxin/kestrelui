"""Edit an inventory table and filter it by item name."""

import argparse

from kestrelui.QtCore import QSortFilterProxyModel, QTimer, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import QApplication, QLineEdit, QMenu, QTableView, QVBoxLayout, QWidget


class TableEditor(QWidget):
    """Filter and edit source items through a sortable table."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Inventory")
        self.resize(530, 310)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter by item name")
        self.model = QStandardItemModel(0, 3, self)
        self.model.setHorizontalHeaderLabels(["Item", "Location", "Count"])
        for record in [("Binder clips", "Stationery", "24"), ("Index cards", "Stationery", "48"),
                       ("Desk lamp", "Lighting", "6"), ("Reading lamp", "Lighting", "3"),
                       ("Cable ties", "Hardware", "12"), ("Graph paper", "Stationery", "9")]:
            self.model.appendRow([QStandardItem(value) for value in record])

        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(0)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)
        header = self.table.horizontalHeader()
        for column in range(header.count() - 1):
            self.table.resizeColumnToContents(column)
        header.setStretchLastSection(True)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_row_menu)
        self.menu = QMenu(self.table)
        self.add_row = self.menu.addAction("Add item")
        self.remove_row = self.menu.addAction("Remove item")
        self.add_row.triggered.connect(self.append_item)
        self.remove_row.triggered.connect(self.remove_item)

        layout = QVBoxLayout(self)
        layout.addWidget(self.search)
        layout.addWidget(self.table, 1)

    def show_row_menu(self, position):
        index = self.table.indexAt(position)
        self.table.setCurrentIndex(index)
        self.remove_row.setEnabled(index.isValid())
        self.menu.popup(self.table.viewport().mapToGlobal(position))

    def append_item(self):
        self.search.clear()
        item = QStandardItem("New item")
        self.model.appendRow([item, QStandardItem(""), QStandardItem("0")])
        index = self.proxy.mapFromSource(item.index())
        self.table.setCurrentIndex(index)
        self.table.edit(index)

    def remove_item(self):
        index = self.proxy.mapToSource(self.table.currentIndex())
        if index.isValid():
            self.model.removeRow(index.row())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = TableEditor()
    window.show()
    timer = QTimer(window)
    remaining = options.frames

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
