"""Browse an accordion, edit document drafts, and choose a highlight colour."""

import argparse

from kestrelui.QtCore import QTimer
from kestrelui.QtGui import QColor
from kestrelui.QtWidgets import (
    QApplication, QColorDialog, QLabel, QMdiArea, QPlainTextEdit, QPushButton, QTabWidget, QToolBox, QVBoxLayout,
    QWidget,
)


def sections(parent=None):
    """Build the accordion of project sections."""
    box = QToolBox(parent)
    for title, description in (
        ("Overview", "Review the current draft and upcoming milestones."),
        ("Deliverables", "Prepare the summary and send it for review."),
        ("Archive", "Browse completed project notes."),
    ):
        box.addItem(QLabel(description), title)
    return box


def drafts(parent=None):
    """Build a workspace with two overlapping drafts."""
    area = QMdiArea(parent)
    for (x, y), (title, notes) in zip(
        ((16, 16), (88, 60)),
        (("Project notes", "Review the first draft."), ("Weekly summary", "Outline the upcoming milestones.")),
    ):
        editor = QPlainTextEdit()
        editor.setWindowTitle(title)
        editor.setPlainText(notes)
        document = area.addSubWindow(editor)
        document.setGeometry(x, y, 322, 158)
        document.show()
    return area


def colour_chooser(parent=None):
    """Build the alpha-enabled chooser used for the highlight."""
    chooser = QColorDialog(parent)
    chooser.setOption(QColorDialog.ShowAlphaChannel)
    chooser.setCurrentColor(QColor("#90527fcf"))
    return chooser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")

    app = QApplication([])
    window = QWidget()
    window.setWindowTitle("Project review")
    window.resize(520, 350)
    layout = QVBoxLayout(window)

    pages = QTabWidget()
    pages.addTab(sections(), "Sections")
    pages.addTab(drafts(), "Drafts")
    layout.addWidget(pages, 1)

    button = QPushButton("Choose highlight")
    chooser = colour_chooser(window)
    button.clicked.connect(chooser.open)
    chooser.colorSelected.connect(lambda colour: button.setText(f"Highlight {colour.name(QColor.HexArgb)}"))
    layout.addWidget(button)

    remaining = options.frames
    if remaining:
        timer = QTimer(window)

        def frame():
            nonlocal remaining
            window.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)

    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
