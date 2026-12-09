# First window and layouts

Create one application object before creating any widgets. A top-level
widget becomes a window when you show it. The event loop then handles input,
layout requests and repaints until the app exits.

This window stacks a heading, a two-column form and a close button. The form
creates a label for the text field. Its ampersand marks a keyboard mnemonic
so Alt+N can move focus to the field.

```python
from kiteui.QtWidgets import (
    QApplication, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

app = QApplication([])
window = QWidget()
window.setWindowTitle("Notebook")

layout = QVBoxLayout(window)
layout.addWidget(QLabel("New notebook"))
form = QFormLayout()
name = QLineEdit()
name.setPlaceholderText("Field notes")
form.addRow("&Name", name)
layout.addLayout(form)

close_button = QPushButton("&Close")
close_button.clicked.connect(window.close)
layout.addWidget(close_button)
window.resize(360, 160)
window.show()
app.exec()
```

Save the block as `notebook.py` and run it with `python notebook.py`. Resize
the window to see the layout distribute space. When you add a widget to the
layout, it becomes a child of the layout's window. Closing the last window
normally quits the application.

Next, [connect signals and slots](02-signals-and-slots.md).
