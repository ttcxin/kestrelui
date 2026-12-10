# Style a form with style sheets

Build a two-button review panel with a scoped action style and a disabled state.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Build a review panel

Use an ordinary widget layout. Give the primary action an object name so a selector can target it.

```python
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Review")
layout = QVBoxLayout(window)
status = QLabel("Ready to review")
approve = QPushButton("Approve")
approve.setObjectName("approve")
reset = QPushButton("Reset")
for widget in (status, approve, reset):
    layout.addWidget(widget)
```

## Write rules for the action

The type and object-name selector limits these rules to the approve button. The hover and disabled pseudo-states apply only when that state is present.

```python
sheet = """
QPushButton#approve {
    color: white;
    background-color: #2F64E0;
    border: 1px solid #2756C8;
    border-radius: 6px;
    padding: 4px 12px;
}
QPushButton#approve:hover { background-color: #2756C8; }
QPushButton#approve:disabled { background-color: #50555F; }
"""
```

## Scope the style sheet to the panel

Setting the sheet on the window applies it to the matching descendants. Other windows keep their own styles.

```python
window.setStyleSheet(sheet)
```

## Connect the state changes

Approval disables the styled action. Reset restores it so you can compare both states repeatedly.

```python
def set_approved(value):
    status.setText("Approved" if value else "Ready to review")
    approve.setEnabled(not value)


approve.clicked.connect(lambda: set_approved(True))
reset.clicked.connect(lambda: set_approved(False))
```

## Try interaction states

Hover over Approve, activate it, and click Reset. Use Tab to verify the focus cue still identifies the active control.

```python
window.resize(300, 152)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Review")
layout = QVBoxLayout(window)
status = QLabel("Ready to review")
approve = QPushButton("Approve")
approve.setObjectName("approve")
reset = QPushButton("Reset")
for widget in (status, approve, reset):
    layout.addWidget(widget)

sheet = """
QPushButton#approve {
    color: white;
    background-color: #2F64E0;
    border: 1px solid #2756C8;
    border-radius: 6px;
    padding: 4px 12px;
}
QPushButton#approve:hover { background-color: #2756C8; }
QPushButton#approve:disabled { background-color: #50555F; }
"""

window.setStyleSheet(sheet)

def set_approved(value):
    status.setText("Approved" if value else "Ready to review")
    approve.setEnabled(not value)


approve.clicked.connect(lambda: set_approved(True))
reset.clicked.connect(lambda: set_approved(False))

window.resize(300, 152)
window.show()
app.exec()
```

See the [style sheet migration notes](../MIGRATING_FROM_PYQT5.md#style-sheets) for the supported selectors, properties and subcontrols. Continue with [Accessibility for custom widgets](10-accessibility.md).
