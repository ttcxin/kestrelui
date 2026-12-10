"""Paged print devices and command-line printer discovery."""

from copy import copy
from dataclasses import dataclass
from enum import IntEnum
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkstemp
import warnings

import skia

from kestrelui.core import QRectF

from .pagedpaint import QPageLayout, QPageSize, _SkiaPagedDevice, _make_pdf, _publish


def _cups(text, timeout=5):
    return subprocess.run(text, capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "LC_ALL": "C"}, timeout=timeout, check=False)


def _printer_list():
    command = shutil.which("lpstat") if os.name == "posix" else None
    if command is None:
        return []
    try:
        output = _cups([command, "-p", "-d"]).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []

    names = {}
    default = ""
    for line in output.splitlines():
        if line.startswith("printer "):
            parts = line.split(maxsplit=2)
            if len(parts) >= 2:
                names[parts[1]] = parts[1]
        elif line.startswith("system default destination:"):
            default = line.partition(":")[2].strip()
        elif line.lstrip().startswith("Description:") and names:
            names[next(reversed(names))] = line.partition(":")[2].strip()
    if default:
        names.setdefault(default, default)
    return [QPrinterInfo._from_queue(name, description, name == default)
            for name, description in names.items()]


class QPrinterInfo:
    """Describe a POSIX print queue reported by the optional lpstat command."""

    def __init__(self, printer=None):
        if isinstance(printer, QPrinterInfo):
            self._name, self._description, self._default = printer._name, printer._description, printer._default
        elif printer is not None:
            info = self.printerInfo(printer.printerName())
            self._name, self._description, self._default = info._name, info._description, info._default
        else:
            self._name = self._description = ""
            self._default = False

    @classmethod
    def _from_queue(cls, name, description, default):
        info = cls()
        info._name, info._description, info._default = name, description, default
        return info

    @staticmethod
    def availablePrinters():
        """Return the discovered queues in lpstat order."""
        return _printer_list()

    @staticmethod
    def availablePrinterNames():
        """Return the names of discovered queues."""
        return [info.printerName() for info in _printer_list()]

    @staticmethod
    def defaultPrinter():
        """Return the system default queue or a null descriptor."""
        return next((info for info in _printer_list() if info.isDefault()), QPrinterInfo())

    @staticmethod
    def defaultPrinterName():
        """Return the system default queue name, if known."""
        return QPrinterInfo.defaultPrinter().printerName()

    @staticmethod
    def printerInfo(printerName):
        """Look up a queue by name, returning a null descriptor when absent."""
        return next((info for info in _printer_list() if info.printerName() == printerName), QPrinterInfo())

    def printerName(self):
        """Return the queue name."""
        return self._name

    def description(self):
        """Return the queue description, using the name when lpstat omits it."""
        return self._description

    def isDefault(self):
        """Return whether this is the reported default queue."""
        return self._default

    def isNull(self):
        """Return whether this descriptor identifies a queue."""
        return not self._name

    def supportedPageSizes(self):
        """Return an empty list because lpstat queue status has no media capabilities."""
        return []


@dataclass
class _PrintSettings:
    filename: str = ""
    queue: str = ""
    copies: int = 1
    collate: bool = False
    title: str = ""
    creator: str = ""
    first: int = 0
    last: int = 0


def _native_command():
    if sys.platform == "win32" and hasattr(os, "startfile"):
        return "startfile", None
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        for name in ("lp", "lpr"):
            executable = shutil.which(name)
            if executable:
                return name, executable
    return None, None


