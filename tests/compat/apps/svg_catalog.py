"""Inspect original vector signs and their intrinsic dimensions."""

import argparse
import sys

from PyQt5.QtCore import QByteArray, QSize, QTimer, Qt
from PyQt5.QtSvg import QSvgWidget
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QListWidget, QSplitter, QVBoxLayout, QWidget


MARKS = {
    "Gate": b"""<svg xmlns="http://www.w3.org/2000/svg" width="200" height="140"
                     viewBox="0 0 200 140">
      <rect x="25" y="24" width="150" height="92" rx="12" fill="#357178"/>
      <path d="M50 91V50H150V91M70 90V51M100 90V51M130 90V51"
            stroke="#fcfaf0" stroke-width="6" fill="none"/>
    </svg>""",
    "Trail": b"""<svg xmlns="http://www.w3.org/2000/svg" width="192" height="128"
                       viewBox="0 0 192 128">
      <rect x="22" y="20" width="148" height="88" rx="10" fill="#657e51"/>
      <path d="M43 89L76 44L100 70L120 53L150 89Z" fill="#edf1df"/>
      <circle cx="126" cy="37" r="8" fill="#ffeaa9"/>
    </svg>""",
    "Water": b"""<svg xmlns="http://www.w3.org/2000/svg" width="152" height="144"
                       viewBox="0 0 152 144">
      <rect x="18" y="19" width="116" height="106" rx="8" fill="#426382"/>
      <path d="M38 75Q50 62 63 75T88 75T114 75M38 92Q50 79 63 92T88 92T114 92"
            stroke="#eaefff" stroke-width="5" fill="none"/>
    </svg>""",
}


class SvgCatalog(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Park sign catalog")
        self.resize(510, 330)
        outer = QVBoxLayout(self)
        self.info = QLabel("Select a sign")
        outer.addWidget(self.info)
        details = QSplitter()
        outer.addWidget(details)
        self.listing = QListWidget()
        self.listing.addItems(list(MARKS))
        details.addWidget(self.listing)
        self.preview = QSvgWidget()
        self.preview.setMinimumSize(210, 185)
        details.addWidget(self.preview)
        details.setStretchFactor(1, 1)
        self.listing.currentTextChanged.connect(self.load_mark)
        self.listing.setCurrentRow(0)

    def load_mark(self, name):
        if name in MARKS:
            self.preview.load(QByteArray(MARKS[name]))
            size = self.preview.renderer().defaultSize()
            self.info.setText(f"{name} · {size.width()} × {size.height()} px")


def build_window():
    return SvgCatalog()


def exercise(window):
    assert window.preview.renderer().isValid()
    assert window.preview.renderer().defaultSize() == QSize(200, 140)
    rect = window.listing.visualItemRect(window.listing.item(1))
    QTest.mouseClick(window.listing.viewport(), Qt.LeftButton, pos=rect.center())
    assert window.preview.renderer().defaultSize() == QSize(192, 128)
    assert window.info.text() == "Trail · 192 × 128 px"
    assert not window.preview.grab().isNull()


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
