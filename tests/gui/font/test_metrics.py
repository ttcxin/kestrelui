"""Font measurement, tab and wrap options, and grapheme-safe fitting."""

from math import ceil

import pytest

from kestrelui.core import QRect, QRectF, QSize, QSizeF, Qt
from kestrelui.gui import QFont, QFontMetrics, QFontMetricsF, QPainter, QTextOption
from kestrelui.gui.text import graphemes


@pytest.fixture
def font():
    return QFont("Noto Sans", 10)


@pytest.mark.parametrize("cls", [QFontMetrics, QFontMetricsF])
@pytest.mark.parametrize("text", ["A", "Kestrel", "To", "AV", "中文", "office", "مرحبا", "a\u0301", "👩‍💻", "hello world"])
def test_bounds_and_advance(font, cls, text):
    metrics = cls(font)
    advance = metrics.horizontalAdvance(text)
    assert advance > 0 and advance == metrics.width(text)
    loose, tight = metrics.boundingRect(text), metrics.tightBoundingRect(text)
    assert loose.width() >= advance and loose.height() >= metrics.height()
    assert tight.width() > 0 and tight.height() > 0
    assert isinstance(loose, QRect if cls is QFontMetrics else QRectF)
    assert type(advance) is (int if cls is QFontMetrics else float)


@pytest.mark.parametrize("cls", [QFontMetrics, QFontMetricsF])
def test_baseline_metrics(font, cls):
    metrics = cls(font)
    floating = QFontMetricsF(metrics)
    assert metrics.height() == metrics.ascent() + metrics.descent()
    assert metrics.lineSpacing() == metrics.height() + metrics.leading()
    assert metrics.capHeight() >= metrics.xHeight() > 0
    assert metrics.maxWidth() >= metrics.averageCharWidth() > 0
    assert metrics.lineWidth() > 0
    assert metrics.underlinePos() >= 0
    assert metrics.overlinePos() >= metrics.strikeOutPos()
    assert metrics.horizontalAdvance("WWW") > metrics.horizontalAdvance("iii")
    assert all(isinstance(value, (int, float)) for value in (
        metrics.leftBearing("j"), metrics.rightBearing("J"), metrics.minLeftBearing(), metrics.minRightBearing(),
    ))
    if cls is QFontMetrics:
        assert metrics.ascent() == ceil(floating.ascent())
        assert metrics.descent() == ceil(floating.descent())


@pytest.mark.parametrize("text,limit", [("office", 2), ("AV", 1), ("עברית", 3), ("a\u0301bc", 2),
                                         ("abc", 0), ("abc", 20), ("abc", -2)])
def test_prefix_advance(font, text, limit):
    fm = QFontMetricsF(font)
    width = fm.horizontalAdvance(text, len=limit)
    total = fm.horizontalAdvance(text)
    if limit < 0 or limit >= len(text):
        assert width == pytest.approx(total)
    elif limit == 0:
        assert width == 0.
    else:
        assert 0. < width < total


def test_prefix_advance_indexes_source_before_flattening_crlf(font):
    fm = QFontMetricsF(font)
    assert fm.horizontalAdvance("a\r\nb", len=3) == fm.horizontalAdvance("a ")


@pytest.mark.parametrize("codepoint,covered", [(ord("A"), True), (ord("0"), True), (0x20, True),
                                               (-1, False), (0x110000, False), (0xD800, False), (0xFFFF, False)])
def test_primary_face_glyph_coverage(font, codepoint, covered):
    fm = QFontMetrics(font)
    assert fm.inFontUcs4(codepoint) is covered
    if 0 <= codepoint <= 0x10FFFF:
        assert fm.inFont(chr(codepoint)) is covered


@pytest.mark.parametrize("mode", [Qt.ElideLeft, Qt.ElideMiddle, Qt.ElideRight])
@pytest.mark.parametrize("width", [20, 40, 80, 120])
def test_elision_fits_font_advance(font, mode, width):
    fm = QFontMetrics(font)
    text = "This sentence has á accents and 👩‍💻 emoji."
    elided = fm.elidedText(text, mode, width)
    assert "…" in elided and fm.horizontalAdvance(elided) <= width
    if mode == Qt.ElideRight:
        assert elided.endswith("…")
    if mode == Qt.ElideLeft:
        assert elided.startswith("…")
    prefix, suffix = elided.split("…")
    boundaries = graphemes.grapheme_boundaries(text)
    assert len(prefix) in boundaries and len(text) - len(suffix) in boundaries


def test_elision_edge_cases(font):
    fm = QFontMetricsF(font)
    assert fm.elidedText("text", Qt.ElideRight, 0.) == ""
    assert fm.elidedText("text", Qt.ElideLeft, 200.) == "text"
    assert fm.elidedText("text", Qt.ElideNone, 0.) == "text"
    assert fm.elidedText("&File", Qt.ElideRight, 200., Qt.TextShowMnemonic) == "File"


@pytest.mark.parametrize("cls", [QFontMetrics, QFontMetricsF])
@pytest.mark.parametrize("flag", [Qt.TextWordWrap, Qt.TextWrapAnywhere])
def test_wrap_measurement_with_zero_height(font, cls, flag):
    fm = cls(font)
    rect_type = QRect if cls is QFontMetrics else QRectF
    box = rect_type(0, 0, 100, 0)
    text = "Short words to wrap " * 10
    bounds = fm.boundingRect(box, flag, text)
    assert 0 < bounds.width() <= box.width()
    assert bounds.height() > fm.boundingRect(box, flag, "Short words").height()
    assert bounds == fm.boundingRect(0, 0, 100, 0, flag, text)
    needed = fm.size(0, text)
    assert isinstance(needed, QSize if cls is QFontMetrics else QSizeF)
    assert needed.width() > bounds.width()


