"""Unchanged Qt 6 imports exercised by the opt-in frozen build."""

import sys

from PyQt6.QtCore import QT_VERSION_STR
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QApplication, QMainWindow
from PySide6.QtCore import __version__ as side_version
from shiboken6 import isValid


app = QApplication([])
window = QMainWindow()
toolbar = window.addToolBar("Report")
toolbar.addAction(QAction("Frozen Qt 6 report", window))
window.resize(340, 150)
window.show()
app.processEvents()
assert isValid(window)
assert window.grab().save(sys.argv[1])
print(QT_VERSION_STR, side_version)
