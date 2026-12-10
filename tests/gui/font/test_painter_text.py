"""Headless raster checks for painter text, prepared text and rich spans."""

import pytest

from kestrelui.core import QPoint, QPointF, QRect, QRectF, Qt
from kestrelui.gui import (
    QColor, QFont, QFontMetricsF, QImage, QPainter, QStaticText, QTextDocumentLite, QTextOption,
    QTransform,
)
from kestrelui.gui.text import LayoutOptions, WrapMode


def _image(width=200, height=40, dpr=1):
    image = QImage(width * dpr, height * dpr, QImage.Format_ARGB32)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.white)
    return image


def _ink(image):
    return {
        (x, y): pixel for y in range(image.height()) for x in range(image.width())
        if (pixel := image.pixel(x, y)) != 0xffffffff
    }


def _extent(ink):
    xs, ys = zip(*ink)
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


@pytest.mark.parametrize("dpr", [1, 2])
def test_centered_painter_glyphs_and_device_scale(dpr):
    image = _image(dpr=dpr)
    with QPainter(image) as painter:
        rect = QRect(0, 0, 200, 40)
        assert painter.drawText(rect, Qt.AlignCenter, "Site") == painter.boundingRect(rect, Qt.AlignCenter, "Site")
    left, top, right, bottom = _extent(_ink(image))
    assert (left + right) / (2 * dpr) == pytest.approx(100, abs=1.5)
    assert (top + bottom) / (2 * dpr) == pytest.approx(20, abs=1.5)
    assert (right - left) / dpr == pytest.approx(22, abs=3)
    assert (bottom - top) / dpr == pytest.approx(10, abs=2)


@pytest.mark.parametrize("form", ["point", "pointf", "coordinates"])
def test_point_drawing_uses_baseline(form):
    image = _image()
    with QPainter(image) as painter:
        args = {"point": (QPoint(10, 24),), "pointf": (QPointF(10, 24),), "coordinates": (10, 24)}
        assert painter.drawText(*args[form], "HI") is None
    left, _, _, bottom = _extent(_ink(image))
    assert 9 <= left <= 13
    assert 23 <= bottom <= 25


@pytest.mark.parametrize("kind", [QRect, QRectF])
@pytest.mark.parametrize("form", ["return", "positional", "keyword", "coordinates"])
def test_rectangle_overloads(kind, form):
    image = _image()
    rect, out = kind(12, 2, 160, 37), kind()
    flags = Qt.AlignHCenter | Qt.AlignBottom
    with QPainter(image) as painter:
        if form == "keyword":
            result = painter.drawText(rect, flags, "Site", boundingRect=out)
        elif form == "coordinates":
            result = painter.drawText(*rect.getRect(), flags, "Site", out)
        elif form == "positional":
            result = painter.drawText(rect, flags, "Site", out)
        else:
            result = painter.drawText(rect, flags, "Site")
        assert result == painter.boundingRect(rect, flags, "Site")
    assert isinstance(result, kind)
    assert result == out or form == "return"
    assert _ink(image)


@pytest.mark.parametrize("form", ["point", "pointf", "coordinates", "rect", "rectf", "option", "rect-coordinates"])
def test_draw_text_rasterizes_markup_literally(form):
    image, reference = _image(), _image()
    text = "<b>x</b>"
    with QPainter(image) as painter:
        metrics = painter.fontMetrics()
        metrics_f = QFontMetricsF(painter.font())
        bounds = painter.boundingRect(QRectF(image.rect()), 0, text)
        assert bounds.width() == metrics_f.horizontalAdvance(text)
        assert round(bounds.width()) == metrics.horizontalAdvance(text)
        assert bounds.width() > metrics.horizontalAdvance("x")
        baseline = metrics_f.ascent()
        args = {
            "point": (QPoint(0, round(baseline)), text),
            "pointf": (QPointF(0, baseline), text),
            "coordinates": (0, baseline, text),
            "rect": (image.rect(), 0, text),
            "rectf": (QRectF(image.rect()), 0, text),
            "option": (QRectF(image.rect()), text, QTextOption()),
            "rect-coordinates": (*image.rect().getRect(), 0, text),
        }
        result = painter.drawText(*args[form])
        if form in ("rect", "rectf", "option", "rect-coordinates"):
            assert result == painter.boundingRect(*args[form])
    static = QStaticText(text)
    static.setTextFormat(Qt.PlainText)
    y = round(baseline) - baseline if form == "point" else 0.
    with QPainter(reference) as painter:
        painter.drawStaticText(QPointF(0, y), static)
    ink = _ink(image)
    assert ink and ink == _ink(reference)


