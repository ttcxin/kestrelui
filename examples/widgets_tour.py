"""Try the Kestrel accordion, shortcut and font inputs, utility overlays, and dialogs."""

import argparse

from kestrelui.QtCore import QDate, QRect, Qt, QTimer
from kestrelui.QtGui import QFont, QKeySequence, QPainter, QPalette, QPixmap
from kestrelui.QtWidgets import (
    QApplication, QCalendarWidget, QCheckBox, QComboBox, QCommandLinkButton,
    QErrorMessage, QFocusFrame, QFontComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QKeySequenceEdit, QLabel, QLCDNumber, QLineEdit, QListWidget, QMenu,
    QProgressBar, QProgressDialog, QPushButton, QSpinBox, QSplashScreen, QSystemTrayIcon,
    QTableWidget, QTableWidgetItem, QToolBox,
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


def _report_inputs(page):
    columns = QHBoxLayout()
    columns.setSpacing(16)
    page.addLayout(columns, 1)
    left = QVBoxLayout()
    right = QVBoxLayout()
    columns.addLayout(left, 3)
    columns.addLayout(right, 2)

    settings = QGroupBox("Report settings")
    form = QFormLayout(settings)
    form.addRow("&Name", QLineEdit("Quarterly field report"))
    formats = QComboBox()
    formats.addItems(["PDF document", "Web page", "Plain text"])
    form.addRow("&Format", formats)
    shortcut = QKeySequenceEdit(QKeySequence("Ctrl+Shift+K"))
    shortcut.setWhatsThis("<b>Keyboard shortcut</b><p>Press one or more key combinations to record them.</p>")
    form.addRow("&Shortcut", shortcut)
    typeface = QFontComboBox()
    typeface.setCurrentFont(QFont("DejaVu Sans"))
    form.addRow("&Typeface", typeface)
    copies = QSpinBox()
    copies.setRange(1, 25)
    copies.setValue(3)
    form.addRow("&Copies", copies)
    cover = QCheckBox("Include a cover page")
    cover.setChecked(True)
    form.addRow("", cover)
    left.addWidget(settings)

    queue = QGroupBox("Export queue")
    table_layout = QVBoxLayout(queue)
    table_layout.setContentsMargins(12, 12, 12, 12)
    files = (
        ("Survey overview", "PDF", "Ready"),
        ("Observations", "PDF", "Ready"),
        ("Location index", "CSV", "Ready"),
        ("Weather log", "CSV", "Ready"),
        ("Photographs", "ZIP", "Preparing"),
        ("Raw measurements", "CSV", "Queued"),
    )
    table = QTableWidget(len(files), 3)
    table.setHorizontalHeaderLabels(["File", "Type", "Status"])
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    table.verticalHeader().setDefaultSectionSize(24)
    table.verticalHeader().hide()
    table.setMinimumHeight(177)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(table.SelectRows)
    for row, values in enumerate(files):
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(value))
    table.setCurrentCell(4, 0)
    table_layout.addWidget(table)
    left.addWidget(queue, 1)

    schedule = QGroupBox("Export date")
    calendar_layout = QVBoxLayout(schedule)
    calendar = QCalendarWidget()
    calendar.setSelectedDate(QDate(2026, 6, 18))
    calendar_layout.addWidget(calendar)
    right.addWidget(schedule, 1)

    status = QGroupBox("Export progress")
    status_layout = QVBoxLayout(status)
    status_layout.addWidget(QLabel("Estimated time remaining (minutes)"))
    lcd = QLCDNumber(5)
    lcd.setMinimumHeight(52)
    lcd.display(12.5)
    status_layout.addWidget(lcd)
    progress = QProgressBar()
    progress.setRange(0, len(files))
    progress.setValue(4)
    progress.setFormat("%v of %m files ready")
    status_layout.addWidget(progress)
    right.addWidget(status)


class WidgetsTour(QToolBox):
    """Group the controls by the interactions the user can try."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kestrel widgets tour")
        self.resize(1080, 680)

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

        _report_inputs(self._section("Inputs and displays"))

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
        self.setCurrentIndex(1)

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
