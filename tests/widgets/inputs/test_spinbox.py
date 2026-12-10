"""Integration coverage for spin editing and stepping."""

import pytest

from kestrelui.core import Qt
from kestrelui.platform.base import WheelEvent
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QAbstractSpinBox, QDoubleSpinBox, QLineEdit, QSpinBox, QStyle, QStyleOptionSpinBox


def show(app, spin):
    spin.resize(140, 32)
    spin.show()
    spin.setFocus()
    app.processEvents()
    return spin


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
@pytest.mark.parametrize("key,steps", [(Qt.Key_Up, 1), (Qt.Key_Down, -1), (Qt.Key_PageUp, 10), (Qt.Key_PageDown, -10)])
@pytest.mark.parametrize("initial", [0, 4, 10])
@pytest.mark.parametrize("wrapping", [False, True])
def test_raw_step_keys(offscreen, cls, key, steps, initial, wrapping):
    spin = cls()
    spin.setRange(0, 10)
    spin.setSingleStep(2)
    spin.setValue(initial)
    spin.setWrapping(wrapping)
    show(offscreen, spin)
    changed = QSignalSpy(spin.valueChanged)
    QTest.keyClick(spin, key)
    expected = max(0, min(10, initial + steps * 2))
    if wrapping and ((initial == 0 and steps < 0) or (initial == 10 and steps > 0)):
        expected = 10 - initial
    assert spin.value() == expected
    assert changed == ([[expected]] if expected != initial else [])


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
@pytest.mark.parametrize("tracking", [True, False])
@pytest.mark.parametrize("prefix,suffix", [("", ""), ("$", " kg"), ("~", "%"), ("£ ", "")])
def test_edit_with_affixes_and_commit(offscreen, cls, tracking, prefix, suffix):
    spin = cls()
    spin.setRange(0, 10)
    spin.setPrefix(prefix)
    spin.setSuffix(suffix)
    spin.setValue(4)
    spin.setKeyboardTracking(tracking)
    show(offscreen, spin)
    spin.selectAll()
    assert spin.lineEdit().selectedText() == spin.textFromValue(4)
    changed = QSignalSpy(spin.valueChanged)
    changed_text = QSignalSpy(spin.textChanged)
    overload = QSignalSpy(spin.valueChanged[str])
    finished = QSignalSpy(spin.editingFinished)
    QTest.keyClicks(spin, "8")
    assert spin.cleanText() == "8"
    assert changed == ([[8]] if tracking else [])
    QTest.keyClick(spin, Qt.Key_Enter)
    assert (spin.value(), spin.text()) == (8, prefix + spin.textFromValue(8) + suffix)
    assert changed == [[8]] and finished == [[]]
    emitted_text = prefix + "8" + suffix if tracking else spin.text()
    assert changed_text == overload == [[emitted_text]]


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("symbols", [QAbstractSpinBox.UpDownArrows, QAbstractSpinBox.PlusMinus, QAbstractSpinBox.NoButtons])
@pytest.mark.parametrize("step", [-1, 1])
def test_spin_button_geometry_and_click(offscreen, cls, direction, symbols, step):
    spin = cls()
    spin.setValue(5)
    spin.setLayoutDirection(direction)
    spin.setButtonSymbols(symbols)
    show(offscreen, spin)
    option = QStyleOptionSpinBox()
    spin.initStyleOption(option)
    part = QStyle.SC_SpinBoxUp if step > 0 else QStyle.SC_SpinBoxDown
    rect = spin.style().subControlRect(QStyle.CC_SpinBox, option, part, spin)
    if symbols == spin.NoButtons:
        assert rect.isEmpty()
        assert spin.lineEdit().width() == spin.width()
    else:
        assert spin.rect().contains(rect)
        assert not spin.lineEdit().geometry().intersects(rect)
        QTest.mouseClick(spin, pos=rect.center())
        assert spin.value() == 5 + step


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
@pytest.mark.parametrize("delta", [-1, 1, .5])
@pytest.mark.parametrize("modifier", [Qt.NoModifier, Qt.ControlModifier])
def test_wheel_steps(offscreen, cls, delta, modifier):
    spin = show(offscreen, cls())
    spin.setRange(-100, 100)
    spin.setValue(0)
    for _ in range(2 if abs(delta) < 1 else 1):
        offscreen._platform.inject(WheelEvent(spin.winId(), 50, 16, 0, delta, False, False, modifier))
        offscreen.processEvents()
    expected = (1 if delta > 0 else -1) * (10 if modifier else 1)
    assert spin.value() == expected


