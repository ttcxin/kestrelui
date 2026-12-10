"""An unchanged PyQt5 entry point used by the freezer integration tests."""

from pathlib import Path
import sys

from PyQt5.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from third_party_button import make_button


def main():
    app = QApplication([])
    window = QWidget()
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("Frozen alias example"))
    layout.addWidget(make_button())
    window.resize(320, 140)
    window.show()
    app.processEvents()
    output = str(Path(sys.argv[1]))
    if not window.grab().save(output, "PNG"):
        raise RuntimeError(f"Could not save {output}")
    print(QApplication.__module__)


if __name__ == "__main__":
    main()
