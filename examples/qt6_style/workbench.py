"""Restore a workbench preference from a local settings file."""

from pathlib import Path

from PyQt6.QtCore import QSettings, QStandardPaths, QTimer
from PyQt6.QtWidgets import QApplication, QCheckBox, QComboBox, QFormLayout, QWidget

from _demo import show


def main():
    app = QApplication([])
    directory = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    settings = QSettings(str(Path(directory) / "woodshop.ini"), QSettings.Format.IniFormat)
    window = QWidget()
    form = QFormLayout(window)
    units = QComboBox()
    units.addItems(["Millimeters", "Inches"])
    units.setCurrentText(settings.value("units", "Millimeters", type=str))
    units.currentTextChanged.connect(lambda value: settings.setValue("units", value))
    grid = QCheckBox("Show cutting grid")
    grid.setChecked(settings.value("grid", True, type=bool))
    grid.toggled.connect(lambda enabled: settings.setValue("grid", enabled))
    form.addRow("Measurement", units)
    form.addRow(grid)
    app.aboutToQuit.connect(settings.sync)
    return show(app, window, QTimer, "Woodshop preferences", height=155)


if __name__ == "__main__":
    raise SystemExit(main())
