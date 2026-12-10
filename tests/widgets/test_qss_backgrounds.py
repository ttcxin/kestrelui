"""Composed QSS background pixels checked against independent Qt 5 probes."""

import pytest

from kiteui.core import Qt
from kiteui.gui import QColor, QImage, QPalette
from kiteui.test import grabWindow, offscreen
from kiteui.widgets import QFrame, QLabel, QSlider, QWidget


WINDOW = "#31465a"
PANEL = "#275b33"
FILL = "#943c26"
BASE = "#29415b"
BUTTON = "#564731"
TOOLTIP = "#463156"
STAMP = "#277ddd"
BORDER = "#169b4e"


class Bare(QWidget):
    pass


class Frame(QFrame):
    pass


class Caption(QLabel):
    pass


class Track(QSlider):
    pass


@pytest.fixture(params=(1, 2))
def scene(request):
    with offscreen(request.param) as app:
        palette = app.palette()
        for role, color in ((QPalette.Window, WINDOW), (QPalette.Base, BASE),
                            (QPalette.Button, BUTTON), (QPalette.ToolTipBase, TOOLTIP)):
            palette.setColor(role, QColor(color))
        app.setPalette(palette)
        host = QWidget()
        host.setObjectName("host")
        host.resize(132, 70)
        yield app, host, request.param


def child_in(host, cls):
    child = cls(host)
    child.setGeometry(10, 10, 100, 40)
    if isinstance(child, QSlider):
        child.setOrientation(Qt.Horizontal)
        child.setValue(50)
    return child


def pixels(scene, *points, presented=False):
    app, host, dpr = scene
    host.show()
    app.processEvents()
    image = grabWindow(host) if presented else host.grab().toImage()
    assert image.devicePixelRatio() == dpr
    return tuple(image.pixelColor(x * dpr, y * dpr).name() for x, y in points)


@pytest.mark.parametrize("cls", (QWidget, Bare, QFrame, Frame, QLabel, Caption, QSlider, Track))
@pytest.mark.parametrize("styled_attribute", (False, True))
def test_background_box_paint_eligibility(scene, cls, styled_attribute):
    app, host, dpr = scene
    child = child_in(host, cls)
    child.setObjectName("target")
    child.setAttribute(Qt.WA_StyledBackground, styled_attribute)
    app.setStyleSheet(f"#host {{ background:{PANEL} }} QWidget#target {{ background:{FILL} }}")
    expected = FILL if cls is not Bare or styled_attribute else PANEL
    assert pixels(scene, (4, 4), (12, 12)) == (PANEL, expected)
    assert pixels(scene, (4, 4), (12, 12), presented=True) == (PANEL, expected)
    assert child.grab().toImage().pixelColor(2 * dpr, 2 * dpr).name() == FILL


@pytest.mark.parametrize("selector,match", (
    ("QWidget", True), ("QFrame", True), ("QLabel", True), ("Caption", True),
    (".QWidget", False), (".Caption", True), ("#target", True), ("#wrong", False),
    ("QLabel[tone=true]", True), ("QLabel[tone=false]", False), ("[objectName=target]", True),
    ("QWidget[tone=true] > QLabel", False),
))
def test_background_selectors_on_python_subclass(scene, selector, match):
    app, host, _ = scene
    child = child_in(host, Caption)
    child.setObjectName("target")
    child.setProperty("tone", True)
    app.setStyleSheet(f"{selector} {{ background-color:{FILL} }} #host {{ background:{PANEL} }}")
    assert pixels(scene, (12, 12)) == (FILL if match else PANEL,)


@pytest.mark.parametrize("cls", (QWidget, Frame, Caption, Track))
@pytest.mark.parametrize("declaration,expected", (
    ("background-color:none", PANEL), ("background:none", PANEL),
    ("background-color:transparent", PANEL), ("background:transparent", PANEL),
    ("background-image:none", FILL), ("background-color:chart", FILL),
))
def test_background_clear_cascade(scene, cls, declaration, expected):
    app, host, _ = scene
    child = child_in(host, cls)
    child.setObjectName("target")
    app.setStyleSheet(f"QWidget {{ background:{FILL}; padding:1px }} "
                      f"#host {{ background:{PANEL} }} #target {{ {declaration} }}")
    assert pixels(scene, (12, 12)) == (expected,)
    brush = child.palette().color(QPalette.Window)
    if "transparent" in declaration:
        assert brush.alpha() == 0
    else:
        assert brush.name() == (WINDOW if expected == PANEL else FILL)


@pytest.mark.parametrize("function,channels", (("rgba", "255,255,255"), ("hsva", "0,0,255"),
                                                ("hsla", "0,0,255")))
@pytest.mark.parametrize("alpha,channel", (
    ("0", 0), ("1", 255), ("1.000", 255), (".5", 127), ("0.133", 33),
    ("2.0", 2), ("127.5", 128), ("255", 255), ("25%", 64), ("50%", 127),
))
def test_functional_alpha_in_background(scene, function, channels, alpha, channel):
    app, host, _ = scene
    frame = child_in(host, Frame)
    app.setStyleSheet(f"#host {{ background:black }} "
                      f"Frame {{ background:{function}({channels},{alpha}) }}")
    assert pixels(scene, (12, 12)) == (QColor(channel, channel, channel).name(),)
    assert frame.palette().window().color().alpha() == channel


