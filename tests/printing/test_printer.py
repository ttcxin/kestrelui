"""Geometry, PDF output, spool command handling, and device lifecycle."""

import os
from pathlib import Path
import re
import subprocess

import pytest

from kestrelui.QtCore import QMarginsF, QRect, QRectF, QSizeF, Qt
from kestrelui.QtGui import QPageLayout, QPageSize, QPagedPaintDevice, QPainter, QTextDocument
from kestrelui.QtPrintSupport import QPrinter, QPrinterInfo
from kestrelui.gui import printer as backend


FORMATS = [
    (QPrinter.A4, (595, 842)), (QPrinter.Letter, (612, 792)), (QPrinter.Legal, (612, 1008)),
    (QPrinter.A5, (420, 595)), (QPrinter.A3, (842, 1191)), (QPrinter.A6, (298, 420)),
    (QPrinter.B5, (499, 709)), (QPrinter.Tabloid, (792, 1224)),
    (QPrinter.JisB5, (516, 729)), (QPrinter.Executive, (540, 720)),
]


def media_boxes(path):
    data = path.read_bytes()
    assert data.startswith(b"%PDF-")
    boxes = re.findall(rb"/MediaBox\s*\[0 0 ([0-9.]+) ([0-9.]+)\]", data)
    assert len(boxes) == len(re.findall(rb"/Type\s*/Page\b", data))
    return [tuple(map(float, box)) for box in boxes]


@pytest.fixture
def printer(monkeypatch):
    monkeypatch.setenv("PATH", "")
    return QPrinter()


@pytest.mark.parametrize("format,points", FORMATS)
@pytest.mark.parametrize("orientation", list(QPrinter.Orientation))
@pytest.mark.parametrize("mode,dpi", [(QPrinter.ScreenResolution, 96), (QPrinter.PrinterResolution, 300),
                                      (QPrinter.HighResolution, 1200)])
@pytest.mark.parametrize("full_page", [False, True])
def test_standard_page_device_geometry(monkeypatch, format, points, orientation, mode, dpi, full_page):
    monkeypatch.setenv("PATH", "")
    printer = QPrinter(mode)
    assert isinstance(printer, QPagedPaintDevice)
    assert printer.resolution() == dpi
    assert printer.supportedResolutions() == [dpi]
    assert printer.setPageSize(QPageSize(format))
    printer.setOrientation(orientation)
    assert printer.setPageMargins(QMarginsF(12, 16, 24, 32), QPrinter.Point)
    printer.setFullPage(full_page)
    assert printer.fullPage() == full_page
    width, height = points if orientation == QPrinter.Portrait else points[::-1]
    paper = QRectF(0, 0, width, height)
    assert printer.paperRect(QPrinter.Point).getRect() == pytest.approx(paper.getRect(), abs=.6)
    box = paper if full_page else paper.adjusted(12, 16, -24, -32)
    assert printer.pageRect(QPrinter.Point).getRect() == pytest.approx(box.getRect(), abs=.6)
    assert printer.paperSize() == format
    assert printer.orientation() == orientation
    assert printer.width() == printer.pageRect().width()
    assert printer.height() == printer.pageRect().height()


@pytest.mark.parametrize("unit,inch", [
    (QPrinter.Millimeter, 25.4), (QPrinter.Point, 72), (QPrinter.Inch, 1),
    (QPrinter.Pica, 6), (QPrinter.Didot, 25.4 / .376065),
    (QPrinter.Cicero, 25.4 / 4.51278), (QPrinter.DevicePixel, None),
])
@pytest.mark.parametrize("orientation", list(QPrinter.Orientation))
@pytest.mark.parametrize("dpi", [72, 96, 600])
@pytest.mark.parametrize("full_page", [False, True])
def test_custom_rect_units_and_legacy_margins(printer, unit, inch, orientation, dpi, full_page):
    printer.setResolution(dpi)
    printer.setPaperSize(QSizeF(4.25, 7.125), QPrinter.Inch)
    assert printer.paperSize() == QPrinter.Custom
    printer.setPageOrientation(orientation)
    assert printer.setPageMargins(.25, .5, .75, 1., QPrinter.Inch)
    assert printer.getPageMargins(QPrinter.Inch) == pytest.approx((.25, .5, .75, 1.))
    printer.setFullPage(full_page)
    w, h = (4.25, 7.125) if orientation == QPrinter.Portrait else (7.125, 4.25)
    expected = (0, 0, w, h) if full_page else (.25, .5, w - 1, h - 1.5)
    factor = dpi if inch is None else inch
    assert printer.pageRect(unit).getRect() == pytest.approx(
        tuple(coord * factor for coord in expected), abs=1 if inch is None else .03
    )
    assert printer.paperRect(unit).getRect() == pytest.approx(
        (0, 0, w * factor, h * factor), abs=.5 if inch is None else .01
    )


