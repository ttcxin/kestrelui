"""Browse platform folders, round-trip a local URL, and save the last path."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from kestrelui.QtCore import QProcess, QSettings, QStandardPaths, QTimer, QUrl, delete
from kestrelui.QtWidgets import QApplication, QFileDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


def build_window(settings):
    """Build the path and settings demo with the supplied settings store."""
    window = QWidget()
    window.setWindowTitle("Platform paths")
    layout = QVBoxLayout(window)
    location = QLineEdit(settings.value("location", QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)))
    location.setAccessibleName("Local path")
    address = QLineEdit()
    address.setAccessibleName("File URL")
    address.setReadOnly(True)
    status = QLabel()
    pick = QPushButton("Browse folders")
    inspect = QPushButton("Check Python")
    process = QProcess(window)

    def refresh():
        path = location.text()
        address.setText(QUrl.fromLocalFile(path).toString())
        settings.setValue("location", path)
        settings.sync()

    def browse():
        path = QFileDialog.getExistingDirectory(window, "Choose a folder", location.text())
        if path:
            location.setText(path)
            refresh()

    def report(code, _exit_status):
        status.setText(bytes(process.readAllStandardOutput()).decode().strip() if code == 0 else "Python check failed")

    location.editingFinished.connect(refresh)
    pick.clicked.connect(browse)
    inspect.clicked.connect(lambda: process.start(sys.executable, ["-c", "import platform; print(platform.system())"]))
    process.finished.connect(report)
    layout.addWidget(QLabel("Local path"))
    layout.addWidget(location)
    layout.addWidget(QLabel("File URL"))
    layout.addWidget(address)
    layout.addWidget(pick)
    layout.addWidget(inspect)
    layout.addWidget(status)
    address.setText(QUrl.fromLocalFile(location.text()).toString())
    window.resize(475, 246)
    return window


def main():
    """Run the example with an optional offscreen frame budget."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication(["platform-readiness"])
    try:
        with TemporaryDirectory(prefix="kestrel-platform-") as storage:
            settings = (QSettings(Path(storage) / "paths", QSettings.IniFormat) if args.frames else
                        QSettings("kestrelui.example", "PlatformPaths"))
            window = build_window(settings)
            window.show()
            if args.frames:
                frames = QTimer(app)
                completed = 0

                def tick():
                    nonlocal completed
                    completed += 1
                    if completed == args.frames:
                        app.quit()

                frames.timeout.connect(tick)
                frames.start(0)
            return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