@pytest.mark.parametrize("cls", (Bare, Caption, Track))
@pytest.mark.parametrize("auto_fill", (False, True))
def test_unmatched_children_paint_only_their_own_auto_fill(scene, cls, auto_fill):
    app, host, _ = scene
    child = child_in(host, cls)
    child.setAutoFillBackground(auto_fill)
    app.setStyleSheet(f"#host {{ background-color:{PANEL} }}")
    assert child.palette().color(QPalette.Window).name() == WINDOW
    assert pixels(scene, (12, 12)) == (WINDOW if auto_fill else PANEL,)


@pytest.mark.parametrize("cls", (QWidget, Bare, Caption, Track))
@pytest.mark.parametrize("explicit_role", (QPalette.Window, QPalette.ToolTipBase))
def test_matched_box_suppresses_auto_fill_until_cleared(scene, cls, explicit_role):
    app, host, _ = scene
    child = child_in(host, cls)
    child.setObjectName("target")
    child.setBackgroundRole(explicit_role)
    child.setAutoFillBackground(True)
    sheet = f"#host {{ background:{PANEL} }} "
    app.setStyleSheet(sheet + f"#target {{ background-color:{FILL}; margin:4px }}")
    assert pixels(scene, (12, 12), (18, 18)) == (PANEL, PANEL if cls is Bare else FILL)
    assert not child.autoFillBackground()
    for role in (QPalette.Window, QPalette.Base, QPalette.Button, explicit_role):
        assert child.palette().color(role).name() == FILL
    assert child.palette().color(QPalette.ToolTipBase).name() == (
        TOOLTIP if explicit_role == QPalette.Window else FILL)
    # An explicit request after polish uses the newly resolved brush.
    child.setAutoFillBackground(True)
    assert pixels(scene, (12, 12)) == (FILL,)
    app.setStyleSheet(sheet + "#target { background-color:none }")
    assert child.autoFillBackground()
    assert pixels(scene, (12, 12)) == (WINDOW if explicit_role == QPalette.Window else TOOLTIP,)


@pytest.mark.parametrize("clip", ("border", "padding", "content", "margin"))
@pytest.mark.parametrize("origin,stamp_start", (("border", 3), ("padding", 5), ("content", 10)))
def test_image_origin_and_color_clip_are_independent(scene, tmp_path, clip, origin, stamp_start):
    _, host, _ = scene
    frame = child_in(host, QFrame)
    sample = QImage(4, 4, QImage.Format_ARGB32)
    sample.fill(QColor(STAMP))
    stamp = tmp_path / "stamp.png"
    assert sample.save(str(stamp))
    frame.setStyleSheet(f"""margin:3px; border:2px solid {BORDER}; padding:5px;
        background-color:{FILL}; background-image:url("{stamp}");
        background-clip:{clip}; background-origin:{origin}; background-repeat:no-repeat;
        background-position:top left;""")
    coordinates = (1, 3, 5, 7, 9, 10, 14)
    clip_start = {"margin": 0, "border": 3, "padding": 5, "content": 10}[clip]
    expected = []
    for coordinate in coordinates:
        if 3 <= coordinate < 5:
            expected.append(BORDER)
        elif coordinate < clip_start:
            expected.append(WINDOW)
        elif stamp_start <= coordinate < stamp_start + 4:
            expected.append(STAMP)
        else:
            expected.append(FILL)
    assert pixels(scene, *((10 + n, 10 + n) for n in coordinates)) == tuple(expected)


@pytest.mark.parametrize("emphasized", (True, False))
def test_inspector_background_is_one_surface_around_text_and_slider(scene, emphasized):
    app, host, _ = scene
    host.setProperty("emphasis", emphasized)
    panel = Frame(host)
    panel.setObjectName("inspector")
    panel.setGeometry(7, 7, 118, 56)
    label = Caption("Gain", panel)
    label.setGeometry(5, 5, 50, 16)
    slider = Track(Qt.Horizontal, panel)
    slider.setValue(50)
    slider.setGeometry(8, 24, 100, 24)
    app.setStyleSheet(f"""
        QWidget {{ background-color:{WINDOW}; padding:1px; color:white }}
        QWidget[emphasis=true] > QFrame#inspector {{ background-color:{PANEL} }}
        QLabel, QSlider {{ background-color:none }}
        QFrame#inspector > QLabel {{ font-size:11px }}
        QSlider::groove:horizontal {{ background:#ecb346; height:4px }}
        QSlider::handle:horizontal {{ background:#87b6cd; width:14px; margin:-2px 0px }}
    """)
    background = PANEL if emphasized else WINDOW
    assert pixels(scene, (10, 10), (13, 13), (57, 24), (18, 33), (116, 53),
                  (34, 43), (65, 43)) == (background,) * 5 + ("#ecb346", "#87b6cd")
