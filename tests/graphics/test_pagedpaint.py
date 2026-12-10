"""Physical page sizes and independently paged vector output."""

from io import BytesIO
import re

import pytest

from kestrelui.QtCore import QMarginsF, QRect, QRectF, QSize, QSizeF
from kestrelui.QtGui import QPageLayout, QPageSize, QPagedPaintDevice, QPainter, QPainterPath, QPdfWriter

# Published page-size IDs and rounded PostScript dimensions.
FORMATS = [
    ("A4", 0, 595, 842), ("B5", 1, 499, 709), ("Letter", 2, 612, 792),
    ("Legal", 3, 612, 1008), ("Executive", 4, 540, 720), ("A0", 5, 2384, 3370),
    ("A1", 6, 1684, 2384), ("A2", 7, 1191, 1684), ("A3", 8, 842, 1191),
    ("A5", 9, 420, 595), ("A6", 10, 298, 420), ("A7", 11, 210, 298),
    ("A8", 12, 147, 210), ("Tabloid", 29, 792, 1224), ("Ledger", 28, 1224, 792),
    ("JisB5", 43, 516, 729), ("AnsiC", 49, 1224, 1584),
]


@pytest.mark.parametrize("name,number,width,height", FORMATS)
def test_standard_page_dimensions(name, number, width, height):
    identifier = getattr(QPageSize, name)
    assert identifier == number == QPageSize.PageSizeId[name]
    size = QPageSize(identifier)
    assert size.id() == identifier
    assert size.name()
    assert size.key()
    assert size.sizePoints() == QSize(width, height)
    assert size.rectPoints() == QRect(0, 0, width, height)
    assert QPageSize(size.sizePoints(), matchPolicy=QPageSize.ExactMatch).isEquivalentTo(size)
    assert QPageSize(size) == size


@pytest.mark.parametrize("name,number,width,height", FORMATS[:10])
@pytest.mark.parametrize("orientation", [QPageLayout.Portrait, QPageLayout.Landscape])
@pytest.mark.parametrize("mode", [QPageLayout.StandardMode, QPageLayout.FullPageMode])
def test_layout_paint_rect_of_standard_sizes(name, number, width, height, orientation, mode):
    page = QPageSize(QPageSize.PageSizeId(number))
    margins = QMarginsF(8, 13, 17, 19)
    layout = QPageLayout(page, orientation, margins, QPageLayout.Point)
    layout.setMode(mode)
    if orientation == QPageLayout.Landscape:
        width, height = height, width
    full = QRect(0, 0, width, height)
    assert layout.fullRectPoints() == full
    expected = full.adjusted(8, 13, -17, -19) if mode == QPageLayout.StandardMode else full
    assert layout.paintRect() == QRectF(expected)
    assert layout.paintRectPoints() == expected
    assert layout.paintRectPixels(72) == expected
    assert layout.pageSize().name() == name
    assert QPageLayout(layout) == layout


@pytest.mark.parametrize("unit,factor", [
    (QPageSize.Millimeter, 72 / 25.4), (QPageSize.Point, 1), (QPageSize.Inch, 72),
    (QPageSize.Pica, 12), (QPageSize.Didot, 72 / 25.4 * .376065),
    (QPageSize.Cicero, 72 / 25.4 * 4.51278),
])
@pytest.mark.parametrize("dpi", [72, 96, 300])
def test_custom_pages_and_margin_units(unit, factor, dpi):
    page = QPageSize(QSizeF(127.5 / factor, 141.75 / factor), unit, "Ticket", QPageSize.ExactMatch)
    assert page.id() == QPageSize.Custom
    assert page.definitionUnits() == unit
    assert page.name() == "Ticket"
    assert page.key().startswith("Custom.")
    assert page.sizePixels(dpi) == QSize(int(127.5*dpi/72 + .5), int(141.75*dpi/72 + .5))
    layout = QPageLayout(page, QPageLayout.Portrait, QMarginsF(9/factor, 12/factor, 6/factor, 3/factor), unit)
    layout.setUnits(QPageLayout.Point)
    assert layout.margins() == QMarginsF(9, 12, 6, 3) or layout.paintRectPoints() == QRect(9, 12, 113, 127)
    assert layout.fullRect(QPageLayout.Point) == QRectF(0, 0, 127.5, 141.75)
    assert layout.paintRect(QPageLayout.Point).width() == pytest.approx(112.5)


