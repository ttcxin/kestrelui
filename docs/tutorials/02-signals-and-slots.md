# Signals and slots

A signal announces a change. A slot is the Python callable that handles it.
Declare custom signals on a `QObject` subclass and use the bound signal on
each instance to connect or emit.

The counter below owns the value. The button calls `add_one`, and the
counter publishes the new value to anything that subscribed. The display
only needs to know how to turn an integer into a label.

```python
from kiteui.QtCore import QObject, pyqtSignal, pyqtSlot
from kiteui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


class Counter(QObject):
    changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.total = 0

    @pyqtSlot()
    def add_one(self):
        self.total += 1
        self.changed.emit(self.total)


app = QApplication([])
window = QWidget()
window.setWindowTitle("Counter")
counter = Counter(window)
layout = QVBoxLayout(window)
total = QLabel("Total: 0")
button = QPushButton("Add one")
layout.addWidget(total)
layout.addWidget(button)


def show_total(value):
    total.setText(f"Total: {value}")


button.clicked.connect(counter.add_one)
counter.changed.connect(show_total)
window.show()
app.exec()
```

`clicked` can supply a checked-state argument. KiteUI inspects the slot
when you connect it and calls the zero-argument `add_one` without that
value. The custom `changed` signal supplies exactly the integer that
`show_total` expects.

Next, [connect a table to a model](03-model-view.md).
