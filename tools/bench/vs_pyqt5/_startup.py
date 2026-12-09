"""Measure first paint with only the form’s own imports."""

from PyQt5.QtWidgets import QFormLayout, QLineEdit, QWidget


def first_frame(app):
    """Show a 20-control form and verify that a paint reached the window."""
    class Form(QWidget):
        painted = False

        def paintEvent(self, event):
            self.painted = True
            super().paintEvent(event)

    form = Form()
    layout = QFormLayout(form)
    for i in range(10):
        layout.addRow(f"Field {i}", QLineEdit(f"Value {i}"))
    form.resize(720, 480)
    form.show()
    app.processEvents()
    if not form.painted or form.devicePixelRatio() != 1:
        raise RuntimeError("first frame was not painted at DPR 1")
    return form
