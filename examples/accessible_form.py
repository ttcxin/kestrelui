"""A keyboard-friendly form that also exposes labels and values to AT-SPI."""

import argparse

from kestrelui.QtCore import QTimer
from kestrelui.QtWidgets import (
    QApplication, QCheckBox, QFormLayout, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QWidget,
)


def main():
    """Run the form interactively or process a fixed number of offscreen turns."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication(["accessible-form"])
    window = QWidget()
    window.setWindowTitle("Contact preferences")
    window.resize(540, 350)
    layout = QFormLayout(window)
    email = QLineEdit()
    label = QLabel("&Email address")
    label.setBuddy(email)
    email.setAccessibleDescription("Enter the address where you receive receipts.")
    layout.addRow(label, email)
    notices = QCheckBox("Send me order updates")
    layout.addRow(notices)
    save = QPushButton("&Save preferences")
    layout.addRow(save)

    table = QTableWidget(1, 2)
    table.setAccessibleName("Saved preferences")
    table.setHorizontalHeaderLabels(["Email address", "Order updates"])
    table.setItem(0, 0, QTableWidgetItem("No email saved"))
    table.setItem(0, 1, QTableWidgetItem("Off"))
    layout.addRow(table)

    def save_preferences():
        table.item(0, 0).setText(email.text() or "No email saved")
        table.item(0, 1).setText("On" if notices.isChecked() else "Off")

    save.clicked.connect(save_preferences)
    window.show()
    if args.frames:
        frames = 0
        timer = QTimer(window)

        def frame():
            nonlocal frames
            frames += 1
            if frames == args.frames:
                app.quit()
            else:
                window.update()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
