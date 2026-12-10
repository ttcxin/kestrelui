"""Page geometry and vector PDF output backed by Skia."""

from dataclasses import dataclass
from enum import IntEnum
from math import floor, isfinite
from os import PathLike, fsdecode
from weakref import ref

import skia

from kestrelui.core import QObject as _QObject, QMarginsF, QRect, QRectF, QSize, QSizeF

from .font import QFont
from .paintdevice import QPaintDevice


class _Unit(IntEnum):
    """Units accepted for physical page geometry."""

    Millimeter, Point, Inch, Pica, Didot, Cicero = range(6)


_POINTS = (72 / 25.4, 1, 72, 12, 72 / 25.4 * .376065, 72 / 25.4 * 4.51278)


def _rounded(value):
    return floor(value + .5)


def _publish(cls):
    for member in tuple(vars(cls).values()):
        if isinstance(member, type) and issubclass(member, IntEnum):
            for name, value in member.__members__.items():
                setattr(cls, name, value)
    return cls


@_publish
class QPageSize:
    """Store the physical dimensions and identity of a page format."""

    Unit = _Unit

    class PageSizeId(IntEnum):
        """IDs for supported ISO, JIS, and North American formats."""

        (A4, B5, Letter, Legal, Executive, A0, A1, A2, A3, A5, A6, A7, A8, A9,
         B0, B1, B10, B2, B3, B4, B6, B7, B8, B9, C5E, Comm10E, DLE, Folio,
         Ledger, Tabloid, Custom, A10) = range(32)
        (JisB0, JisB1, JisB2, JisB3, JisB4, JisB5, JisB6, JisB7, JisB8, JisB9,
         JisB10, AnsiC, AnsiD, AnsiE) = range(38, 52)
        AnsiA = Letter
        AnsiB = Ledger
        A3Extra = 32
        A4Extra = 33
        A4Plus = 34
        A4Small = 35
        A5Extra = 36
        ArchA = 57
        ArchB = 58
        ArchC = 59
        ArchD = 60
        ArchE = 61
        B5Extra = 37
        DoublePostcard = 78
        Envelope10 = 25
        Envelope11 = 97
        Envelope12 = 98
        Envelope14 = 99
        Envelope9 = 96
        EnvelopeB4 = 85
        EnvelopeB5 = 86
        EnvelopeB6 = 87
        EnvelopeC0 = 88
        EnvelopeC1 = 89
        EnvelopeC2 = 90
        EnvelopeC3 = 91
        EnvelopeC4 = 92
        EnvelopeC5 = 24
        EnvelopeC6 = 93
        EnvelopeC65 = 94
        EnvelopeC7 = 95
        EnvelopeChou3 = 102
        EnvelopeChou4 = 103
        EnvelopeDL = 26
        EnvelopeInvite = 104
        EnvelopeItalian = 105
        EnvelopeKaku2 = 106
        EnvelopeKaku3 = 107
        EnvelopeMonarch = 100
        EnvelopePersonal = 101
        EnvelopePrc1 = 108
        EnvelopePrc10 = 117
        EnvelopePrc2 = 109
        EnvelopePrc3 = 110
        EnvelopePrc4 = 111
        EnvelopePrc5 = 112
        EnvelopePrc6 = 113
        EnvelopePrc7 = 114
        EnvelopePrc8 = 115
        EnvelopePrc9 = 116
        EnvelopeYou4 = 118
        ExecutiveStandard = 71
        FanFoldGerman = 83
        FanFoldGermanLegal = 84
        FanFoldUS = 82
        Imperial10x11 = 66
        Imperial10x13 = 67
        Imperial10x14 = 68
        Imperial12x11 = 69
        Imperial15x11 = 70
        Imperial7x9 = 62
        Imperial8x10 = 63
        Imperial9x11 = 64
        Imperial9x12 = 65
        LastPageSize = 118
        LegalExtra = 52
        LetterExtra = 53
        LetterPlus = 54
        LetterSmall = 55
        NPageSize = 118
        NPaperSize = 118
        Note = 72
        Postcard = 77
        Prc16K = 79
        Prc32K = 80
        Prc32KBig = 81
        Quarto = 73
        Statement = 74
        SuperA = 75
        SuperB = 76
        TabloidExtra = 56

    class SizeMatchPolicy(IntEnum):
        """Control matching custom dimensions against standard formats."""

        FuzzyMatch, FuzzyOrientationMatch, ExactMatch = range(3)

    def __init__(self, size=None, units=_Unit.Point, name="", matchPolicy=SizeMatchPolicy.FuzzyMatch):
        self._id = self.Custom
        self._units = self.Point
        self._size = QSizeF()
        self._name = self._key = ""
        if isinstance(size, QPageSize):
            self.__dict__.update(size.__dict__)
        elif isinstance(size, (QSize, QSizeF)):
            if isinstance(size, QSize):
                if isinstance(units, str):
                    if not isinstance(name, str):
                        matchPolicy = name
                    name = units
                units = self.Point
            self._units = self.Unit(units)
            self._size = QSizeF(size)
            if self.isValid():
                self._id = _match_size(self._size, self._units, matchPolicy)
                if self._id != self.Custom:
                    self._set_standard(self._id)
                else:
                    self._key = f"Custom.{size.width():g}x{size.height():g}{_SUFFIX[self._units]}"
                    self._name = f"Custom ({size.width():g} x {size.height():g})"
                if name:
                    self._name = str(name)
        elif size is not None:
            self._set_standard(self.PageSizeId(size))

    def _set_standard(self, page_id):
        entry = _FORMATS.get(page_id)
        if entry is not None:
            width, height, self._units, self._key, self._name = entry
            self._id, self._size = page_id, QSizeF(width, height)

    def isValid(self):
        """Return whether the format specifies a finite, nonempty size."""
        return all(isfinite(value) and value > 0 for value in (self._size.width(), self._size.height()))

    def id(self, *args):
        """Return this format's ID, or match physical dimensions to an ID."""
        if isinstance(self, QPageSize):
            return self._id
        size = self
        if isinstance(size, QSize):
            return _match_size(size, QPageSize.Point, args[0] if args else QPageSize.FuzzyMatch)
        return _match_size(size, args[0], args[1] if len(args) > 1 else QPageSize.FuzzyMatch)

    def name(self):
        """Return the display name of this page or the supplied standard ID."""
        return self._name if isinstance(self, QPageSize) else QPageSize(self)._name

    def key(self):
        """Return the format's PostScript key."""
        return self._key if isinstance(self, QPageSize) else QPageSize(self)._key

    def definitionSize(self):
        """Return the original dimensions in definitionUnits()."""
        return QSizeF(self._size) if isinstance(self, QPageSize) else QPageSize(self).definitionSize()

    def definitionUnits(self):
        """Return the unit used to define the dimensions."""
        return self._units if isinstance(self, QPageSize) else QPageSize(self).definitionUnits()

    def size(self, units):
        """Return the dimensions in the requested units."""
        if not isinstance(self, QPageSize):
            return QPageSize(self).size(units)
        if not self.isValid() or units == self._units:
            return self.definitionSize()
        if units == self.Point and self._id != self.Custom:
            return QSizeF(self.sizePoints())
        ratio = _POINTS[self._units] / _POINTS[units]
        return QSizeF(round(self._size.width() * ratio, 2), round(self._size.height() * ratio, 2))

    def sizePoints(self):
        """Return the dimensions rounded to integral PostScript points."""
        if not isinstance(self, QPageSize):
            return QPageSize(self).sizePoints()
        return self._integral_size(72)

    def _integral_size(self, resolution):
        if not self.isValid():
            return QSize()
        factor = _POINTS[self._units] * resolution / 72
        return QSize(_rounded(self._size.width() * factor), _rounded(self._size.height() * factor))

    def sizePixels(self, resolution):
        """Return the dimensions in pixels at the requested DPI."""
        if not isinstance(self, QPageSize):
            return QPageSize(self).sizePixels(resolution)
        return self._integral_size(resolution)

    def swap(self, other):
        """Exchange this page format with another one."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def rect(self, units):
        """Return the page rectangle at the origin in the requested units."""
        return QRectF(0, 0, self.size(units).width(), self.size(units).height())

    def rectPoints(self):
        """Return the integral page rectangle in points."""
        size = self.sizePoints()
        return QRect(0, 0, size.width(), size.height())

    def rectPixels(self, resolution):
        """Return the integral page rectangle in pixels."""
        size = self.sizePixels(resolution)
        return QRect(0, 0, size.width(), size.height())

    def isEquivalentTo(self, other):
        """Compare the physical page dimensions independently of names."""
        return isinstance(other, QPageSize) and self.sizePoints() == other.sizePoints()

    def __eq__(self, other):
        return (isinstance(other, QPageSize) and self._id == other._id and self._name == other._name
                and self._size == other._size and self._units == other._units)


_SUFFIX = ("mm", "pt", "in", "pc", "DD", "CC")
_FORMATS = {}
for prefix, sizes in (
    ("A", ((841, 1189), (594, 841), (420, 594), (297, 420), (210, 297), (148, 210),
           (105, 148), (74, 105), (52, 74), (37, 52), (26, 37))),
    ("B", ((1000, 1414), (707, 1000), (500, 707), (353, 500), (250, 353), (176, 250),
           (125, 176), (88, 125), (62, 88), (44, 62), (31, 44))),
    ("JisB", ((1030, 1456), (728, 1030), (515, 728), (364, 515), (257, 364), (182, 257),
              (128, 182), (91, 128), (64, 91), (45, 64), (32, 45))),
):
    for i, (width, height) in enumerate(sizes):
        key = f"{prefix}{i}"
        _FORMATS[QPageSize.PageSizeId[key]] = (width, height, _Unit.Millimeter, key, key)
for identifier, width, height, unit, key in (
    ("Letter", 8.5, 11, _Unit.Inch, "Letter"),
    ("Legal", 8.5, 14, _Unit.Inch, "Legal"),
    ("Executive", 7.5, 10, _Unit.Inch, "Executive.7.5x10in"),
    ("Ledger", 17, 11, _Unit.Inch, "Ledger"),
    ("Tabloid", 11, 17, _Unit.Inch, "Tabloid"),
    ("AnsiC", 17, 22, _Unit.Inch, "AnsiC"),
    ("AnsiD", 22, 34, _Unit.Inch, "AnsiD"),
    ("AnsiE", 34, 44, _Unit.Inch, "AnsiE"),
    ("Folio", 210, 330, _Unit.Millimeter, "Folio"),
    ("C5E", 163, 229, _Unit.Millimeter, "EnvC5"),
    ("Comm10E", 4.125, 9.5, _Unit.Inch, "Env10"),
    ("DLE", 110, 220, _Unit.Millimeter, "EnvDL"),
    ('A3Extra', 322, 445, _Unit.Millimeter, 'A3Extra'),
    ('A4Extra', 235.5, 322.3, _Unit.Millimeter, 'A4Extra'),
    ('A4Plus', 210, 330, _Unit.Millimeter, 'A4Plus'),
    ('A4Small', 210, 297, _Unit.Millimeter, 'A4Small'),
    ('A5Extra', 174, 235, _Unit.Millimeter, 'A5Extra'),
    ('ArchA', 9, 12, _Unit.Inch, 'ARCHA'),
    ('ArchB', 12, 18, _Unit.Inch, 'ARCHB'),
    ('ArchC', 18, 24, _Unit.Inch, 'ARCHC'),
    ('ArchD', 24, 36, _Unit.Inch, 'ARCHD'),
    ('ArchE', 36, 48, _Unit.Inch, 'ARCHE'),
    ('B5Extra', 201, 276, _Unit.Millimeter, 'ISOB5Extra'),
    ('DoublePostcard', 200, 148, _Unit.Millimeter, 'DoublePostcard'),
    ('Envelope11', 4.5, 10.375, _Unit.Inch, 'Env11'),
    ('Envelope12', 4.75, 11, _Unit.Inch, 'Env12'),
    ('Envelope14', 5, 11.5, _Unit.Inch, 'Env14'),
    ('Envelope9', 3.875, 8.875, _Unit.Inch, 'Env9'),
    ('EnvelopeB4', 250, 353, _Unit.Millimeter, 'EnvISOB4'),
    ('EnvelopeB5', 176, 250, _Unit.Millimeter, 'EnvISOB5'),
    ('EnvelopeB6', 176, 125, _Unit.Millimeter, 'EnvISOB6'),
    ('EnvelopeC0', 917, 1297, _Unit.Millimeter, 'EnvC0'),
    ('EnvelopeC1', 648, 917, _Unit.Millimeter, 'EnvC1'),
    ('EnvelopeC2', 458, 648, _Unit.Millimeter, 'EnvC2'),
    ('EnvelopeC3', 324, 458, _Unit.Millimeter, 'EnvC3'),
    ('EnvelopeC4', 229, 324, _Unit.Millimeter, 'EnvC4'),
    ('EnvelopeC6', 114, 162, _Unit.Millimeter, 'EnvC6'),
    ('EnvelopeC65', 114, 229, _Unit.Millimeter, 'EnvC65'),
    ('EnvelopeC7', 81, 114, _Unit.Millimeter, 'EnvC7'),
    ('EnvelopeChou3', 120, 235, _Unit.Millimeter, 'EnvChou3'),
    ('EnvelopeChou4', 90, 205, _Unit.Millimeter, 'EnvChou4'),
    ('EnvelopeInvite', 220, 220, _Unit.Millimeter, 'EnvInvite'),
    ('EnvelopeItalian', 110, 230, _Unit.Millimeter, 'EnvItalian'),
    ('EnvelopeKaku2', 240, 332, _Unit.Millimeter, 'EnvKaku2'),
    ('EnvelopeKaku3', 216, 277, _Unit.Millimeter, 'EnvKaku3'),
    ('EnvelopeMonarch', 3.875, 7.5, _Unit.Inch, 'EnvMonarch'),
    ('EnvelopePersonal', 3.625, 6.5, _Unit.Inch, 'EnvPersonal'),
    ('EnvelopePrc1', 102, 165, _Unit.Millimeter, 'EnvPRC1'),
    ('EnvelopePrc10', 324, 458, _Unit.Millimeter, 'EnvPRC10'),
    ('EnvelopePrc2', 102, 176, _Unit.Millimeter, 'EnvPRC2'),
    ('EnvelopePrc3', 125, 176, _Unit.Millimeter, 'EnvPRC3'),
    ('EnvelopePrc4', 110, 208, _Unit.Millimeter, 'EnvPRC4'),
    ('EnvelopePrc5', 110, 220, _Unit.Millimeter, 'EnvPRC5'),
    ('EnvelopePrc6', 120, 230, _Unit.Millimeter, 'EnvPRC6'),
    ('EnvelopePrc7', 160, 230, _Unit.Millimeter, 'EnvPRC7'),
    ('EnvelopePrc8', 120, 309, _Unit.Millimeter, 'EnvPRC8'),
    ('EnvelopePrc9', 229, 324, _Unit.Millimeter, 'EnvPRC9'),
    ('EnvelopeYou4', 105, 235, _Unit.Millimeter, 'EnvYou4'),
    ('ExecutiveStandard', 7.25, 10.5, _Unit.Inch, 'Executive'),
    ('FanFoldGerman', 8.5, 12, _Unit.Inch, 'FanFoldGerman'),
    ('FanFoldGermanLegal', 8.5, 13, _Unit.Inch, 'FanFoldGermanLegal'),
    ('FanFoldUS', 14.875, 11, _Unit.Inch, 'FanFoldUS'),
    ('Imperial10x11', 10, 11, _Unit.Inch, '10x11'),
    ('Imperial10x13', 10, 13, _Unit.Inch, '10x13'),
    ('Imperial10x14', 10, 14, _Unit.Inch, '10x14'),
    ('Imperial12x11', 12, 11, _Unit.Inch, '12x11'),
    ('Imperial15x11', 15, 11, _Unit.Inch, '15x11'),
    ('Imperial7x9', 7, 9, _Unit.Inch, '7x9'),
    ('Imperial8x10', 8, 10, _Unit.Inch, '8x10'),
    ('Imperial9x11', 9, 11, _Unit.Inch, '9x11'),
    ('Imperial9x12', 9, 12, _Unit.Inch, '9x12'),
    ('LegalExtra', 9.5, 15, _Unit.Inch, 'LegalExtra'),
    ('LetterExtra', 9.5, 12, _Unit.Inch, 'LetterExtra'),
    ('LetterPlus', 8.5, 12.69, _Unit.Inch, 'LetterPlus'),
    ('LetterSmall', 8.5, 11, _Unit.Inch, 'LetterSmall'),
    ('Note', 8.5, 11, _Unit.Inch, 'Note'),
    ('Postcard', 100, 148, _Unit.Millimeter, 'Postcard'),
    ('Prc16K', 146, 215, _Unit.Millimeter, 'PRC16K'),
    ('Prc32K', 97, 151, _Unit.Millimeter, 'PRC32K'),
    ('Prc32KBig', 97, 151, _Unit.Millimeter, 'PRC32KBig'),
    ('Quarto', 8.5, 10.83, _Unit.Inch, 'Quarto'),
    ('Statement', 5.5, 8.5, _Unit.Inch, 'Statement'),
    ('SuperA', 227, 356, _Unit.Millimeter, 'SuperA'),
    ('SuperB', 305, 487, _Unit.Millimeter, 'SuperB'),
    ('TabloidExtra', 12, 18, _Unit.Inch, 'TabloidExtra'),
):
    _FORMATS[QPageSize.PageSizeId[identifier]] = (width, height, unit, key, identifier)


def _match_size(size, unit, policy):
    width, height = (_rounded(value * _POINTS[unit]) for value in (size.width(), size.height()))
    distances = []
    for page_id, (w, h, original, _, _) in _FORMATS.items():
        w, h = _rounded(w * _POINTS[original]), _rounded(h * _POINTS[original])
        distance = max(abs(w - width), abs(h - height))
        if policy == QPageSize.FuzzyOrientationMatch:
            distance = min(distance, max(abs(w - height), abs(h - width)))
        distances.append((distance, page_id))
    distance, page_id = min(distances)
    return page_id if distance <= (0 if policy == QPageSize.ExactMatch else 3) else QPageSize.Custom


def _margins(value):
    return value.left(), value.top(), value.right(), value.bottom()


@_publish
class QPageLayout:
    """Describe a page's orientation and printable area."""

    Unit = _Unit

    class Orientation(IntEnum):
        """Orient the short or long edge horizontally."""

        Portrait, Landscape = range(2)

    class Mode(IntEnum):
        """Choose whether margins limit the printable area."""

        StandardMode, FullPageMode = range(2)

    def __init__(self, pageSize=None, orientation=Orientation.Portrait, margins=None,
                 units=_Unit.Point, minMargins=None):
        if isinstance(pageSize, QPageLayout):
            self.__dict__.update(pageSize.__dict__)
            return
        self._page = QPageSize(pageSize)
        self._orientation = self.Orientation(orientation)
        self._units = self.Unit(units)
        self._mode = self.StandardMode
        self._minimum = QMarginsF() if minMargins is None else QMarginsF(minMargins)
        self._margins = self._minimum if margins is None else QMarginsF(margins)
        self._clamp()

    def isValid(self):
        """Return whether the layout describes a valid page format."""
        return self._page.isValid()

    def pageSize(self):
        """Return the page format independently of orientation."""
        return QPageSize(self._page)

    def setPageSize(self, pageSize, minMargins=None):
        """Replace the page format and its minimum margins."""
        self._page = QPageSize(pageSize)
        self.setMinimumMargins(QMarginsF() if minMargins is None else minMargins)

    def units(self):
        """Return the units of the margins and unqualified rectangles."""
        return self._units

    def setUnits(self, units):
        """Convert the stored margins to a new unit."""
        units = self.Unit(units)
        self._margins = self.margins(units)
        self._minimum = self._convert(self._minimum, units)
        self._units = units

    def orientation(self):
        """Return the page orientation."""
        return self._orientation

    def setOrientation(self, orientation):
        """Rotate the page and revalidate the margins."""
        self._orientation = self.Orientation(orientation)
        self._clamp()

    def mode(self):
        """Return whether printing uses the full page."""
        return self._mode

    def setMode(self, mode):
        """Choose whether the printable rectangle excludes margins."""
        self._mode = self.Mode(mode)
        self._clamp()

    def _convert(self, margins, units):
        ratio = _POINTS[self._units] / _POINTS[units]
        return QMarginsF(*(value * ratio for value in _margins(margins)))

    def margins(self, units=None):
        """Return the four margins in current or specified units."""
        return QMarginsF(self._margins) if units is None else self._convert(self._margins, units)

    def marginsPoints(self):
        """Return the four margins rounded to points."""
        from kestrelui.core import QMargins
        return QMargins(*map(_rounded, _margins(self.margins(self.Point))))

    def marginsPixels(self, resolution):
        """Return the four margins rounded to pixels at the supplied DPI."""
        from kestrelui.core import QMargins
        return QMargins(*(_rounded(v * resolution / 72) for v in _margins(self.margins(self.Point))))

    def minimumMargins(self):
        """Return minimum allowed margins in current units."""
        return QMarginsF(self._minimum)

    def maximumMargins(self):
        """Return each edge's maximum with the opposite minimum reserved."""
        width, height = self.fullRect().width(), self.fullRect().height()
        l, t, r, b = _margins(self._minimum)
        return QMarginsF(width - r, height - b, width - l, height - t)

    def setMinimumMargins(self, margins):
        """Set minimum margins and clamp the stored margins."""
        self._minimum = QMarginsF(margins)
        self._clamp()

    def _clamp(self):
        if self.isValid() and self._mode == self.StandardMode:
            self._margins = QMarginsF(*(max(lo, min(hi, v)) for v, lo, hi in zip(
                _margins(self._margins), _margins(self._minimum), _margins(self.maximumMargins()))))

    def setMargins(self, margins):
        """Set margins in current units and return whether they were allowed."""
        values = _margins(margins)
        if self._mode == self.StandardMode and any(
            not lo <= value <= hi for value, lo, hi in zip(
                values, _margins(self._minimum), _margins(self.maximumMargins()))
        ):
            return False
        self._margins = QMarginsF(margins)
        return True

    def _set_edge(self, edge, value):
        margins = list(_margins(self._margins))
        margins[edge] = value
        return self.setMargins(QMarginsF(*margins))

    def setLeftMargin(self, margin):
        """Set the left margin and return whether it was accepted."""
        return self._set_edge(0, margin)

    def setTopMargin(self, margin):
        """Set the top margin and return whether it was accepted."""
        return self._set_edge(1, margin)

    def setRightMargin(self, margin):
        """Set the right margin and return whether it was accepted."""
        return self._set_edge(2, margin)

    def setBottomMargin(self, margin):
        """Set the bottom margin and return whether it was accepted."""
        return self._set_edge(3, margin)

    def _oriented(self, size, cls):
        w, h = size.width(), size.height()
        return cls(0, 0, h, w) if self._orientation == self.Landscape else cls(0, 0, w, h)

    def fullRect(self, units=None):
        """Return the full oriented page in current or requested units."""
        return self._oriented(self._page.size(self._units if units is None else units), QRectF)

    def fullRectPoints(self):
        """Return the full oriented page in integral points."""
        return self._oriented(self._page.sizePoints(), QRect)

    def fullRectPixels(self, resolution):
        """Return the full oriented page in integral pixels."""
        return self._oriented(self._page.sizePixels(resolution), QRect)

    def _paint_rect(self, rect, margins):
        if self._mode == self.FullPageMode:
            return rect
        l, t, r, b = _margins(margins)
        return rect.adjusted(l, t, -r, -b)

    def paintRect(self, units=None):
        """Return the printable rectangle in current or requested units."""
        return self._paint_rect(self.fullRect(units), self.margins(units))

    def paintRectPoints(self):
        """Return the printable rectangle in integral points."""
        return self._paint_rect(self.fullRectPoints(), self.marginsPoints())

    def paintRectPixels(self, resolution):
        """Return the printable rectangle at the requested DPI."""
        return self._paint_rect(self.fullRectPixels(resolution), self.marginsPixels(resolution))

    def isEquivalentTo(self, other):
        """Compare layouts by their full and printable geometry in points."""
        return (isinstance(other, QPageLayout) and self.fullRectPoints() == other.fullRectPoints()
                and self.paintRectPoints() == other.paintRectPoints())

    def swap(self, other):
        """Exchange this layout with another one."""
        self.__dict__, other.__dict__ = other.__dict__, self.__dict__

    def __eq__(self, other):
        return isinstance(other, QPageLayout) and self.__dict__ == other.__dict__


