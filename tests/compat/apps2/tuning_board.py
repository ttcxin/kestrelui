"""Calibrate a slider and identify its handle using style hit testing."""

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QLabel, QSlider, QStyle, QStyleOptionSlider, QStyleOptionTab,
    QStylePainter, QTabBar, QVBoxLayout, QWidget,
)


class TuningSlider(QSlider):
    """Report whether a press began on the live handle."""

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.hit = QStyle.SC_None

    def handle_option(self):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        return option

    def paintEvent(self, event):
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_Slider, self.handle_option())
        painter.end()

    def mousePressEvent(self, event):
        self.hit = self.style().hitTestComplexControl(
            QStyle.CC_Slider, self.handle_option(), event.pos(), self,
        )
        super().mousePressEvent(event)


class BandTabs(QTabBar):
    """Render each band as a standard tab using its live option."""

    def paintEvent(self, event):
        painter = QStylePainter(self)
        for index in range(self.count()):
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            painter.drawControl(QStyle.CE_TabBarTab, option)
        painter.end()


class Window(QWidget):
    """Provide two tuning presets with independent numeric feedback."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Tuning board")
        self.tab = BandTabs()
        self.tab.addTab("Low band")
        self.tab.addTab("High band")
        self.slider = TuningSlider()
        self.slider.setRange(0, 99)
        self.readout = QLabel()
        layout = QVBoxLayout(self)
        for widget in (self.tab, self.slider, self.readout):
            layout.addWidget(widget)
        self.tab.currentChanged.connect(lambda tab: self.slider.setValue((24, 67)[tab]))
        self.slider.valueChanged.connect(lambda number: self.readout.setText(f"{number} kHz"))
        self.slider.setValue(24)


def exercise(window):
    """Choose a preset, hit the handle, and increment the tuning."""
    QTest.mouseClick(window.tab, Qt.LeftButton, pos=window.tab.tabRect(1).center())
    assert window.readout.text() == "67 kHz"
    slider = window.slider
    handle = slider.style().subControlRect(
        QStyle.CC_Slider, slider.handle_option(), QStyle.SC_SliderHandle, slider,
    )
    QTest.mouseClick(slider, Qt.LeftButton, pos=handle.center())
    assert slider.hit == QStyle.SC_SliderHandle
    QTest.keyClick(slider, Qt.Key_Up)
    assert window.readout.text() == "68 kHz"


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
