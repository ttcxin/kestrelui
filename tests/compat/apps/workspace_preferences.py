"""Persist workspace and export defaults in an INI settings file."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QSettings, QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)


class Preferences(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setWindowTitle("Workspace preferences")
        self.resize(450, 270)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        workspace = QWidget()
        workspace_form = QFormLayout(workspace)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Workspace name")
        self.restore = QCheckBox("Reopen last workspace")
        workspace_form.addRow("&Name", self.name)
        workspace_form.addRow(self.restore)
        self.tabs.addTab(workspace, "&Workspace")
        export = QWidget()
        export_form = QFormLayout(export)
        self.format = QComboBox()
        self.format.addItems(["CSV", "JSON", "Text"])
        self.limit = QSpinBox()
        self.limit.setRange(1, 10000)
        export_form.addRow("&Format", self.format)
        export_form.addRow("Row &limit", self.limit)
        self.tabs.addTab(export, "&Export")
        self.feedback = QLabel()
        self.save = QPushButton("&Save settings")
        self.save.clicked.connect(self.save_settings)
        layout.addWidget(self.save)
        layout.addWidget(self.feedback)
        self.load_settings()

    def load_settings(self):
        self.name.setText(self.settings.value("workspace/name", "Studio", type=str))
        self.restore.setChecked(self.settings.value("workspace/restore", True, type=bool))
        self.format.setCurrentText(self.settings.value("export/format", "CSV", type=str))
        self.limit.setValue(self.settings.value("export/limit", 500, type=int))

    def save_settings(self):
        name = self.name.text().strip()
        if not name:
            self.feedback.setText("Enter a workspace name.")
            return
        self.settings.setValue("workspace/name", name)
        self.settings.setValue("workspace/restore", self.restore.isChecked())
        self.settings.setValue("export/format", self.format.currentText())
        self.settings.setValue("export/limit", self.limit.value())
        self.settings.sync()
        self.feedback.setText("Settings saved")


def build_window():
    if not any(arg == "--frames" or arg.startswith("--frames=") for arg in sys.argv[1:]):
        return Preferences(QSettings("Kestrel Corpus", "Workspace"))
    directory = TemporaryDirectory(prefix="workspace-preferences-")
    window = Preferences(QSettings(str(Path(directory.name) / "prefs.ini"), QSettings.IniFormat))
    window.test_directory = directory
    return window


def exercise(window):
    QTest.mouseClick(window.name, Qt.LeftButton)
    window.name.selectAll()
    QTest.keyClicks(window.name, "Harbor")
    QTest.mouseClick(window.restore, Qt.LeftButton, pos=window.restore.rect().topLeft() +
                     window.restore.rect().center() / 4)
    bar = window.tabs.tabBar()
    QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(1).center())
    assert window.tabs.currentIndex() == 1
    window.format.setCurrentText("JSON")
    window.limit.setValue(240)
    QTest.mouseClick(window.save, Qt.LeftButton)
    fresh = QSettings(window.settings.fileName(), QSettings.IniFormat)
    assert fresh.value("workspace/name", type=str) == "Harbor"
    assert fresh.value("export/format", type=str) == "JSON"
    assert fresh.value("export/limit", type=int) == 240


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
