"""Reflow workstation reservations when the operator changes the panel width."""

from PyQt5.QtCore import QRect, QSize, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QHBoxLayout, QLabel, QLayout, QPushButton, QSpacerItem,
    QVBoxLayout, QWidget, QWidgetItem,
)


class ReservationFlow(QLayout):
    """Arrange fixed-footprint cards in width-dependent lines."""

    def __init__(self):
        self.cards = []
        super().__init__()
        self.setContentsMargins(6, 6, 6, 6)
        self.setSpacing(6)

    def addItem(self, item):
        self.cards.append(item)
        self.invalidate()

    def count(self):
        return len(self.cards)

    def itemAt(self, index):
        return self.cards[index] if 0 <= index < self.count() else None

    def takeAt(self, index):
        return self.cards.pop(index) if 0 <= index < self.count() else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self.arrange(QRect(0, 0, width, 0), False)

    def sizeHint(self):
        return QSize(300, self.heightForWidth(300))

    def minimumSize(self):
        return QSize(110, 50)

    def setGeometry(self, rectangle):
        super().setGeometry(rectangle)
        self.arrange(rectangle, True)

    def arrange(self, rect, apply):
        left, top, right, bottom = self.getContentsMargins()
        start = rect.x() + left
        x, y = start, rect.y() + top
        height = 0
        for item in self.cards:
            size = item.sizeHint()
            if x > start and x + size.width() > rect.x() + rect.width() - right:
                x, y, height = start, y + height + self.spacing(), 0
            if apply:
                item.setGeometry(QRect(x, y, size.width(), size.height()))
            x += size.width() + self.spacing()
            height = max(height, size.height())
        return y + height - rect.y() + bottom


class Window(QWidget):
    """Fit a small reservation grid next to a live status readout."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Capacity flow")
        outer = QVBoxLayout(self)
        outer.setSizeConstraint(QLayout.SetMinimumSize)
        toolbar = QHBoxLayout()
        self.narrow = QPushButton("Compact")
        self.status = QLabel("Available")
        toolbar.addWidget(self.narrow, 1)
        toolbar.addWidget(self.status, 2)
        outer.addLayout(toolbar)
        panel = QWidget()
        self.flow = ReservationFlow()
        self.buttons = []
        for name in ("Bench A", "Bench B", "Bench C", "Bench D"):
            button = QPushButton(name)
            button.setFixedSize(92, 32)
            button.clicked.connect(lambda checked=False, name=name: self.status.setText(name))
            self.flow.addWidget(button)
            self.buttons.append(button)
        self.flow.addItem(QSpacerItem(10, 10))
        panel.setLayout(self.flow)
        outer.addWidget(panel, 1)
        self.narrow.clicked.connect(lambda: self.resize(245, self.height()))


def exercise(window):
    """Wrap the cards, then reserve a card in the lower row."""
    assert isinstance(window.flow.itemAt(0), QWidgetItem)
    assert window.flow.heightForWidth(180) > window.flow.heightForWidth(460)
    assert isinstance(window.flow.takeAt(4), QSpacerItem)
    QTest.mouseClick(window.narrow, Qt.LeftButton)
    assert window.buttons[-1].y() > window.buttons[0].y()
    QTest.mouseClick(window.buttons[-1], Qt.LeftButton)
    assert window.status.text() == "Bench D"


def main():
    """Launch the tool and optionally run its headless interaction script."""
    import argparse
    import sys

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options, qt_options = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_options])
    window = Window()
    window.resize(520, 360)
    window.show()
    if options.frames:
        QTest.qWait(10)
        exercise(window)
        remaining = options.frames
        clock = QTimer(window)

        def finish_frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                clock.stop()
                window.close()
                app.quit()

        clock.timeout.connect(finish_frame)
        clock.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