@pytest.mark.parametrize("mode", list(QTextOption.WrapMode))
def test_wrap_options(font, mode):
    painter = QPainter()
    painter.setFont(font)
    option = QTextOption()
    option.setWrapMode(mode)
    rect = painter.boundingRect(QRectF(0, 0, 35, 10), "Abcdefghijk abcdefghijk", option)
    if mode in (QTextOption.NoWrap, QTextOption.ManualWrap):
        assert rect.height() < 25 and rect.width() > 35
    elif mode == QTextOption.WordWrap:
        assert rect.height() > 25 and rect.width() > 35
    else:
        assert rect.height() > 25 and rect.width() <= 35


@pytest.mark.parametrize("direction", list(Qt.LayoutDirection))
@pytest.mark.parametrize("flag", [QTextOption.ShowTabsAndSpaces, QTextOption.SuppressColors,
                                  QTextOption.IncludeTrailingSpaces])
def test_text_option_copy(direction, flag):
    option = QTextOption(Qt.AlignRight)
    option.setFlags(flag | QTextOption.ShowLineAndParagraphSeparators)
    option.setTabStopDistance(18.5)
    option.setTextDirection(direction)
    copied = QTextOption(option)
    option.setFlags(0)
    assert copied.alignment() == Qt.AlignRight and copied.textDirection() == direction
    assert copied.flags() == flag | QTextOption.ShowLineAndParagraphSeparators
    assert copied.tabStopDistance() == 18.5
    assert QTextOption().wrapMode() == QTextOption.WordWrap


def test_flags_control_tabs_lines_and_trailing_space(font):
    fm = QFontMetricsF(font)
    rect = QRectF(0, 0, 200, 0)
    assert fm.boundingRect(rect, Qt.TextSingleLine, "a\nb").height() < fm.boundingRect(rect, 0, "a\nb").height()
    assert fm.boundingRect(rect, Qt.TextExpandTabs, "a\tb", tabStops=50).width() > 50
    assert fm.boundingRect(rect, Qt.TextExpandTabs, "a\tb", 50).width() > fm.boundingRect(rect, 0, "a\tb").width()
    assert fm.boundingRect(rect, Qt.TextIncludeTrailingSpaces, "a ").width() > fm.boundingRect(rect, 0, "a ").width()


@pytest.mark.parametrize("mode", list(QFont.Capitalization))
def test_capitalization_uses_transformed_text(font, mode):
    sample = "hello kestrel Ö"
    displayed = ("hello kestrel Ö", "HELLO KESTREL Ö", "hello kestrel ö", "HELLO KESTREL Ö", "Hello Kestrel Ö")
    normal = QFontMetricsF(font)
    font.setCapitalization(mode)
    assert QFontMetricsF(font).horizontalAdvance(sample) == normal.horizontalAdvance(displayed[mode])


@pytest.mark.parametrize("spacing_type,value", [(QFont.AbsoluteSpacing, 2.5), (QFont.PercentageSpacing, 150)])
def test_letter_spacing_is_shaped(font, spacing_type, value):
    plain = QFontMetricsF(font).horizontalAdvance("WWW")
    font.setLetterSpacing(spacing_type, value)
    advance = QFontMetricsF(font).horizontalAdvance("WWW")
    assert advance == pytest.approx(plain * 1.5 if spacing_type == QFont.PercentageSpacing else plain + 7.5)


def test_word_spacing_and_stretch(font):
    plain = QFontMetricsF(font).horizontalAdvance("w w")
    font.setWordSpacing(4)
    assert QFontMetricsF(font).horizontalAdvance("w w") == pytest.approx(plain + 4)
    font.setStretch(150)
    assert QFontMetricsF(font).horizontalAdvance("w w") > plain + 4


@pytest.mark.parametrize("absolute", [True, False])
def test_relative_alignment_explicit_direction(absolute):
    option = QTextOption()
    option.setTextDirection(Qt.RightToLeft)
    option.setAlignment(Qt.AlignLeft | (Qt.AlignAbsolute if absolute else 0))
    rect = QPainter().boundingRect(QRectF(0, 0, 120, 40), "שלום", option)
    assert (rect.x() == 0) == absolute
    if not absolute:
        assert rect.right() == pytest.approx(120)


@pytest.mark.parametrize("text", ["small words on several lines", "שלום לכל מי שקורא כאן"])
def test_justify_only_expands_wrapped_lines(text):
    painter = QPainter()
    rect = QRectF(0, 0, 92, 80)
    left = painter.boundingRect(rect, Qt.AlignLeft | Qt.TextWordWrap, text)
    justified = painter.boundingRect(rect, Qt.AlignJustify | Qt.TextWordWrap, text)
    assert justified.height() == left.height()
    assert justified.width() == pytest.approx(rect.width())
    assert QFontMetricsF(painter.font()).boundingRect(
        rect, Qt.AlignJustify | Qt.TextWordWrap, "short"
    ).width() < rect.width()