@pytest.mark.parametrize("show", [True, False])
def test_mnemonic_underline_is_limited_to_first_glyph(show):
    image, reference = _image(), _image()
    rect = QRectF(10, 0, 80, 40)
    with QPainter(image) as painter:
        metrics = QFontMetricsF(painter.font())
        flags = Qt.AlignVCenter | (Qt.TextShowMnemonic if show else Qt.TextHideMnemonic)
        painter.drawText(rect, flags, "&File")
    with QPainter(reference) as painter:
        painter.drawText(rect, Qt.AlignVCenter, "File")
    ink, base = _ink(image), _ink(reference)
    added = {point for point, color in ink.items() if base.get(point) != color}
    if show:
        assert added and max(x for x, _ in added) <= rect.x() + metrics.horizontalAdvance("F") + 1
        assert min(y for _, y in added) >= 24
    else:
        assert not added and ink == base


def test_mnemonic_escaped_ampersand():
    painter = QPainter()
    rect = QRectF(0, 0, 100, 40)
    assert painter.boundingRect(rect, Qt.TextHideMnemonic, "Fish && Chips") == painter.boundingRect(rect, 0, "Fish & Chips")


@pytest.mark.parametrize("clip", [True, False])
def test_text_box_clipping_flag(clip):
    image = _image()
    with QPainter(image) as painter:
        flags = Qt.AlignLeft | (0 if clip else Qt.TextDontClip)
        painter.drawText(QRect(8, 0, 12, 40), flags, "Long text")
    assert (max(x for x, _ in _ink(image)) < 20) is clip


def test_painter_clip_translation_and_opacity():
    image, reference = _image(), _image()
    for target, opacity in ((image, 0.5), (reference, 1.0)):
        with QPainter(target) as painter:
            painter.translate(20, 3)
            painter.setClipRect(QRect(4, 0, 10, 30))
            painter.setOpacity(opacity)
            painter.setPen(Qt.red)
            painter.drawText(QPoint(4, 20), "WWWW")
    ink = _ink(image)
    assert ink and all(24 <= x < 34 and 3 <= y < 33 for x, y in ink)
    for (x, y), pixel in ink.items():
        opaque_blue = reference.pixel(x, y) & 0xff
        assert (pixel & 0xff) == pytest.approx((255 + opaque_blue) / 2, abs=1)


def test_composition_mode_respected():
    image = _image()
    with QPainter(image) as painter:
        painter.setCompositionMode(painter.CompositionMode_Clear)
        painter.drawText(QPoint(4, 22), "W")
    assert any(pixel >> 24 < 32 for pixel in _ink(image).values())


@pytest.mark.parametrize("mode", [Qt.RichText, Qt.AutoText])
def test_rich_foreground_and_font_weight(mode):
    font = QFont("Noto Sans", 10)
    text = '<span style="color:#ff0000">r</span> <b>bold</b> normal'
    doc = QTextDocumentLite(text, font, mode)
    run = next(run for run in doc.runs() if run.font.weight == 700)
    assert doc.toPlainText()[run.start:run.end] == "bold"
    assert QTextDocumentLite("<b>bold</b>", font).layout().width > QTextDocumentLite("bold", font).layout().width
    image = _image()
    with QPainter(image) as painter:
        painter.setFont(font)
        static = QStaticText(text)
        assert static.textFormat() == Qt.AutoText
        static.setTextFormat(mode)
        painter.drawStaticText(QPoint(0, 0), static)
    assert any(((pixel >> 16) & 0xff) == 255 and (pixel & 0xff) < 80 for pixel in _ink(image).values())


