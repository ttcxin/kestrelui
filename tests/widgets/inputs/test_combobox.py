"""Integration coverage for combo choice, the popup and inline entry."""

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.gui import QIcon, QIntValidator, QPixmap
from kestrelui.platform.base import WheelEvent
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QComboBox, QLineEdit, QWidget


def show(app, combo):
    combo.resize(150, 32)
    combo.show()
    combo.setFocus()
    app.processEvents()
    return combo


@pytest.mark.parametrize("count", [1, 2, 3, 10, 100, 1000])
@pytest.mark.parametrize("max_rows", [1, 3, 10, 20])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_popup_height_screen_bounds_and_wheel(offscreen, count, max_rows, direction):
    combo = QComboBox()
    combo.addItems(f"Row {i}" for i in range(count))
    combo.setMaxVisibleItems(max_rows)
    combo.setLayoutDirection(direction)
    combo.move(12, 2)
    show(offscreen, combo)
    QTest.mouseClick(combo)
    popup = offscreen.activePopupWidget()
    assert popup is not None and popup.isVisible() and popup.windowType() == Qt.Popup
    assert popup.height() == min(count, max_rows) * 28 + 8
    assert combo.screen().availableGeometry().contains(popup.geometry())
    offscreen._platform.inject(WheelEvent(popup.winId(), 20, 15, 0, -1, False, False, Qt.NoModifier))
    offscreen.processEvents()
    assert popup._top == min(3, max(0, count - max_rows))
    QTest.keyClick(popup, Qt.Key_Escape)
    assert offscreen.activePopupWidget() is None
    assert combo.currentIndex() == 0


@pytest.mark.parametrize("key,index", [(Qt.Key_Down, 2), (Qt.Key_Up, 0), (Qt.Key_Home, 0), (Qt.Key_End, 4),
                                      (Qt.Key_PageUp, 0), (Qt.Key_PageDown, 4)])
@pytest.mark.parametrize("commit", [False, True])
def test_popup_keyboard_highlight_skips_separator(offscreen, key, index, commit):
    combo = QComboBox()
    combo.addItems(["a", "b", "c", "d"])
    combo.insertSeparator(1)
    combo.setCurrentIndex(0 if key == Qt.Key_Down else 3)
    show(offscreen, combo)
    initial = combo.currentIndex()
    highlighted = QSignalSpy(combo.highlighted)
    text_highlighted = QSignalSpy(combo.textHighlighted)
    activated = QSignalSpy(combo.activated)
    QTest.keyClick(combo, Qt.Key_F4)
    popup = offscreen.activePopupWidget()
    if key == Qt.Key_Up:
        QTest.keyClick(popup, key)
        highlighted.clear()
        text_highlighted.clear()
    QTest.keyClick(popup, key)
    assert highlighted == [[index]] and text_highlighted == [[combo.itemText(index)]]
    assert combo.currentIndex() == initial
    QTest.keyClick(popup, Qt.Key_Return if commit else Qt.Key_Escape)
    assert offscreen.activePopupWidget() is None
    assert combo.currentIndex() == (index if commit else initial)
    assert activated == ([[index]] if commit else [])


@pytest.mark.parametrize("policy,text,expected", [
    (QComboBox.NoInsert, "z", ["a", "c", "e"]),
    (QComboBox.InsertAtTop, "z", ["z", "a", "c", "e"]),
    (QComboBox.InsertAtCurrent, "z", ["a", "z", "e"]),
    (QComboBox.InsertAtBottom, "z", ["a", "c", "e", "z"]),
    (QComboBox.InsertAfterCurrent, "z", ["a", "c", "z", "e"]),
    (QComboBox.InsertBeforeCurrent, "z", ["a", "z", "c", "e"]),
    (QComboBox.InsertAlphabetically, "d", ["a", "c", "d", "e"]),
])
@pytest.mark.parametrize("custom_editor", [False, True])
def test_editable_insert_policies(offscreen, policy, text, expected, custom_editor):
    combo = QComboBox()
    combo.addItems(["a", "c", "e"])
    combo.setCurrentIndex(1)
    combo.setInsertPolicy(policy)
    if custom_editor:
        editor = QLineEdit()
        combo.setLineEdit(editor)
        assert combo.lineEdit() is editor
    else:
        combo.setEditable(True)
    show(offscreen, combo)
    edit_changes = QSignalSpy(combo.editTextChanged)
    combo.lineEdit().selectAll()
    QTest.keyClicks(combo, text)
    QTest.keyClick(combo, Qt.Key_Return)
    assert [combo.itemText(i) for i in range(combo.count())] == expected
    assert combo.currentText() == text
    assert edit_changes == [[text]]
    if policy != combo.NoInsert:
        assert combo.itemText(combo.currentIndex()) == text


@pytest.mark.parametrize("duplicates", [False, True])
@pytest.mark.parametrize("initial_index", [0, 1, 2])
def test_duplicate_rule_and_activation(offscreen, duplicates, initial_index):
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    combo.setCurrentIndex(initial_index)
    combo.setEditable(True)
    combo.setDuplicatesEnabled(duplicates)
    show(offscreen, combo)
    activated = QSignalSpy(combo.activated)
    text_activated = QSignalSpy(combo.textActivated)
    combo.lineEdit().selectAll()
    QTest.keyClicks(combo, "b")
    QTest.keyClick(combo, Qt.Key_Return)
    assert combo.count() == (4 if duplicates else 3)
    assert activated == [[3 if duplicates else 1]]
    assert text_activated == [["b"]]