def test_exact_a4_mm_and_layout_copy(printer):
    printer.setPageMargins(QMarginsF(15, 15, 15, 15), QPrinter.Millimeter)
    assert printer.pageRect(QPrinter.Millimeter) == QRectF(15, 15, 180, 267)
    layout = printer.pageLayout()
    layout.setOrientation(QPageLayout.Landscape)
    assert printer.pageLayout().orientation() == QPageLayout.Portrait
    assert not printer.setPageMargins(QMarginsF(-1, 0, 0, 0))
    assert not printer.setPageLayout(QPageLayout())
    assert printer.setPageLayout(layout)
    assert printer.pageRect(QPrinter.Millimeter) == QRectF(15, 15, 267, 180)


@pytest.mark.parametrize("from_to,count", [
    ((0, 0), 3), ((2, 3), 2), ((3, 3), 1), ((1, 2), 2),
    ((0, 1), 1), ((3, 0), 1), ((4, 5), 0), ((3, 2), 0),
])
@pytest.mark.parametrize("dpi", [72, 96, 300])
@pytest.mark.parametrize("orientation", list(QPrinter.Orientation))
def test_document_pdf_pagination_on_a4(printer, tmp_path, from_to, count, dpi, orientation):
    path = tmp_path / "document.pdf"
    printer.setResolution(dpi)
    printer.setPageOrientation(orientation)
    printer.setPageMargins(QMarginsF(15, 15, 15, 15), QPrinter.Millimeter)
    printer.setOutputFileName(path)
    printer.setFromTo(*from_to)
    lines = 150 if orientation == QPrinter.Portrait else 95
    document = QTextDocument("\n".join(f"Line {index}" for index in range(lines)))
    document.setTextWidth(180)
    document.print_(printer)
    assert document.textWidth() == 180
    assert (printer.fromPage(), printer.toPage()) == from_to
    assert printer.printerState() == printer.Idle
    if not count:
        assert not path.exists()
    else:
        size = (595, 842) if orientation == QPrinter.Portrait else (842, 595)
        assert media_boxes(path) == [size] * count
        assert b"/ToUnicode" in path.read_bytes()


@pytest.mark.parametrize("dpi", [72, 96, 300])
@pytest.mark.parametrize("op", ["new_page", "abort"])
@pytest.mark.parametrize("color", list(QPrinter.ColorMode))
def test_paged_painter_state_and_atomic_destination(printer, tmp_path, dpi, op, color):
    path = tmp_path / "output.pdf"
    path.write_bytes(b"previous output")
    printer.setOutputFileName(path)
    printer.setResolution(dpi)
    printer.setDocName("Invoice")
    printer.setCreator("Kestrel print test")
    printer.setColorMode(color)
    assert not printer.newPage() and not printer.abort()
    with QPainter(printer) as paint:
        assert printer.printerState() == printer.Active and printer.paintingActive()
        assert not QPainter().begin(printer)
        paint.translate(12, 15)
        paint.save()
        paint.translate(3, 4)
        paint.fillRect(QRectF(8, 8, 20, 20), Qt.red)
        printer.setResolution(600)
        printer.setOutputFileName(tmp_path / "wrong.pdf")
        assert printer.resolution() == dpi and printer.outputFileName() == str(path)
        printer.setPageSize(QPageSize(QPageSize.Letter))
        assert printer.paperRect(QPrinter.Point).width() == pytest.approx(595, abs=.5)
        if op == "abort":
            assert printer.abort()
            assert not paint.isActive()
        else:
            assert printer.newPage()
            assert paint.worldTransform().dx() == 15
            assert paint.viewport() == QRect(0, 0, printer.width(), printer.height())
            paint.restore()
            assert paint.worldTransform().dx() == 12
            paint.fillRect(QRect(1, 1, 20, 20), Qt.blue)
    assert not printer.paintingActive()
    if op == "abort":
        assert path.read_bytes() == b"previous output"
        assert printer.printerState() == printer.Aborted
        assert sorted(tmp_path.iterdir()) == [path]
        with QPainter(printer):
            pass
        assert media_boxes(path) == [(612, 792)]
    else:
        assert printer.printerState() == printer.Idle
        assert media_boxes(path) == [(595, 842), (612, 792)]
        assert b"Invoice" in path.read_bytes()
        assert b"Kestrel print test" in path.read_bytes()


