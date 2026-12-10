"""A reservation dialog with a standard button box."""

from PyQt6.QtCore import QDate, QTimer
from PyQt6.QtWidgets import (
    QApplication, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QSpinBox,
)

from _demo import show


def main():
    app = QApplication([])
    dialog = QDialog()
    form = QFormLayout(dialog)
    date = QDateEdit(QDate(2026, 12, 18))
    date.setCalendarPopup(True)
    guests = QSpinBox()
    guests.setRange(1, 12)
    guests.setValue(4)
    form.addRow("Arrival", date)
    form.addRow("Guests", guests)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    return show(app, dialog, QTimer, "Reserve a table", height=180)


if __name__ == "__main__":
    raise SystemExit(main())
