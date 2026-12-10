# First window and layouts

Build a notebook form that grows with its window and lets the keyboard reach all controls.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Create the application and window

Create one application before creating widgets. A widget with no parent becomes a top-level window when shown.

```python
from kestrelui.QtWidgets import (
    QApplication, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

app = QApplication([])
window = QWidget()
window.setWindowTitle("Notebook")
```

## Stack the heading and form

The vertical layout owns the placement and sizing of its contents. Add a form layout to keep its label and input aligned.

```python
layout = QVBoxLayout(window)
layout.addWidget(QLabel("New notebook"))
form = QFormLayout()
layout.addLayout(form)
```

## Add a notebook name

The placeholder gives an example until the user types. The ampersand creates a mnemonic, so Alt+N moves focus to the input.

```python
name = QLineEdit()
name.setPlaceholderText("Field notes")
form.addRow("&Name", name)
```

## Connect the close button

The clicked signal calls the window's close method. Closing the last window normally quits the application.

```python
close_button = QPushButton("&Close")
close_button.clicked.connect(window.close)
layout.addWidget(close_button)
```

## Run the window

The resize sets the initial dimensions. The event loop dispatches input and paint requests until the app exits.

```python
window.resize(360, 160)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtWidgets import (
    QApplication, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

app = QApplication([])
window = QWidget()
window.setWindowTitle("Notebook")

layout = QVBoxLayout(window)
layout.addWidget(QLabel("New notebook"))
form = QFormLayout()
layout.addLayout(form)

name = QLineEdit()
name.setPlaceholderText("Field notes")
form.addRow("&Name", name)

close_button = QPushButton("&Close")
close_button.clicked.connect(window.close)
layout.addWidget(close_button)

window.resize(360, 160)
window.show()
app.exec()
```

Save as `notebook.py`, run it with `python notebook.py`, and resize the window to see the layouts distribute space. Continue with [Signals and slots](02-signals-and-slots.md).
