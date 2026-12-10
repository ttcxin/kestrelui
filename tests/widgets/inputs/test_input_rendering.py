"""Pixel and responsiveness regressions for the Kestrel input controls."""

from time import perf_counter

import pytest

from kestrelui.core import QPoint, QRectF, Qt
from kestrelui.gui import QImage, QPainter, kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow
from kestrelui.widgets import QComboBox, QLineEdit, QSpinBox, QStyle, QWidget


def _field(stage, kind):
    if kind == "line":
        return QLineEdit(stage)
    if kind == "spin":
        return QSpinBox(stage)
    combo = QComboBox(stage)
    combo.setEditable(kind == "editable combo")
    return combo


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("kind", ["line", "spin", "editable combo"])
def test_read_only_fill_border_and_caret(offscreen, dark, kind):
    offscreen.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
    stage = QWidget()
    sink = QLineEdit(stage)
    control = _field(stage, kind)
    control.setGeometry(10, 40, 160, control.sizeHint().height())
    editor = control if kind == "line" else control.lineEdit()
    if kind == "spin":
        control.setSpecialValueText(" ")
        control.setReadOnly(True)
    else:
        editor.setReadOnly(True)
    stage.show()
    sink.setFocus()
    offscreen.processEvents()

    before = control.grab().toImage()
    assert before.pixelColor(70, 16) == tokenColor("window", dark)
    assert before.pixelColor(0, 16) == tokenColor("border", dark)
    caret_x = editor.inputMethodQuery(Qt.ImCursorRectangle).x() + (editor.x() if editor is not control else 0)
    assert before.pixelColor(caret_x, 16) == tokenColor("window", dark)

    QTest.mouseMove(control, pos=QPoint(145, 10))
    hover = control.grab().toImage()
    assert all(before.pixel(x, y) == hover.pixel(x, y) for y in range(32) for x in range(160))
    QTest.mouseMove(stage, pos=QPoint(5, 90))
    QTest.keyClick(sink, Qt.Key_Tab)
    assert editor.hasFocus()
    focused = control.grab().toImage()
    assert focused.pixelColor(70, 16) == tokenColor("window", dark)
    assert focused.pixelColor(caret_x, 16) == tokenColor("text", dark)
    QTest.keyClick(editor, Qt.Key_Tab)
    assert control.grab().toImage().pixelColor(caret_x, 16) == tokenColor("window", dark)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_input_text_starts_at_the_same_eight_pixel_inset(offscreen, direction):
    stage = QWidget()
    stage.resize(180, 225)
    sink = QLineEdit(stage)
    controls = [_field(stage, kind) for kind in ("line", "spin", "combo", "editable combo")]
    line, spin, combo, editable = controls
    line.setText("H")
    spin.setSpecialValueText("H")
    combo.addItem("H")
    editable.addItem("H")
    for index, control in enumerate(controls):
        control.setLayoutDirection(direction)
        control.setGeometry(10, 40 + index * 40, 140, control.sizeHint().height())
    stage.show()
    sink.setFocus()
    offscreen.processEvents()

    dpr = int(stage.devicePixelRatio())
    distances = []
    for control in controls:
        capture = control.grab().toImage()
        for leading in range(5 * dpr, 20 * dpr):
            x = leading if direction == Qt.LeftToRight else capture.width() - 1 - leading
            if any(capture.pixelColor(x, y).red() < 190 for y in range(7 * dpr, 25 * dpr)):
                distances.append(leading)
                break
    assert len(distances) == len(controls)
    assert len(set(distances)) == 1 and 8 * dpr <= distances[0] < 10 * dpr


def _assert_spin_ink(spin, image, half, glyph, fill, ink):
    dpr = int(spin.devicePixelRatio())
    reference = QImage(half.width() * dpr, half.height() * dpr, QImage.Format_ARGB32_Premultiplied)
    reference.setDevicePixelRatio(dpr)
    reference.fill(tokenColor(fill))
    with QPainter(reference) as painter:
        glyph_rect = QRectF((20 - 14) / 2, (half.height() - 14) / 2, 14, 14)
        spin.style().drawGlyph(glyph, painter, glyph_rect, spin.palette(), tokenColor(ink))
    for y in range(4 * dpr, 9 * dpr):
        for x in range(5 * dpr, 15 * dpr):
            assert image.pixel(half.x() * dpr + x, half.y() * dpr + y) == reference.pixel(x, y)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("up", [False, True])
