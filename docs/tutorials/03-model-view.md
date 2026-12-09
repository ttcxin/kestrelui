# Build a model/view table

A table view asks its model for the text and other values to show. Start
with `QStandardItemModel` when the rows fit comfortably in memory. A proxy
lets you change the order or filter what the view receives while the source
keeps the original inventory.

```python
from kiteui.QtCore import QSortFilterProxyModel, Qt
from kiteui.QtGui import QStandardItem, QStandardItemModel
from kiteui.QtWidgets import QApplication, QLineEdit, QTableView, QVBoxLayout, QWidget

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

The quantity uses an integer display role so comparisons can use numbers.
Click a header to sort and type into the field to filter by item name.
When you need to update the source for a selected row, convert the view's
index with `proxy.mapToSource(index)`. An index belongs to its model, so a
visible row number may refer to a different source row after sorting.

Next, [paint a widget](04-custom-painting.md).
