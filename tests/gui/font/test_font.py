"""Font requests, explicit inheritance, typeface discovery and serialization."""

from pathlib import Path

import pytest

from kestrelui.gui import QFont, QFontDatabase, QFontInfo, QFontMetrics, QPainter
from kestrelui.gui.text import FontResolver, TextLayout


@pytest.mark.parametrize(
    "weight,css",
    [(0, 100), (6, 150), (12, 200), (25, 300), (37, 348), (50, 400), (57, 500),
     (60, 550), (63, 600), (69, 650), (75, 700), (78, 750), (81, 800), (84, 850), (87, 900), (99, 900)],
)
def test_weight_scale_and_interpolation(weight, css):
    font = QFont(weight=weight)
    assert font.weight() == weight
    assert font._spec().weight == css
    assert font.bold() == (weight > 50)


@pytest.mark.parametrize("family", ["Noto Sans", "DejaVu Sans", ""])
@pytest.mark.parametrize("points", [8, 10, 12, 15, 24])
def test_point_size_conversion(family, points):
    font = QFont(family, points)
    assert font.pointSize() == points
    assert font.pointSizeF() == float(points)
    assert font.pixelSize() == -1
    assert font._spec().pixel_size == pytest.approx(points * 4 / 3)
    assert QFontInfo(font).pixelSize() == round(points * 4 / 3)
    assert QFontInfo(font).pointSizeF() == pytest.approx(points)


@pytest.mark.parametrize("pixels", [1, 8, 12, 13, 24, 47])
def test_pixel_size_conversion(pixels):
    font = QFont()
    font.setPixelSize(pixels)
    assert (font.pixelSize(), font.pointSize(), font.pointSizeF()) == (pixels, -1, -1.)
    assert QFontInfo(QFont(font)).pixelSize() == pixels
    font.setPointSizeF(12.25)
    assert font.pointSizeF() == 12.25 and font.pixelSize() == -1


@pytest.mark.parametrize(
    "set_to,getter,value,inherit",
    [
        ("setFamily", "family", "Noto Sans", "serif"),
        ("setFamilies", "families", ["DejaVu Sans", "serif"], ["monospace"]),
        ("setPointSize", "pointSize", 10, 19),
        ("setPointSizeF", "pointSizeF", 10.5, 15.25),
        ("setPixelSize", "pixelSize", 13, 21),
        ("setWeight", "weight", QFont.Normal, QFont.DemiBold),
        ("setBold", "bold", False, True),
        ("setItalic", "italic", False, True),
        ("setStyle", "style", QFont.StyleOblique, QFont.StyleItalic),
        ("setUnderline", "underline", False, True),
        ("setOverline", "overline", True, False),
        ("setStrikeOut", "strikeOut", True, False),
        ("setFixedPitch", "fixedPitch", True, False),
        ("setKerning", "kerning", True, False),
        ("setWordSpacing", "wordSpacing", 2.5, 3),
        ("setCapitalization", "capitalization", QFont.MixedCase, QFont.Capitalize),
        ("setStretch", "stretch", 128, 90),
        ("setHintingPreference", "hintingPreference", QFont.PreferNoHinting, QFont.PreferFullHinting),
        ("setStyleHint", "styleHint", QFont.SansSerif, QFont.Serif),
        ("setStyleStrategy", "styleStrategy", QFont.PreferQuality, QFont.PreferDefault),
    ],
)
def test_independent_resolution(set_to, getter, value, inherit):
    font, base = QFont(), QFont()
    getattr(font, set_to)(value)
    getattr(base, set_to)(inherit)
    base.setLetterSpacing(QFont.AbsoluteSpacing, 3.25)
    result = font.resolve(base)
    assert getattr(result, getter)() == value
    assert result.letterSpacing() == 3.25
    assert result.letterSpacingType() == QFont.AbsoluteSpacing
    assert result.resolveMask() == font.resolveMask() | base.resolveMask()
    assert getattr(base, getter)() == inherit


def test_default_and_resolve_mask():
    font = QFont()
    assert font.resolveMask() == font.resolve() == 0
    assert font.weight() == QFont.Normal == 50
    assert font._spec().pixel_size == QFontInfo(font).pixelSize() == 13
    assert font.defaultFamily() == QFontInfo(font).family()
    font.setBold(True)
    mask = font.resolveMask()
    assert font.weight() == 75 and mask
    font.setResolveMask(0)
    assert font.resolve(QFont()).weight() == QFont.Normal
    font.resolve(mask)
    assert font.resolve(QFont()).weight() == QFont.Bold


def test_snapshot_and_key():
    font = QFont("Noto Sans", 10, QFont.Bold, True)
    copy = QFont(font)
    assert copy == font and hash(copy) == hash(font) and font.key() == copy.key()
    assert copy._spec() is font._spec()
    copy.setOverline(True)
    assert font != copy and font.key() != copy.key()
    assert copy._spec().overline and not font._spec().overline
    families = copy.families()
    families.append("serif")
    assert copy.families() == ["Noto Sans"]


@pytest.mark.parametrize("style", [QFont.StyleNormal, QFont.StyleItalic, QFont.StyleOblique])
@pytest.mark.parametrize("size", [("pixel", 18), ("point", 10), ("point", 12.75)])
def test_qt5_comma_round_trip(size, style):
    font = QFont("Noto Sans", weight=QFont.DemiBold)
    if size[0] == "pixel":
        font.setPixelSize(size[1])
    else:
        font.setPointSizeF(size[1])
    font.setStyle(style)
    font.setUnderline(True)
    font.setStrikeOut(True)
    font.setFixedPitch(True)
    fields = font.toString().split(",")
    assert fields[:1] == ["Noto Sans"]
    assert fields[3:] == ["5", "63", str(int(style)), "1", "1", "1", "0"]
    copy = QFont()
    assert copy.fromString(font.toString()) and copy == font