@_publish
class QPrinter(_SkiaPagedDevice):
    """Paint paged output to a PDF file or submit it through the platform print command."""

    class PrinterMode(IntEnum):
        """Initial device resolution presets."""
        ScreenResolution, PrinterResolution, HighResolution = range(3)

    class OutputFormat(IntEnum):
        """Select platform submission or file output."""
        NativeFormat, PdfFormat = range(2)

    class ColorMode(IntEnum):
        """Choose color or monochrome output."""
        GrayScale, Color = range(2)

    class DuplexMode(IntEnum):
        """Choose single-sided, automatic, or edge-bound output."""
        DuplexNone, DuplexAuto, DuplexLongSide, DuplexShortSide = range(4)

    class PrintRange(IntEnum):
        """Select the subset an application should print."""
        AllPages, Selection, PageRange, CurrentPage = range(4)

    class PrinterState(IntEnum):
        """State of the local print job."""
        Idle, Active, Aborted, Error = range(4)

    class Unit(IntEnum):
        """Physical lengths and device pixels for paper and page rectangles."""
        Millimeter, Point, Inch, Pica, Didot, Cicero, DevicePixel = range(7)

    Orientation = QPageLayout.Orientation
    PaperSize = QPageSize.PageSizeId

    def __init__(self, printer=None, mode=PrinterMode.ScreenResolution):
        super().__init__()
        if isinstance(printer, QPrinterInfo):
            name = printer.printerName()
        else:
            name = QPrinterInfo.defaultPrinterName()
            if printer is not None:
                mode = printer
        self._resolution = (96, 300, 1200)[self.PrinterMode(mode)]
        self._settings = _PrintSettings(queue=name)
        self._format = self.NativeFormat
        self._range = self.AllPages
        self._color = self.Color
        self._duplex = self.DuplexNone
        self._status = self.Idle
        self._painter = self._stream = self._document = self._job_path = None
        self._gray_save = None
        self._preview_page = 0

    def outputFormat(self):
        """Return the selected output format."""
        return self._format

    def setOutputFormat(self, format):
        """Choose file output or platform submission for the next job."""
        if not type(self).paintingActive(self):
            self._format = self.OutputFormat(format)

    def outputFileName(self):
        """Return the configured output path, including any PDF fallback path."""
        return self._settings.filename

    def setOutputFileName(self, fileName):
        """Set the output path, selecting PDF automatically for a .pdf suffix."""
        if not type(self).paintingActive(self):
            self._settings.filename = os.fsdecode(fileName) if fileName else ""
            if self._settings.filename.lower().endswith(".pdf"):
                self._format = self.PdfFormat
            elif not self._settings.filename:
                self._format = self.NativeFormat

    def setFullPage(self, enabled):
        """Place the painter origin at the paper edge when enabled."""
        self._layout.setMode(QPageLayout.FullPageMode if enabled else QPageLayout.StandardMode)

    def fullPage(self):
        """Return whether painter coordinates cover the whole paper."""
        return self._layout.mode() == QPageLayout.FullPageMode

    def setOrientation(self, orientation):
        """Set the orientation through the legacy printer API."""
        type(self).setPageOrientation(self, orientation)

    def orientation(self):
        """Return the configured orientation."""
        return self._layout.orientation()

    def setPaperSize(self, size, unit=Unit.Point):
        """Choose a standard format or set custom physical dimensions."""
        if isinstance(size, self.PaperSize):
            type(self).setPageSize(self, QPageSize(size))
        else:
            type(self).setPageSize(self, QPageSize(size, QPageLayout.Unit(unit)))

    def paperSize(self, unit=None):
        """Return the paper ID or its physical size in the requested unit."""
        return self._layout.pageSize().id() if unit is None else type(self).paperRect(self, unit).size()

    def pageRect(self, unit=None):
        """Return the printable rectangle relative to the paper's top-left corner."""
        layout = self._active_layout or self._layout
        if unit is None:
            return layout.paintRectPixels(self._resolution)
        if unit == self.DevicePixel:
            return QRectF(layout.paintRectPixels(self._resolution))
        return layout.paintRect(QPageLayout.Unit(unit))

    def paperRect(self, unit=None):
        """Return the complete oriented sheet rectangle."""
        layout = self._active_layout or self._layout
        if unit is None:
            return layout.fullRectPixels(self._resolution)
        if unit == self.DevicePixel:
            return QRectF(layout.fullRectPixels(self._resolution))
        return layout.fullRect(QPageLayout.Unit(unit))

    def setPageMargins(self, *args, **kwargs):
        """Set margins with QMarginsF or the legacy four-edge and unit overload."""
        if len(args) == 5:
            from kestrelui.core import QMarginsF
            return super().setPageMargins(QMarginsF(*args[:4]), args[4])
        return super().setPageMargins(*args, **kwargs)

    def getPageMargins(self, unit):
        """Return left, top, right and bottom margins in physical units."""
        margins = self._layout.margins(QPageLayout.Unit(unit))
        return margins.left(), margins.top(), margins.right(), margins.bottom()

    def resolution(self):
        """Return painter units per inch."""
        return self._resolution

    def setResolution(self, dpi):
        """Set the drawing resolution before starting a job."""
        dpi = int(dpi)
        if dpi > 0 and not type(self).paintingActive(self):
            self._resolution = dpi

    def supportedResolutions(self):
        """Return the configured drawing resolution. Queue capabilities are unavailable."""
        return [self._resolution]

    def setCopyCount(self, count):
        """Request at least one copy for platform submission."""
        self._settings.copies = max(1, int(count))

    def copyCount(self):
        """Return the requested number of copies."""
        return self._settings.copies

    def setCollateCopies(self, enabled):
        """Request grouped copies for platform submission."""
        self._settings.collate = bool(enabled)

    def collateCopies(self):
        """Return whether copies should be grouped."""
        return self._settings.collate

    def setColorMode(self, mode):
        """Choose color or grayscale for subsequent pages."""
        self._color = self.ColorMode(mode)

    def colorMode(self):
        """Return the selected color mode."""
        return self._color

    def setDuplex(self, mode):
        """Select a duplex preference for platform submission."""
        self._duplex = self.DuplexMode(mode)

    def duplex(self):
        """Return the requested duplex mode."""
        return self._duplex

    def setFromTo(self, fromPage, toPage):
        """Set the inclusive one-based page bounds. Zero leaves a bound open."""
        self._settings.first = max(0, int(fromPage))
        self._settings.last = max(0, int(toPage))
        self._range = self.PageRange if type(self).fromPage(self) or type(self).toPage(self) else self.AllPages

    def fromPage(self):
        """Return the first requested page or zero."""
        return self._settings.first

    def toPage(self):
        """Return the last requested page or zero."""
        return self._settings.last

    def setPrintRange(self, range):
        """Set the range mode for applications that support it."""
        self._range = self.PrintRange(range)

    def printRange(self):
        """Return the selected range mode."""
        return self._range

    def setDocName(self, name):
        """Set the PDF title and platform job name."""
        self._settings.title = str(name)

    def docName(self):
        """Return the document title."""
        return self._settings.title

    def setCreator(self, name):
        """Set PDF creator metadata."""
        self._settings.creator = str(name)

    def creator(self):
        """Return the PDF creator metadata."""
        return self._settings.creator

    def setPrinterName(self, name):
        """Select a queue. An empty name selects file output."""
        if not type(self).paintingActive(self):
            self._settings.queue = str(name)
            self._format = self.NativeFormat if name else self.PdfFormat

    def printerName(self):
        """Return the selected queue name or an empty string for system routing."""
        return self._settings.queue

    def printerState(self):
        """Return the local job state."""
        return self._status

    def isValid(self):
        """Return whether a PDF backend or a platform print command is available."""
        return self._format == self.PdfFormat or _native_command()[0] is not None

    def _begin_paint(self):
        self._job_settings = copy(self._settings)
        self._job_duplex, self._job_color = self._duplex, self._color
        self._backend, self._command = _native_command() if self._format == self.NativeFormat else (None, None)
        if self._format == self.NativeFormat and self._backend is None:
            warnings.warn("Native printing is unavailable. Saving the print job as PDF.", RuntimeWarning, stacklevel=3)
            self._format = self.PdfFormat

        filename = self._settings.filename if self._backend is None else ""
        try:
            destination = Path(filename).absolute() if filename else None
            fd, name = mkstemp(prefix="kestrelui-print-", suffix=".pdf",
                                dir=destination.parent if destination else None)
            self._job_path = Path(name)
            os.close(fd)
            if filename and destination.is_dir():
                raise IsADirectoryError(filename)
            self._destination = destination
            self._stream = skia.FILEWStream(name)
            if not self._stream.isValid():
                raise OSError("Could not open print job PDF")
            self._document = _make_pdf(self._stream, type(self).docName(self), type(self).creator(self))
            canvas = self._begin_page()
        except (OSError, RuntimeError) as error:
            self._discard()
            self._status = self.Error
            warnings.warn(str(error), RuntimeWarning, stacklevel=3)
            return None
        self._status = self.Active
        return canvas

    def _make_page(self, page):
        canvas = self._document.beginPage(page.width(), page.height())
        self._apply_grayscale(canvas, page)
        return canvas

    def _apply_grayscale(self, canvas, page):
        if self._color == self.GrayScale:
            matrix = [.2126, .7152, .0722, 0, 0] * 3 + [0, 0, 0, 1, 0]
            paint = skia.Paint(ColorFilter=skia.ColorFilters.Matrix(matrix))
            self._gray_save = canvas.saveLayer(skia.Rect.MakeWH(page.width(), page.height()), paint)
            self._gray_canvas = canvas

    def _restore_grayscale(self):
        if self._gray_save is not None:
            self._gray_canvas.restoreToCount(self._gray_save)
            self._gray_save = self._gray_canvas = None

    def _finish_page(self):
        self._restore_grayscale()
        self._document.endPage()

    def abort(self):
        """Discard an active job before it reaches the platform spooler."""
        painter = self._painter() if self._painter is not None else None
        if painter is None or not painter.isActive():
            return False
        self._status = self.Aborted
        painter.end()
        return True

    def _discard(self):
        self._restore_grayscale()
        if self._document is not None:
            self._document.abort()
        self._document = self._stream = self._active_layout = self._painter = None
        if self._job_path is not None:
            self._job_path.unlink(missing_ok=True)
            self._job_path = None

    def _end_paint(self):
        if self._document is None:
            return
        if self._status == self.Aborted:
            self._discard()
            return
        path = self._job_path
        try:
            self._finish_page()
            self._document.close()
            self._stream.flush()
            self._document = self._stream = None
            if self._backend is not None:
                self._submit(path)
                if self._backend != "startfile":
                    path.unlink()
            elif self._destination is not None:
                path.replace(self._destination)
            else:
                self._settings.filename = str(path)
            self._status = self.Idle
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            self._settings.filename = str(path)
            self._status = self.Error
            warnings.warn(f"Printing failed: {error}. Job PDF: {path}", RuntimeWarning, stacklevel=3)
        finally:
            self._document = self._stream = self._active_layout = self._painter = self._job_path = None

    def _submit(self, path):
        if self._backend == "startfile":
            os.startfile(str(path), "print")
            return
        job = self._job_settings
        if self._backend == "lp":
            args = [self._command, "-n", str(job.copies)]
            if job.queue:
                args += ["-d", job.queue]
            if job.title:
                args += ["-t", job.title]
        else:
            args = [self._command, "-#", str(job.copies)]
            if job.queue:
                args += ["-P", job.queue]
            if job.title:
                args += ["-J", job.title]
        args += ["-o", f"Collate={'True' if job.collate else 'False'}"]
        sides = {self.DuplexNone: "one-sided", self.DuplexLongSide: "two-sided-long-edge",
                 self.DuplexShortSide: "two-sided-short-edge"}.get(self._job_duplex)
        if sides is not None:
            args += ["-o", f"sides={sides}"]
        if self._job_color == self.GrayScale:
            args += ["-o", "print-color-mode=monochrome"]
        result = _cups([*args, str(path)], timeout=30)
        if result.returncode:
            raise OSError(result.stderr.strip() or f"{self._backend} exited with status {result.returncode}")


class _RecordingPrinter(QPrinter):
    """A printer-shaped paint device that keeps one vector picture per sheet."""

    def __init__(self, printer):
        super().__init__(QPrinterInfo())
        self._settings = copy(printer._settings)
        self._settings.first = self._settings.last = 0
        self._format, self._color, self._duplex = printer._format, printer._color, printer._duplex
        self._layout = printer.pageLayout()
        self._resolution = printer.resolution()
        self.pages = []

    def _begin_paint(self):
        self.pages.clear()
        self._recorder = skia.PictureRecorder()
        canvas = self._begin_page()
        self._status = self.Active
        return canvas

    def _make_page(self, page):
        canvas = self._recorder.beginRecording(page.width(), page.height())
        self._apply_grayscale(canvas, page)
        return canvas

    def _finish_page(self):
        self._restore_grayscale()
        self.pages.append(self._recorder.finishRecordingAsPicture())

    def _end_paint(self):
        self._finish_page()
        self._recorder = self._painter = self._active_layout = None
        if self._status == self.Aborted:
            self.pages.clear()
        else:
            self._status = self.Idle
