"""Check colour values, brush state and the Kestrel palette mappings."""

import pytest

from kestrelui.core import QPointF, Qt
from kestrelui.gui import (
    QBrush, QColor, QConicalGradient, QGradient, QImage, QLinearGradient, QPalette,
    QPen, QPixmap, QRadialGradient, QTransform, kestrelDarkPalette, kestrelLightPalette,
)
from kestrelui.gui.tokens import DARK, LIGHT, tokenColor


@pytest.mark.parametrize("name,rgb", [
    ("#7b2", "#77bb22"), ("#0A1B2C", "#0a1b2c"), ("#80123456", "#123456"),
    ("#123456789", "#124578"), ("#ffff00008080", "#ff0080"),
    ("AliceBlue", "#f0f8ff"), (" light grey ", "#d3d3d3"), ("green", "#008000"),
    ("yellowgreen", "#9acd32"), ("transparent", "#000000"), ("DarkSlateGray", "#2f4f4f"),
])
def test_color_names(name, rgb):
    assert QColor.isValidColor(name)
    assert QColor(name).name() == rgb


@pytest.mark.parametrize("name", ["", "#", "#ggg", "#ca", "#12345", "#1234567", "imaginary", "rebeccapurple"])
def test_invalid_names(name):
    color = QColor(name)
    assert not color.isValid()
    assert color.spec() == QColor.Invalid


@pytest.mark.parametrize("color,name", list(zip(Qt.GlobalColor, [
    "#ffffff", "#000000", "#000000", "#ffffff", "#808080", "#a0a0a4", "#c0c0c0",
    "#ff0000", "#00ff00", "#0000ff", "#00ffff", "#ff00ff", "#ffff00", "#800000",
    "#008000", "#000080", "#008080", "#800080", "#808000", "#000000",
])))
def test_global_colors(color, name):
    value = QColor(color)
    assert value.isValid() and value.name() == name
    assert value.alpha() == (0 if color == Qt.transparent else 255)


def test_svg_name_table_is_sorted_and_round_trips():
    names = QColor.colorNames()
    assert sorted(set(names)) == names
    assert len(names) == 148
    for name in names:
        value = QColor(name)
        assert value.isValid()
        assert QColor(value.name(QColor.HexArgb)) == value


@pytest.mark.parametrize("channels", [(0, 0, 0, 0), (255, 255, 255, 255), (171, 8, 215, 127)])
def test_packed_and_fractional_rgb(channels):
    color = QColor(*channels)
    assert color.getRgb() == channels
    assert QColor.fromRgba(color.rgba()) == color
    assert QColor(color.rgba()).getRgb() == (*channels[:3], 255)
    assert QColor.fromRgb(color.rgb()).getRgb() == (*channels[:3], 255)
    assert QColor.fromRgbF(*color.getRgbF()) == color
    assert color.getRgbF() == pytest.approx([component/255 for component in channels])


@pytest.mark.parametrize("model", ["Hsv", "Hsl"])
@pytest.mark.parametrize("hue,rgb", [
    (0, (255, 0, 0)), (60, (255, 255, 0)), (120, (0, 255, 0)),
    (180, (0, 255, 255)), (240, (0, 0, 255)), (300, (255, 0, 255)),
])
def test_cylindrical_color_models(model, hue, rgb):
    component = 255 if model == "Hsv" else 128
    value = getattr(QColor, "from" + model)(hue, 255, component, 123)
    assert value.spec() == getattr(QColor, model)
    assert value.getRgb() == pytest.approx((*rgb, 123), abs=1)
    assert value.hue() == hue
    assert value.toRgb().spec() == QColor.Rgb
    other = getattr(value.toRgb(), "to" + model)()
    assert other.getRgb() == pytest.approx(value.getRgb(), abs=1)


