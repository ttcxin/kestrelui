"""Try the Kite accordion, shortcut and font inputs, utility overlays, and dialogs."""

import argparse

from kiteui.QtCore import QRect, Qt, QTimer
from kiteui.QtGui import QFont, QKeySequence, QPainter, QPalette, QPixmap
from kiteui.QtWidgets import (
    QApplication, QCommandLinkButton, QErrorMessage, QFocusFrame, QFontComboBox,
    QKeySequenceEdit, QLabel, QLCDNumber, QLineEdit, QListWidget, QMenu, QProgressDialog,
    QPushButton, QSplashScreen, QSystemTrayIcon, QToolBox,
    QVBoxLayout, QWhatsThis, QWidget, QWizard, QWizardPage,
)


def build_wizard(parent=None):
    """Create a three-page wizard with a required report name."""
    wizard = QWizard(parent)
    wizard.setWindowTitle("Export report")
    wizard.setStepPanelVisible(True)
    wizard.setOption(QWizard.NoBackButtonOnStartPage)
    for title, subtitle in (
        ("Name", "Name the report before choosing its typeface."),
        ("Typeface", "Choose a family for headings in the report."),
        ("Export", "Finish to save your report settings."),
    ):
        page = QWizardPage()
        page.setTitle(title)
        page.setSubTitle(subtitle)
        column = QVBoxLayout(page)
        if title == "Name":
            editor = QLineEdit()
            editor.setPlaceholderText("Report name")
            page.registerField("reportName*", editor)
            column.addWidget(editor)
        elif title == "Typeface":
            picker = QFontComboBox()
            column.addWidget(picker)
            page.registerField("reportFamily", picker, "currentFont", picker.currentFontChanged)
        else:
            label = QLabel("Your report settings are ready.")
            column.addWidget(label)
        column.addStretch()
        wizard.addPage(page)
    return wizard


def splash_pixmap(palette, dpr=1.0):
    """Draw a theme-aware startup image in the window's device scale."""
    image = QPixmap(round(360 * dpr), round(128 * dpr))
    image.setDevicePixelRatio(dpr)
    image.fill(palette.color(QPalette.Base))
    with QPainter(image) as painter:
        painter.fillRect(QRect(0, 0, 360, 4), palette.color(QPalette.Highlight))
        font = QFont()
        font.setPixelSize(24)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(palette.color(QPalette.WindowText))
        painter.drawText(QRect(20, 16, 320, 58), Qt.AlignVCenter, "Widgets tour")
    return image


class WidgetsTour(QToolBox):
    """Group the controls by the interactions the user can try."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kite widgets tour")
        self.resize(530, 470)

        column = self._section("Dialogs")
        wizard = QCommandLinkButton("Run wizard", "Name a report and choose its typeface")
        wizard.clicked.connect(self._wizard)
        column.addWidget(wizard)
        task = QPushButton("Long task")
        task.clicked.connect(self._long_task)
        column.addWidget(task)
        error = QPushButton("Show error")
        error.clicked.connect(self._show_error)
        column.addWidget(error)
        splash = QPushButton("Show splash")
        splash.clicked.connect(self._show_splash)
        column.addWidget(splash)
        column.addStretch()
        self._error = QErrorMessage(self)
        self._error.setWindowTitle("Report export")

        column = self._section("Inputs and displays")
        column.addWidget(QLabel("Shortcut"))
        shortcut = QKeySequenceEdit(QKeySequence("Ctrl+Shift+K"))
        shortcut.setWhatsThis("<b>Keyboard shortcut</b><p>Press one or more key combinations to record them.</p>")
        column.addWidget(shortcut)
        column.addWidget(QLabel("Typeface"))
        column.addWidget(QFontComboBox())
        lcd = QLCDNumber(5)
        lcd.display(12.5)
        column.addWidget(lcd)
        column.addStretch()

        column = self._section("Selection and context help")
        view = QListWidget()
        view.addItems(["Annual report", "Meeting notes", "Source data"])
        view.setSelectionMode(view.ExtendedSelection)
        view.setWhatsThis("<b>Select reports</b><p>Drag from empty space to select several rows.</p>")
        column.addWidget(view, 1)
        help_button = QPushButton("What's This?")
        action = QWhatsThis.createAction(self)
        help_button.clicked.connect(action.trigger)
        column.addWidget(help_button)
        self._focus_frame = QFocusFrame()
        self._focus_frame.setWidget(help_button)

        column = self._section("Desktop")
        desktop = QApplication.desktop()
        work = desktop.availableGeometry()
        column.addWidget(QLabel(f"{desktop.screenCount()} screen(s) · {work.width()} × {work.height()} work area"))
        self._tray = QSystemTrayIcon(self)
        self._tray.setToolTip("Widgets tour")
        self._tray.setContextMenu(QMenu(self))
        self._tray.show()
        available = "available" if self._tray.isSystemTrayAvailable() else "unavailable on this backend"
        column.addWidget(QLabel(f"System tray {available}"))
        column.addStretch()

    def _section(self, title):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.addItem(page, title)
        return layout

    def _wizard(self):
        wizard = build_wizard(self)
        wizard.setAttribute(Qt.WA_DeleteOnClose)
        wizard.exec()

    def _long_task(self):
        dialog = QProgressDialog("Preparing report files…", "Cancel", 0, 100, self)
        dialog.setMinimumDuration(0)
        dialog.setWindowTitle("Long task")
        timer = QTimer(dialog)

        def step():
            value = dialog.value() + 2
            dialog.setValue(value)
            if value >= dialog.maximum():
                timer.stop()
                dialog.deleteLater()

        def stop():
            timer.stop()
            dialog.deleteLater()

        dialog.canceled.connect(stop)
        dialog.setValue(0)
        timer.timeout.connect(step)
        timer.start(45)

    def _show_error(self):
        self._error.showMessage("The destination folder is read-only.", "export")

    def _show_splash(self):
        splash = QSplashScreen(splash_pixmap(self.palette(), self.devicePixelRatio()))
        splash.setAttribute(Qt.WA_DeleteOnClose)
        splash.show()
        splash.showMessage("Loading preview…", Qt.AlignBottom | Qt.AlignRight,
                           self.palette().color(QPalette.PlaceholderText))
        QTimer.singleShot(1100, splash.close)


def main():
    """Run the tour interactively or quit after a headless frame budget."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=0)
    options = parser.parse_args()
    if options.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    tour = WidgetsTour()
    tour.show()
    if options.frames:
        timer = QTimer(tour)
        remaining = options.frames

        def frame():
            nonlocal remaining
            tour.repaint()
            remaining -= 1
            if remaining == 0:
                app.quit()

        timer.timeout.connect(frame)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
