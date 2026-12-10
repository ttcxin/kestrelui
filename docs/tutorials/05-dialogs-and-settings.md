# Dialogs and settings

Build a preferences dialog that restores the last accepted author name.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Choose a settings namespace

Use stable organization and application names. Together they identify the settings store on this machine.

```python
from kestrelui.QtCore import QSettings
from kestrelui.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
)

app = QApplication([])
settings = QSettings("KestrelUI tutorials", "Notebook")
```

## Load the current author

Read before showing the dialog so the initial value appears immediately. Supply an empty default for the first run.

```python
dialog = QDialog()
dialog.setWindowTitle("Notebook preferences")
form = QFormLayout(dialog)
author = QLineEdit(settings.value("author", "", type=str))
form.addRow("&Author", author)
```

## Wire the standard buttons

The button box announces acceptance or rejection. The dialog tracks that outcome and closes.

```python
buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
form.addRow(buttons)
buttons.accepted.connect(dialog.accept)
buttons.rejected.connect(dialog.reject)
```

## Save on acceptance

Connect persistence to the dialog's accepted signal. Cancel closes the dialog and discards the edit.

```python
def save_preferences():
    settings.setValue("author", author.text())
    settings.sync()


dialog.accepted.connect(save_preferences)
```

## Open the dialog

open returns immediately, so the same pattern can run inside a larger application's existing event loop.

```python
dialog.open()
app.exec()
```

## Complete listing

```python
from kestrelui.QtCore import QSettings
from kestrelui.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
)

app = QApplication([])
settings = QSettings("KestrelUI tutorials", "Notebook")

dialog = QDialog()
dialog.setWindowTitle("Notebook preferences")
form = QFormLayout(dialog)
author = QLineEdit(settings.value("author", "", type=str))
form.addRow("&Author", author)

buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
form.addRow(buttons)
buttons.accepted.connect(dialog.accept)
buttons.rejected.connect(dialog.reject)

def save_preferences():
    settings.setValue("author", author.text())
    settings.sync()


dialog.accepted.connect(save_preferences)

dialog.open()
app.exec()
```

Run twice. Accept an edit on the first run and confirm that the value reappears. Then cancel another edit and confirm the accepted value is still saved. Continue with [Styling with palettes and fonts](06-styling.md).
