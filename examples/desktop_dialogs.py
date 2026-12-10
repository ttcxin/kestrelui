#!/usr/bin/env python3
"""Browse local files and choose a sample font and colour with KestrelUI."""

from argparse import ArgumentParser
from sys import argv

from kestrelui.core import QFileInfo, QSettings, QStandardPaths, QTimer, delete
from kestrelui.gui import QColor, QPalette
from kestrelui.widgets import (
    QApplication, QColorDialog, QFileDialog, QFileSystemModel, QFontDialog, QHBoxLayout,
    QLabel, QPushButton, QTreeView, QVBoxLayout, QWidget,
)


def build_window(settings):
    """Build a filesystem browser with persisting sample preferences."""
    window = QWidget()
    window.setWindowTitle("Desktop Dialogs")
    window.resize(686, 425)
    layout = QVBoxLayout(window)
    controls = QHBoxLayout()
    layout.addLayout(controls)
    sample = QLabel("Choose a file to inspect", window)
    layout.addWidget(sample)
    model = QFileSystemModel(window)
    tree = QTreeView(window)
    tree.setModel(model)
    tree.setSortingEnabled(True)
    for column, width in enumerate((200, 90, 108, 145)):
        tree.setColumnWidth(column, width)
    tree.header().setSectionResizeMode(0, tree.header().Stretch)
    layout.addWidget(tree, 1)
    home = QStandardPaths.writableLocation(QStandardPaths.HomeLocation)
    directory = settings.value("directory", home)
    if not QFileInfo(directory).isDir():
        directory = home
    tree.setRootIndex(model.setRootPath(directory))

    def browse():
        path, _ = QFileDialog.getOpenFileName(window, "Choose a File", model.rootPath())
        if path:
            info = QFileInfo(path)
            directory = info.dir().absolutePath()
            tree.setRootIndex(model.setRootPath(directory))
            tree.setCurrentIndex(model.index(path))
            settings.setValue("directory", directory)
            settings.sync()
            sample.setText(f"{info.fileName()} · {info.size():,} bytes")

    def apply_color(color):
        palette = sample.palette()
        palette.setColor(QPalette.WindowText, color)
        sample.setPalette(palette)

    def choose_color():
        color = QColorDialog.getColor(sample.palette().color(QPalette.WindowText), window, "Sample Colour")
        if color.isValid():
            apply_color(color)
            settings.setValue("foreground", color.name())
            settings.sync()

    def choose_font():
        font, ok = QFontDialog.getFont(sample.font(), window, "Sample Font")
        if ok:
            sample.setFont(font)

    color = QColor(settings.value("foreground", ""))
    if color.isValid():
        apply_color(color)
    for text, callback in (("&Open File…", browse), ("Sample &Colour…", choose_color), ("Sample &Font…", choose_font)):
        button = QPushButton(text, window)
        button.clicked.connect(lambda checked, callback=callback: callback())
        controls.addWidget(button)
    controls.addStretch()
    return window


def main(args=None):
    """Run the showcase, optionally quitting after a fixed number of frames."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([argv[0]])
    try:
        window = build_window(QSettings("KestrelUI", "Desktop Dialogs"))
        window.show()
        if options.frames:
            timer = QTimer(window)
            remaining = options.frames

            def frame():
                nonlocal remaining
                window.repaint()
                remaining -= 1
                if not remaining:
                    app.quit()

            timer.timeout.connect(frame)
            timer.start(16)
        return app.exec_()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
