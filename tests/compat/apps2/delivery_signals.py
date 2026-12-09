"""Route delivery buttons through a mapper and remove a live subscriber."""

from functools import partial

from PyQt5.QtCore import QObject, QRegularExpression, QSignalMapper, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QComboBox, QLabel, QPushButton, QVBoxLayout, QWidget


class RouteBus(QObject):
    """Announce route numbers paired with the selected service name."""

    dispatched = pyqtSignal(int, str, name="packageDispatched")

    @pyqtSlot(result=str)
    def service(self):
        return self.property("serviceName")


class Window(QWidget):
    """Keep operational and audit readouts on different signal connections."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Delivery signals")
        self.bus = RouteBus(self)
        self.mapper = QSignalMapper(self)
        self.level = QComboBox()
        self.level.addItems(["Standard", "Priority"])
        self.bus.setProperty("serviceName", self.level.currentText())
        self.level.currentIndexChanged[str].connect(partial(self.bus.setProperty, "serviceName"))
        self.log = QLabel()
        self.audit = QLabel()
        self.sender_names = []
        self.route_labels = []
        self.unsubscribe = QPushButton("Stop auditing")
        self.unsubscribe.clicked.connect(lambda: self.bus.dispatched.disconnect(self.observe_audit))
        self.bus.dispatched.connect(self.observe_delivery)
        self.bus.dispatched.connect(self.observe_audit)
        self.mapper.mapped[int].connect(self.dispatch)
        layout = QVBoxLayout(self)
        layout.addWidget(self.level)
        for number, label in enumerate(("Garden", "Terrace"), 1):
            button = QPushButton(label)
            button.setObjectName(f"route_{number}")
            self.mapper.setMapping(button, number)
            button.clicked.connect(self.mapper.map)
            button.clicked.connect(self.observe_sender)
            button.clicked.connect(lambda checked=False, label=label: self.route_labels.append(label))
            layout.addWidget(button)
        for widget in (self.log, self.audit, self.unsubscribe):
            layout.addWidget(widget)

    def observe_sender(self):
        self.sender_names.append(self.sender().objectName())

    def dispatch(self, route):
        self.bus.dispatched.emit(route, self.bus.service())

    def observe_delivery(self, route, service):
        self.log.setText(f"{route}: {service}")

    def observe_audit(self, route, service):
        self.audit.setText(f"Archived {route}: {service}")


def exercise(window):
    """Compare remembered senders, service values, and disconnected audit output."""
    routes = window.findChildren(QPushButton, QRegularExpression("^route_[0-9]+$"))
    assert len(routes) == 2
    assert window.findChild(QPushButton, "route_2") is routes[1]
    QTest.keyClick(window.level, Qt.Key_Down)
    QTest.mouseClick(routes[0], Qt.LeftButton)
    assert window.log.text() == "1: Priority"
    assert window.audit.text() == "Archived 1: Priority"
    QTest.mouseClick(window.unsubscribe, Qt.LeftButton)
    window.level.blockSignals(True)
    QTest.keyClick(window.level, Qt.Key_Up)
    window.level.blockSignals(False)
    QTest.mouseClick(routes[1], Qt.LeftButton)
    assert window.level.currentText() == "Standard"
    assert window.log.text() == "2: Priority"
    assert window.audit.text() == "Archived 1: Priority"
    assert window.sender_names == ["route_1", "route_2"]
    assert window.route_labels == ["Garden", "Terrace"]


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
