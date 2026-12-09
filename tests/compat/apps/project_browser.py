"""Browse a project tree and inspect file metadata."""

import argparse
from pathlib import Path
import sys

from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import (
    QApplication, QLabel, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)


class ProjectBrowser(QWidget):
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.setWindowTitle("Project browser")
        self.resize(570, 385)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(str(root)))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter visible names")
        layout.addWidget(self.filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Size"])
        layout.addWidget(self.tree)
        self.detail = QLabel("Select a file")
        self.reload = QPushButton("&Refresh")
        layout.addWidget(self.detail)
        layout.addWidget(self.reload)
        self.reload.clicked.connect(self.scan)
        self.filter.textChanged.connect(self.apply_filter)
        self.tree.currentItemChanged.connect(self.describe)
        self.scan()

    def scan(self):
        self.tree.clear()
        for name, size in self.children(self.root):
            item = QTreeWidgetItem(self.tree, [name.name, size])
            item.setData(0, Qt.UserRole, str(name))
            if name.is_dir() and not name.is_symlink():
                for child, child_size in self.children(name):
                    leaf = QTreeWidgetItem(item, [child.name, child_size])
                    leaf.setData(0, Qt.UserRole, str(child))
        self.apply_filter(self.filter.text())

    @staticmethod
    def children(path):
        try:
            contents = sorted(path.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name))
        except OSError:
            return
        for entry in contents[:40]:
            try:
                yield entry, "Folder" if entry.is_dir() else f"{entry.stat().st_size:,} B"
            except OSError:
                continue

    def apply_filter(self, text):
        needle = text.casefold()
        for row in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(row)
            match = needle in item.text(0).casefold()
            for index in range(item.childCount()):
                child = item.child(index)
                child_match = needle in child.text(0).casefold()
                child.setHidden(not (match or child_match))
            item.setHidden(not match and all(item.child(i).isHidden()
                                            for i in range(item.childCount())))
            if needle and not item.isHidden():
                item.setExpanded(True)

    def describe(self, item, _previous):
        self.detail.setText(item.data(0, Qt.UserRole) if item else "Select a file")


def build_window():
    return ProjectBrowser(Path(__file__).parent)


def exercise(window):
    QTest.keyClicks(window.filter, "project_browser")
    first = window.tree.topLevelItem(0)
    visible = [window.tree.topLevelItem(i) for i in range(window.tree.topLevelItemCount())
               if not window.tree.topLevelItem(i).isHidden()]
    assert visible and visible[0].text(0) == "project_browser.py", first.text(0)
    rect = window.tree.visualItemRect(visible[0])
    QTest.mouseClick(window.tree.viewport(), Qt.LeftButton, pos=rect.center())
    assert window.detail.text().endswith("project_browser.py")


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
