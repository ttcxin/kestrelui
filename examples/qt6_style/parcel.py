"""Display the state of a parcel using PySide signals and metadata."""

from enum import Enum

from PySide6.QtCore import ClassInfo, Property, QEnum, QObject, QTimer, Signal, Slot
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from _demo import show


@ClassInfo(domain="shipping")
class Parcel(QObject):
    class State(Enum):
        Packed = 0
        Dispatched = 1

    QEnum(State)
    changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.state = self.State.Packed

    @Property(str, notify=changed)
    def status(self):
        return self.state.name

    @Slot()
    def dispatch(self):
        self.state = self.State.Dispatched
        self.changed.emit(self.status)


if __name__ == "__main__":
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    parcel = Parcel()
    label = QLabel(parcel.status)
    parcel.changed.connect(label.setText)
    button = QPushButton("Dispatch parcel")
    button.clicked.connect(parcel.dispatch)
    layout.addWidget(QLabel("Parcel 0428"))
    layout.addWidget(label)
    layout.addWidget(button)
    raise SystemExit(show(app, window, QTimer, "Parcel dispatch", height=180))