@_publish
class QPagedPaintDevice(QPaintDevice):
    """Base paint device for documents with independent pages."""

    PageSize = QPageSize.PageSizeId

    class PdfVersion(IntEnum):
        """PDF configuration identifiers shared by paged devices."""

        PdfVersion_1_4, PdfVersion_A1b, PdfVersion_1_6 = range(3)

    @dataclass(init=False)
    class Margins:
        """Four millimeter distances used by the legacy page API."""

        left: float
        top: float
        right: float
        bottom: float

        def __init__(self, other=None):
            if other is None:
                self.left = self.top = self.right = self.bottom = 0.
            else:
                self.left, self.top = other.left, other.top
                self.right, self.bottom = other.right, other.bottom

    def __init__(self):
        super().__init__()
        self._layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                                   QMarginsF(10, 10, 10, 10), QPageLayout.Point)
        self._resolution = 1200
        self._active_layout = None

    def pageLayout(self):
        """Return a copy of the layout for the next page."""
        return QPageLayout(self._layout)

    def setPageLayout(self, layout):
        """Set the layout for subsequent pages."""
        if not layout.isValid():
            return False
        self._layout = QPageLayout(layout)
        return True

    def setPageSize(self, size):
        """Choose the page format, preserving orientation and margins."""
        size = QPageSize(size)
        if not size.isValid():
            return False
        self._layout.setPageSize(size)
        return True

    def pageSize(self):
        """Return the current page format identifier."""
        return self._layout.pageSize().id()

    def pageSizeMM(self):
        """Return the dimensions of the paper in millimeters."""
        return self._layout.pageSize().size(QPageSize.Millimeter)

    def setPageSizeMM(self, size):
        """Choose a page size from millimeter dimensions."""
        type(self).setPageSize(self, QPageSize(size, QPageSize.Millimeter))

    def margins(self):
        """Return the legacy four-field margins value in millimeters."""
        value = self._layout.margins(QPageLayout.Millimeter)
        margins = self.Margins()
        margins.left, margins.top, margins.right, margins.bottom = (
            value.left(), value.top(), value.right(), value.bottom())
        return margins

    def setMargins(self, margins):
        """Set margins from the legacy millimeter margins value."""
        type(self).setPageMargins(self, QMarginsF(margins.left, margins.top, margins.right, margins.bottom),
                            QPageLayout.Millimeter)

    def setPageOrientation(self, orientation):
        """Set the orientation of subsequent pages."""
        self._layout.setOrientation(orientation)
        return True

    def setPageMargins(self, margins, units=None):
        """Set margins in current or explicitly specified units."""
        layout = type(self).pageLayout(self)
        if units is not None:
            layout.setUnits(units)
        return layout.setMargins(margins) and type(self).setPageLayout(self, layout)

    def width(self):
        """Return the printable width in device pixels."""
        layout = self._layout if self._active_layout is None else self._active_layout
        return layout.paintRectPixels(self._resolution).width()

    def height(self):
        """Return the printable height in device pixels."""
        layout = self._layout if self._active_layout is None else self._active_layout
        return layout.paintRectPixels(self._resolution).height()

    def newPage(self):
        """Finish the current page and begin another."""
        raise NotImplementedError


