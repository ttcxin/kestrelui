# Accessibility for custom widgets

Build an upload meter that exposes its current value and reports changes to assistive technology.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Define a visual meter

Give the meter a stable accessible name. Announce a value change only after the rendered content and model value have been updated.

```python
from kestrelui.QtGui import QAccessible, QAccessibleValueChangeEvent
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget
from kestrelui.test.accessibility import AccessibilityObserver
from kestrelui.widgets import QAccessibleWidget


class UploadMeter(QLabel):
    def __init__(self):
        super().__init__("0% uploaded")
        self.progress = 0
        self.setAccessibleName("Upload progress")

    def set_progress(self, value):
        value = min(100, max(0, value))
        if value == self.progress:
            return
        self.progress = value
        self.setText(f"{value}% uploaded")
        if QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleValueChangeEvent(self, value))
```

## Expose the progress role and value text

Subclass QAccessibleWidget to retain the default widget bounds, state, and name. Supply a progress role and an accessible value for this control.

```python
class AccessibleMeter(QAccessibleWidget):
    def __init__(self, widget):
        super().__init__(widget, QAccessible.ProgressBar)

    def text(self, kind):
        if kind == QAccessible.Value:
            return f"{self.widget().progress}%"
        return super().text(kind)


def meter_factory(class_name, obj):
    if isinstance(obj, UploadMeter):
        return AccessibleMeter(obj)
    return None
```

## Register the factory and build the form

Install the factory before the meter is queried. Use a standard button for the action so keyboard interaction and the accessible action come from the toolkit.

```python
app = QApplication([])
QAccessible.installFactory(meter_factory)
window = QWidget()
window.setWindowTitle("Upload meter")
layout = QVBoxLayout(window)
meter = UploadMeter()
advance = QPushButton("Advance upload")
advance.clicked.connect(lambda: meter.set_progress(meter.progress + 25))
layout.addWidget(meter)
layout.addWidget(advance)
```

## Verify the interface offscreen

The observer activates the in-process accessibility model for the check. Query the name, role and value through the same model used by a desktop bridge.

```python
with AccessibilityObserver():
    interface = QAccessible.queryAccessibleInterface(meter)
    assert interface.text(QAccessible.Name) == "Upload progress"
    assert interface.role() == QAccessible.ProgressBar
    advance.click()
    assert interface.text(QAccessible.Value) == "25%"
```

## Run the application

Use the button to update the meter. Remove the factory as the sample exits.

```python
window.resize(260, 96)
window.show()
try:
    app.exec()
finally:
    QAccessible.removeFactory(meter_factory)
```

## Complete listing

```python
from kestrelui.QtGui import QAccessible, QAccessibleValueChangeEvent
from kestrelui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget
from kestrelui.test.accessibility import AccessibilityObserver
from kestrelui.widgets import QAccessibleWidget


class UploadMeter(QLabel):
    def __init__(self):
        super().__init__("0% uploaded")
        self.progress = 0
        self.setAccessibleName("Upload progress")

    def set_progress(self, value):
        value = min(100, max(0, value))
        if value == self.progress:
            return
        self.progress = value
        self.setText(f"{value}% uploaded")
        if QAccessible.isActive():
            QAccessible.updateAccessibility(QAccessibleValueChangeEvent(self, value))

class AccessibleMeter(QAccessibleWidget):
    def __init__(self, widget):
        super().__init__(widget, QAccessible.ProgressBar)

    def text(self, kind):
        if kind == QAccessible.Value:
            return f"{self.widget().progress}%"
        return super().text(kind)


def meter_factory(class_name, obj):
    if isinstance(obj, UploadMeter):
        return AccessibleMeter(obj)
    return None

app = QApplication([])
QAccessible.installFactory(meter_factory)
window = QWidget()
window.setWindowTitle("Upload meter")
layout = QVBoxLayout(window)
meter = UploadMeter()
advance = QPushButton("Advance upload")
advance.clicked.connect(lambda: meter.set_progress(meter.progress + 25))
layout.addWidget(meter)
layout.addWidget(advance)

with AccessibilityObserver():
    interface = QAccessible.queryAccessibleInterface(meter)
    assert interface.text(QAccessible.Name) == "Upload progress"
    assert interface.role() == QAccessible.ProgressBar
    advance.click()
    assert interface.text(QAccessible.Value) == "25%"

window.resize(260, 96)
window.show()
try:
    app.exec()
finally:
    QAccessible.removeFactory(meter_factory)
```

Read the [accessibility guide](../ACCESSIBILITY.md) for the Linux AT-SPI2 bridge, specialized interfaces, and observer-based tests.
