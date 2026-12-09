"""Validate a museum accession code before opening its confirmation page."""

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWizard, QWizardPage


class AccessionPage(QWizardPage):
    """Require a nonempty code and validate its prefix before proceeding."""

    def __init__(self):
        super().__init__()
        self.setTitle("Accession")
        self.code = QLineEdit()
        self.feedback = QLabel()
        self.registerField("code*", self.code)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Accession code"))
        layout.addWidget(self.code)
        layout.addWidget(self.feedback)

    def validatePage(self):
        valid = str(self.field("code")).startswith("M-")
        self.feedback.setText("" if valid else "Use the M- prefix")
        return valid


class ConfirmationPage(QWizardPage):
    """Read the registered field each time this page opens."""

    def __init__(self):
        super().__init__()
        self.setTitle("Confirm")
        self.summary = QLabel()
        QVBoxLayout(self).addWidget(self.summary)

    def initializePage(self):
        self.summary.setText(f"Accession {self.field('code')}")


class Window(QWizard):
    """Wire entry and confirmation into a two-page wizard."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Museum intake")
        self.entry = AccessionPage()
        self.confirmation = ConfirmationPage()
        self.entry_id = self.addPage(self.entry)
        self.confirm_id = self.addPage(self.confirmation)


def exercise(window):
    """Reject an invalid code, then confirm the corrected value."""
    forward = window.button(QWizard.NextButton)
    assert not forward.isEnabled()
    QTest.keyClicks(window.entry.code, "X-381")
    QTest.mouseClick(forward, Qt.LeftButton)
    assert window.currentId() == window.entry_id
    assert window.entry.feedback.text() == "Use the M- prefix"
    window.entry.code.selectAll()
    QTest.keyClicks(window.entry.code, "M-381")
    QTest.mouseClick(forward, Qt.LeftButton)
    assert window.currentId() == window.confirm_id
    assert window.confirmation.summary.text() == "Accession M-381"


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
