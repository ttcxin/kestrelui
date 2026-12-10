"""Edit profile and notification preferences in a tabbed dialog."""

import argparse

from kestrelui.QtCore import QTimer
from kestrelui.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QLineEdit, QMessageBox, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)


class Preferences(QDialog):
    """Collect settings and require a display name before accepting."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Preferences")
        self.resize(460, 290)

        profile = QWidget()
        form = QFormLayout(profile)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Name shown to your team")
        form.addRow("&Display name", self.name)
        self.language = QComboBox()
        self.language.addItems(["English", "Deutsch", "日本語"])
        form.addRow("&Language", self.language)

        notifications = QWidget()
        form = QFormLayout(notifications)
        self.digest = QCheckBox("Send a daily summary")
        self.digest.setChecked(True)
        form.addRow(self.digest)
        self.hour = QSpinBox()
        self.hour.setRange(0, 23)
        self.hour.setValue(9)
        self.digest.toggled.connect(self.hour.setEnabled)
        form.addRow("&Delivery hour", self.hour)

        self.tabs = QTabWidget()
        self.tabs.addTab(profile, "Profile")
        self.tabs.addTab(notifications, "Notifications")
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.validate)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.buttons)
        self.values = None

    def validate(self):
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "Display name required", "Enter a display name before saving.")
            self.tabs.setCurrentIndex(0)
            self.name.setFocus()
            return
        self.values = {
            "name": name,
            "language": self.language.currentText(),
            "digest_hour": self.hour.value() if self.digest.isChecked() else None,
        }
        self.accept()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = Preferences()
    window.show()
    timer = QTimer(window)
    remaining = options.frames

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if remaining == 0:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
