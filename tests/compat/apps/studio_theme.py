"""Preview two named stylesheet profiles on a desktop control panel."""

import argparse
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QFrame, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)


class StudioTheme(QWidget):
    profiles = {
        "Day": ("#ebf2f7", "#18334b", "#bfd8e8", "#192e40"),
        "Night": ("#172536", "#f0f6fc", "#324d68", "#f5faee"),
    }

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Studio theme settings")
        self.resize(450, 300)
        outer = QVBoxLayout(self)
        self.panel = QFrame()
        self.panel.setObjectName("console")
        inner = QVBoxLayout(self.panel)
        self.profile = QLabel()
        self.profile.setObjectName("profile")
        self.name = QLineEdit("Draft studio")
        self.name.setPlaceholderText("Workspace label")
        self.preview = QLabel("Draft studio")
        self.toggle = QCheckBox("Use night theme")
        self.save_button = QPushButton("&Apply workspace name")
        for widget in (self.profile, self.name, self.preview, self.toggle, self.save_button):
            inner.addWidget(widget)
        outer.addWidget(self.panel)
        self.toggle.toggled.connect(self.restyle)
        self.save_button.clicked.connect(self.save)
        self.restyle(False)

    def restyle(self, night):
        name = "Night" if night else "Day"
        surface, text, button, ink = self.profiles[name]
        self.panel.setStyleSheet(f"""
            QFrame#console {{ background-color: {surface}; border-radius: 8px; }}
            QLabel#profile {{ color: {text}; font-weight: bold; }}
            QPushButton {{ background-color: {button}; color: {ink}; }}
            QLineEdit {{ color: {text}; background-color: {surface}; }}
        """)
        self.profile.setText(name + " profile")

    def save(self):
        name = self.name.text().strip()
        if name:
            self.preview.setText(name)


def build_window():
    return StudioTheme()


def exercise(window):
    assert window.profile.palette().color(QPalette.WindowText) == QColor("#18334b")
    QTest.mouseClick(window.toggle, Qt.LeftButton, pos=window.toggle.rect().topLeft() +
                     window.toggle.rect().center() / 5)
    assert window.profile.text() == "Night profile"
    assert window.profile.palette().color(QPalette.WindowText) == QColor("#f0f6fc")
    QTest.mouseClick(window.name, Qt.LeftButton)
    window.name.selectAll()
    QTest.keyClicks(window.name, "Production")
    QTest.mouseClick(window.save_button, Qt.LeftButton)
    assert window.preview.text() == "Production"


def main():
    """Launch the application or run its scripted smoke test."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    app = QApplication(sys.argv[:1])
    window = build_window()
    window.show()
    if options.frames:
        QTest.qWait(1)
        exercise(window)
        remaining = options.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                window.close()
                app.quit()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
