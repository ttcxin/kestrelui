"""Model a producer-consumer loading dock with a blocking work queue."""

from collections import deque

from PyQt5.QtCore import QMutex, QThread, QWaitCondition, Qt, pyqtSignal
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


class Loader(QThread):
    """Wait for work without blocking the window's event loop."""

    loaded = pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.mutex = QMutex()
        self.changed = QWaitCondition()
        self.pending = deque()
        self.stopping = False

    def add(self, label):
        self.mutex.lock()
        try:
            self.pending.append(label)
            self.changed.wakeOne()
        finally:
            self.mutex.unlock()

    def run(self):
        while True:
            self.mutex.lock()
            try:
                while not self.pending and not self.stopping:
                    self.changed.wait(self.mutex)
                if self.stopping:
                    return
                label = self.pending.popleft()
            finally:
                self.mutex.unlock()
            self.loaded.emit(label)

    def stop(self):
        self.mutex.lock()
        try:
            self.stopping = True
            self.changed.wakeAll()
        finally:
            self.mutex.unlock()
        self.wait()


class Window(QWidget):
    """Queue labels and show the order in which the dock received them."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Loading queue")
        self.loader = Loader(self)
        self.loader.loaded.connect(self.record, Qt.QueuedConnection)
        self.input = QLineEdit()
        self.submit = QPushButton("Load")
        self.history = QLabel()
        self.loaded = []
        layout = QVBoxLayout(self)
        for widget in (self.input, self.submit, self.history):
            layout.addWidget(widget)
        self.input.returnPressed.connect(self.submit.click)
        self.submit.clicked.connect(self.enqueue)
        self.loader.start()

    def enqueue(self):
        label = self.input.text().strip()
        if label:
            self.loader.add(label)
            self.input.clear()

    def record(self, entry):
        self.loaded.append(entry)
        self.history.setText(" → ".join(self.loaded))

    def closeEvent(self, event):
        self.loader.stop()
        super().closeEvent(event)


def exercise(window):
    """Submit two jobs while the consumer can sleep between deliveries."""
    try:
        for label in ("Deck 14", "Deck 21"):
            QTest.keyClicks(window.input, label)
            QTest.keyClick(window.input, Qt.Key_Return)
        for _ in range(50):
            if len(window.loaded) == 2:
                break
            QTest.qWait(10)
        assert window.history.text() == "Deck 14 → Deck 21"
        assert not window.input.text()
    except BaseException:
        window.close()
        raise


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
