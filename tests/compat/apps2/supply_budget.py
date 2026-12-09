"""Edit warehouse reorder quantities using a column-specific spin editor."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QStandardItem, QStandardItemModel
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QLabel, QSpinBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QTableView, QVBoxLayout, QWidget,
)


class QuantityDelegate(QStyledItemDelegate):
    """Keep the numeric editor and the painted quantity in agreement."""

    def paint(self, painter, option, index):
        prepared = QStyleOptionViewItem(option)
        self.initStyleOption(prepared, index)
        prepared.text = f"{index.data(Qt.EditRole)} trays"
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, prepared, painter, option.widget)

    def createEditor(self, parent, option, index):
        editor = QSpinBox(parent)
        editor.setRange(1, 60)
        editor.setSuffix(" trays")
        return editor

    def setEditorData(self, editor, index):
        editor.setValue(index.data(Qt.EditRole))

    def setModelData(self, editor, model, index):
        model.setData(index, editor.value(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class Window(QWidget):
    """Display two types of storage tray and their combined order."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Reorder budget")
        layout = QVBoxLayout(self)
        self.view = QTableView()
        self.model = QStandardItemModel(0, 2, self)
        self.model.setHorizontalHeaderLabels(["Supply", "Reorder"])
        for name, quantity in [("Cabling", 12), ("Fuse packs", 8)]:
            amount = QStandardItem()
            amount.setData(quantity, Qt.EditRole)
            self.model.appendRow([QStandardItem(name), amount])
        self.view.setModel(self.model)
        self.delegate = QuantityDelegate(self.view)
        self.view.setItemDelegateForColumn(1, self.delegate)
        self.total = QLabel()
        self.model.dataChanged.connect(self.summarize)
        layout.addWidget(self.view)
        layout.addWidget(self.total)
        self.summarize()

    def summarize(self):
        total = sum(self.model.index(row, 1).data() for row in range(self.model.rowCount()))
        self.total.setText(f"Weekly order: {total} trays")


def exercise(window):
    """Commit the editor with Return and inspect the live summary."""
    index = window.model.index(0, 1)
    window.view.setCurrentIndex(index)
    QTest.keyClick(window.view, Qt.Key_F2)
    editor = window.view.findChild(QSpinBox)
    assert editor.value() == 12
    assert editor.geometry() == window.view.visualRect(index)
    QTest.keyClick(editor, Qt.Key_Up)
    QTest.keyClick(editor, Qt.Key_Return)
    assert index.data(Qt.EditRole) == 13
    assert window.total.text() == "Weekly order: 21 trays"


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
