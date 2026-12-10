"""A tabbed notebook with read-only field observations."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QTabWidget

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    notebook = QTabWidget()
    for name, text in [
        ("Monday", "07:20 — Tide falling.\n\nTwo terns on the outer jetty.\nWind from the northeast."),
        ("Tuesday", "08:05 — Low cloud.\n\nWater clear near the pilings."),
    ]:
        entry = QPlainTextEdit()
        entry.setPlainText(text)
        notebook.addTab(entry, name)
    raise SystemExit(show(app, notebook, QTimer, "Field notebook"))
