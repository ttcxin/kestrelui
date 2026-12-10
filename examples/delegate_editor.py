"""Edit dispatch limits with a model-aware delegate and live total."""

import argparse

from kestrelui.QtCore import QTimer, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel
from kestrelui.QtWidgets import (
    QApplication, QLabel, QSpinBox, QStyle, QStyledItemDelegate,
    QStyleOptionViewItem, QTableView, QVBoxLayout, QWidget,
)


class LimitDelegate(QStyledItemDelegate):
    """Display a bay capacity and edit it with a bounded spin box."""

    def paint(self, painter, option, index):
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        styled.text = f"{index.data(Qt.EditRole)} crates"
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, styled, painter, option.widget)

    def createEditor(self, parent, option, index):
        editor = QSpinBox(parent)
        editor.setRange(0, 100)
        editor.setSuffix(" crates")
        return editor

    def setEditorData(self, editor, index):
        editor.setValue(index.data(Qt.EditRole))

    def setModelData(self, editor, model, index):
        model.setData(index, editor.value(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class DispatchLimits(QWidget):
    """Show editable bay limits and their combined capacity."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Dispatch bay limits")
        layout = QVBoxLayout(self)
        self.view = QTableView()
        self.model = QStandardItemModel(0, 2, self)
        self.model.setHorizontalHeaderLabels(["Bay", "Capacity"])
        for name, value in [("North", 24), ("West", 32), ("South", 40)]:
            bay = QStandardItem(name)
            bay.setEditable(False)
            amount = QStandardItem()
            amount.setData(value, Qt.EditRole)
            self.model.appendRow([bay, amount])
        self.view.setModel(self.model)
        self.view.setItemDelegateForColumn(1, LimitDelegate(self.view))
        self.view.horizontalHeader().setStretchLastSection(True)
        self.total = QLabel()
        self.model.dataChanged.connect(self.update_total)
        layout.addWidget(self.view)
        layout.addWidget(self.total)
        self.update_total()
        self.resize(440, 270)

    def update_total(self):
        """Recalculate capacity from the committed editor values."""
        total = sum(self.model.index(row, 1).data(Qt.EditRole) for row in range(self.model.rowCount()))
        self.total.setText(f"Total capacity: {total} crates")


def main():
    """Start the example and optionally limit the number of timer ticks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    app = QApplication([])
    window = DispatchLimits()
    window.show()
    if args.frames:
        remaining = args.frames
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            remaining -= 1
            if remaining <= 0:
                timer.stop()
                app.quit()

        timer.timeout.connect(frame)
        timer.start(1)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