@pytest.mark.parametrize("base", [2, 3, 8, 10, 16, 21, 36])
@pytest.mark.parametrize("value", [-31, 0, 31])
def test_integer_radix_round_trip(offscreen, base, value):
    spin = QSpinBox()
    spin.setRange(-100, 100)
    spin.setDisplayIntegerBase(base)
    spin.setValue(value)
    assert spin.valueFromText(spin.text()) == value
    assert int(spin.text(), base) == value


@pytest.mark.parametrize("decimals,value,expected", [
    (2, 1.234, 1.23), (2, 1.235, 1.24), (2, -1.235, -1.24),
    (0, .5, 1), (0, -.5, -1), (3, 1.1234, 1.123), (4, -1.23456, -1.2346),
    (6, .0000001, 0), (6, .0000009, .000001),
])
def test_rounding_and_double_text(offscreen, decimals, value, expected):
    spin = QDoubleSpinBox()
    spin.setRange(-10, 10)
    spin.setDecimals(decimals)
    spin.setValue(value)
    assert spin.value() == expected
    assert spin.text() == f"{expected:.{decimals}f}"


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
@pytest.mark.parametrize("value,step,expected", [(99, 1, 100), (100, -1, 99), (999, 1, 1009),
                                               (1000, -1, 990), (-100, 1, -99), (-100, -1, -110)])
def test_adaptive_decimal_steps(offscreen, cls, value, step, expected):
    spin = cls()
    spin.setRange(-2000, 2000)
    spin.setValue(value)
    spin.setSingleStep(22)
    spin.setStepType(spin.AdaptiveDecimalStepType)
    spin.stepBy(step)
    assert spin.value() == expected
    assert spin.singleStep() == 22


def test_replace_editor_and_special_minimum(offscreen):
    spin = QSpinBox()
    spin.setPrefix("$")
    spin.setSpecialValueText("Free")
    old = spin.lineEdit()
    new = QLineEdit()
    spin.setLineEdit(new)
    show(offscreen, spin)
    assert spin.lineEdit() is new and new.hasFocus()
    assert new.text() == "Free"
    QTest.keyClick(spin, Qt.Key_Up)
    assert new.text() == "$1"
    assert old._deleted


def test_repeating_spin_button_stops_on_release(offscreen):
    spin = show(offscreen, QSpinBox())
    point = spin.style().subControlRect(QStyle.CC_SpinBox, spin._style_option(), QStyle.SC_SpinBoxUp, spin).center()
    QTest.mousePress(spin, pos=point)
    assert spin.value() == 1
    assert spin._repeat.interval() == 300
    QTest.qWait(330)
    assert spin.value() >= 2
    assert spin._repeat.interval() == 100
    QTest.mouseRelease(spin, pos=point)
    assert not spin._repeat.isActive()


@pytest.mark.parametrize("cls", [QSpinBox, QDoubleSpinBox])
def test_key_navigation_preserves_affixes_and_numeric_prefix(offscreen, cls):
    spin = cls()
    spin.setRange(0, 200)
    spin.setPrefix("1")
    spin.setSuffix(" kg")
    spin.setValue(5)
    show(offscreen, spin)
    QTest.keyClick(spin, Qt.Key_Home)
    QTest.keyClick(spin, Qt.Key_Backspace)
    assert spin.text() == "1" + spin.textFromValue(5) + " kg"
    QTest.keyClick(spin, Qt.Key_A, Qt.ControlModifier)
    QTest.keyClicks(spin, "82")
    QTest.keyClick(spin, Qt.Key_Return)
    assert spin.value() == 82
    assert spin.cleanText() == spin.textFromValue(82)
    assert spin.text() == "1" + spin.textFromValue(82) + " kg"