def test_color_alpha_edits_and_brightness():
    hsv = QColor.fromHsv(120, 255, 255, 0)
    hsv.setAlphaF(.5)
    assert hsv.spec() == QColor.Hsv
    assert hsv.name(QColor.HexArgb) == "#8000ff00"
    hsv.setBlue(255)
    assert hsv.name() == "#00ffff"
    assert QColor("#80ff0000").alpha() == 128
    # Scale the 16-bit HSV value and subtract its overflow from saturation.
    saturation = 32768 - (200 * 257 * 150 // 100 - 65535)
    expected = QColor.fromHsvF(210/360, saturation/65535, 1).toRgb()
    assert QColor(100, 150, 200).lighter(150) == expected
    assert QColor(100, 150, 200).lighter(150).getRgb() == (172, 214, 255, 255)
    assert QColor(100, 150, 200).darker(200).getRgb() == (50, 75, 100, 255)
    assert QColor(12, 12, 12).hue() == -1


@pytest.mark.parametrize("style", [Qt.NoBrush, Qt.SolidPattern, *list(Qt.BrushStyle)[2:15]])
def test_brush_styles_and_copy(style):
    brush = QBrush(Qt.red, style)
    brush.setTransform(QTransform.fromTranslate(2, 3))
    other = QBrush(brush)
    assert other == brush
    assert other.style() == style
    assert other.isOpaque() == (style == Qt.SolidPattern)
    other.setColor(Qt.blue)
    assert other != brush and brush.color() == QColor(Qt.red)
    assert brush.transform().map(QPointF()) == QPointF(2, 3)


@pytest.mark.parametrize("cls,args,style", [
    (QLinearGradient, (0, 0, 30, 10), Qt.LinearGradientPattern),
    (QRadialGradient, (0, 0, 5, 2, 2), Qt.RadialGradientPattern),
    (QConicalGradient, (0, 0, 30), Qt.ConicalGradientPattern),
])
@pytest.mark.parametrize("spread", list(QGradient.Spread))
def test_gradient_stops_and_brush_value_semantics(cls, args, style, spread):
    gradient = cls(*args)
    assert gradient.stops() == [(0., QColor(Qt.black)), (1., QColor(Qt.white))]
    gradient.setStops(((.9, Qt.red), (.1, Qt.blue)))
    gradient.setColorAt(.9, Qt.green)
    gradient.setColorAt(2, Qt.yellow)
    gradient.setSpread(spread)
    gradient.setCoordinateMode(QGradient.ObjectBoundingMode)
    brush = QBrush(gradient)
    assert brush.style() == style
    restored = brush.gradient()
    assert restored == gradient and restored is not gradient
    assert restored.stops() == [(.1, QColor(Qt.blue)), (.9, QColor(Qt.green))]
    gradient.setColorAt(.5, Qt.cyan)
    assert brush.gradient() != gradient


def test_brush_texture_copies_source_and_getter():
    image = QImage(2, 2, QImage.Format_ARGB32)
    image.fill(Qt.red)
    for value in (image, QPixmap.fromImage(image)):
        brush = QBrush(value)
        assert brush.style() == Qt.TexturePattern
        assert brush.textureImage().pixelColor(0, 0) == QColor(Qt.red)
        changed = brush.textureImage()
        changed.fill(Qt.blue)
        assert brush.texture().toImage().pixelColor(0, 0) == QColor(Qt.red)
        assert QBrush(brush) == brush


@pytest.mark.parametrize("style,length", [
    (Qt.NoPen, 0), (Qt.SolidLine, 0), (Qt.DashLine, 2), (Qt.DotLine, 2),
    (Qt.DashDotLine, 4), (Qt.DashDotDotLine, 6),
])
def test_pen_properties(style, length):
    pen = QPen(QBrush(Qt.green), 2.75, style, Qt.RoundCap, Qt.MiterJoin)
    assert pen.width() == 3
    assert pen.widthF() == 2.75
    assert pen.capStyle() == Qt.RoundCap
    assert pen.joinStyle() == Qt.MiterJoin
    assert pen.style() == style
    assert len(pen.dashPattern()) == length
    copy = QPen(pen)
    assert copy == pen
    copy.setWidth(0)
    assert copy.isCosmetic() and not pen.isCosmetic()
    copy.setMiterLimit(7)
    assert copy.miterLimit() == 7 and pen.miterLimit() == 2


def test_custom_pen_pattern_and_offset():
    pen = QPen()
    pen.setDashPattern([2, 1, 3])
    pen.setDashOffset(1.5)
    assert pen.dashPattern() == [2, 1, 3, 2, 1, 3]
    assert pen.dashOffset() == 1.5
    assert pen.style() == Qt.CustomDashLine
    pen.setStyle(Qt.DotLine)
    assert pen.dashOffset() == 0


@pytest.mark.parametrize("factory,dark", [(kestrelLightPalette, False), (kestrelDarkPalette, True)])
@pytest.mark.parametrize("role,token", [
    ("Window", "window"), ("WindowText", "text"), ("Base", "surface"),
    ("AlternateBase", "window"), ("Text", "text"), ("Button", "surface"),
    ("ButtonText", "text"), ("Highlight", "accent"), ("HighlightedText", "on-accent"),
    ("PlaceholderText", "text-secondary"), ("Link", "accent"), ("ToolTipBase", "tooltip-bg"),
    ("ToolTipText", "tooltip-text"), ("Mid", "border"), ("Dark", "border-strong"),
    ("Light", "surface"),
])
def test_palette_theme_role_mapping(factory, dark, role, token):
    palette = factory()
    enum = getattr(QPalette, role)
    expected = tokenColor(token, dark)
    for group in (QPalette.Active, QPalette.Inactive):
        assert palette.color(group, enum) == expected
    text_roles = {"WindowText", "Text", "ButtonText", "HighlightedText", "PlaceholderText", "Link", "ToolTipText"}
    assert palette.color(QPalette.Disabled, enum) == (tokenColor("text-disabled", dark)
                                                      if role in text_roles else expected)


@pytest.mark.parametrize("dark,table,opacities", [(False, LIGHT, (.12, .28, .45, .14)),
                                                 (True, DARK, (.2, .4, .6, .45))])
def test_theme_alpha_tokens(dark, table, opacities):
    assert len(table) == 24
    for name, alpha in zip(("accent-soft", "selection", "focus-ring", "shadow"), opacities):
        color = tokenColor(name, dark)
        assert color.alphaF() == pytest.approx(alpha, abs=1/65535)
        assert color.rgb() == (QColor(Qt.black).rgb() if name == "shadow" else tokenColor("accent", dark).rgb())


def test_palette_resolves_and_detaches():
    parent = kestrelDarkPalette()
    child = QPalette()
    child.setColor(QPalette.Text, Qt.red)
    copied = QPalette(child)
    assert copied.isCopyOf(child) and copied == child
    copy_brush = copied.brush(QPalette.Text)
    copy_brush.setColor(Qt.green)
    assert copied.color(QPalette.Text) == QColor(Qt.red)
    copied.setBrush(QPalette.Disabled, QPalette.Text, copy_brush)
    assert not copied.isCopyOf(child)
    assert copied != child
    resolved = copied.resolve(parent)
    assert resolved.color(QPalette.Text) == QColor(Qt.red)
    assert resolved.color(QPalette.Disabled, QPalette.Text) == QColor(Qt.green)
    assert resolved.window() == parent.window()
    resolved.setCurrentColorGroup(QPalette.Disabled)
    assert resolved.text() == QBrush(Qt.green)