def test_programmatic_and_click_signal_contract(offscreen):
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    show(offscreen, combo)
    changed = QSignalSpy(combo.currentIndexChanged)
    overload = QSignalSpy(combo.currentIndexChanged[str])
    activated = QSignalSpy(combo.activated)
    text_activated = QSignalSpy(combo.textActivated)
    combo.setCurrentIndex(0)
    assert not changed
    combo.setCurrentIndex(1)
    assert changed == [[1]] and overload == [["b"]] and not activated
    QTest.mouseClick(combo)
    popup = offscreen.activePopupWidget()
    QTest.mouseClick(popup, pos=popup._row_rect(2).center())
    assert not popup.isVisible() and combo.currentIndex() == 2
    assert activated == [[2]] and text_activated == [["c"]]


@pytest.mark.parametrize("flags,needle,expected", [
    (Qt.MatchExactly | Qt.MatchCaseSensitive, "Bravo", 2),
    (Qt.MatchExactly | Qt.MatchCaseSensitive, "bravo", -1),
    (Qt.MatchExactly, "bravo", 2), (Qt.MatchContains, "ra", 2),
    (Qt.MatchStartsWith, "al", 0), (Qt.MatchEndsWith, "MA", 3),
    (Qt.MatchWildcard, "a*e", 1), (Qt.MatchRegularExpression, "gam.a", 3),
])
def test_data_search(offscreen, flags, needle, expected):
    combo = QComboBox()
    combo.addItems(["Alpha", "Alpine", "Bravo", "Gamma"])
    for i in range(combo.count()):
        combo.setItemData(i, {"row": i})
    assert combo.findText(needle, flags) == expected
    assert combo.findData({"row": 2}) == 2


@pytest.mark.parametrize("limit", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("index", [0, 1, 2, 3])
def test_max_count_and_index_after_insertion(offscreen, limit, index):
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    combo.setCurrentIndex(2)
    combo.setMaxCount(limit)
    initial = ["a", "b", "c"][:limit]
    insert = min(index, len(initial))
    combo.insertItem(index, "new", 17)
    expected = (initial[:insert] + ["new"] + initial[insert:])[:limit]
    assert [combo.itemText(i) for i in range(combo.count())] == expected
    assert combo.findData(17) == (insert if "new" in expected else -1)
    assert combo.currentIndex() == -1 or combo.currentText() in expected


@pytest.mark.parametrize("key,modifier", [(Qt.Key_Space, Qt.NoModifier), (Qt.Key_F4, Qt.NoModifier),
                                         (Qt.Key_Down, Qt.AltModifier)])
def test_closed_combo_keys_and_type_ahead(offscreen, key, modifier):
    combo = QComboBox()
    combo.addItems(["a", "b", "c"])
    show(offscreen, combo)
    activated = QSignalSpy(combo.activated)
    QTest.keyClick(combo, Qt.Key_Down)
    QTest.keyClicks(combo, "c")
    assert activated == [[1], [2]]
    QTest.keyClick(combo, key, modifier)
    popup = offscreen.activePopupWidget()
    assert popup is not None
    QTest.keyClicks(popup, "b")
    QTest.keyClick(popup, Qt.Key_Enter)
    assert combo.currentIndex() == 1 and activated[-1] == [1]


def test_outside_click_is_consumed(offscreen):
    root = QWidget()
    root.resize(260, 160)
    combo = QComboBox(root)
    combo.addItems(["a", "b", "c"])
    other = QLineEdit(root)
    other.move(110, 115)
    root.show()
    offscreen.processEvents()
    QTest.mouseClick(combo)
    assert combo.hasFocus() is False
    QTest.mouseClick(root, pos=QPoint(150, 125))
    assert offscreen.activePopupWidget() is None
    assert combo.hasFocus()
    assert not other.hasFocus()


def test_edit_validator_and_icon_overload(offscreen):
    combo = QComboBox()
    icon_image = QPixmap(16, 16)
    icon_image.fill(Qt.red)
    icon = QIcon(icon_image)
    combo.addItem(icon, "12", 77)
    combo.setEditable(True)
    combo.setValidator(QIntValidator(0, 99))
    show(offscreen, combo)
    combo.lineEdit().selectAll()
    QTest.keyClicks(combo, "abc")
    QTest.keyClick(combo, Qt.Key_Return)
    assert combo.itemText(0) == "12" and combo.currentData() == 77
    assert not combo.itemIcon(0).isNull()


def test_popup_overlays_current_row_when_scroll_window_can_shift(offscreen):
    combo = QComboBox()
    combo.addItems(f"Row {i}" for i in range(100))
    combo.setCurrentIndex(50)
    combo.move(20, 10)
    show(offscreen, combo)
    QTest.keyClick(combo, Qt.Key_F4)
    popup = offscreen.activePopupWidget()
    assert popup.geometry().contains(combo.geometry().center())
    row_center = popup.mapToGlobal(popup._row_rect(50).center())
    assert abs(row_center.y() - combo.geometry().center().y()) <= 1


def test_invalid_programmatic_index_clears_selection(offscreen):
    combo = QComboBox()
    combo.addItems(["a", "b"])
    changed = QSignalSpy(combo.currentIndexChanged)
    combo.setCurrentIndex(200)
    assert combo.currentIndex() == -1
    assert combo.currentText() == ""
    assert changed == [[-1]]