@pytest.mark.parametrize("with_path", [False, True])
def test_native_missing_command_falls_back_with_warning(printer, monkeypatch, tmp_path, with_path):
    monkeypatch.setattr(backend, "mkstemp", lambda **kwargs: _temp_in(tmp_path, kwargs))
    if with_path:
        printer.setOutputFileName(tmp_path / "existing.pdf")
        printer.setOutputFormat(printer.NativeFormat)
    assert printer.outputFormat() == printer.NativeFormat
    with pytest.warns(RuntimeWarning, match="Native printing.*PDF"):
        with QPainter(printer) as painter:
            assert painter.isActive()
            painter.drawText(10, 20, "Local output")
    assert printer.outputFormat() == printer.PdfFormat
    destination = Path(printer.outputFileName())
    assert destination.parent == tmp_path
    assert media_boxes(destination) == [(595, 842)]


def _temp_in(directory, kwargs):
    from tempfile import mkstemp

    return mkstemp(**{**kwargs, "dir": directory})


def put_command(directory, name, body):
    path = directory / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)


@pytest.mark.skipif(os.name != "posix", reason="Spool shell fixture uses POSIX shell")
@pytest.mark.parametrize("command,copy_flag,queue_flag", [("lp", "-n", "-d"), ("lpr", "-#", "-P")])
@pytest.mark.parametrize("copies,collate", [(1, False), (2, True), (5, False)])
def test_native_spool_uses_argument_vector(tmp_path, monkeypatch, command, copy_flag, queue_flag, copies, collate):
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("CAPTURE", str(tmp_path / "capture"))
    put_command(tmp_path, command, """
for argument do
  printf '%s\n' "$argument" >> "$CAPTURE"
  submitted=$argument
done
test -s "$submitted"
""")
    printer = QPrinter()
    printer.setPrinterName("Design floor")
    printer.setDocName("Quote ; local only")
    printer.setCopyCount(copies)
    printer.setCollateCopies(collate)
    printer.setColorMode(printer.GrayScale)
    printer.setDuplex(printer.DuplexShortSide)
    QTextDocument("Queue output").print_(printer)
    argv = (tmp_path / "capture").read_text().splitlines()
    assert argv[argv.index(copy_flag) + 1] == str(copies)
    assert argv[argv.index(queue_flag) + 1] == "Design floor"
    assert "Quote ; local only" in argv
    assert f"Collate={'True' if collate else 'False'}" in argv
    assert "sides=two-sided-short-edge" in argv
    assert "print-color-mode=monochrome" in argv
    assert argv[-1].endswith(".pdf") and not Path(argv[-1]).exists()
    assert printer.printerState() == printer.Idle


