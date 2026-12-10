"""Kestrel dialogs for configuring printers and page layout."""

from enum import IntFlag
from pathlib import Path

from kestrelui.core._dispatch import _class_method, _signal
from kestrelui.core import QObject, QMarginsF, QRectF, QSize, Signal
from kestrelui.gui import QKeySequence, QPageLayout, QPageSize, QPainter, QPrinter, QPrinterInfo
from kestrelui.gui.pagedpaint import _publish
from kestrelui.gui.printer import _native_command

from .checkbox import QCheckBox
from .combobox import QComboBox
from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .filedialog import QFileDialog
from .label import QLabel
from .layout import QFormLayout, QGridLayout, QHBoxLayout, QVBoxLayout
from .shortcut import QShortcut
from .spinbox import QDoubleSpinBox, QSpinBox
from .style import QStyleOption
from .style.kestrel._print import PRINT_SHEET, draw_margins
from .widget import QWidget


def _printer_parent(printer, parent):
    if isinstance(printer, QWidget):
        parent, printer = printer, None
    return (QPrinter() if printer is None else printer), parent


def _combo(name, parent, entries):
    combo = QComboBox(parent)
    combo.setObjectName(name)
    for title, value in entries:
        combo.addItem(title, value)
    return combo


def _select(combo, value):
    combo.setCurrentIndex(max(0, combo.findData(value)))


def _dialog_buttons(dialog, label):
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, parent=dialog)
    buttons.setObjectName("buttonBox")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    accept = buttons.button(QDialogButtonBox.Ok)
    accept.setText(label)
    accept.setDefault(True)
    return buttons, accept


def _save_pdf(parent, printer):
    suggested = printer.outputFileName() or (printer.docName() or "document") + ".pdf"
    filename, _ = QFileDialog.getSaveFileName(parent, "Save as PDF", suggested, "PDF (*.pdf)")
    if filename and not Path(filename).suffix:
        filename += ".pdf"
    return filename


