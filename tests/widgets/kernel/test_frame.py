import pytest

from kestrelui.core import QMargins, QRect, QSize
from kestrelui.gui import QColor, QPalette, kestrelDarkPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.widgets import QFrame, QStyle, QStyleOptionFrame, QVBoxLayout, QWidget


def test_default_frame(offscreen):
    frame = QFrame()
    assert frame.frameStyle() == QFrame.Plain | QFrame.NoFrame
    assert frame.frameWidth() == 0
    assert frame.lineWidth() == 1
    assert frame.midLineWidth() == 0
    assert frame.frameRect() == frame.rect()


@pytest.mark.parametrize("shape", list(QFrame.Shape))
@pytest.mark.parametrize("shadow", list(QFrame.Shadow))
def test_frame_properties(offscreen, shape, shadow):
    frame = QFrame()
    frame.setFrameShadow(shadow)
    frame.setFrameShape(shape)
    assert frame.frameStyle() == shape | shadow
    assert frame.frameShape() is shape
    assert frame.frameShadow() is shadow
    frame.setLineWidth(3)
    frame.setMidLineWidth(2)
    if shape == QFrame.NoFrame:
        expected = 0
    elif shape == QFrame.WinPanel:
        expected = 2
    elif shape == QFrame.StyledPanel:
        expected = 1
    elif shape in (QFrame.Box, QFrame.HLine, QFrame.VLine) and shadow != QFrame.Plain:
        expected = 8
    else:
        expected = 3
    assert frame.frameWidth() == expected
    assert frame.contentsMargins() == QMargins(expected, expected, expected, expected)


@pytest.mark.parametrize("shape", [QFrame.Box, QFrame.Panel, QFrame.StyledPanel])
@pytest.mark.parametrize("shadow", [QFrame.Plain, QFrame.Raised, QFrame.Sunken])
@pytest.mark.parametrize("dark", [True, False])
def test_flat_frame_pixels(offscreen, shape, shadow, dark):
    if dark:
        offscreen.setPalette(kestrelDarkPalette())
    frame = QFrame()
    frame.resize(56, 40)
    frame.setFrameStyle(shape | shadow)
    frame.setLineWidth(5)
    frame.setMidLineWidth(3)
    image = frame.grab().toImage()
    assert image.pixelColor(28, 0) == tokenColor("border", dark)
    assert image.pixelColor(28, 1) == tokenColor("window", dark)
    assert image.pixelColor(0, 0) == tokenColor("window", dark)


@pytest.mark.parametrize("shape", [QFrame.HLine, QFrame.VLine])
@pytest.mark.parametrize("dark", [True, False])
def test_frame_separator(offscreen, shape, dark):
    if dark:
        offscreen.setPalette(kestrelDarkPalette())
    frame = QFrame()
    frame.setFrameShape(shape)
    assert frame.sizeHint() == (QSize(-1, 3) if shape == frame.HLine else QSize(3, -1))
    frame.resize(41, 41)
    image = frame.grab().toImage()
    assert image.pixelColor(20, 20) == tokenColor("divider", dark)
    x, y = (20, 21) if shape == frame.HLine else (21, 20)
    assert image.pixelColor(x, y) == tokenColor("window", dark)


def test_frame_margins_and_layout(offscreen):
    frame = QFrame()
    frame.setFrameStyle(QFrame.Panel | QFrame.Plain)
    frame.setLineWidth(3)
    frame.setContentsMargins(2, 4, 6, 8)
    frame.resize(100, 80)
    frame.setFrameRect(QRect(1, 2, 96, 74))
    assert frame.contentsRect() == QRect(6, 9, 82, 56)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 0)
    child = QWidget()
    layout.addWidget(child)
    frame.show()
    assert child.geometry() == frame.contentsRect()
    frame.resize(110, 90)
    assert frame.frameRect() == QRect(1, 2, 106, 84)
    frame.setFrameRect(QRect())
    assert frame.frameRect() == frame.rect()
    assert frame.contentsMargins() == QMargins(5, 7, 9, 11)
    assert child.geometry() == frame.contentsRect()


def test_frame_style_and_subclass_option(offscreen):
    frame = QFrame()
    frame.resize(100, 80)
    frame.setFrameStyle(QFrame.StyledPanel | QFrame.Sunken)
    frame.setLineWidth(3)
    frame.setMidLineWidth(2)
    option = QStyleOptionFrame()
    frame.initStyleOption(option)
    assert option.rect == frame.frameRect()
    assert option.frameShape == QFrame.StyledPanel
    assert option.state & QStyle.State_Sunken
    assert option.lineWidth == 3
    assert option.midLineWidth == 2
    palette = frame.palette()
    palette.setColor(QPalette.Mid, QColor("red"))
    frame.setPalette(palette)
    assert frame.grab().toImage().pixelColor(25, 0) == QColor("red")
