"""Explicit IDs, overloads, ownership, and radio exclusivity."""

import pytest

from kestrelui.core import Qt, delete
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QAbstractButton, QButtonGroup, QRadioButton


def radios(host):
    items = []
    for i in range(3):
        button = QRadioButton(f"Choice {i}", host)
        button.setGeometry(20, 20 + 40 * i, 100, 32)
        button.show()
        items.append(button)
    return items


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("explicit", [True, False])
def test_exclusive_radio_choice(scene, index, explicit):
    _, host, _ = scene
    buttons = radios(host)
    group = QButtonGroup(host) if explicit else None
    if group is not None:
        for identifier, button in enumerate(buttons, 1):
            group.addButton(button, identifier)
    previous = buttons[(index + 1) % 3]
    previous.setChecked(True)
    selected = buttons[index]
    changes = []
    previous.toggled.connect(lambda on: changes.append(("previous", on, selected.isChecked())))
    selected.toggled.connect(lambda on: changes.append(("selected", on, previous.isChecked())))
    QTest.mouseClick(selected)
    assert changes == [("previous", False, True), ("selected", True, False)]
    QTest.mouseClick(selected)
    selected.setChecked(False)
    assert selected.isChecked()
    if group is not None:
        assert group.checkedId() == index + 1


@pytest.mark.parametrize("identifier", [-8, -2, 0, 17])
@pytest.mark.parametrize("event", ["Pressed", "Released", "Clicked", "Toggled"])
def test_object_numeric_and_legacy_signals(scene, identifier, event):
    _, host, _ = scene
    group = QButtonGroup(host)
    button = radios(host)[0]
    group.addButton(button, identifier)
    signal = getattr(group, "button" + event)
    args = [True] if event == "Toggled" else []
    key = (int, bool) if args else int
    object_key = (QAbstractButton, bool) if args else QAbstractButton
    spies = [QSignalSpy(signal[object_key]), QSignalSpy(signal[key]), QSignalSpy(getattr(group, "id" + event))]
    QTest.mouseClick(button)
    assert spies == [[[button, *args]], [[identifier, *args]], [[identifier, *args]]]


def test_member_ownership_and_auto_ids(scene):
    _, host, _ = scene
    first, second, third = radios(host)
    a, b = QButtonGroup(host), QButtonGroup(host)
    a.addButton(first)
    a.addButton(second)
    assert [a.id(member) for member in a.buttons()] == [-2, -3]
    a.setId(second, -8)
    a.addButton(third)
    assert a.id(third) == -9
    b.addButton(first, 10)
    assert first.group() is b and a.button(-2) is None
    assert b.button(10) is first
    delete(first)
    assert b.buttons() == []
    delete(a)
    assert second.group() is None and third.group() is None


def test_nonexclusive_checked_tracking(scene):
    _, host, _ = scene
    first, second, third = radios(host)
    group = QButtonGroup(host)
    group.setExclusive(False)
    for button in (first, second, third):
        group.addButton(button)
    first.setChecked(True)
    second.setChecked(True)
    assert group.checkedButton() is second
    second.setChecked(False)
    assert group.checkedButton() is first
    first.setChecked(False)
    assert group.checkedButton() is None
    assert group.checkedId() == -1


@pytest.mark.parametrize("key,target", [(Qt.Key_Right, 1), (Qt.Key_Down, 1), (Qt.Key_Left, 2), (Qt.Key_Up, 2)])
def test_radio_arrow_navigation(scene, key, target):
    _, host, _ = scene
    items = radios(host)
    items[0].setChecked(True)
    items[0].setFocus()
    QTest.keyClick(items[0], key)
    assert items[target].hasFocus() and items[target].isChecked()
