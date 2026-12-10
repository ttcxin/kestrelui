"""Explore a two-level parts catalog."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QTreeView

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    tree = QTreeView()
    catalog = QStandardItemModel(tree)
    catalog.setHorizontalHeaderLabels(["Assembly", "Stock"])
    hub = QStandardItem("Front hub")
    hub.appendRow([QStandardItem("Bearing"), QStandardItem("10")])
    hub.appendRow([QStandardItem("Spacer"), QStandardItem("22")])
    catalog.appendRow([hub, QStandardItem("4")])
    catalog.appendRow([QStandardItem("Rear hub"), QStandardItem("6")])
    tree.setModel(catalog)
    tree.expandAll()
    tree.setColumnWidth(0, 220)
    raise SystemExit(show(app, tree, QTimer, "Parts catalog"))
