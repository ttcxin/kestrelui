"""A four-function calculator with a number pad and keyboard shortcuts."""

import argparse
from decimal import Decimal, DecimalException
import operator

from kestrelui.QtCore import Qt, QTimer
from kestrelui.QtGui import QKeySequence
from kestrelui.QtWidgets import QApplication, QGridLayout, QLineEdit, QPushButton, QShortcut, QWidget


_OPERATIONS = {"+": operator.add, "−": operator.sub, "×": operator.mul, "÷": operator.truediv}
_KEYS = {"−": ("-",), "×": ("*", "Shift+8"), "÷": ("/",),
         "+": ("+", "Shift+="), "=": ("=", "Return", "Enter"), "C": ("Escape",)}


class Calculator(QWidget):
    """Evaluate operations as they are entered."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Calculator")
        self.resize(330, 250)
        self.display = QLineEdit("0")
        self.display.setReadOnly(True)
        self.display.setAlignment(Qt.AlignRight)
        self.display.setFocusPolicy(Qt.NoFocus)
        self.buttons = {}

        grid = QGridLayout(self)
        grid.addWidget(self.display, 0, 0, 1, 4)
        for row, labels in enumerate(("789÷", "456×", "123−", "0.C+", "="), start=1):
            for column, label in enumerate(labels):
                button = QPushButton(label)
                grid.addWidget(button, row, column, 1, 4 if label == "=" else 1)
                self.buttons[label] = button
                button.clicked.connect(lambda checked=False, label=label: self.press(label))
                for key in _KEYS.get(label, (label,)):
                    shortcut = QShortcut(QKeySequence(key), self)
                    shortcut.activated.connect(lambda label=label: self.press(label))
        self.reset()

    def reset(self):
        self.left = None
        self.operation = None
        self.start_entry = True
        self.display.setText("0")

    def press(self, label):
        if label == "C":
            self.reset()
        elif label in _OPERATIONS or label == "=":
            self.finish_entry(label)
        else:
            text = "0" if self.start_entry else self.display.text()
            if label != "." or "." not in text:
                self.display.setText(label if text == "0" and label != "." else text + label)
            self.start_entry = False

    def finish_entry(self, label):
        try:
            current = Decimal(self.display.text())
            if self.operation and not self.start_entry:
                current = _OPERATIONS[self.operation](self.left, current)
            self.display.setText(format(current.normalize(), "f"))
        except DecimalException:
            self.reset()
            self.display.setText("Error")
            return
        self.left = current
        self.operation = None if label == "=" else label
        self.start_entry = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = Calculator()
    window.show()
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
