"""Remap keys and track hover in an editor with scoped event filters."""

from PyQt5.QtCore import QCoreApplication, QEvent, QObject, QPoint, QPointF, Qt
from PyQt5.QtGui import QHelpEvent, QKeyEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget


class KeyMap(QObject):
    """Map the application-wide F4 action to the editor's separator key."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def eventFilter(self, receiver, event):
        if (receiver is self.panel.field and event.type() == QEvent.KeyPress
                and event.key() == Qt.Key_F4):
            translated = QKeyEvent(QEvent.KeyPress, Qt.Key_Slash, Qt.NoModifier, "/")
            QCoreApplication.sendEvent(receiver, translated)
            return True
        return False


class ScopeFilter(QObject):
    """Track hover transitions and prevent wheel edits to the record number."""

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def eventFilter(self, receiver, event):
        if event.type() in (QEvent.HoverEnter, QEvent.HoverMove):
            self.panel.hover.setText("Pointer over path")
        if event.type() == QEvent.Wheel:
            self.panel.number.setToolTip("Use the arrow keys to change the record")
            return True
        return False


class Window(QWidget):
    """Inspect a path while observing normal widget event delivery."""

    def __init__(self):
        self.observed = set()
        super().__init__()
        self.setWindowTitle("Editor inspector")
        layout = QVBoxLayout(self)
        self.field = QLineEdit()
        self.field.setAttribute(Qt.WA_Hover)
        self.number = QSpinBox()
        self.number.setValue(8)
        self.hover = QLabel("Pointer outside path")
        for widget in (self.field, self.number, self.hover):
            layout.addWidget(widget)
        self.keyboard = KeyMap(self)
        QApplication.instance().installEventFilter(self.keyboard)
        self.scope = ScopeFilter(self)
        self.field.installEventFilter(self.scope)
        self.number.installEventFilter(self.scope)

    def event(self, event):
        if event.type() in (QEvent.Polish, QEvent.LayoutRequest, QEvent.ToolTip):
            self.observed.add(event.type())
        if event.type() == QEvent.ToolTip:
            event.accept()
            return True
        return super().event(event)


def exercise(window):
    """Use the remapped key, the hover filter, and a blocked wheel event."""
    QTest.keyClicks(window.field, "raw")
    QTest.keyClick(window.field, Qt.Key_F4)
    assert window.field.text() == "raw/"
    QTest.mouseMove(window.field, window.field.rect().center())
    assert window.hover.text() == "Pointer over path"
    point = window.number.rect().center()
    wheel = QWheelEvent(QPointF(point), QPointF(window.number.mapToGlobal(point)),
                        QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QCoreApplication.sendEvent(window.number, wheel)
    assert window.number.value() == 8
    QCoreApplication.sendEvent(window, QHelpEvent(QEvent.ToolTip, QPoint(), window.pos()))
    assert {QEvent.Polish, QEvent.LayoutRequest, QEvent.ToolTip} <= window.observed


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
