"""Route a signal through custom-painted channel controls."""

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QComboBox, QLabel, QPushButton, QStyle, QStyleOptionButton, QStyleOptionComboBox,
    QStylePainter, QVBoxLayout, QWidget,
)


class ChannelBox(QComboBox):
    """Render the native combo controls and an explicit input prefix."""

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        option.currentText = f"Input · {option.currentText}"
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)
        painter.end()


class RouteButton(QPushButton):
    """Use the style's standard button rendering with an armed label."""

    def paintEvent(self, event):
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        if self.isChecked():
            option.text = "Route live"
        painter.drawControl(QStyle.CE_PushButton, option)
        painter.end()


class Window(QWidget):
    """Select a monitor source and route it to the live display."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Channel console")
        self.channel = ChannelBox()
        self.channel.addItems(["Desk", "Field", "Archive"])
        self.route = RouteButton("Route")
        self.route.setCheckable(True)
        self.readout = QLabel()
        self.channel.currentIndexChanged[str].connect(self.refresh)
        self.route.toggled.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.addWidget(self.channel)
        layout.addWidget(self.route)
        layout.addWidget(self.readout)
        self.refresh()

    def refresh(self, _changed=None):
        text = f"Live · {self.channel.currentText()}" if self.route.isChecked() else "Standby"
        self.readout.setText(text)


def exercise(window):
    """Change the combo selection and toggle the styled routing button."""
    QTest.keyClick(window.channel, Qt.Key_Down)
    assert window.channel.currentText() == "Field"
    QTest.mouseClick(window.route, Qt.LeftButton)
    assert window.readout.text() == "Live · Field"
    assert not window.grab().isNull()
    QTest.keyClick(window.channel, Qt.Key_Down)
    assert window.readout.text() == "Live · Archive"
    QTest.keyClick(window.route, Qt.Key_Space)
    assert window.readout.text() == "Standby"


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
