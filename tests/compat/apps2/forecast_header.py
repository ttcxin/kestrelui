"""Mark the reviewed forecast column in a style-painted table header."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QStandardItem, QStandardItemModel
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QHeaderView, QLabel, QStyle, QStyleOptionHeader, QTableView, QVBoxLayout, QWidget,
)


class ForecastHeader(QHeaderView):
    """Use common header chrome while showing an application review mark."""

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setSectionsClickable(True)
        self.reviewed = -1
        self.painted_labels = {}

    def paintSection(self, painter, rect, logical_index):
        option = QStyleOptionHeader()
        self.initStyleOption(option)
        option.rect = rect
        option.section = logical_index
        option.text = self.model().headerData(logical_index, Qt.Horizontal, Qt.DisplayRole)
        if logical_index == self.reviewed:
            option.text = f"✓ {option.text}"
        self.painted_labels[logical_index] = option.text
        self.style().drawControl(QStyle.CE_Header, option, painter, self)


class Window(QWidget):
    """Choose the latest reviewed period by clicking its heading."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Forecast review")
        self.table = QTableView()
        self.header = ForecastHeader()
        self.table.setHorizontalHeader(self.header)
        self.model = QStandardItemModel(0, 2, self)
        self.model.setHorizontalHeaderLabels(["Morning", "Evening"])
        for values in [("14 °C", "8 °C"), ("17 °C", "10 °C")]:
            self.model.appendRow([QStandardItem(value) for value in values])
        self.table.setModel(self.model)
        self.report = QLabel("No period reviewed")
        self.header.sectionClicked.connect(self.review)
        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.report)

    def review(self, section):
        self.header.reviewed = section
        self.header.viewport().update()
        self.report.setText(self.model.headerData(section, Qt.Horizontal))


def exercise(window):
    """Click the evening column and verify that its override painted."""
    from PyQt5.QtCore import QPoint

    header = window.header
    point = QPoint(header.sectionViewportPosition(1) + header.sectionSize(1) // 2,
                   header.viewport().height() // 2)
    QTest.mouseClick(header.viewport(), Qt.LeftButton, pos=point)
    assert window.report.text() == "Evening"
    window.grab()
    assert header.painted_labels == {0: "Morning", 1: "✓ Evening"}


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
