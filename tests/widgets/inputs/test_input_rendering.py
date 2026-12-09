"""Pixel and responsiveness regressions for the Kite input controls."""

from time import perf_counter

import pytest

from kiteui.core import QPoint, Qt
from kiteui.gui import kiteDarkPalette, kiteLightPalette
from kiteui.gui.tokens import tokenColor
from kiteui.test import QTest
from kiteui.widgets import QComboBox, QLineEdit, QSpinBox, QStyle, QWidget


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("dark", [False, True])
def test_focus_ring_border_placeholder_and_caret_pixels(offscreen, dark):
    dpr = int(offscreen.primaryScreen().devicePixelRatio())
    offscreen.setPalette(kiteDarkPalette() if dark else kiteLightPalette())
    edit = QLineEdit()
    edit.resize(160, 32)
    edit.show()
    edit.setFocus()
    offscreen.processEvents()
    y = 16 * dpr
    img = edit.grab().toImage()
    assert img.pixelColor(3 * dpr, y) == tokenColor("accent", dark)
    assert img.pixelColor(0, y) != tokenColor("window", dark)
    caret_x = edit.inputMethodQuery(Qt.ImCursorRectangle).x() * dpr
    caret_color = tokenColor("text", dark)
    assert [x for x in range(8 * dpr, 15 * dpr) if img.pixelColor(x, y) == caret_color] == list(range(caret_x, caret_x + dpr))
    edit.setProperty("invalid", True)
    assert edit.grab().toImage().pixelColor(3 * dpr, y) == tokenColor("danger", dark)
    edit.clearFocus()
    edit.setPlaceholderText("Example placeholder")
    img = edit.grab().toImage()
    color = tokenColor("text-secondary", dark)
    pixels = (img.pixelColor(x, y) for x in range(10 * dpr, 143 * dpr) for y in range(6 * dpr, 25 * dpr))
    assert any(max(abs(a - b) for a, b in zip(pixel.getRgb(), color.getRgb())) <= 8 for pixel in pixels)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("cls", [QSpinBox, QComboBox])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_glyph_ink_inside_subcontrol(offscreen, cls, direction):
    control = cls()
    if isinstance(control, QSpinBox):
        control.setValue(5)
    control.setLayoutDirection(direction)
    control.resize(140, 32)
    control.show()
    offscreen.processEvents()
    image = control.grab().toImage()
    dpr = int(control.devicePixelRatio())
    if isinstance(control, QSpinBox):
        option = control._style_option()
        rect = control.style().subControlRect(QStyle.CC_SpinBox, option, QStyle.SC_SpinBoxUp, control)
    else:
        x = 116 if direction == Qt.LeftToRight else 6
        rect = control.rect().adjusted(x, 8, -(140 - x - 18), -8)
    color = tokenColor("text")
    def dark(pixel):
        return all(a <= b + 160 for a, b in zip(pixel.getRgb()[:3], color.getRgb()[:3]))
    assert any(dark(image.pixelColor(x, y))
               for x in range((rect.left() + 4) * dpr, (rect.right() - 3) * dpr)
               for y in range((rect.top() + 3) * dpr, (rect.bottom() - 1) * dpr))


def test_ime_adds_pixels_only_in_preedit_span(offscreen):
    root = QWidget()
    root.resize(200, 100)
    edit = QLineEdit(root)
    edit.resize(160, 32)
    root.show()
    edit.setFocus()
    offscreen.processEvents()
    before = edit.grab().toImage()
    x = edit.inputMethodQuery(Qt.ImCursorRectangle).x()
    QTest.inputMethod(edit, preedit="ni", cursor=0)
    after = edit.grab().toImage()
    width = round(edit._visual().width)
    diff = [(i, j) for j in range(32) for i in range(160) if before.pixel(i, j) != after.pixel(i, j)]
    assert diff and all(x <= i <= x + width and 4 <= j < 28 for i, j in diff)
    assert max(sum(j == y for _, j in diff) for y in range(32)) >= width - 1


def test_editor_speed_and_popup_virtualization(offscreen):
    edit = QLineEdit()
    edit.resize(120, 32)
    edit.show()
    edit.setFocus()
    offscreen.processEvents()
    start = perf_counter()
    QTest.keyClicks(edit, "a" * 1000)
    assert len(edit.text()) == 1000
    assert perf_counter() - start < 1.5
    edit.setText("abcd" * 2500)
    QTest.keyClick(edit, Qt.Key_Home)
    elapsed = []
    for _ in range(5):
        start = perf_counter()
        QTest.keyClick(edit, Qt.Key_End)
        edit.repaint()
        elapsed.append(perf_counter() - start)
        assert edit.rect().contains(edit.inputMethodQuery(Qt.ImCursorRectangle))
        QTest.keyClick(edit, Qt.Key_Home)
    assert sorted(elapsed)[2] < .015
    edit.close()
    combo = QComboBox()
    combo.resize(140, 32)
    combo.addItems("Row " + str(i) for i in range(1000))
    combo.show()
    offscreen.processEvents()
    start = perf_counter()
    QTest.mouseClick(combo, pos=QPoint(125, 16))
    assert perf_counter() - start < .080
    assert offscreen.activePopupWidget()._rows == 10