class _SkiaPagedDevice(QPagedPaintDevice):
    """Share page coordinates and active painter state across Skia backends."""

    _engine_type = 12

    _paper_text = True

    def _begin_page(self):
        self._active_layout = QPageLayout(self._layout)
        page, paint = self._active_layout.fullRectPoints(), self._active_layout.paintRectPoints()
        canvas = self._make_page(page)
        canvas.clipRect(skia.Rect.MakeXYWH(*paint.getRect()))
        canvas.translate(paint.x(), paint.y())
        canvas.scale(72 / self._resolution, 72 / self._resolution)
        return canvas

    def _paint_parameters(self):
        return 1., QSize(type(self).width(self), type(self).height(self)), QFont()

    def _painter_started(self, painter):
        self._painter = ref(painter)

    def newPage(self):
        """Start a page with the current layout while preserving drawing settings."""
        painter = self._painter() if self._painter is not None else None
        if painter is None or not painter.isActive():
            return False
        painter._canvas.restoreToCount(painter._base_save)
        self._finish_page()
        previous_rect = QRect(0, 0, type(self).width(self), type(self).height(self))
        painter._canvas = self._begin_page()
        next_rect = QRect(0, 0, type(self).width(self), type(self).height(self))
        for state in (painter._state, *painter._stack):
            if not state.view_enabled:
                if state.viewport == previous_rect:
                    state.viewport = QRect(next_rect)
                if state.window == previous_rect:
                    state.window = QRect(next_rect)
        painter._base_matrix = painter._canvas.getTotalMatrix()
        painter._base_save = painter._canvas.save()
        painter._update_matrix()
        painter._update_clip()
        return True