class _PageControls(QObject):
    changed = Signal()

    def __init__(self, page_layout, form, parent):
        super().__init__(parent)
        self._original = QPageLayout(page_layout)
        self.size_combo = _combo("pageSizeCombo", parent, ())
        self.orientation = _combo("orientationCombo", parent, (
            ("Portrait", QPageLayout.Portrait), ("Landscape", QPageLayout.Landscape)))
        form.addRow("Paper si&ze", self.size_combo)
        form.addRow("&Orientation", self.orientation)
        self._margin_box = QWidget(parent)
        margin_grid = QGridLayout(self._margin_box)
        self.edges = []
        for index, (label, name) in enumerate((("Left", "leftMargin"), ("Top", "topMargin"),
                                              ("Right", "rightMargin"), ("Bottom", "bottomMargin"))):
            spin = QDoubleSpinBox(self._margin_box)
            spin.setObjectName(name)
            spin.setDecimals(0)
            spin.setSingleStep(1)
            spin.setRange(0, 9999)
            spin.setSuffix(" mm")
            spin.setValue(0)
            caption = QLabel(label, self._margin_box)
            caption.setBuddy(spin)
            margin_grid.addWidget(caption, index // 2, (index % 2) * 2)
            margin_grid.addWidget(spin, index // 2, (index % 2) * 2 + 1)
            self.edges.append(spin)
            spin.valueChanged.connect(self._notify_change)
        self._paper_label = form.labelForField(self.size_combo)
        margin_grid.setContentsMargins(0, 0, 0, 0)
        form.addRow("Margins", self._margin_box)
        self._margin_label = form.labelForField(self._margin_box)
        type(self).load(self, page_layout)
        self.size_combo.currentIndexChanged.connect(self._notify_change)
        self.orientation.currentIndexChanged.connect(self._notify_change)

    def _notify_change(self):
        _signal(self, "changed").emit()

    def load(self, layout):
        self._original = QPageLayout(layout)
        old = type(self).blockSignals(self, True)
        try:
            current = layout.pageSize()
            formats = [QPageSize(identifier) for identifier in QPageSize.PageSizeId
                       if identifier != QPageSize.Custom]
            if current.id() == QPageSize.Custom:
                formats.insert(0, current)
            self.size_combo.clear()
            for page in formats:
                self.size_combo.addItem(page.name(), page)
            _select(self.size_combo, current)
            _select(self.orientation, layout.orientation())
            margins = layout.margins(QPageLayout.Millimeter)
            values = margins.left(), margins.top(), margins.right(), margins.bottom()
            for spin, value in zip(self.edges, values):
                spin.setValue(value)
            self._original_mm = values
            self._initial_margins = tuple(spin.value() for spin in self.edges)
        finally:
            type(self).blockSignals(self, old)
        _signal(self, "changed").emit()

    def show_paper_settings(self, visible):
        for control in (self.size_combo, self._paper_label, self._margin_box, self._margin_label):
            control.setVisible(visible)

    def page_layout(self):
        page = self.size_combo.currentData()
        if page is None:
            return None
        layout = QPageLayout(self._original)
        layout.setPageSize(page)
        layout.setOrientation(self.orientation.currentData())
        values = tuple(spin.value() for spin in self.edges)
        if self._initial_margins != values:
            # Only convert edited fields to the new whole-millimetre values.
            units = layout.units()
            layout.setUnits(QPageLayout.Millimeter)
            margins = QMarginsF(*(original if initial == value else value
                                  for original, initial, value in
                                  zip(self._original_mm, self._initial_margins, values)))
            if not layout.setMargins(margins):
                return None
            layout.setUnits(units)
        elif not layout.setMargins(self._original.margins()):
            return None
        paint = layout.paintRect()
        return layout if paint.width() > 0 and paint.height() > 0 else None


@_publish
class QAbstractPrintDialog(QDialog):
    """Base dialog with a printer, page bounds and print option flags."""

    class PrintDialogOption(IntFlag):
        """Control which print settings are available."""
        PrintToFile = 0x01
        PrintSelection = 0x02
        PrintPageRange = 0x04
        PrintShowPageSize = 0x08
        PrintCollateCopies = 0x10
        PrintCurrentPage = 0x40
        None_ = 0

    PrintDialogOptions = PrintDialogOption
    locals().update(PrintDialogOption.__members__)
    PrintRange = QPrinter.PrintRange

    def __init__(self, printer=None, parent=None):
        self._printer, parent = _printer_parent(printer, parent)
        super().__init__(parent)
        self._options = self.PrintDialogOption(0)
        self._min_page, self._max_page = 1, 2**31 - 1
        self._first, self._last = self._printer.fromPage(), self._printer.toPage()
        self._range = self._printer.printRange()

    def printer(self):
        """Return the printer configured by the dialog."""
        return self._printer

    def options(self):
        """Return the enabled print dialog options."""
        return self._options

    def setOptions(self, options):
        """Replace the dialog's option flags."""
        self._options = self.PrintDialogOptions(options)
        self._sync_options()

    def setOption(self, option, on=True):
        """Enable or disable one print option."""
        type(self).setOptions(self, self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether all the supplied option flags are enabled."""
        return self._options & option == option

    def minPage(self):
        """Return the lowest selectable page number."""
        return self._min_page

    def maxPage(self):
        """Return the highest selectable page number."""
        return self._max_page

    def setMinMax(self, minimum, maximum):
        """Constrain selectable page numbers and enable the page range option."""
        self._min_page = max(1, int(minimum))
        self._max_page = max(self._min_page, int(maximum))
        type(self).setOption(self, self.PrintPageRange)

    def setFromTo(self, first, last):
        """Set initial one-based page bounds without committing to the printer."""
        self._first, self._last = max(0, int(first)), max(0, int(last))
        type(self).setPrintRange(self, self.PageRange if self._first or self._last else self.AllPages)

    def fromPage(self):
        """Return the first page bound or zero."""
        return self._first if type(self).printRange(self) == self.PageRange else 0

    def toPage(self):
        """Return the last page bound or zero."""
        return self._last if type(self).printRange(self) == self.PageRange else 0

    def setPrintRange(self, range):
        """Select the print range in the dialog."""
        self._range = self.PrintRange(range)
        self._sync_options()

    def printRange(self):
        """Return the range selected in the dialog."""
        return self._range

    def _sync_options(self):
        pass


class QPrintDialog(QAbstractPrintDialog):
    """Choose a printer or PDF and commit the selected settings on acceptance."""

    accepted = Signal([QPrinter], [])
    _PDF = object()

    def __init__(self, printer=None, parent=None):
        super().__init__(printer, parent)
        type(self).setWindowTitle(self, "Print")
        printer = type(self).printer(self)
        self._accept_connection = None
        self._picking_file = False

        self._destination = _combo("printerCombo", self, ())
        self._copies = QSpinBox(self)
        self._copies.setObjectName("copiesSpin")
        self._copies.setRange(1, 9999)
        self._collate = QCheckBox("Co&llate", self)
        self._collate.setObjectName("collateCheck")
        copy_row = QHBoxLayout()
        copy_row.addWidget(self._copies)
        copy_row.addWidget(self._collate)
        copy_row.addStretch()

        self._range_combo = _combo("rangeCombo", self, ())
        self._from, self._to = QSpinBox(self), QSpinBox(self)
        self._from.setObjectName("fromPageSpin")
        self._to.setObjectName("toPageSpin")
        self._bounds = QWidget(self)
        bounds = QHBoxLayout(self._bounds)
        bounds.setContentsMargins(0, 0, 0, 0)
        bounds.addWidget(self._from)
        to_label = QLabel("&to", self._bounds)
        to_label.setBuddy(self._to)
        bounds.addWidget(to_label)
        bounds.addWidget(self._to)
        bounds.addStretch()
        from_shortcut = QShortcut(QKeySequence.mnemonic("&From"), self._from)
        from_shortcut.activated.connect(self._from.setFocus)

        self._color = _combo("colorCombo", self, (("Color", QPrinter.Color), ("Grayscale", QPrinter.GrayScale)))
        self._duplex = _combo("duplexCombo", self, (
            ("One-sided", QPrinter.DuplexNone), ("Printer default", QPrinter.DuplexAuto),
            ("Two-sided, long edge", QPrinter.DuplexLongSide), ("Two-sided, short edge", QPrinter.DuplexShortSide)))

        root = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("&Printer", self._destination)
        form.addRow("&Copies", copy_row)
        form.labelForField(copy_row).setBuddy(self._copies)
        form.addRow("Page &range", self._range_combo)
        self._bounds_label = QLabel("", self)
        form.addRow(self._bounds_label, self._bounds)
        self._page = _PageControls(printer.pageLayout(), form, self)
        form.addRow("C&olor mode", self._color)
        form.addRow("&Duplex", self._duplex)
        root.addLayout(form)
        self._message = QLabel("", self)
        self._message.setWordWrap(True)
        root.addWidget(self._message)
        buttons, self._accept_button = _dialog_buttons(self, "&Print")
        root.addWidget(buttons)

        self._queues = [info.printerName() for info in QPrinterInfo.availablePrinters()]
        if printer.printerName() and printer.printerName() not in self._queues:
            self._queues.insert(0, printer.printerName())
        if not self._queues and _native_command()[0] is not None:
            self._queues.append("")
        self._options = self.PrintDialogOptions(sum(self.PrintDialogOption))
        self._load_printer()
        self._range_combo.currentIndexChanged.connect(self._range_changed)
        self._from.valueChanged.connect(self._bounds_changed)
        self._to.valueChanged.connect(self._bounds_changed)
        self._copies.valueChanged.connect(self._update_actions)
        self._destination.currentIndexChanged.connect(self._update_actions)
        self._page.changed.connect(self._update_actions)
        self._sync_options()

    def _load_printer(self):
        printer = type(self).printer(self)
        self._copies.setValue(printer.copyCount())
        self._collate.setChecked(printer.collateCopies())
        _select(self._color, printer.colorMode())
        _select(self._duplex, printer.duplex())

    def _sync_options(self):
        printer = type(self).printer(self)
        chosen = self._destination.currentData()
        if chosen is None:
            chosen = self._PDF if printer.outputFormat() == QPrinter.PdfFormat else printer.printerName()
        for combo in (self._destination, self._range_combo):
            combo.blockSignals(True)
            combo.clear()
        for name in self._queues:
            self._destination.addItem(name or "System default printer", name)
        if type(self).testOption(self, self.PrintToFile):
            self._destination.addItem("Save as PDF", self._PDF)
        _select(self._destination, chosen)
        self._range_combo.addItem("All pages", self.AllPages)
        for label, value, flag in (("Pages", self.PageRange, self.PrintPageRange),
                                   ("Selection", self.Selection, self.PrintSelection),
                                   ("Current page", self.CurrentPage, self.PrintCurrentPage)):
            if type(self).testOption(self, flag):
                self._range_combo.addItem(label, value)
        _select(self._range_combo, self._range)
        for combo in (self._destination, self._range_combo):
            combo.blockSignals(False)
        for spin, value in ((self._from, self._first), (self._to, self._last)):
            spin.blockSignals(True)
            spin.setRange(self._min_page, self._max_page)
            spin.setValue(value or self._min_page)
            spin.blockSignals(False)
        self._collate.setVisible(type(self).testOption(self, self.PrintCollateCopies))
        range_visible = type(self).testOption(self, self.PrintPageRange)
        self._bounds.setVisible(range_visible)
        self._bounds_label.setVisible(range_visible)
        self._page.show_paper_settings(type(self).testOption(self, self.PrintShowPageSize))
        self._update_actions()

    def printRange(self):
        """Return the currently visible print range."""
        return self._range_combo.currentData()

    def _range_changed(self):
        self._range = type(self).printRange(self)
        self._update_actions()

    def _bounds_changed(self):
        self._first, self._last = self._from.value(), self._to.value()
        self._update_actions()

    def _update_actions(self):
        ranged = type(self).printRange(self) == self.PageRange
        self._bounds.setEnabled(ranged)
        self._collate.setEnabled(self._copies.value() > 1)
        self._duplex.setEnabled(self._destination.currentData() is not self._PDF)
        message = ""
        if self._destination.currentIndex() < 0:
            message = "No printer is available."
        elif ranged and self._from.value() > self._to.value():
            message = "The last page must be at or after the first page."
        elif self._page.page_layout() is None:
            message = "The margins must leave room on the paper."
        self._message.setText(message)
        self._message.setVisible(bool(message))
        self._accept_button.setEnabled(not message)

    def open(self, slot=None):
        """Show asynchronously and optionally connect a one-use accepted handler."""
        if slot is not None and not type(self).isVisible(self):
            if self._accept_connection is not None:
                _signal(self, "accepted").disconnect(self._accept_connection)
            self._accept_connection = _signal(self, "accepted").connect(slot)
        super().open()

    def done(self, result):
        """Commit valid options for Accepted and close with the requested result."""
        if self._completing or self._picking_file:
            return
        if result == self.Accepted:
            self._update_actions()
            if not self._accept_button.isEnabled() or type(self).printer(self).paintingActive():
                return
            page_layout = self._page.page_layout()
            destination = self._destination.currentData()
            filename = ""
            if destination is self._PDF:
                self._picking_file = True
                try:
                    filename = _save_pdf(self, type(self).printer(self))
                finally:
                    self._picking_file = False
                if not filename:
                    return
            printer = type(self).printer(self)
            printer.setOutputFileName(filename)
            if destination is self._PDF:
                printer.setPrinterName("")
                printer.setOutputFormat(QPrinter.PdfFormat)
            else:
                printer.setPrinterName(destination)
                printer.setOutputFormat(QPrinter.NativeFormat)
            printer.setPageLayout(page_layout)
            printer.setCopyCount(self._copies.value())
            if type(self).testOption(self, self.PrintCollateCopies):
                printer.setCollateCopies(self._collate.isChecked())
            printer.setColorMode(self._color.currentData())
            printer.setDuplex(self._duplex.currentData())
            if type(self).printRange(self) == self.PageRange:
                printer.setFromTo(self._from.value(), self._to.value())
            else:
                printer.setFromTo(0, 0)
            printer.setPrintRange(type(self).printRange(self))
        try:
            super().done(result)
        finally:
            if self._accept_connection is not None and not self._deleted:
                _signal(self, "accepted").disconnect(self._accept_connection)
                self._accept_connection = None

    def _emit_accepted(self):
        QDialog.accepted.__get__(self).emit()
        if not self._deleted:
            _signal(self, 'accepted')[()].emit()
        if not self._deleted:
            _signal(self, "accepted").emit(type(self).printer(self))


class _SetupPreview(QWidget):
    def __init__(self, controls, parent):
        super().__init__(parent)
        self._controls = controls
        type(self).setMinimumSize(self, 148, 160)
        controls.changed.connect(_class_method(self, "update"))

    def sizeHint(self):
        return QSize(176, 204)

    def paintEvent(self, event):
        layout = self._controls.page_layout()
        if layout is None:
            return
        full = layout.fullRect()
        scale = min((type(self).width(self) - 16) / full.width(), (type(self).height(self) - 16) / full.height())
        width, height = round(full.width() * scale), round(full.height() * scale)
        rect = QRectF((type(self).width(self) - width) // 2, (type(self).height(self) - height) // 2, width, height)
        option = QStyleOption()
        option.initFrom(self)
        option.rect = rect
        with QPainter(self) as painter:
            type(self).style(self).drawControl(PRINT_SHEET, option, painter, self)
            paint = layout.paintRect()
            if paint != full:
                margins = QRectF(rect.x() + paint.x() * scale, rect.y() + paint.y() * scale,
                                 paint.width() * scale, paint.height() * scale)
                draw_margins(painter, margins, option.palette)


class QPageSetupDialog(QDialog):
    """Adjust the page layout using a live preview of the sheet and margins."""

    def __init__(self, printer=None, parent=None):
        self._printer, parent = _printer_parent(printer, parent)
        super().__init__(parent)
        type(self).setWindowTitle(self, "Page Setup")
        fields = QWidget(self)
        form = QFormLayout(fields)
        form.setContentsMargins(0, 0, 0, 0)
        self._page = _PageControls(self._printer.pageLayout(), form, fields)
        self._preview = _SetupPreview(self._page, self)
        self._preview.setObjectName("pageSetupPreview")

        layout = QVBoxLayout(self)
        body = QHBoxLayout()
        body.addWidget(fields, 1)
        body.addWidget(self._preview)
        layout.addLayout(body)
        self._message = QLabel("The margins must leave room on the paper.", self)
        layout.addWidget(self._message)
        buttons, self._accept_button = _dialog_buttons(self, "OK")
        layout.addWidget(buttons)
        self._page.changed.connect(self._update_actions)
        self._update_actions()

    def printer(self):
        """Return the associated printer."""
        return self._printer

    def _update_actions(self):
        valid = self._page.page_layout() is not None
        self._message.setVisible(not valid)
        self._accept_button.setEnabled(valid)

    def done(self, result):
        """Apply the edited page layout on Accepted and finish the dialog."""
        if not self._completing and result == self.Accepted:
            page_layout = self._page.page_layout()
            if page_layout is None or not self._printer.setPageLayout(page_layout):
                return
        super().done(result)
