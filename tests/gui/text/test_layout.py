"""Headless tests for fonts, shaping, editing geometry, and raster output."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from math import isclose
from random import Random

import pytest
import skia

from kestrelui.gui.text import (
    FontResolver, FontSpec, HAlign, LayoutOptions, Selection, TextDirection,
    TextLayout, WrapMode, defaultFontFamilies, defaultLocale, elideText, setDefaultLocale,
)
from kestrelui.gui.text.bidi import resolve_bidi
from kestrelui.gui.text.graphemes import grapheme_boundaries
from kestrelui.gui.text.shaping import shape_text

_SPEC = FontSpec(("Noto Sans",), pixel_size=16)


def _require_family(name):
    if skia.FontMgr.RefDefault().matchFamilyStyle(name, skia.FontStyle()) is None:
        pytest.skip(f"{name} is unavailable")


@pytest.fixture(autouse=True)
def restore_locale():
    previous = defaultLocale()
    yield
    setDefaultLocale(previous)


def test_primary_metrics_and_skia_settings():
    resolver = FontResolver()
    assert resolver is FontResolver()
    assert defaultFontFamilies()
    spec = replace(_SPEC, families=("missing family", *defaultFontFamilies()), hinting="full")
    face = resolver.primary(spec)
    assert face.getFamilyName() != "missing family"
    font = resolver.skiaFont(spec)
    assert font.isSubpixel()
    assert font.getEdging() == skia.Font.Edging.kAntiAlias
    assert font.getHinting() == skia.FontHinting.kFull
    assert font.isBaselineSnap()
    assert font.isEmbeddedBitmaps()
    metrics = resolver.metrics(spec)
    assert metrics.ascent > 0 and metrics.descent > 0
    assert metrics.height == metrics.ascent + metrics.descent
    assert metrics.line_spacing == metrics.height + metrics.leading
    assert metrics.x_height > 0 and metrics.cap_height > 0
    assert metrics.max_char_width >= metrics.avg_char_width > 0
    assert metrics.underline_thickness > 0 and metrics.strikeout_thickness > 0


def test_spec_is_frozen():
    with pytest.raises(FrozenInstanceError):
        _SPEC.italic = True


@pytest.mark.parametrize("change", [
    {"pixel_size": 0}, {"weight": 5000}, {"stretch": 0}, {"hinting": "normal"},
    {"letter_spacing": float("nan")}, {"word_spacing": float("inf")},
])
def test_invalid_font_spec(change):
    with pytest.raises(ValueError):
        replace(_SPEC, **change)


def test_cjk_locale_switch():
    _require_family("Noto Sans CJK JP")
    _require_family("Noto Sans CJK SC")
    resolver = FontResolver()
    setDefaultLocale("ja")
    jp = resolver.fallback(_SPEC, ord("直"))
    setDefaultLocale("zh-CN")
    sc = resolver.fallback(_SPEC, ord("直"))
    assert defaultLocale() == "zh-CN"
    assert jp.uniqueID() != sc.uniqueID()
    assert "CJK" in sc.getFamilyName()
    assert resolver.fallback(_SPEC, ord("好")).uniqueID() == sc.uniqueID()


def test_arabic_shaping():
    text = "مرحبا"
    [(start, end, level, run)] = shape_text(text, _SPEC)
    isolated = tuple(shape_text(ch, _SPEC)[0][3].glyphs[0] for ch in reversed(text))
    assert (start, end, level) == (0, len(text), 1)
    assert run.glyphs != isolated
    assert all(run.glyphs)
    assert run.clusters == tuple(reversed(range(len(text))))


def test_ligature_and_kerning_features():
    _require_family("Noto Sans")
    ligature = shape_text("ffi", _SPEC)[0][3]
    plain = shape_text("ffi", replace(_SPEC, features=(("liga", 0),)))[0][3]
    assert len(ligature.glyphs) < len(plain.glyphs) == 3
    assert TextLayout("AV", _SPEC).width < TextLayout("AV", replace(_SPEC, kerning=False)).width
    lay = TextLayout("ffi", _SPEC)
    assert [lay.hitTest(lay.cursorToX(i)[0], 0) for i in range(4)] == list(range(4))


def test_family_emoji_shapes_as_one_glyph():
    _require_family("Noto Color Emoji")
    text = "👨‍👩‍👧"
    [(start, end, _, run)] = shape_text(text, _SPEC)
    assert (start, end) == (0, 5)
    assert len(run.glyphs) == 1
    assert run.glyphs[0] != 0
    assert run.typeface.getFamilyName() == "Noto Color Emoji"
    assert run.boundaries == (0, 5)


def test_hb_faces_survive_font_cache_churn_across_threads():
    texts = ["ffi", "👨‍👩‍👧", "مرحبا", "世界"]

    def measure(i):
        text = texts[i % len(texts)]
        spec = replace(_SPEC, pixel_size=10 + i / 64)
        return TextLayout(text, spec).width

    with ThreadPoolExecutor(max_workers=4) as pool:
        widths = list(pool.map(measure, range(540)))
    assert all(width > 0 for width in widths)
    assert widths[0] == measure(0)


def test_spacing_applied_after_shaping():
    text = "ffi café"
    spec = replace(_SPEC, letter_spacing=1.5, word_spacing=2.0)
    assert TextLayout(text, spec).width - TextLayout(text, _SPEC).width == pytest.approx(14.0)


def test_empty_and_hard_lines():
    empty = TextLayout("", _SPEC)
    assert empty.width == 0
    assert empty.lines[0].start == empty.lines[0].end == 0
    assert empty.lines[0].baseline == empty.lines[0].ascent
    assert empty.cursorRect(0) == (0., 0., 1., empty.height)
    text = "a\r\nb\u2028c\u2029"
    layout = TextLayout(text, _SPEC)
    assert [(line.start, line.end, line.hard_break) for line in layout.lines] == [
        (0, 1, True), (3, 4, True), (5, 6, True), (7, 7, False),
    ]
    assert layout.lineForIndex(2) == 0
    assert layout.lineForIndex(3) == 1
    assert layout.lineAt(-1) == 0 and layout.lineAt(layout.height) == 3
    assert layout.nextCursorPosition(1) == 3
    assert layout.previousCursorPosition(3) == 1


@pytest.mark.parametrize("alignment,fraction", [(HAlign.Left, 0), (HAlign.Center, .5), (HAlign.Right, 1)])
def test_alignment(alignment, fraction):
    layout = TextLayout("abc", _SPEC, LayoutOptions(width=100, align=alignment))
    assert layout.lines[0].x == pytest.approx((100 - layout.width) * fraction)
    assert layout.cursorToX(0)[0] == layout.lines[0].x


def test_line_height_and_fallback_metrics():
    layout = TextLayout("a\n你好 😀", _SPEC, LayoutOptions(line_height=2.0))
    m = FontResolver().metrics(_SPEC)
    assert isclose(layout.lines[1].y, m.height * 2)
    assert all(line.baseline == line.y + line.ascent for line in layout.lines)
    assert layout.height >= m.height * 4


@pytest.mark.parametrize("tabs", [None, 24., 40., 100.])
def test_tab_stop(tabs):
    layout = TextLayout("a\tb\tc", _SPEC, LayoutOptions(tab_width=tabs))
    step = tabs or 8 * TextLayout(" ", _SPEC).width
    assert layout.cursorToX(2)[0] == pytest.approx(step)
    assert layout.cursorToX(4)[0] == pytest.approx(2 * step)


@pytest.mark.parametrize("width", [0., 15., 35., 75., 200.])
@pytest.mark.parametrize("mode", list(WrapMode))
def test_wrap_modes(width, mode):
    text = "abcdefghij 你好，世界。 abc"
    layout = TextLayout(text, _SPEC, LayoutOptions(width=width, wrap=mode))
    assert layout.minIntrinsicWidth <= layout.naturalWidth
    assert layout.lines[0].start == 0 and layout.lines[-1].end == len(text)
    assert "".join(text[line.start:line.end] for line in layout.lines) == text
    if mode == WrapMode.NoWrap:
        assert len(layout.lines) == 1
    if mode in {WrapMode.WrapAnywhere, WrapMode.WrapAtWordBoundaryOrAnywhere}:
        for line in layout.lines:
            assert line.width <= width + .01 or len(grapheme_boundaries(text[line.start:line.end])) == 2


@pytest.mark.parametrize("wrap", [WrapMode.WordWrap, WrapMode.WrapAtWordBoundaryOrAnywhere])
def test_mixed_cjk_wrapping(wrap):
    text = ("KestrelUI fits mixed text 你好，欢迎来到世界。 British English and 日本語。 " * 8)[:300]
    layout = TextLayout(text, _SPEC, LayoutOptions(width=200, wrap=wrap))
    assert len(layout.lines) > 2
    assert all(line.width <= 200.5 for line in layout.lines)
    assert all(text[line.start] not in "，。" for line in layout.lines)


@pytest.mark.parametrize("text", [
    "", "abc", "abc אבג def", "مرحبا abc 世界", "a\u0308 🇨🇦 👨‍👩‍👧\nxyz",
    "soft\u200bhyphen\u00adword \t second", "אבג\u2028abc def", "abc \u2067אב\u2069 def",
])
@pytest.mark.parametrize("width", [None, 37., 72.])
@pytest.mark.parametrize("direction", [TextDirection.Auto, TextDirection.LeftToRight, TextDirection.RightToLeft])
def test_caret_hit_test_roundtrip(text, width, direction):
    layout = TextLayout(text, _SPEC, LayoutOptions(
        width=width, wrap=WrapMode.WrapAtWordBoundaryOrAnywhere, direction=direction,
    ))
    for i in grapheme_boundaries(text):
        x, line = layout.cursorToX(i)
        assert line == layout.lineForIndex(i)
        assert layout.hitTest(x, layout.lines[line].y) == i


def test_split_selection_and_visual_movement():
    layout = TextLayout("abc אבג def", _SPEC)
    x = [layout.cursorToX(i)[0] for i in range(12)]
    assert x[0] < x[1] < x[2] < x[3]
    assert x[4] > x[5] > x[6]
    assert x[7] < x[8] < x[9] < x[10] < x[11]
    assert len(layout.selectionRects(2, 6)) == 2
    assert layout.selectionRects(6, 2) == layout.selectionRects(2, 6)
    assert layout.leftCursorPosition(5) == 6
    assert layout.rightCursorPosition(5) == 4
    assert layout.cursorToX(5, trailing=True)[0] < x[5]


def test_word_and_grapheme_navigation():
    layout = TextLayout("can't 你好 e\u0301", _SPEC)
    assert layout.nextWordBoundary(1) == 5
    assert layout.previousWordBoundary(5) == 0
    assert layout.wordAt(7) == (7, 8)
    assert layout.nextCursorPosition(9) == 11
    assert layout.previousCursorPosition(11) == 9
    assert layout.wordAt(11) == (9, 11)


def test_scaled_caret_line_boxes_and_preedit():
    layout = TextLayout("ab", _SPEC, LayoutOptions(preedit=(1, "你好", 1)))
    assert layout.text == "a你好b"
    assert layout.preeditCursor == 2
    assert layout.width > TextLayout("ab", _SPEC).width
    assert layout.cursorRect(layout.preeditCursor)[3] == layout.height
    assert layout.selectionRects(1, 3)[0][2] == pytest.approx(
        layout.cursorToX(3)[0] - layout.cursorToX(1)[0]
    )


def test_max_lines_and_elision():
    text = "Start\nMore\nLast"
    plain = TextLayout(text, _SPEC, LayoutOptions(width=60, max_lines=1))
    assert len(plain.lines) == 1 and plain.lines[0].end == 5
    for mode in ("left", "right", "middle"):
        elided = TextLayout(text, _SPEC, LayoutOptions(width=60, max_lines=1, elide=mode))
        assert len(elided.lines) == 1 and elided.lines[0].end == len(text)
        assert elided.width <= 60
        assert plain.naturalWidth == elided.naturalWidth


def test_elision_preserves_base_direction_and_cut_isolate_scope():
    source = "אבג hello"
    result = elideText(source, _SPEC, "left", 45)
    assert resolve_bidi(result).paragraph_level == 1
    source = "abc \u2067one two three\u2069"
    left = elideText(source, _SPEC, "left", 50)
    assert left.count("\u2067") == left.count("\u2069")
    right = elideText(source, _SPEC, "right", 65)
    assert right.count("\u2067") == right.count("\u2069")
    assert elideText("Hello", _SPEC, "right", 0.01) == ""


def _elision_cases():
    random = Random(349091)
    choices = ["a", "f", "i", "b", " ", "e\u0301", "你", "。", "文", "م", "ב", "😊", "👨‍👩‍👧", "🇯🇵", "\t", "\n"]
    return [
        (
            "".join(random.choices(choices, k=random.randrange(1, 40))),
            random.choice(["left", "middle", "right"]),
            random.uniform(0, 180),
        )
        for _ in range(200)
    ]


@pytest.mark.parametrize("text,mode,width", _elision_cases(), ids=[str(i) for i in range(200)])
def test_seeded_elision_fits(text, mode, width):
    out = elideText(text, _SPEC, mode, width)
    assert TextLayout(out, _SPEC).width <= width + 1e-7
    if out and out != text:
        assert "…" in out
        prefix, suffix = out.strip("\u200f\u200e").split("…")
        boundaries = grapheme_boundaries(text)
        assert text.startswith(prefix) and len(prefix) in boundaries
        assert text.endswith(suffix) and len(text) - len(suffix) in boundaries


def test_raster_glyphs_color_emoji_and_selection_geometry():
    _require_family("Noto Color Emoji")
    text = "Site 你好 مرحبا 😀"
    layout = TextLayout(text, _SPEC)
    surface = skia.Surface(400, 60)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    layout.draw(canvas, 0, 0, skia.ColorBLACK)
    emoji_color = False
    pixels = surface.toarray()
    for start, end in [(0, 4), (5, 7), (8, 13), (14, 15)]:
        [(x, _, width, _)] = layout.selectionRects(start, end)
        region = pixels[:, round(x):round(x + width), :3]
        assert (region < 255).any()
        if start == 14:
            emoji_color = (region[:, :, 0] != region[:, :, 1]).any()
    assert emoji_color
    canvas.clear(skia.ColorWHITE)
    start, end = 3, 12
    layout.draw(canvas, 0, 0, skia.ColorBLACK, [Selection(start, end, 0xFF00FF00, 0xFF000000)])
    pixels = surface.toarray()
    expected = set()
    for x, _, width, _ in layout.selectionRects(start, end):
        expected.update(range(round(x), round(x + width)))
    actual = {i for i, pixel in enumerate(pixels[0]) if tuple(pixel[:3]) == (0, 255, 0)}
    assert all(any(abs(x - y) <= 1 for y in actual) for x in expected)
    assert all(any(abs(x - y) <= 1 for y in expected) for x in actual)


def test_draw_decorations_preedit_offset_and_clip():
    layout = TextLayout("abcdef", replace(_SPEC, underline=True, strikeout=True, overline=True),
                        LayoutOptions(preedit=(2, "哈", 1)))
    surface = skia.Surface(140, 60)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    layout.draw(canvas, 10, 8, skia.ColorBLACK, clip=(4, 0, 23, 30))
    pixels = surface.toarray()
    assert (pixels[8:38, 14:37, :3] < 255).any()
    assert (pixels[:, :14] == 255).all() and (pixels[:, 37:] == 255).all()
    assert (pixels[:8] == 255).all() and (pixels[38:] == 255).all()


def test_foreground_selection_tints_only_the_selected_text():
    layout = TextLayout("ab abc", _SPEC)
    surface = skia.Surface(120, 40)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    layout.draw(canvas, 0, 0, skia.ColorBLACK, [Selection(1, 3, 0, skia.ColorRED)])
    pixels = surface.toarray()
    order = surface.imageInfo().colorType()
    red, green = (0, 1) if order == skia.ColorType.kRGBA_8888_ColorType else (2, 1)
    tinted = pixels[:, :, red] > pixels[:, :, green]
    assert tinted.any()
    [(x, _, width, _)] = layout.selectionRects(1, 3)
    assert not tinted[:, :max(0, round(x) - 1)].any()
    assert not tinted[:, round(x + width) + 1:].any()
