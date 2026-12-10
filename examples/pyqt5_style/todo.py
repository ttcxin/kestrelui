"""A to-do list that remembers its entries between launches."""

import argparse
import json

from kestrelui.QtCore import QSettings, QTimer
from kestrelui.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton,
    QVBoxLayout, QWidget,
)


class TodoList(QWidget):
    """Edit and persist a list of tasks."""

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setWindowTitle("To-do list")
        self.resize(420, 320)

        self.tasks = QListWidget()
        self.tasks.addItems(json.loads(settings.value("tasks", "[]")))
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("What needs doing?")
        add = QPushButton("&Add")
        self.remove = QPushButton("&Remove selected")
        buttons = QHBoxLayout()
        buttons.addWidget(self.entry, 1)
        buttons.addWidget(add)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Tasks"))
        layout.addWidget(self.tasks, 1)
        layout.addLayout(buttons)
        layout.addWidget(self.remove)
        add.clicked.connect(self.add_task)
        self.entry.returnPressed.connect(self.add_task)
        self.remove.clicked.connect(self.remove_task)
        self.tasks.currentRowChanged.connect(self.update_remove)
        self.update_remove(-1)

    def update_remove(self, row):
        self.remove.setEnabled(row >= 0)

    def add_task(self):
        text = self.entry.text().strip()
        if text:
            self.tasks.addItem(text)
            self.tasks.setCurrentRow(self.tasks.count() - 1)
            self.entry.clear()
            self.save()

    def remove_task(self):
        row = self.tasks.currentRow()
        if row >= 0:
            self.tasks.takeItem(row)
            self.save()

    def save(self):
        tasks = [self.tasks.item(row).text() for row in range(self.tasks.count())]
        self.settings.setValue("tasks", json.dumps(tasks, ensure_ascii=False))
        self.settings.sync()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    parser.add_argument("--capture", help="save the main window to a PNG and exit")
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = TodoList(QSettings("KestrelUI Examples", "To-do list"))
    window.show()
    if options.capture:
        app.processEvents()
        if not window.grab().save(options.capture, "PNG"):
            parser.error(f"could not save {options.capture}")
        return 0

    timer = QTimer(window)
    remaining = options.frames

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