def test_spin_button_geometry_and_state_pixels(offscreen, direction, up):
    stage = QWidget()
    sink = QLineEdit(stage)
    spin = QSpinBox(stage)
    spin.setValue(5)
    spin.setLayoutDirection(direction)
    spin.setGeometry(10, 40, 140, spin.sizeHint().height())
    stage.show()
    sink.setFocus()
    offscreen.processEvents()

    option = spin._style_option()
    part = QStyle.SC_SpinBoxUp if up else QStyle.SC_SpinBoxDown
    other_part = QStyle.SC_SpinBoxDown if up else QStyle.SC_SpinBoxUp
    half = spin.style().subControlRect(QStyle.CC_SpinBox, option, part, spin)
    other = spin.style().subControlRect(QStyle.CC_SpinBox, option, other_part, spin)
    glyph = "spin-up" if up else "spin-down"
    assert (half.x(), half.y(), half.width(), half.height()) == (
        120 if direction == Qt.LeftToRight else 0, 0 if up else 16, 20, 16
    )
    QTest.mouseMove(spin, pos=QPoint(70, 16))
    image = spin.grab().toImage()
    _assert_spin_ink(spin, image, half, glyph, "surface", "text-secondary")

    QTest.mouseMove(spin, pos=half.center())
    dpr = int(spin.devicePixelRatio())
    hovered = spin.grab().toImage()
    _assert_spin_ink(spin, hovered, half, glyph, "hover", "text")
    for x, y in ((half.x() + 1, half.center().y()), (half.right() - 1, half.center().y()),
                 (half.x() + 2, half.top() + (2 if up else 1)),
                 (half.center().x(), half.bottom() if up else half.top()),
                 (half.center().x(), half.top() + 1 if up else half.bottom() - 1),
                 (other.x() + 4, other.center().y())):
        assert hovered.pixel(x * dpr, y * dpr) == image.pixel(x * dpr, y * dpr)

    QTest.mousePress(spin, pos=half.center())
    _assert_spin_ink(spin, spin.grab().toImage(), half, glyph, "pressed", "text")
    QTest.mouseMove(spin, pos=other.center())
    dragged = spin.grab().toImage()
    assert dragged.pixelColor((other.x() + 4) * dpr, other.center().y() * dpr) == tokenColor("hover")
    QTest.mouseRelease(spin, pos=other.center())

    QTest.mouseMove(spin, pos=half.center())
    spin.setValue(spin.maximum() if up else spin.minimum())
    _assert_spin_ink(spin, spin.grab().toImage(), half, glyph, "surface", "text-disabled")
    spin.setWrapping(True)
    _assert_spin_ink(spin, spin.grab().toImage(), half, glyph, "hover", "text")
    spin.setEnabled(False)
    _assert_spin_ink(spin, spin.grab().toImage(), half, glyph, "surface", "text-disabled")


@pytest.mark.parametrize("dark", [False, True])
@pytest.mark.parametrize("editable", [False, True])
def test_combo_keyboard_focus_ring_and_pointer_fills(offscreen, dark, editable):
    offscreen.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
    stage = QWidget()
    sink = QLineEdit(stage)
    combo = QComboBox(stage)
    combo.setEditable(editable)
    combo.setGeometry(10, 40, 160, combo.sizeHint().height())
    stage.show()
    sink.setFocus()
    offscreen.processEvents()
    pointer = QPoint(145, 16)
    QTest.mouseMove(combo, pos=pointer)
    assert combo.grab().toImage().pixelColor(70, 16) == tokenColor("hover", dark)
    QTest.mousePress(combo, pos=pointer)
    pressed = combo.grab().toImage()
    assert pressed.pixelColor(70, 16) == tokenColor("pressed", dark)
    assert combo.hasFocus()
    assert pressed.pixelColor(0, 16) == tokenColor("accent" if editable else "border-strong", dark)
    assert (grabWindow(stage).pixelColor(8, 56) != tokenColor("window", dark)) == editable
    QTest.mouseRelease(combo, pos=pointer)

    QTest.mouseMove(stage, pos=QPoint(5, 90))
    QTest.keyClick(combo, Qt.Key_Tab)
    assert sink.hasFocus()

    assert combo.grab().toImage().pixelColor(0, 16) == tokenColor("border", dark)
    QTest.keyClick(sink, Qt.Key_Tab)
    assert combo.hasFocus() and not combo.underMouse()
    focused = combo.grab().toImage()
    assert focused.pixelColor(70, 16) == tokenColor("surface", dark)
    for x, y in ((0, 16), (159, 16), (80, 0), (80, 31)):
        assert focused.pixelColor(x, y) == tokenColor("accent", dark)
    assert grabWindow(stage).pixelColor(8, 56) != tokenColor("window", dark)


@pytest.mark.parametrize("offscreen", [1, 2], indirect=True)
@pytest.mark.parametrize("dark", [False, True])
def test_focus_ring_border_placeholder_and_caret_pixels(offscreen, dark):
    dpr = int(offscreen.primaryScreen().devicePixelRatio())
    offscreen.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
    stage = QWidget()
    edit = QLineEdit(stage)
    edit.setGeometry(12, 12, 160, 32)
    stage.show()
    QTest.keyClick(stage, Qt.Key_Tab)
    assert edit.hasFocus()
    offscreen.processEvents()
    y = 16 * dpr
    img = edit.grab().toImage()
    assert img.pixelColor(0, y) == tokenColor("accent", dark)
    accent_ring = grabWindow(stage).pixelColor(10 * dpr, 28 * dpr)
    assert accent_ring.blue() > accent_ring.red()
    caret_x = edit.inputMethodQuery(Qt.ImCursorRectangle).x() * dpr
    caret_color = tokenColor("text", dark)
    assert [x for x in range(8 * dpr, 15 * dpr) if img.pixelColor(x, y) == caret_color] == list(range(caret_x, caret_x + dpr))
    edit.setProperty("invalid", True)
    offscreen.processEvents()
    assert edit.grab().toImage().pixelColor(0, y) == tokenColor("danger", dark)
    danger_ring = grabWindow(stage).pixelColor(10 * dpr, 28 * dpr)
    assert danger_ring.red() > danger_ring.blue()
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


@pytest.mark.perf
def test_editor_speed_and_popup_virtualization(offscreen, perf_budget):
    edit = QLineEdit()
    edit.resize(120, 32)
    edit.show()
    edit.setFocus()
    offscreen.processEvents()
    start = perf_counter()
    QTest.keyClicks(edit, "a" * 1000)
    assert len(edit.text()) == 1000
    assert perf_counter() - start < 1.5 * perf_budget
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
    assert sorted(elapsed)[2] < .015 * perf_budget
    edit.close()
    combo = QComboBox()
    combo.resize(140, 32)
    combo.addItems("Row " + str(i) for i in range(1000))
    combo.show()
    offscreen.processEvents()
    start = perf_counter()
    QTest.mouseClick(combo, pos=QPoint(125, 16))
    assert perf_counter() - start < .080 * perf_budget
    assert offscreen.activePopupWidget()._rows == 10
