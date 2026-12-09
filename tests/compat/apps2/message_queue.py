"""Deliver queued notices while a command editor reserves its shortcut."""

from PyQt5.QtCore import QCoreApplication, QEvent, Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QLineEdit, QPushButton, QShortcut, QVBoxLayout, QWidget


NOTICE = QEvent.Type(QEvent.registerEventType())


class Notice(QEvent):
    """Carry a rendering-independent status message."""

    def __init__(self, text):
        super().__init__(NOTICE)
        self.text = text


class CommandLine(QLineEdit):
    """Treat Ctrl+L as local input before shortcuts get a chance."""

    def event(self, event):
        if (event.type() in (QEvent.ShortcutOverride, QEvent.KeyPress)
                and event.key() == Qt.Key_L and event.modifiers() & Qt.ControlModifier):
            if event.type() == QEvent.KeyPress:
                self.insert("local")
            event.accept()
            return True
        return super().event(event)


class Window(QWidget):
    """Show immediate notices ahead of queued updates."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Message queue")
        self.messages = []
        self.editor = CommandLine()
        self.deliver = QPushButton("Deliver notices")
        self.history = QLabel("Ready")
        self.clear_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        self.clear_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        self.clear_shortcut.activated.connect(self.clear_messages)
        self.deliver.clicked.connect(self.push)
        layout = QVBoxLayout(self)
        layout.addWidget(self.editor)
        layout.addWidget(self.deliver)
        layout.addWidget(self.history)

    def clear_messages(self):
        self.messages.clear()
        self.history.setText("Cleared")

    def push(self):
        QCoreApplication.postEvent(self, Notice("follow-up"))
        QCoreApplication.postEvent(self, Notice("audit"))
        QCoreApplication.sendEvent(self, Notice("urgent"))
        assert self.messages[-1] == "urgent"

    def customEvent(self, event):
        if event.type() == NOTICE:
            self.messages.append(event.text)
            self.history.setText(" / ".join(self.messages))
        else:
            super().customEvent(event)


def exercise(window):
    """Send a local key command and wait for posted notices."""
    window.editor.setFocus()
    QTest.keyClick(window.editor, Qt.Key_L, Qt.ControlModifier)
    assert window.editor.text() == "local"
    QTest.mouseClick(window.deliver, Qt.LeftButton)
    QTest.qWait(15)
    assert window.messages == ["urgent", "follow-up", "audit"]
    assert window.history.text() == "urgent / follow-up / audit"
    QTest.keyClick(window.deliver, Qt.Key_L, Qt.ControlModifier)
    assert window.history.text() == "Cleared"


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
