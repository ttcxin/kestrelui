#!/usr/bin/env python3
"""Run a KiteUI application shell with shared commands and dialogs."""

from argparse import ArgumentParser
from sys import argv

from kiteui.core import QTimer, Qt, delete
from kiteui.widgets import (
    QActionGroup, QApplication, QDockWidget, QInputDialog, QLabel, QMainWindow, QMessageBox, QStyle,
)


def build_window():
    """Create a window with document commands, a sidebar, and a status area."""
    window = QMainWindow()
    window.setWindowTitle("Text Editor Shell")
    window.resize(720, 460)
    page = QLabel("Untitled document")
    page.setAlignment(Qt.AlignCenter)
    window.setCentralWidget(page)
    status = window.statusBar()
    status.showMessage("Ready")

    sidebar = QDockWidget("Document")
    sidebar.setObjectName("document")
    sidebar.setWidget(QLabel("Document properties"))
    window.addDockWidget(Qt.RightDockWidgetArea, sidebar)

    def name_document():
        name, ok = QInputDialog.getText(window, "New Document", "Document &name", text=page.text())
        if ok and name:
            page.setText(name)
            status.showMessage("Document renamed", 1600)

    def preview():
        box = QMessageBox(QMessageBox.Information, "Document Preview", page.text(), QMessageBox.Ok, window)
        box.setInformativeText("Preview of the current document title.")
        box.setDetailedText("This example previews the shell while the text editor is being built.")
        box.exec_()
        box.deleteLater()

    file = window.menuBar().addMenu("&File")
    create = file.addAction("&New…", name_document, "Ctrl+N")
    show_preview = file.addAction("&Preview…", preview, "Ctrl+P")
    file.addSeparator()
    file.addAction("&Quit", window.close, "Ctrl+Q")
    create.setStatusTip("Name a new document")
    show_preview.setStatusTip("Preview the current document")
    create.setIcon(window.style().standardIcon(QStyle.SP_FileIcon, widget=window))
    show_preview.setIcon(window.style().standardIcon(QStyle.SP_MessageBoxInformation, widget=window))

    view = window.menuBar().addMenu("&View")
    view.addAction(sidebar.toggleViewAction())
    alignment = view.addMenu("&Alignment")
    group = QActionGroup(window)
    for name, flag in (("&Left", Qt.AlignLeft), ("&Center", Qt.AlignHCenter), ("&Right", Qt.AlignRight)):
        action = alignment.addAction(name)
        group.addAction(action)
        action.setCheckable(True)
        action.setChecked(flag == Qt.AlignHCenter)
        action.triggered.connect(lambda checked, flag=flag: page.setAlignment(flag | Qt.AlignVCenter))

    toolbar = window.addToolBar("Document Commands")
    toolbar.setObjectName("commands")
    toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    toolbar.addActions([create, show_preview])
    toolbar.addSeparator()
    toolbar.addAction(sidebar.toggleViewAction())
    return window


def main(args=None):
    """Show the application, optionally exiting after a fixed number of paints."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0, help="exit after this many timed frames")
    options = parser.parse_args(args)
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([argv[0]])
    try:
        window = build_window()
        window.show()
        if options.frames:
            timer = QTimer(window)
            remaining = options.frames

            def frame():
                nonlocal remaining
                window.repaint()
                remaining -= 1
                if remaining == 0:
                    timer.stop()
                    window.close()

            timer.timeout.connect(frame)
            timer.start(16)
        return app.exec_()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
