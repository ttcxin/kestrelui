"""Request periodic samples from a timer owned by a worker thread."""

from PyQt5.QtCore import (
    Q_ARG, Q_RETURN_ARG, QMetaObject, QObject, QThread, QTimer, Qt, pyqtSignal, pyqtSlot,
)
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget


class Sampler(QObject):
    """Publish calibrated readings only from the worker dispatcher."""

    sampled = pyqtSignal(int)
    failed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.sample)
        self.offset = 0

    @pyqtSlot(int)
    def request(self, offset):
        self.offset = offset
        self.timer.start(5)

    @pyqtSlot()
    def sample(self):
        if QThread.currentThread() != self.thread():
            self.failed.emit("sample ran on wrong thread")
            return
        self.sampled.emit(self.reading())

    @pyqtSlot(result=int)
    def reading(self):
        return 23 + self.offset


class Window(QWidget):
    """Display readings queued across the thread boundary."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Telemetry sampler")
        self.worker_thread = QThread(self)
        self.worker = Sampler()
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.finished.connect(self.worker.deleteLater)
        self.worker.sampled.connect(self.show_reading, Qt.QueuedConnection)
        self.worker.failed.connect(self.show_failure, Qt.QueuedConnection)
        self.worker_thread.start()
        self.request = QPushButton("Measure")
        self.result = QLabel("Waiting")
        self.request.clicked.connect(self.request_reading)
        layout = QVBoxLayout(self)
        layout.addWidget(self.request)
        layout.addWidget(self.result)

    def request_reading(self):
        QMetaObject.invokeMethod(self.worker, "request", Qt.QueuedConnection, Q_ARG(int, 9))

    @pyqtSlot(int)
    def show_reading(self, value):
        assert QThread.currentThread() == self.thread()
        self.result.setText(f"{value} mV")

    @pyqtSlot(str)
    def show_failure(self, message):
        self.result.setText(message)

    def closeEvent(self, event):
        self.worker_thread.quit()
        self.worker_thread.wait()
        super().closeEvent(event)


def exercise(window):
    """Sample asynchronously and compare the blocking slot return."""
    try:
        QTest.mouseClick(window.request, Qt.LeftButton)
        for _ in range(50):
            if window.result.text() != "Waiting":
                break
            QTest.qWait(10)
        assert window.result.text() == "32 mV"
        assert QMetaObject.invokeMethod(
            window.worker, "reading", Qt.BlockingQueuedConnection, Q_RETURN_ARG(int),
        ) == 32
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
