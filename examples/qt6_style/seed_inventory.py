"""Browse seed inventory through a sortable model proxy."""

from PyQt6.QtCore import QSortFilterProxyModel, QTimer, Qt
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import QApplication, QTableView

from _demo import show


def main():
    app = QApplication([])
    table = QTableView()
    seeds = QStandardItemModel(table)
    seeds.setHorizontalHeaderLabels(["Variety", "Tray", "Seed count"])
    for variety, tray, count in [("Basil", "North", "24"), ("Dill", "East", "12"), ("Thyme", "West", "36")]:
        seeds.appendRow([QStandardItem(variety), QStandardItem(tray), QStandardItem(count)])
    proxy = QSortFilterProxyModel(table)
    proxy.setSourceModel(seeds)
    table.setModel(proxy)
    table.setSortingEnabled(True)
    table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    table.setColumnWidth(0, 160)
    return show(app, table, QTimer, "Seed inventory")


if __name__ == "__main__":
    raise SystemExit(main())
