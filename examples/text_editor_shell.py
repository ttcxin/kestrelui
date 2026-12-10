#!/usr/bin/env python3
"""Edit plain-text documents with KestrelUI menus, actions and dialogs."""

from argparse import ArgumentParser
from pathlib import Path
from sys import argv

from kestrelui.core import QTimer, delete
from kestrelui.widgets import QApplication, QFileDialog, QMainWindow, QMessageBox, QPlainTextEdit


class TextEditorWindow(QMainWindow):
    """A UTF-8 document window with file, editing, and display commands."""

    def __init__(self):
        super().__init__()
        self._path = None
        self._editor = QPlainTextEdit(self)
        self.setCentralWidget(self._editor)
        self.resize(720, 460)
        self._editor.modificationChanged.connect(self._update_title)
        self._editor.cursorPositionChanged.connect(self._update_position)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction("&New", self._new, "Ctrl+N")
        file_menu.addAction("&Open…", self._open, "Ctrl+O")
        file_menu.addAction("&Save", self._save, "Ctrl+S")
        file_menu.addAction("Save &As…", self._save_as, "Ctrl+Shift+S")
        file_menu.addSeparator()
        file_menu.addAction("&Quit", self.close, "Ctrl+Q")

        edit = self.menuBar().addMenu("&Edit")
        undo = edit.addAction("&Undo", self._editor.undo, "Ctrl+Z")
        redo = edit.addAction("&Redo", self._editor.redo, "Ctrl+Shift+Z")
        edit.addSeparator()
        cut = edit.addAction("Cu&t", self._editor.cut, "Ctrl+X")
        copy = edit.addAction("&Copy", self._editor.copy, "Ctrl+C")
        paste = edit.addAction("&Paste", self._editor.paste, "Ctrl+V")
        select = edit.addAction("Select &All", self._editor.selectAll, "Ctrl+A")
        undo.setEnabled(False)
        redo.setEnabled(False)
        cut.setEnabled(False)
        copy.setEnabled(False)
        self._editor.undoAvailable.connect(undo.setEnabled)
        self._editor.redoAvailable.connect(redo.setEnabled)
        self._editor.copyAvailable.connect(cut.setEnabled)
        self._editor.copyAvailable.connect(copy.setEnabled)

        def update_actions():
            paste.setEnabled(self._editor.canPaste())
            select.setEnabled(not self._editor.document().isEmpty())

        edit.aboutToShow.connect(update_actions)
        self._editor.textChanged.connect(update_actions)
        self._kestrel_app.clipboard().dataChanged.connect(update_actions)
        update_actions()

        view = self.menuBar().addMenu("&View")
        wrap = view.addAction("&Word Wrap")
        wrap.setCheckable(True)
        wrap.setChecked(self._editor.lineWrapMode() != self._editor.NoWrap)
        wrap.toggled.connect(self._set_wrap)
        view.addAction("Zoom &In", lambda: self._editor.zoomIn())
        view.addAction("Zoom &Out", lambda: self._editor.zoomOut())
        self._update_title()
        self._update_position()

    def _set_wrap(self, wrap):
        self._editor.setLineWrapMode(self._editor.WidgetWidth if wrap else self._editor.NoWrap)

    def _update_title(self, modified=None):
        if modified is None:
            modified = self._editor.document().isModified()
        name = self._path.name if self._path else "Untitled"
        marker = "*" if modified else ""
        self.setWindowTitle(f"{name}{marker} — Text Editor")

    def _update_position(self):
        cursor = self._editor.textCursor()
        self.statusBar().showMessage(f"{cursor.blockNumber() + 1}:{cursor.positionInBlock() + 1}")

    def _replace_document(self, text, path=None):
        self._path = path
        self._editor.setPlainText(text)
        self._update_title()
        self._update_position()
        self._editor.setFocus()

    def _may_replace(self):
        if not self._editor.document().isModified():
            return True
        choice = QMessageBox.question(
            self, "Unsaved Changes", "Save changes to this document?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        return choice == QMessageBox.Discard or (choice == QMessageBox.Save and self._save())

    def _new(self):
        if self._may_replace():
            self._replace_document("")

    def _open(self):
        if not self._may_replace():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Open Document", str(self._path.parent) if self._path else "",
                                              "Text files (*.txt);;All files (*)")
        if name:
            path = Path(name)
            try:
                contents = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                QMessageBox.critical(self, "Could Not Open Document", str(error))
            else:
                self._replace_document(contents, path)

    def _write(self, path):
        try:
            path.write_text(self._editor.toPlainText(), encoding="utf-8")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Could Not Save Document", str(error))
            return False
        self._path = path
        self._editor.document().setModified(False)
        self._update_title()
        return True

    def _save(self):
        return self._write(self._path) if self._path else self._save_as()

    def _save_as(self):
        name, _ = QFileDialog.getSaveFileName(self, "Save Document As", str(self._path or ""),
                                              "Text files (*.txt);;All files (*)")
        return self._write(Path(name)) if name else False

    def closeEvent(self, event):
        """Ask what to do with an unsaved document before closing."""
        if self._may_replace():
            event.accept()
        else:
            event.ignore()


def build_window():
    """Create the editor window ready to display."""
    return TextEditorWindow()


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
                    app.quit()

            timer.timeout.connect(frame)
            timer.start(16)
        return app.exec_()
    finally:
        delete(app)


if __name__ == "__main__":
    raise SystemExit(main())
