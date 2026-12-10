# Build a model/view table

Build a workshop inventory with sortable quantities and a live search field.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Create a search field

Give the filter a hint and leave room in the layout for the table.

```python
from kestrelui.QtCore import QSortFilterProxyModel, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import QApplication, QLineEdit, QTableView, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Workshop inventory")
layout = QVBoxLayout(window)
query = QLineEdit()
query.setPlaceholderText("Filter by item name")
layout.addWidget(query)
```

## Populate the source model

Store quantities as integers in the display role so the view can display them and the proxy can compare them numerically.

```python
inventory = QStandardItemModel(0, 2, window)
inventory.setHorizontalHeaderLabels(["Item", "Quantity"])
for name, quantity in [("Binder clips", 24), ("Paper rolls", 3), ("Pencils", 12)]:
    count = QStandardItem()
    count.setData(quantity, Qt.DisplayRole)
    inventory.appendRow([QStandardItem(name), count])
```

## Filter names with a proxy

Keep the original inventory in the source. Filter the proxy's first column and respond to each edit in the search field.

```python
proxy = QSortFilterProxyModel(window)
proxy.setSourceModel(inventory)
proxy.setFilterKeyColumn(0)
proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
query.textChanged.connect(proxy.setFilterFixedString)
```

## Attach the table to the proxy

Enable sorting on the view. A visible index belongs to the proxy, so use mapToSource when an operation needs the original row.

```python
table = QTableView()
table.setModel(proxy)
table.setSortingEnabled(True)
layout.addWidget(table)
```

## Try sorting and filtering

Click Quantity to sort. Type “paper” and clear the field again to see the proxy hide and restore the other rows.

```python
window.resize(420, 240)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtCore import QSortFilterProxyModel, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import QApplication, QLineEdit, QTableView, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Workshop inventory")
layout = QVBoxLayout(window)
query = QLineEdit()
query.setPlaceholderText("Filter by item name")
layout.addWidget(query)

inventory = QStandardItemModel(0, 2, window)
inventory.setHorizontalHeaderLabels(["Item", "Quantity"])
for name, quantity in [("Binder clips", 24), ("Paper rolls", 3), ("Pencils", 12)]:
    count = QStandardItem()
    count.setData(quantity, Qt.DisplayRole)
    inventory.appendRow([QStandardItem(name), count])

proxy = QSortFilterProxyModel(window)
proxy.setSourceModel(inventory)
proxy.setFilterKeyColumn(0)
proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
query.textChanged.connect(proxy.setFilterFixedString)

table = QTableView()
table.setModel(proxy)
table.setSortingEnabled(True)
layout.addWidget(table)

window.resize(420, 240)
window.show()
app.exec()
```

Continue with [Custom painting](04-custom-painting.md).
