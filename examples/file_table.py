"""Browse a directory with a filterable tree and an editable table."""

from argparse import ArgumentParser
from pathlib import Path
from sys import argv

from kestrelui.core import QSortFilterProxyModel, QTimer, Qt, delete
from kestrelui.gui import QStandardItem, QStandardItemModel
from kestrelui.widgets import (
    QApplication, QHeaderView, QLineEdit, QTabWidget, QTableWidget, QTableWidgetItem,
    QTreeView, QVBoxLayout, QWidget,
)


def _directory_model(path, parent):
    model = QStandardItemModel(0, 3, parent)
    model.setHorizontalHeaderLabels(["Name", "Kind", "Bytes"])
    remaining = 600

    def children(directory, owner, depth):
        nonlocal remaining
        try:
            paths = sorted(directory.iterdir(), key=lambda current: current.name.casefold())
        except OSError:
            return
        for entry in paths:
            if remaining <= 0:
                return
            try:
                folder = entry.is_dir()
                size = None if folder else entry.stat().st_size
            except OSError:
                folder, size = False, None
            name = QStandardItem(entry.name)
            name.setToolTip(str(entry))
            category = QStandardItem("Directory" if folder else "File")
            bytes_item = QStandardItem()
            if size is not None:
                bytes_item.setData(size, Qt.DisplayRole)
                bytes_item.setData(Qt.AlignRight, Qt.TextAlignmentRole)
            for item in (name, category, bytes_item):
                item.setEditable(False)
            owner.appendRow([name, category, bytes_item])
            remaining -= 1
            if folder and not entry.is_symlink() and depth < 1:
                children(entry, name, depth + 1)

    children(path, model.invisibleRootItem(), 0)
    return model


def main(args=None):
    """Open the file table and optionally quit after a fixed number of frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([argv[0]])
    try:
        window = QWidget()
        window.setWindowTitle(f"Files — {options.directory.resolve().name or '/'}")
        window.resize(790, 510)
        tabs = QTabWidget(window)
        QVBoxLayout(window).addWidget(tabs)

        directory_page = QWidget()
        directory_layout = QVBoxLayout(directory_page)
        field = QLineEdit()
        field.setPlaceholderText("Filter file names")
        directory_layout.addWidget(field)
        tree = QTreeView()
        directory_layout.addWidget(tree)
        tree.setAlternatingRowColors(True)
        source = _directory_model(options.directory, tree)
        proxy = QSortFilterProxyModel(tree)
        proxy.setSourceModel(source)
        proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)
        proxy.setSortCaseSensitivity(Qt.CaseInsensitive)
        proxy.setRecursiveFilteringEnabled(True)
        tree.setModel(proxy)
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        tree.header().resizeSection(1, 110)
        tree.header().resizeSection(2, 105)
        tree.setSortingEnabled(True)
        tree.sortByColumn(0, Qt.AscendingOrder)
        field.textChanged.connect(proxy.setFilterFixedString)
        tabs.addTab(directory_page, "Directory")

        table = QTableWidget(4, 3)
        table.setHorizontalHeaderLabels(["Folder", "Label", "Review"])
        for row, (name, label, state) in enumerate((
            ("src", "Toolkit", Qt.Checked),
            ("tests", "Verification", Qt.PartiallyChecked),
            ("examples", "Showcase", Qt.Unchecked),
            ("docs", "Reference", Qt.Checked),
        )):
            table.setItem(row, 0, QTableWidgetItem(name))
            table.setItem(row, 1, QTableWidgetItem(label))
            item = QTableWidgetItem()
            item.setCheckState(state)
            table.setItem(row, 2, item)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.setAlternatingRowColors(True)
        table.setSortingEnabled(True)
        tabs.addTab(table, "Review table")

        if options.frames:
            timer = QTimer(window)
            timer.setInterval(16)
            frames = 0

            def frame():
                nonlocal frames
                frames += 1
                if frames == options.frames // 2:
                    tabs.setCurrentIndex(1)
                window.repaint()
                if frames == options.frames:
                    timer.stop()
                    window.close()

            timer.timeout.connect(frame)
            timer.start()
        window.show()
        return app.exec()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
