# Signals and slots

Build a click counter whose model owns the count and publishes changes to the interface.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Define a model and signal

Declare signals on the class. Each instance gets a bound signal and its own counter value.

```python
from kestrelui.QtCore import QObject, pyqtSignal, pyqtSlot
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


class Counter(QObject):
    changed = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.total = 0

    @pyqtSlot()
    def add_one(self):
        self.total += 1
        self.changed.emit(self.total)
```

## Build the display

Parent the model to the window so they share a lifetime. Give the label an initial value before the first click.

```python
app = QApplication([])
window = QWidget()
window.setWindowTitle("Counter")
counter = Counter(window)
layout = QVBoxLayout(window)
total = QLabel("Total: 0")
button = QPushButton("Add one")
layout.addWidget(total)
layout.addWidget(button)
```

## Connect the button to the model

The button can supply a checked-state argument. KestrelUI calls the zero-argument slot without that value.

```python
button.clicked.connect(counter.add_one)
```

## Connect the model to the display

The custom signal passes exactly the integer that the display callback expects. Another listener could subscribe to the same signal.

```python
def show_total(value):
    total.setText(f"Total: {value}")


counter.changed.connect(show_total)
```

## Try the counter

Click repeatedly and watch the label update. The button only requests a change. The model publishes the resulting value.

```python
window.resize(240, 100)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtCore import QObject, pyqtSignal, pyqtSlot
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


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

button.clicked.connect(counter.add_one)

def show_total(value):
    total.setText(f"Total: {value}")


counter.changed.connect(show_total)

window.resize(240, 100)
window.show()
app.exec()
```

Continue with [Build a model/view table](03-model-view.md).
