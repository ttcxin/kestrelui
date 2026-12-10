#!/usr/bin/env python3
"""Explore multiple documents and a shared history of document renames."""

import argparse

from kestrelui.QtCore import QTimer, Qt
from kestrelui.QtWidgets import (
    QApplication, QDockWidget, QInputDialog, QMainWindow, QMdiArea, QPlainTextEdit,
    QUndoCommand, QUndoGroup, QUndoStack, QUndoView,
)


class RenameDocument(QUndoCommand):
    """Change a document title while keeping its previous value."""

    def __init__(self, document, title):
        super().__init__("Rename " + document.windowTitle() + "\nRename")
        self.document = document
        self.old_title = document.windowTitle()
        self.title = title

    def redo(self):
        self.document.setWindowTitle(self.title)

    def undo(self):
        self.document.setWindowTitle(self.old_title)


class Editor(QMainWindow):
    """A workspace with separate text editing and document command histories."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Document workspace")
        self.resize(940, 540)
        self.area = QMdiArea(self)
        self.area.setTabsClosable(True)
        self.area.setTabsMovable(True)
        self.setCentralWidget(self.area)

        self.group = QUndoGroup(self)
        self.history = QUndoView(self.group)
        dock = QDockWidget("Document history", self)
        dock.setWidget(self.history)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        self.area.subWindowActivated.connect(self.activate_document)

        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addAction(self.group.createUndoAction(self))
        edit_menu.addAction(self.group.createRedoAction(self))
        edit_menu.addAction("&Rename document…", self.rename_document)

        window_menu = self.menuBar().addMenu("&Window")
        window_menu.addAction("&Tile", self.area.tileSubWindows)
        window_menu.addAction("&Cascade", self.area.cascadeSubWindows)
        window_menu.addAction("&Next", self.area.activateNextSubWindow)
        window_menu.addAction("&Previous", self.area.activatePreviousSubWindow)
        tabbed = window_menu.addAction("&Tabbed documents")
        tabbed.setCheckable(True)
        tabbed.toggled.connect(self.set_tabbed)

        self.add_document("Brief.txt", "Design brief\n\nCollect requirements and working notes here.")
        self.add_document("Ideas.txt", "Ideas\n\nTry tiling the workspace from the Window menu.")
        self.add_document("Checklist.txt", "Checklist\n\nRename this document to add a command to its history.")

    def add_document(self, title, content):
        """Open an editor and attach a stack for its document commands."""
        editor = QPlainTextEdit()
        editor.setWindowTitle(title)
        editor.setPlainText(content)
        document = self.area.addSubWindow(editor)
        document.history = QUndoStack(document)
        self.group.addStack(document.history)
        document.history.push(RenameDocument(document, title.replace(".txt", "")))
        document.history.setClean()
        document.show()

    def activate_document(self, document):
        """Follow the active document's history."""
        self.group.setActiveStack(document.history if document is not None else None)

    def rename_document(self):
        """Ask for a new document title and record the edit."""
        document = self.area.activeSubWindow()
        if document is not None:
            name, accepted = QInputDialog.getText(self, "Rename document", "Name", text=document.windowTitle())
            if accepted and name and name != document.windowTitle():
                document.history.push(RenameDocument(document, name))

    def set_tabbed(self, tabbed):
        """Switch the workspace between windows and document tabs."""
        self.area.setViewMode(QMdiArea.TabbedView if tabbed else QMdiArea.SubWindowView)


def main():
    """Run the MDI example with an optional timed headless exit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window = Editor()
    window.show()
    remaining = options.frames
    timer = QTimer(window)

    def frame():
        nonlocal remaining
        window.repaint()
        remaining -= 1
        if not remaining:
            app.quit()

    if remaining:
        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
