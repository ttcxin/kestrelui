"""Record workshop inspection counts using a generated-style form."""

import argparse
import sys

from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication


class Ui_MainWindow:
    """Build and translate the original inspection form."""

    def setupUi(self, MainWindow):
        MainWindow.setObjectName("MainWindow")
        MainWindow.resize(420, 265)
        self.centralwidget = QtWidgets.QWidget(MainWindow)
        self.centralwidget.setObjectName("centralwidget")
        self.verticalLayout = QtWidgets.QVBoxLayout(self.centralwidget)
        self.verticalLayout.setObjectName("verticalLayout")
        self.lineLabel = QtWidgets.QLabel(self.centralwidget)
        self.lineLabel.setObjectName("lineLabel")
        self.verticalLayout.addWidget(self.lineLabel)
        self.productionLine = QtWidgets.QComboBox(self.centralwidget)
        self.productionLine.setObjectName("productionLine")
        self.productionLine.addItem("")
        self.productionLine.addItem("")
        self.verticalLayout.addWidget(self.productionLine)
        self.addCheck = QtWidgets.QPushButton(self.centralwidget)
        self.addCheck.setObjectName("addCheck")
        self.verticalLayout.addWidget(self.addCheck)
        self.total = QtWidgets.QLabel(self.centralwidget)
        self.total.setObjectName("total")
        self.verticalLayout.addWidget(self.total)
        MainWindow.setCentralWidget(self.centralwidget)
        self.statusbar = QtWidgets.QStatusBar(MainWindow)
        self.statusbar.setObjectName("statusbar")
        MainWindow.setStatusBar(self.statusbar)
        self.lineLabel.setBuddy(self.productionLine)
        self.retranslateUi(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslateUi(self, MainWindow):
        translate = QtCore.QCoreApplication.translate
        MainWindow.setWindowTitle(translate("MainWindow", "Inspection counter"))
        self.lineLabel.setText(translate("MainWindow", "&Production line"))
        self.productionLine.setItemText(0, translate("MainWindow", "Assembly"))
        self.productionLine.setItemText(1, translate("MainWindow", "Packaging"))
        self.addCheck.setText(translate("MainWindow", "&Record inspection"))
        self.total.setText(translate("MainWindow", "0 inspections recorded"))


class InspectionCounter(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.counts = [0, 0]
        self.ui.setupUi(self)
        self.ui.productionLine.currentIndexChanged.connect(self.display_count)

    @QtCore.pyqtSlot()
    def on_addCheck_clicked(self):
        index = self.ui.productionLine.currentIndex()
        self.counts[index] += 1
        self.display_count(index)
        self.statusBar().showMessage(f"Recorded for {self.ui.productionLine.currentText()}")

    def display_count(self, index):
        self.ui.total.setText(f"{self.counts[index]} inspections recorded")


def build_window():
    return InspectionCounter()


def exercise(window):
    QTest.mouseClick(window.ui.addCheck, Qt.LeftButton)
    QTest.mouseClick(window.ui.addCheck, Qt.LeftButton)
    assert window.ui.total.text() == "2 inspections recorded"
    window.ui.productionLine.setCurrentIndex(1)
    assert window.ui.total.text() == "0 inspections recorded"
    QTest.mouseClick(window.ui.addCheck, Qt.LeftButton)
    assert window.ui.total.text() == "1 inspections recorded"
    assert window.statusBar().currentMessage() == "Recorded for Packaging"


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
