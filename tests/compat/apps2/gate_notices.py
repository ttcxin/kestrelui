"""Switch a gate notice to German while keeping a right-to-left preview."""

from functools import cmp_to_key
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from PyQt5.QtCore import QCollator, QDate, QLocale, QTranslator, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget


def write_catalog(path):
    """Write a one-message QM catalog for the original Go notice."""
    def record(tag, data):
        return pack(">BI", tag, len(data)) + data

    message = b"".join((
        record(3, "Los".encode("utf-16-be")),
        record(6, b"Go"),
        record(7, b"Window"),
        b"\x01",
    ))
    header = bytes.fromhex("3c b8 64 18 ca ef 9c 95 cd 21 1c bf 60 a1 bd dd")
    path.write_bytes(header + record(0x42, pack(">II", 0x4DF, 0)) + record(0x69, message))


class Window(QWidget):
    """Render the translated notice, date, amount, and sorted gate list."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gate notices")
        self.directory = TemporaryDirectory()
        self.translator = QTranslator(self)
        catalog = Path(self.directory.name) / "gate_de.qm"
        write_catalog(catalog)
        self.localized = QPushButton("German preview")
        self.localized.setCheckable(True)
        self.localized.toggled.connect(self.preview)
        self.notice = QLabel()
        self.details = QLabel()
        self.gates = QLabel()
        layout = QVBoxLayout(self)
        for widget in (self.localized, self.notice, self.details, self.gates):
            layout.addWidget(widget)
        self.preview(False)

    def preview(self, localized):
        app = QApplication.instance()
        if localized:
            assert self.translator.load(str(Path(self.directory.name) / "gate_de.qm"))
            assert app.installTranslator(self.translator)
        else:
            app.removeTranslator(self.translator)
        locale = QLocale("de_DE" if localized else "en_US")
        self.setLayoutDirection(Qt.RightToLeft if localized else Qt.LeftToRight)
        self.notice.setText(self.tr("Go"))
        date = locale.toString(QDate(2027, 2, 3), "dd.MM.yyyy")
        self.details.setText(f"{locale.toString(1234.5, 'f', 1)} · {date}")
        collator = QCollator(locale)
        collator.setNumericMode(True)
        choices = sorted(["Tor 10", "Tor 1", "Tor 2"], key=cmp_to_key(collator.compare))
        self.gates.setText(", ".join(choices))

    def closeEvent(self, event):
        QApplication.instance().removeTranslator(self.translator)
        self.directory.cleanup()
        super().closeEvent(event)


def exercise(window):
    """Install and remove the generated catalog using the preview button."""
    assert window.notice.text() == "Go"
    QTest.mouseClick(window.localized, Qt.LeftButton)
    assert window.notice.text() == "Los"
    assert window.layoutDirection() == Qt.RightToLeft
    assert window.details.text() == "1.234,5 · 03.02.2027"
    assert window.gates.text() == "Tor 1, Tor 2, Tor 10"
    QTest.keyClick(window.localized, Qt.Key_Space)
    assert window.notice.text() == "Go"
    assert window.layoutDirection() == Qt.LeftToRight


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