@pytest.mark.parametrize("value", ["", "a,1", "a,nan,0,5,50,0,0,0,0,0", "a,12,-1,5,100,0,0,0,0,0",
                                  "a,12,-1,5,50,3,0,0,0,0", "a,12,-1,foo,50,0,0,0,0,0"])
def test_rejected_font_description_leaves_request_alone(value):
    font = QFont("Noto Sans", 10)
    before = QFont(font)
    assert not font.fromString(value)
    assert before == font
    assert before.resolveMask() == font.resolveMask()


@pytest.mark.parametrize("role,pixels", [(QFontDatabase.GeneralFont, 13), (QFontDatabase.FixedFont, 13),
                                         (QFontDatabase.TitleFont, 15), (QFontDatabase.SmallestReadableFont, 12)])
def test_system_fonts(role, pixels):
    font = QFontDatabase.systemFont(role)
    info = QFontInfo(font)
    assert info.pixelSize() == pixels and info.family() in QFontDatabase.families()
    assert font.fixedPitch() == (role == QFontDatabase.FixedFont)
    assert font.weight() == (QFont.DemiBold if role == QFontDatabase.TitleFont else QFont.Normal)
    if role == QFontDatabase.FixedFont:
        assert info.fixedPitch()


@pytest.mark.parametrize("hint,family", [(QFont.SansSerif, "sans-serif"), (QFont.Serif, "serif"),
                                          (QFont.TypeWriter, "monospace"), (QFont.Monospace, "monospace")])
def test_generic_style_fallback(hint, family):
    font = QFont("No KestrelUI Test Typeface")
    font.setStyleHint(hint)
    assert font._spec().families == ("No KestrelUI Test Typeface", family)
    assert font.defaultFamily() == QFontInfo(font).family()
    assert not font.exactMatch()


def test_actual_font_info():
    font = QFont("Noto Sans", 10, QFont.Bold, True)
    info = QFontInfo(font)
    if "Noto Sans" not in QFontDatabase.families():
        pytest.skip("Noto Sans is required to verify exact family and style matching")
    assert (info.family(), info.weight(), info.bold(), info.italic()) == ("Noto Sans", 75, True, True)
    assert info.exactMatch() and font.exactMatch()
    assert not info.fixedPitch()


def test_font_database_queries():
    db = QFontDatabase()
    assert db.families() and db.families() == sorted(db.families(), key=str.casefold)
    assert db.styles(QFont().defaultFamily())
    assert db.styles("No KestrelUI Test Typeface") == []
    assert not db.isFixedPitch("No KestrelUI Test Typeface")


@pytest.mark.parametrize("from_file", [False, True])
def test_register_and_remove_font_invalidates_new_layouts(from_file):
    paths = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    )
    path = next((path for path in paths if path.is_file()), None)
    if path is None:
        pytest.skip("requires an installed test font file")
    import skia
    family = skia.Typeface.MakeFromFile(str(path)).getFamilyName()
    font = QFont(family)
    spec = font._spec()
    before = FontResolver().primary(spec).uniqueID()
    old_metrics = QFontMetrics(font)
    assert old_metrics._face.uniqueID() == before
    old_layout = TextLayout("Hello", spec)
    old_layout.layout()
    font_id = (QFontDatabase.addApplicationFont(path) if from_file
               else QFontDatabase.addApplicationFontFromData(path.read_bytes()))
    assert font_id >= 0
    try:
        assert QFontDatabase.applicationFontFamilies(font_id) == [family]
        assert family in QFontDatabase.families()
        registered = FontResolver().primary(spec).uniqueID()
        assert registered != before
        assert QFontMetrics(font)._face.uniqueID() == registered
        assert old_metrics._face.uniqueID() == before
        layout = TextLayout("Hello", spec)
        layout.layout()
        assert layout._data is not old_layout._data
    finally:
        assert QFontDatabase.removeApplicationFont(font_id)
    assert FontResolver().primary(spec).uniqueID() == before
    assert QFontMetrics(font)._face.uniqueID() == before
    assert not QFontDatabase.applicationFontFamilies(font_id)
    assert not QFontDatabase.removeApplicationFont(font_id)


@pytest.mark.parametrize("data", [b"", b"not a font", b"ttcf", b"ttcf\x00\x01\x00\x00\xff\xff\xff\xff"])
def test_invalid_font_data(data):
    assert QFontDatabase.addApplicationFontFromData(data) == -1


def test_missing_font_path():
    assert QFontDatabase.addApplicationFont("tests/gui/font/this-file-does-not-exist.ttf") == -1


def test_painter_font_state_copies():
    from kestrelui.gui import QImage
    with QPainter(QImage(40, 40, QImage.Format_ARGB32)) as painter:
        font = QFont("monospace", 20)
        painter.setFont(font)
        painter.save()
        font.setBold(True)
        assert not painter.font().bold()
        painter.setFont(font)
        assert painter.font().bold()
        painter.restore()
        assert not painter.font().bold()
        assert painter.fontInfo().pixelSize() == 27
        assert isinstance(painter.fontMetrics(), QFontMetrics)
