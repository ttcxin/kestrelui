"""Sign off patrol checkpoints directly in a painted table cell."""

from PyQt5.QtCore import QEvent, QSize, Qt
from PyQt5.QtGui import QStandardItem, QStandardItemModel
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QLabel, QStyle, QStyledItemDelegate, QStyleOptionButton,
    QTableView, QVBoxLayout, QWidget,
)


class SignoffDelegate(QStyledItemDelegate):
    """Provide a whole-cell button controlled by the mouse or Space."""

    def paint(self, painter, option, index):
        if index.column() == 0:
            super().paint(painter, option, index)
            return
        button = QStyleOptionButton()
        button.initFrom(option.widget)
        button.rect = option.rect.adjusted(4, 3, -4, -3)
        button.text = "Reopen" if index.data(Qt.UserRole) else "Sign off"
        option.widget.style().drawControl(QStyle.CE_PushButton, button, painter, option.widget)

    def sizeHint(self, option, index):
        return QSize(120, 43)

    def editorEvent(self, event, model, option, index):
        if index.column() == 0:
            changed = super().editorEvent(event, model, option, index)
            if changed and event.type() in (QEvent.MouseButtonRelease, QEvent.KeyPress):
                if index.data(Qt.CheckStateRole) == Qt.Unchecked:
                    model.setData(index.sibling(index.row(), 1), False, Qt.UserRole)
            return changed
        pointer = (event.type() == QEvent.MouseButtonRelease and
                   event.button() == Qt.LeftButton and option.rect.contains(event.pos()))
        keyboard = event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space
        if pointer or keyboard:
            return model.setData(index, not index.data(Qt.UserRole), Qt.UserRole)
        return False


class Window(QWidget):
    """Track inspection state while allowing a signoff to be reversed."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Patrol signoff")
        layout = QVBoxLayout(self)
        self.table = QTableView()
        self.model = QStandardItemModel(0, 2, self)
        self.model.setHorizontalHeaderLabels(["Checkpoint", "Reviewed"])
        for label in ("East entry", "Loading yard"):
            cell = QStandardItem()
            cell.setEditable(False)
            cell.setData(False, Qt.UserRole)
            checkpoint = QStandardItem(label)
            checkpoint.setCheckable(True)
            checkpoint.setEditable(False)
            self.model.appendRow([checkpoint, cell])
        self.table.setModel(self.model)
        self.delegate = SignoffDelegate(self.table)
        self.table.setItemDelegateForRow(0, self.delegate)
        self.table.setItemDelegateForColumn(1, self.delegate)
        self.table.resizeRowsToContents()
        self.label = QLabel("0 signed")
        self.model.dataChanged.connect(self.update_count)
        layout.addWidget(self.table)
        layout.addWidget(self.label)

    def update_count(self):
        self.label.setText(f"{sum(bool(self.model.index(row, 1).data(Qt.UserRole)) for row in range(2))} signed")


def exercise(window):
    """Find the cell by the view's geometry and sign it twice."""
    index = window.model.index(0, 1)
    assert window.table.rowHeight(0) >= 43
    QTest.mouseClick(window.table.viewport(), Qt.LeftButton, pos=window.table.visualRect(index).center())
    assert index.data(Qt.UserRole) is True
    assert window.label.text() == "1 signed"
    QTest.keyClick(window.table, Qt.Key_Space)
    assert index.data(Qt.UserRole) is False
    assert window.label.text() == "0 signed"
    checkpoint = window.model.index(0, 0)
    window.table.setCurrentIndex(checkpoint)
    QTest.keyClick(window.table, Qt.Key_Space)
    assert checkpoint.data(Qt.CheckStateRole) == Qt.Checked
    window.table.setCurrentIndex(index)
    QTest.keyClick(window.table, Qt.Key_Space)
    assert window.label.text() == "1 signed"
    window.table.setCurrentIndex(checkpoint)
    QTest.keyClick(window.table, Qt.Key_Space)
    assert checkpoint.data(Qt.CheckStateRole) == Qt.Unchecked
    assert window.label.text() == "0 signed"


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