def test_windows_dispatch_keeps_file_for_associated_application(printer, monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(backend, "_native_command", lambda: ("startfile", None))
    monkeypatch.setattr(backend.os, "startfile", lambda *args: called.append(args), raising=False)
    monkeypatch.setattr(backend, "mkstemp", lambda **kwargs: _temp_in(tmp_path, kwargs))
    QTextDocument("Windows print verb").print_(printer)
    assert len(called) == 1
    filename, verb = called[0]
    assert verb == "print"
    assert media_boxes(Path(filename)) == [(595, 842)]
    assert printer.printerState() == printer.Idle


def test_submission_failure_retains_pdf_for_recovery(printer, monkeypatch, tmp_path):
    monkeypatch.setattr(backend, "_native_command", lambda: ("lp", "lp"))
    monkeypatch.setattr(backend, "_cups", lambda args, timeout: subprocess.CompletedProcess(args, 1, "", "Queue busy"))
    monkeypatch.setattr(backend, "mkstemp", lambda **kwargs: _temp_in(tmp_path, kwargs))
    with pytest.warns(RuntimeWarning, match="Queue busy"):
        QTextDocument("Preserve me").print_(printer)
    assert printer.printerState() == printer.Error
    assert media_boxes(Path(printer.outputFileName())) == [(595, 842)]


def test_unwritable_destination_can_be_retried(printer, tmp_path):
    printer.setOutputFileName(tmp_path / "missing" / "output.pdf")
    with pytest.warns(RuntimeWarning):
        assert not QPainter().begin(printer)
    assert printer.printerState() == printer.Error
    assert not printer.paintingActive()
    path = tmp_path / "fine.pdf"
    printer.setOutputFileName(path)
    QTextDocument("Retry").print_(printer)
    assert printer.printerState() == printer.Idle
    assert media_boxes(path) == [(595, 842)]


@pytest.mark.parametrize("output,expected,default", [
    ("", [], ""),
    ("no system default destination\n", [], ""),
    ("printer lab is idle.\n", ["lab"], ""),
    ("printer lab is idle.\nprinter office disabled.\nsystem default destination: office\n",
     ["lab", "office"], "office"),
    ("system default destination: lab\n", ["lab"], "lab"),
    ("printer lab is idle.\n\tDescription: Main Lab\nsystem default destination: lab\n", ["lab"], "lab"),
])
def test_lpstat_queue_parsing(tmp_path, monkeypatch, output, expected, default):
    monkeypatch.setenv("PATH", str(tmp_path))
    (tmp_path / "lpstat").touch(mode=0o755)
    monkeypatch.setattr(backend, "_cups", lambda args: subprocess.CompletedProcess(args, 0, output, ""))
    printers = QPrinterInfo.availablePrinters()
    assert [q.printerName() for q in printers] == QPrinterInfo.availablePrinterNames() == expected
    assert QPrinterInfo.defaultPrinterName() == default
    assert QPrinterInfo.defaultPrinter().isNull() == (not default)
    assert QPrinter().printerName() == default
    for info in printers:
        assert info.supportedPageSizes() == []
        assert info.isDefault() == (info.printerName() == default)
        assert QPrinter(info).printerName() == info.printerName()
        assert info.description() == ("Main Lab" if "Description" in output else info.printerName())


def test_missing_lpstat_is_empty(monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert QPrinterInfo.availablePrinters() == []
    assert QPrinterInfo.defaultPrinter().isNull()


def test_print_reuses_paginated_draw_contents_and_restores_settings(printer, tmp_path):
    class PagedDocument(QTextDocument):
        def __init__(self):
            super().__init__("Paginated layout")
            self._page_size = QSizeF(125, 240)
            self.painted = []

        def pageSize(self):
            return QSizeF(self._page_size)

        def setPageSize(self, size):
            self._page_size = QSizeF(size)

        def pageCount(self):
            return 3

        def drawContents(self, painter, rect):
            self.painted.append((self.pageSize(), QRectF(rect)))
            painter.drawText(8, rect.y() + 20, "Repeated header")

    path = tmp_path / "paginated.pdf"
    printer.setOutputFileName(path)
    printer.setFromTo(2, 3)
    source = PagedDocument()
    original = source.pageSize()
    source.print_(printer)
    assert source.pageSize() == original and not source.signalsBlocked()
    assert not source.documentLayout().signalsBlocked()
    assert media_boxes(path) == [(595, 842)] * 2
    assert len(source.painted) == 2
    for page, (size, clip) in enumerate(source.painted, 1):
        assert size == QSizeF(printer.width(), printer.height())
        assert clip == QRectF(0, page * size.height(), size.width(), size.height())
