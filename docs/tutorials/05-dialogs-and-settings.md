# Dialogs and settings

Load the saved value before showing the dialog. Connect the button box to
the dialog's acceptance and rejection methods, then save only on
`accepted`. Opening the dialog with `open()` lets the existing event loop
continue to run.

```python
from kiteui.QtCore import QSettings
from kiteui.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
)

app = QApplication([])
settings = QSettings("KiteUI tutorials", "Notebook")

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

Run the example twice. Accept a change on the first run and the field will
open with that value on the second. Cancel discards the current edit. Choose
stable organization, application and key names for your own settings.

Next, [style the interface](06-styling.md).