class QPdfWriter(_SkiaPagedDevice, _QObject):
    """Write a vector PDF to a path or an open binary output device."""

    def __init__(self, destination):
        _QObject.__init__(self)
        super().__init__()
        self._destination = destination
        self._title = self._creator = ""
        self._stream = self._document = self._painter = None

    def title(self):
        """Return the document title."""
        return self._title

    def setTitle(self, title):
        """Set PDF title metadata before starting the painter."""
        self._title = str(title)

    def creator(self):
        """Return the document creator."""
        return self._creator

    def setCreator(self, creator):
        """Set PDF creator metadata before starting the painter."""
        self._creator = str(creator)

    def resolution(self):
        """Return the drawing resolution in DPI."""
        return self._resolution

    def setResolution(self, resolution):
        """Set the conversion between painter units and PDF points."""
        if resolution > 0 and not type(self).paintingActive(self):
            self._resolution = int(resolution)

    def _begin_paint(self):
        if isinstance(self._destination, (str, bytes, PathLike)):
            self._stream = skia.FILEWStream(fsdecode(self._destination))
            if not self._stream.isValid():
                self._stream = None
                return None
        else:
            self._stream = skia.DynamicMemoryWStream()
        self._document = _make_pdf(self._stream, self._title, self._creator)
        return self._begin_page()

    def _make_page(self, page):
        return self._document.beginPage(page.width(), page.height())

    def _finish_page(self):
        self._document.endPage()

    def _end_paint(self):
        if self._document is None:
            return
        self._document.close()
        self._document = self._painter = self._active_layout = None
        stream, self._stream = self._stream, None
        if isinstance(stream, skia.DynamicMemoryWStream):
            self._destination.write(bytes(stream.detachAsData()))
        else:
            stream.flush()


def _make_pdf(stream, title, creator):
    metadata = skia.PDF.Metadata()
    metadata.fTitle, metadata.fCreator = title, creator
    return skia.PDF.MakeDocument(stream, metadata)