@pytest.mark.parametrize("edge,Min,Max", [("Left", 10, 70), ("Right", 30, 90),
                                           ("Top", 20, 60), ("Bottom", 40, 80)])
@pytest.mark.parametrize("mode", [QPageLayout.StandardMode, QPageLayout.FullPageMode])
def test_margins_enforce_each_opposite_minimum(edge, Min, Max, mode):
    minima = QMarginsF(10, 20, 30, 40)
    page = QPageSize(QSize(100, 100), matchPolicy=QPageSize.ExactMatch)
    layout = QPageLayout(page, QPageLayout.Portrait, minima, QPageLayout.Point, minima)
    layout.setMode(mode)
    setter = getattr(layout, "set" + edge + "Margin")
    assert setter(Min)
    assert setter(Max)
    full = mode == QPageLayout.FullPageMode
    assert setter(Max + 1) == full
    assert setter(Min - 1) == full
    assert layout.minimumMargins() == minima


@pytest.mark.parametrize("resolution", [72, 96, 300, 1200])
@pytest.mark.parametrize("as_file", [False, True])
def test_pdf_pages_keep_font_resources_and_physical_size(tmp_path, resolution, as_file):
    destination = tmp_path / "example.pdf" if as_file else BytesIO()
    writer = QPdfWriter(destination)
    assert isinstance(writer, QPagedPaintDevice)
    writer.setResolution(resolution)
    writer.setPageSize(QPageSize(QPageSize.A4))
    assert writer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Point)
    writer.setTitle("Two graphics pages")
    writer.setCreator("KestrelUI test")
    assert not writer.newPage()
    path = QPainterPath()
    path.moveTo(2, 10)
    path.cubicTo(12, 24, 30, 21, 40, 46)
    with QPainter(writer) as painter:
        painter.drawText(30, 50, "First diagram")
        painter.drawPath(path)
        assert writer.newPage()
        painter.drawText(40, 70, "Second diagram")
        painter.drawPath(path)
    result = destination.read_bytes() if as_file else destination.getvalue()
    assert result.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", result)) == 2
    sizes = re.findall(rb"/MediaBox\s*\[0 0 ([0-9.]+) ([0-9.]+)\]", result)
    assert len(sizes) == 2
    assert all(tuple(map(float, pair)) == pytest.approx((595, 842), abs=1) for pair in sizes)
    assert re.search(rb"/Font\s*<<", result)
    assert b"/ToUnicode" in result
    assert b"Two graphics pages" in result
    assert b"KestrelUI test" in result


def test_new_pdf_page_accepts_another_layout_and_preserves_painter_state():
    output = BytesIO()
    writer = QPdfWriter(output)
    writer.setResolution(72)
    with QPainter(writer) as painter:
        painter.translate(31, 32)
        painter.save()
        painter.translate(1, 2)
        writer.setPageSize(QPageSize(QPageSize.Letter))
        writer.setPageOrientation(QPageLayout.Landscape)
        assert writer.newPage()
        assert painter.worldTransform().dx() == 32
        painter.restore()
        assert painter.worldTransform().dx() == 31
        painter.drawText(10, 30, "Letter page")
    assert b"/MediaBox [0 0 595 842]" in output.getvalue()
    assert b"/MediaBox [0 0 792 612]" in output.getvalue()


def test_pdf_painter_creation_fails_on_unwritable_destination(tmp_path):
    writer = QPdfWriter(tmp_path / "missing" / "page.pdf")
    painter = QPainter()
    assert not painter.begin(writer)
    assert not writer.paintingActive()
