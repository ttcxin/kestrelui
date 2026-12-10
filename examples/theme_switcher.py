"""Switch live between two original stylesheet themes and the Kestrel palettes."""

import argparse
from pathlib import Path

from kestrelui.QtCore import QDate, QDateTime, QTime, QTimer, Qt
from kestrelui.QtGui import QStandardItem, QStandardItemModel, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import (
    QAbstractScrollArea, QApplication, QCalendarWidget, QCheckBox, QColumnView, QComboBox,
    QDateEdit, QDateTimeEdit, QDial, QDockWidget, QDoubleSpinBox, QFormLayout, QGridLayout, QLabel,
    QLCDNumber, QLineEdit, QListWidget, QMainWindow, QMenu, QMenuBar, QProgressBar, QPushButton,
    QRadioButton, QRubberBand, QScrollBar, QSizeGrip, QSlider, QSpinBox,
    QSplitter, QTabBar, QTableWidget, QTableWidgetItem, QTabWidget, QToolBar, QToolBox,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

THEME_DIR = Path(__file__).resolve().with_name("themes")
THEMES = ("Kestrel Light", "Kestrel Dark", "Kestrel Midnight", "Paper")
SHEETS = {"Kestrel Midnight": "kestrel_midnight.qss", "Paper": "paper.qss"}


def theme_source(theme):
    """Read the selected sheet and make its bundled art paths independent of cwd."""
    name = SHEETS.get(theme)
    if name is None:
        return ""
    return (THEME_DIR / name).read_text(encoding="utf-8").replace("examples/themes/art/", f"{THEME_DIR}/art/")


def apply_theme(app, theme):
    """Apply a complete theme to both the showcase and its popup windows."""
    # These sheets intentionally reuse Kestrel's neutral roles for unstyled parts.
    palette = kestrelDarkPalette() if theme in ("Kestrel Dark", "Kestrel Midnight") else kestrelLightPalette()
    if app.palette() != palette:
        app.setPalette(palette)
    app.setStyleSheet(theme_source(theme))


def sample(label):
    """Construct a populated control for the showcase and screenshot gallery."""
    if label == "QCheckBox":
        widget = QCheckBox("Synchronize")
        widget.setTristate(True)
        widget.setChecked(True)
        return widget
    if label == "QRadioButton":
        widget = QRadioButton("Automatic")
        widget.setChecked(True)
        return widget
    if label == "QLineEdit":
        return QLineEdit("Maple")
    if label.startswith("QComboBox"):
        widget = QComboBox()
        widget.addItems(["Maple", "Alder", "Juniper"])
        widget.setEditable(label.endswith("editable"))
        return widget
    if label in ("QSpinBox", "QDoubleSpinBox"):
        widget = QSpinBox() if label == "QSpinBox" else QDoubleSpinBox()
        widget.setRange(0, 100)
        widget.setValue(24)
        return widget
    if label == "QDateTimeEdit":
        widget = QDateTimeEdit(QDateTime(QDate(2026, 6, 18), QTime(10, 30)))
        widget.setDisplayFormat("MMM d, yyyy HH:mm")
        return widget
    if label == "QDateEdit":
        widget = QDateEdit(QDate(2026, 6, 18))
        widget.setDisplayFormat("MMM d, yyyy")
        widget.setCalendarPopup(True)
        return widget
    if label.startswith(("QSlider", "QScrollBar")):
        orientation = Qt.Vertical if label.endswith("vertical") else Qt.Horizontal
        widget = QSlider(orientation) if label.startswith("QSlider") else QScrollBar(orientation)
        widget.setRange(0, 100)
        widget.setValue(42)
        widget.setPageStep(20)
        if isinstance(widget, QSlider):
            widget.setTickPosition(widget.TicksBelow)
        return widget
    if label == "QProgressBar":
        widget = QProgressBar()
        widget.setValue(64)
        return widget
    if label == "QDial":
        widget = QDial()
        widget.setValue(55)
        widget.setNotchesVisible(True)
        return widget
    if label == "QLCDNumber":
        widget = QLCDNumber(5)
        widget.display(123.4)
        return widget
    if label == "QRubberBand":
        host = QWidget()
        band = QRubberBand(QRubberBand.Rectangle, host)
        band.setGeometry(12, 7, 68, 18)
        band.show()
        host.setMinimumSize(88, 32)
        return host
    if label == "QTabWidget":
        widget = QTabWidget()
        widget.setTabsClosable(True)
        for name in ("Overview", "Activity", "Files"):
            widget.addTab(QLabel(f"{name} content"), name)
        widget.tabCloseRequested.connect(widget.removeTab)
        return widget
    if label == "QTabBar":
        widget = QTabBar()
        widget.setTabsClosable(True)
        for name in ("Overview", "Activity", "Files", "Archive"):
            widget.addTab(name)
        widget.tabCloseRequested.connect(widget.removeTab)
        return widget
    if label == "QListView":
        widget = QListWidget()
        widget.setAlternatingRowColors(True)
        widget.addItems(["Mercury", "Venus", "Earth", "Mars"])
        widget.item(2).setCheckState(Qt.Checked)
        widget.setCurrentRow(1)
        return widget
    if label == "QTreeView":
        widget = QTreeWidget()
        widget.setHeaderLabels(["Folders"])
        root = QTreeWidgetItem(widget, ["Documents"])
        QTreeWidgetItem(root, ["Reports"])
        QTreeWidgetItem(root, ["Notes"])
        QTreeWidgetItem(widget, ["Archive"])
        root.setExpanded(True)
        return widget
    if label in ("QTableView", "QHeaderView"):
        widget = QTableWidget(4, 3)
        widget.setHorizontalHeaderLabels(["City", "Code", "Year"])
        for row, data in enumerate((("Boston", "BOS", "1630"), ("Portland", "PDX", "1845"),
                                    ("Seattle", "SEA", "1851"), ("Austin", "AUS", "1839"))):
            for column, value in enumerate(data):
                widget.setItem(row, column, QTableWidgetItem(value))
        widget.setAlternatingRowColors(True)
        widget.setSortingEnabled(True)
        return widget
    if label == "QColumnView":
        widget = QColumnView()
        model = QStandardItemModel(widget)
        root = QStandardItem("Workspace")
        root.appendRow(QStandardItem("Notes"))
        model.appendRow(root)
        model.appendRow(QStandardItem("Archive"))
        widget.setModel(model)
        widget.setCurrentIndex(root.index())
        return widget
    if label in ("QMenu", "QMenuBar", "QPushButton", "QToolButton"):
        if label == "QMenu":
            return sample_menu()
        if label == "QMenuBar":
            widget = QMenuBar()
            widget.addMenu(sample_menu(widget))
            widget.addAction("&Help")
            return widget
        if label == "QPushButton":
            widget = QPushButton("Options")
        else:
            widget = QToolButton()
            widget.setObjectName("themeArrow")
            widget.setArrowType(Qt.RightArrow)
            widget.setPopupMode(widget.MenuButtonPopup)
        widget.setMenu(sample_menu(widget))
        return widget
    if label == "QToolBar":
        widget = QToolBar("Edit")
        widget.addAction("New")
        widget.addSeparator()
        widget.addAction("Save")
        widget.addAction("Print")
        return widget
    if label == "QDockWidget":
        return inspector()
    if label == "QToolBox":
        widget = QToolBox()
        widget.addItem(QLabel("Connection settings"), "Network")
        widget.addItem(QLabel("Privacy settings"), "Privacy")
        return widget
    if label == "QCalendarWidget":
        return QCalendarWidget()
    if label == "QSizeGrip":
        return QSizeGrip(QWidget())
    if label == "QSplitter":
        widget = QSplitter()
        widget.addWidget(QLabel("Source"))
        widget.addWidget(QLabel("Preview"))
        return widget
    if label == "QAbstractScrollArea":
        widget = QAbstractScrollArea()
        widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        widget.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        return widget
    raise ValueError(f"Unknown showcase control {label}")


def sample_menu(parent=None):
    """Create a menu with check, separator, disabled, and submenu rows."""
    menu = QMenu("&File", parent)
    menu.setTearOffEnabled(True)
    menu.addAction("&Open")
    pinned = menu.addAction("&Pinned")
    pinned.setCheckable(True)
    pinned.setChecked(True)
    menu.addSeparator()
    more = menu.addMenu("Recent")
    more.addAction("Meeting notes")
    menu.addAction("Unavailable").setEnabled(False)
    return menu


def inspector():
    """Create a dock with editable properties for a sample component."""
    dock = QDockWidget("Inspector")
    panel = QWidget()
    panel.setMinimumWidth(248)
    column = QVBoxLayout(panel)
    column.setContentsMargins(16, 16, 16, 16)
    form = QFormLayout()
    form.addRow("&Name", QLineEdit("Maple"))
    for label, value in (("&Width", 320), ("&Height", 180)):
        field = QSpinBox()
        field.setRange(1, 4096)
        field.setValue(value)
        field.setSuffix(" px")
        form.addRow(label, field)
    visible = QCheckBox()
    visible.setChecked(True)
    form.addRow("&Visible", visible)
    colour = QComboBox()
    colour.addItems(["Indigo", "Moss", "Slate"])
    form.addRow("&Colour", colour)
    column.addLayout(form)
    column.addStretch()
    dock.setWidget(panel)
    return dock


def build_showcase(app, theme="Kestrel Midnight"):
    """Build the widget showcase and connect its live theme selector."""
    window = QMainWindow()
    window.setWindowTitle("Kestrel theme showcase")
    window.menuBar().addMenu(sample_menu(window.menuBar()))
    window.menuBar().addAction("&View")
    window.addToolBar(sample("QToolBar"))

    outer = QWidget()
    outer.setObjectName("themeShowcase")
    column = QVBoxLayout(outer)
    selector = QComboBox()
    selector.addItems(THEMES)
    selector.setCurrentText(theme)
    column.addWidget(QLabel("Theme"))
    column.addWidget(selector)

    tabs = QTabWidget()
    pages = {
        "Inputs": (
            ("QCheckBox", "QRadioButton", "QComboBox", "QComboBox editable"),
            ("QSpinBox", "QDoubleSpinBox", "QDateEdit", "QDateTimeEdit"),
            ("QPushButton", "QToolButton", "QSlider", "QLCDNumber"),
            ("QLineEdit", "QProgressBar", "QScrollBar", "QDial"),
        ),
        "Views": (
            ("QListView", "QTreeView"), ("QTableView", "QColumnView"),
        ),
        "Ranges": (
            ("QProgressBar", "QScrollBar", "QDial"),
            ("QSlider vertical", "QScrollBar vertical", "QAbstractScrollArea"),
        ),
        "Containers": (
            ("QTabBar", "QTabWidget", "QToolBox"),
            ("QCalendarWidget", "QSplitter", "QRubberBand"),
        ),
    }
    for page, rows in pages.items():
        panel = QWidget()
        grid = QGridLayout(panel)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(24 if page == "Inputs" else 8)
        for row, names in enumerate(rows):
            for col, name in enumerate(names):
                box = QWidget()
                layout = QVBoxLayout(box)
                layout.setContentsMargins(0, 0, 0, 0)
                layout.setSpacing(8)
                layout.addWidget(QLabel(name[1:]))
                layout.addWidget(sample(name), 0 if page == "Inputs" else 1)
                grid.addWidget(box, row, col)
                if page == "Inputs":
                    layout.addStretch()
                    grid.setColumnStretch(col, 1)
        if page == "Inputs":
            grid.setRowStretch(len(rows), 1)
        tabs.addTab(panel, page)
    column.addWidget(tabs, 1)
    window.setCentralWidget(outer)
    window.addDockWidget(Qt.RightDockWidgetArea, sample("QDockWidget"))
    window.statusBar().showMessage("Stylesheet controls")
    selector.currentTextChanged.connect(lambda name: apply_theme(app, name))
    apply_theme(app, theme)
    window.resize(1100, 668)
    return window, selector


def main():
    """Run the showcase, with an optional finite frame count for automation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=THEMES, default="Kestrel Midnight")
    parser.add_argument("--frames", type=int, default=0)
    args = parser.parse_args()
    if args.frames < 0:
        parser.error("--frames must be nonnegative")
    app = QApplication([])
    window, selector = build_showcase(app, args.theme)
    window.show()
    if args.frames:
        count = 0
        timer = QTimer(window)

        def paint():
            nonlocal count
            count += 1
            if count == max(1, args.frames // 2):
                selector.setCurrentIndex((selector.currentIndex() + 1) % len(THEMES))
            window.repaint()
            if count >= args.frames:
                app.quit()

        timer.timeout.connect(paint)
        timer.start(16)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
