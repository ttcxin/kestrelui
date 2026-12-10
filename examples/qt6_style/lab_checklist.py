"""Open a Designer checklist from a Qt file device."""

from pathlib import Path

from PySide6.QtCore import QFile, QIODevice, QTimer
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication

from _demo import show


if __name__ == "__main__":
    app = QApplication([])
    device = QFile(str(Path(__file__).with_name("lab_checklist.ui")))
    if not device.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(device.errorString())
    window = QUiLoader().load(device)
    device.close()
    raise SystemExit(show(app, window, QTimer, "Lab checklist", height=185))
