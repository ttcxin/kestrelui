"""Validate inventory tags with a regular expression."""

from PyQt6.QtCore import QRegularExpression, QTimer
from PyQt6.QtGui import QRegularExpressionValidator
from PyQt6.QtWidgets import QApplication, QFormLayout, QLabel, QLineEdit, QWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    form = QFormLayout(window)
    tag = QLineEdit("PL-042")
    tag.setValidator(QRegularExpressionValidator(QRegularExpression(r"[A-Z]{2}-\d{3}"), tag))
    status = QLabel("Valid tag")
    tag.textChanged.connect(lambda: status.setText("Valid tag" if tag.hasAcceptableInput() else "Expected AA-000"))
    form.addRow("Inventory tag", tag)
    form.addRow(status)
    raise SystemExit(show(app, window, QTimer, "Tag editor", height=140))