def test_rich_tags_entities_nested_style_and_layout():
    doc = QTextDocumentLite(
        '<p>A &amp; B</p><p><font color="green"><i><u><s>X</s></u></i></font><br>'
        '<span style="font-size:24px; font-weight:600">large</span></p>'
    )
    assert doc.toPlainText() == "A & B\nX\nlarge"
    x = next(run for run in doc.runs() if doc.toPlainText()[run.start:run.end] == "X")
    assert x.font.italic and x.font.underline and x.font.strikeout
    assert x.color == QColor("green").rgba()
    assert any(run.font.pixel_size == 24 and run.font.weight == 600 for run in doc.runs())
    lines = doc.layout().lines
    assert lines[-1].ascent > lines[0].ascent


@pytest.mark.parametrize("source,expected", [
    ("2 < 3", False), ("a <bar>c", False), ("<B>hi</B>", True), ("<p>x</p>", True),
    ("<br/>", True), ("<span style='color:red'>x</span>", True), ("&lt;b&gt;", True),
])
def test_rich_text_detection(source, expected):
    assert Qt.mightBeRichText(source) is expected


def test_rich_point_to_link_after_wrapping():
    doc = QTextDocumentLite('before <a href="/here">click this</a> after')
    layout = doc.layout(LayoutOptions(width=40, wrap=WrapMode.WordWrap))
    link = next(run for run in doc.runs() if run.href)
    assert link.color is not None and link.font.underline
    assert doc.toPlainText()[link.start:link.end] == "click this"
    rectangles = layout.selectionRects(link.start, link.end)
    assert len(rectangles) >= 2
    for x, y, w, h in rectangles:
        assert doc.anchorAt(QPointF(x + w / 2, y + h / 2), layout) == "/here"
    assert not doc.anchorAt(QPointF(100, 100), layout)


def test_rich_style_contributes_to_ellipsis_fitting():
    doc = QTextDocumentLite('<span style="font-size:34px">Kestrel UI label with wide glyphs</span>')
    layout = doc.layout(LayoutOptions(width=80, elide="right", max_lines=1))
    assert 0 < layout.width <= 80
    assert layout.lines[0].ascent > QFontMetricsF(QFont()).ascent()


def test_option_suppresses_rich_colors():
    image = _image()
    option = QTextOption()
    option.setFlags(QTextOption.SuppressColors)
    static = QStaticText('<font color="red">text</font>')
    static.setTextOption(option)
    with QPainter(image) as painter:
        painter.drawStaticText(QPoint(0, 0), static)
    ink = _ink(image)
    assert ink and all((pixel >> 16) & 0xff == pixel & 0xff for pixel in ink.values())


@pytest.mark.parametrize("kind", [Qt.AutoText, Qt.RichText, Qt.PlainText])
def test_static_text_prepare_wrap_and_draw(kind):
    font = QFont("Noto Sans", 10)
    text = QStaticText("<font color='red'>red</font> words to wrap")
    text.setTextFormat(kind)
    text.prepare(QTransform().scale(2, 2), font)
    initial = text.size()
    text.setTextWidth(45)
    assert text.size().height() > initial.height()
    image = _image(height=140)
    with QPainter(image) as painter:
        painter.setFont(font)
        painter.drawStaticText(QPointF(6, 3), text)
    ink = _ink(image)
    assert ink
    assert any((pixel & 0xff) < 50 and (pixel >> 16) & 0xff == 255 for pixel in ink.values()) == (kind != Qt.PlainText)
    copy = QStaticText(text)
    text.setText("a")
    assert copy.size().height() > text.size().height()


def test_qtextoption_painter_draws_and_measures_the_same_box():
    image = _image()
    rect = QRectF(5, 5, 180, 30)
    option = QTextOption(Qt.AlignRight | Qt.AlignVCenter)
    option.setTabStopDistance(55)
    with QPainter(image) as painter:
        bounds = painter.drawText(rect, "a\tb", option)
        assert bounds == painter.boundingRect(rect, "a\tb", option)
    assert bounds.width() > 55 and bounds.right() == pytest.approx(rect.right())
    assert _ink(image)
