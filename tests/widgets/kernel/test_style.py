import pytest

from kestrelui.core import QPoint, QRect, QSize, Qt
from kestrelui.gui import QColor, QIcon, QPainter, QPixmap
from kestrelui.gui.glyphs import GLYPHS
from kestrelui.test import QTest, grabWindow
from kestrelui.widgets import (
    KestrelStyle, QCommonStyle, QProxyStyle, QStyle, QStyleFactory, QStyleOption,
    QStyleOptionButton, QStyleOptionComplex, QStyleOptionFocusRect, QToolButton, QWidget,
)
from kestrelui.widgets.style import kestrel
from kestrelui.widgets.style.kestrel._glyphs import _paths


@pytest.mark.parametrize("glyph", list(GLYPHS))
@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
def test_all_builtin_glyphs(offscreen, glyph):
    dpr = offscreen.primaryScreen().devicePixelRatio()
    pixmap = QPixmap(int(16 * dpr), int(16 * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        offscreen.style().drawGlyph(glyph, painter, QRect(0, 0, 16, 16))
    image = pixmap.toImage()
    pixels = [image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())]
    assert 0 < sum(pixels) < len(pixels) * 255
    assert _paths(glyph, 16) is _paths(glyph, 16)


@pytest.mark.parametrize(("table", "register", "method", "args"), [
    ("_primitives", "register_primitive", "drawPrimitive", (None, None)),
    ("_controls", "register_control", "drawControl", (None, None)),
    ("_complex", "register_complex_control", "drawComplexControl", (None, None)),
    ("_sub_elements", "register_sub_element", "subElementRect", (None,)),
    ("_sub_controls", "register_sub_control", "subControlRect", (None, QStyle.SC_None)),
    ("_contents", "register_contents", "sizeFromContents", (None, QSize(7, 9))),
    ("_hit_tests", "register_hit_test", "hitTestComplexControl", (None, QPoint())),
    ("_metrics", "register_pixel_metric", "pixelMetric", ()),
    ("_hints", "register_style_hint", "styleHint", ()),
])
def test_registry_dispatch_and_fallback(monkeypatch, table, register, method, args):
    custom = 0xF000ABCD
    style, common = KestrelStyle(), QCommonStyle()
    assert getattr(style, method)(custom, *args) == getattr(common, method)(custom, *args)
    marker = object()
    monkeypatch.setitem(getattr(kestrel, table), custom, None)

    @getattr(kestrel, register)(custom)
    def handle(instance, *args):
        assert instance is style
        return marker

    assert getattr(style, method)(custom, *args) is marker


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("alignment", [Qt.AlignLeft, Qt.AlignRight, Qt.AlignCenter, Qt.AlignBottom])
def test_alignment(direction, alignment):
    bounds = QRect(10, 20, 56, 30)
    rect = QStyle.alignedRect(direction, alignment, QSize(6, 8), bounds)
    assert bounds.contains(rect)
    if alignment & Qt.AlignLeft:
        assert rect.x() == (60 if direction == Qt.RightToLeft else 10)
    if alignment & Qt.AlignRight:
        assert rect.x() == (10 if direction == Qt.RightToLeft else 60)
    if alignment & Qt.AlignBottom:
        assert rect.bottom() == bounds.bottom()
    assert QStyle.visualRect(direction, bounds, QStyle.visualRect(direction, bounds, rect)) == rect


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("value", [-100, -25, 0, 100, 155])
def test_slider_styles(reverse, value):
    position = QStyle.sliderPositionFromValue(-25, 100, value, 250, reverse)
    assert 0 <= position <= 250
    assert QStyle.sliderValueFromPosition(-25, 100, position, 250, reverse) == max(-25, min(value, 100))


def test_style_option_snapshot(offscreen):
    widget = QWidget()
    widget.show()
    QTest.mouseMove(widget)
    option = QStyleOptionButton()
    option.initFrom(widget)
    assert option.styleObject is widget
    assert option.state & QStyle.State_Enabled
    assert option.state & QStyle.State_Window
    assert option.state & QStyle.State_MouseOver
    copy = QStyleOptionButton(option)
    option.rect.setWidth(1)
    assert copy.rect == widget.rect()
    assert QStyleOptionComplex().subControls == QStyle.SC_All
    assert QStyleOption().styleObject is None


def test_proxy_lifecycle_and_style_polish(offscreen):
    class Style(QProxyStyle):
        def __init__(self):
            super().__init__()
            self.polished = []

        def polish(self, target):
            self.polished.append(target)
            return super().polish(target)

    assert QStyleFactory.keys() == ["Kestrel"]
    assert isinstance(QStyleFactory.create("kEstreL"), KestrelStyle)
    assert QStyleFactory.create("missing") is None
    widget = QWidget()
    widget.show()
    style = Style()
    offscreen.setStyle(style)
    assert style.baseStyle().proxy() is style
    assert style.polished[0] is offscreen and style.polished[-1] is widget
    assert style.pixelMetric(QStyle.PM_LayoutLeftMargin) == 16
    assert style.pixelMetric(QStyle.PM_LayoutHorizontalSpacing) == 8
    assert not style.standardIcon(QStyle.SP_MessageBoxInformation).isNull()


def test_hover_press_transitions_with_animations_disabled(offscreen):
    class Pressed(QWidget):
        def mousePressEvent(self, event):
            event.accept()

    widget = Pressed()
    widget.show()
    style = widget.style()
    QTest.mouseMove(widget)
    assert style.hoverProgress(widget) == 1
    QTest.mousePress(widget)
    assert style.pressProgress(widget) == 1
    QTest.mouseRelease(widget)
    assert style.pressProgress(widget) == 0
    QTest.mouseMove(widget, QPoint(-2, -2))
    assert style.hoverProgress(widget) == 0


@pytest.mark.parametrize("focus,keyboard", [(True, True), (True, False), (False, True)])
def test_focus_primitive(offscreen, focus, keyboard):
    option = QStyleOptionFocusRect()
    option.rect = QRect(3, 3, 40, 32)
    if focus:
        option.state |= QStyle.State_HasFocus
    if keyboard:
        option.state |= QStyle.State_KeyboardFocusChange
    pixmap = QPixmap(46, 38)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        offscreen.style().drawPrimitive(QStyle.PE_FrameFocusRect, option, painter)
    image = pixmap.toImage()
    assert (image.pixelColor(20, 0).alpha() > 0) is (focus and keyboard)
    assert image.pixelColor(20, 16) == QColor(Qt.transparent)


@pytest.mark.parametrize("offscreen", (1, 2), indirect=True)
@pytest.mark.parametrize("nested", (False, True))
def test_stylesheet_paints_tool_arrow_through_standard_icon_proxy(offscreen, nested):
    dpr = int(offscreen.primaryScreen().devicePixelRatio())

    class IconStyle(QProxyStyle):
        def standardIcon(self, icon, option=None, widget=None):
            if icon == QStyle.SP_DialogApplyButton:
                pixmap = QPixmap(16, 16)
                pixmap.fill(QColor("#277ddd"))
                return QIcon(pixmap)
            return super().standardIcon(icon, option, widget)

    host = QWidget()
    host.resize(132, 70)
    button = QToolButton(host)
    button.setGeometry(10, 10, 100, 40)
    button.setArrowType(Qt.DownArrow)
    offscreen.setStyleSheet("QToolButton { background:#275b33; border:none; color:white }")
    offscreen.setStyle(IconStyle(QProxyStyle()) if nested else IconStyle())
    host.show()
    offscreen.processEvents()
    image = grabWindow(host)
    assert image.pixelColor(14 * dpr, 14 * dpr).name() == "#275b33"
    assert any(image.pixelColor(x, y).lightness() > 180
               for x in range(50 * dpr, 70 * dpr) for y in range(20 * dpr, 40 * dpr))
    icon = button.style().standardIcon(QStyle.SP_DialogApplyButton, None, button)
    assert icon.pixmap(16, 16).toImage().pixelColor(8, 8).name() == "#277ddd"
