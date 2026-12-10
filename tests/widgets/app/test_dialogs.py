"""Dialog result, focus, standard button, and input behavior."""

import pytest

from kestrelui.core import QPoint, Qt, QTimer
from kestrelui.gui import keysequence
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QInputDialog, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)


_B = QDialogButtonBox
_STANDARD_ROLES = [
    (_B.Ok, _B.AcceptRole, "accepted"), (_B.Open, _B.AcceptRole, "accepted"),
    (_B.Save, _B.AcceptRole, "accepted"), (_B.SaveAll, _B.AcceptRole, "accepted"),
    (_B.Cancel, _B.RejectRole, "rejected"), (_B.Close, _B.RejectRole, "rejected"),
    (_B.Discard, _B.DestructiveRole, None), (_B.Apply, _B.ApplyRole, None),
    (_B.Reset, _B.ResetRole, None), (_B.RestoreDefaults, _B.ResetRole, None),
    (_B.Help, _B.HelpRole, "helpRequested"), (_B.Yes, _B.YesRole, "accepted"),
    (_B.YesToAll, _B.YesRole, "accepted"), (_B.No, _B.NoRole, "rejected"),
    (_B.NoToAll, _B.NoRole, "rejected"), (_B.Abort, _B.RejectRole, "rejected"),
    (_B.Retry, _B.AcceptRole, "accepted"), (_B.Ignore, _B.AcceptRole, "accepted"),
]


@pytest.mark.parametrize("platform", ["linux", "win", "mac"])
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("standard,role,signal", _STANDARD_ROLES, ids=[row[0].name for row in _STANDARD_ROLES])
def test_standard_button_signals(app, monkeypatch, platform, orientation, standard, role, signal):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    box = QDialogButtonBox(standard, orientation)
    box.show()
    app.processEvents()
    button = box.button(standard)
    assert box.standardButtons() == standard
    assert box.standardButton(button) == standard
    assert box.buttonRole(button) == role
    assert box.orientation() == orientation
    events = []
    box.clicked.connect(lambda actual: events.append(("clicked", actual)))
    for name in ("accepted", "rejected", "helpRequested"):
        getattr(box, name).connect(lambda name=name: events.append((name,)))
    QTest.mouseClick(button)
    assert events == [("clicked", button)] + ([(signal,)] if signal else [])


@pytest.mark.parametrize("platform", ["linux", "win", "mac"])
@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("center", [False, True])
def test_standard_button_order(app, monkeypatch, platform, orientation, center):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    box = QDialogButtonBox(_B.Ok | _B.Cancel, orientation)
    box.setCenterButtons(center)
    box.resize(400, 160)
    box.show()
    app.processEvents()
    ok, cancel = box.button(_B.Ok), box.button(_B.Cancel)
    coords = [widget.x() if orientation == Qt.Horizontal else widget.y() for widget in (ok, cancel)]
    assert (coords[0] < coords[1]) is (platform != "mac")
    assert box.centerButtons() is center
    if center:
        a, b = ok.geometry(), cancel.geometry()
        middle = a.united(b).center()
        assert abs((middle.x() if orientation == Qt.Horizontal else middle.y())
                   - (box.width() if orientation == Qt.Horizontal else box.height()) / 2) <= 2


@pytest.mark.parametrize("how,expected", [("ok", 1), ("cancel", 0), ("escape", 0),
                                         ("native-close", 0), ("custom", 29), ("enter", 1)])
def test_dialog_nested_loop_and_signals(app, how, expected):
    parent = QWidget()
    parent.show()
    dialog = QDialog(parent)
    layout = QVBoxLayout(dialog)
    entry = QLineEdit(dialog)
    layout.addWidget(entry)
    box = QDialogButtonBox(_B.Ok | _B.Cancel, dialog)
    layout.addWidget(box)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    history = []
    dialog.accepted.connect(lambda: history.append("accept"))
    dialog.rejected.connect(lambda: history.append("reject"))
    dialog.finished.connect(history.append)

    def close():
        assert app.activeModalWidget() is dialog
        assert dialog.isModal()
        if how == "ok":
            QTest.mouseClick(box.button(_B.Ok))
        elif how == "cancel":
            QTest.mouseClick(box.button(_B.Cancel))
        elif how == "escape":
            QTest.keyClick(dialog, Qt.Key_Escape)
        elif how == "enter":
            entry.setFocus()
            QTest.keyClick(entry, Qt.Key_Return)
        elif how == "native-close":
            dialog.close()
        else:
            dialog.done(29)

    QTimer.singleShot(0, close)
    assert dialog.exec_() == expected
    assert history == {1: ["accept", 1], 0: ["reject", 0], 29: [29]}[expected]
    assert not dialog.isVisible()
    assert dialog.windowModality() == Qt.NonModal
    assert app.activeModalWidget() is None


@pytest.mark.parametrize("second_auto", [False, True])
def test_auto_default_follows_keyboard_focus(app, second_auto):
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    first, second = QPushButton("First", dialog), QPushButton("Second", dialog)
    layout.addWidget(first)
    layout.addWidget(second)
    first.setDefault(True)
    second.setAutoDefault(second_auto)
    dialog.show()
    app.processEvents()
    first.setFocus()
    assert first.isDefault()
    assert not second.isDefault()
    QTest.keyClick(first, Qt.Key_Tab)
    assert second.hasFocus()
    assert first.isDefault() is not second_auto
    assert second.isDefault() is second_auto
    spies = (QSignalSpy(first.clicked), QSignalSpy(second.clicked))
    QTest.keyClick(second, Qt.Key_Return)
    assert tuple(len(spy) for spy in spies) == ((0, 1) if second_auto else (1, 0))


def test_open_dialog_uses_window_modality(app):
    parent, other = QWidget(), QPushButton("Other")
    parent.show()
    other.show()
    dialog = QDialog(parent)
    dialog.open()
    app.processEvents()
    assert dialog.windowModality() == Qt.WindowModal
    assert app.activeModalWidget() is dialog
    clicked = QSignalSpy(other.clicked)
    QTest.mouseClick(other)
    assert len(clicked) == 1
    dialog.reject()
    assert dialog.windowModality() == Qt.NonModal


@pytest.mark.parametrize("answer", [QMessageBox.Yes, QMessageBox.No])
@pytest.mark.parametrize("method", ["enter", "pointer", "escape"])
def test_question_results(app, answer, method):
    parent = QWidget()
    parent.show()

    def choose():
        active = app.activeModalWidget()
        assert active.icon() == active.Question
        if method == "enter":
            QTest.keyClick(active, Qt.Key_Return)
        elif method == "pointer":
            QTest.mouseClick(active.button(answer))
        else:
            QTest.keyClick(active, Qt.Key_Escape)

    QTimer.singleShot(0, choose)
    assert QMessageBox.question(parent, "Question", "Save a copy?", QMessageBox.Yes | QMessageBox.No,
                                answer) == (QMessageBox.No if method == "escape" else answer)


def test_details_checkbox_and_custom_command(app):
    box = QMessageBox(QMessageBox.Warning, "Read only", "Could not write", QMessageBox.Cancel)
    box.setInformativeText("Choose a different path.")
    box.setDetailedText("A long explanation.")
    box.setTextFormat(Qt.PlainText)
    check = QCheckBox("Remember choice")
    box.setCheckBox(check)
    button = box.addButton("Choose path", box.AcceptRole)
    picked = QSignalSpy(box.buttonClicked)
    box.show()
    app.processEvents()
    collapsed = box.height()
    toggle = next(control for control in box.findChildren(QPushButton) if control.text().startswith("Show Details"))
    QTest.mouseClick(toggle)
    assert box._detail_area.isVisible()
    assert box.height() > collapsed
    assert box.clickedButton() is None
    QTest.mouseClick(toggle)
    assert not box._detail_area.isVisible()
    assert box.height() == collapsed
    QTest.mouseClick(check, pos=QPoint(8, check.height() // 2))
    assert box.checkBox().isChecked()
    QTest.mouseClick(button)
    assert box.clickedButton() is button
    assert picked == [[button]]


@pytest.mark.parametrize("accept", [False, True])
@pytest.mark.parametrize("kind", ["text", "password", "multi", "int", "double", "editable", "fixed"])
def test_input_dialog_results(app, kind, accept):
    parent = QWidget()
    parent.show()
    arguments = {
        "text": (QInputDialog.getText, (QLineEdit.Normal, "old"), "old", "new"),
        "password": (QInputDialog.getText, (QLineEdit.Password, "secret"), "secret", "new"),
        "multi": (QInputDialog.getMultiLineText, ("old",), "old", "new"),
        "int": (QInputDialog.getInt, (5, 0, 10), 5, 7),
        "double": (QInputDialog.getDouble, (2.5, 0, 10, 2), 2.5, 7.25),
        "editable": (QInputDialog.getItem, (["first", "second"], 0, True), "first", "new"),
        "fixed": (QInputDialog.getItem, (["first", "second"], 0, False), "first", "second"),
    }
    method, args, initial, value = arguments[kind]

    def drive():
        active = app.activeModalWidget()
        if kind == "fixed":
            QTest.keyClick(active, Qt.Key_Down)
        elif kind == "multi":
            # A multi-line editor keeps Return for new lines, so replace the text and use the OK button.
            QTest.keyClick(active, Qt.Key_A, Qt.ControlModifier)
            QTest.keyClicks(active, str(value))
            if accept:
                QTest.mouseClick(active.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok))
                return
        else:
            QTest.keyClicks(active, str(value))
        QTest.keyClick(active, Qt.Key_Return if accept else Qt.Key_Escape)

    QTimer.singleShot(0, drive)
    assert method(parent, "Test", "&Value", *args) == (value if accept else initial, accept)


@pytest.mark.parametrize(
    "setter,args,kind,editor_type,properties,selected",
    [
        ("setIntValue", (12,), "Int", QSpinBox, {"value": 12}, 12),
        ("setIntRange", (10, 30), "Int", QSpinBox, {"minimum": 10, "maximum": 30}, 10),
        ("setIntMinimum", (10,), "Int", QSpinBox, {"minimum": 10}, 10),
        ("setIntMaximum", (-10,), "Int", QSpinBox, {"maximum": -10}, -10),
        ("setIntStep", (4,), "Int", QSpinBox, {"singleStep": 4}, 0),
        ("setDoubleValue", (3.5,), "Double", QDoubleSpinBox, {"value": 3.5}, 3.5),
        ("setDoubleRange", (1.25, 8.75), "Double", QDoubleSpinBox,
         {"minimum": 1.25, "maximum": 8.75}, 1.25),
        ("setDoubleMinimum", (1.25,), "Double", QDoubleSpinBox, {"minimum": 1.25}, 1.25),
        ("setDoubleMaximum", (-1.25,), "Double", QDoubleSpinBox, {"maximum": -1.25}, -1.25),
        ("setDoubleDecimals", (3,), "Double", QDoubleSpinBox, {"decimals": 3}, 0.0),
        ("setDoubleStep", (0.25,), "Double", QDoubleSpinBox, {"singleStep": 0.25}, 0.0),
        ("setTextValue", ("entry",), "Text", QLineEdit, {"text": "entry"}, "entry"),
        ("setComboBoxItems", (["first", "second"],), "Text", QComboBox, {"count": 2}, "first"),
        ("setTextEchoMode", (QLineEdit.Password,), "Text", QLineEdit,
         {"echoMode": QLineEdit.Password}, ""),
    ],
)
def test_input_dialog_setter_activates_mode(app, setter, args, kind, editor_type, properties, selected):
    dialog = QInputDialog()
    if kind == "Text":
        dialog.setIntValue(12)
    selections = {
        "Text": QSignalSpy(dialog.textValueSelected),
        "Int": QSignalSpy(dialog.intValueSelected),
        "Double": QSignalSpy(dialog.doubleValueSelected),
    }
    getattr(dialog, setter)(*args)
    assert dialog.inputMode() == getattr(QInputDialog, kind + "Input")
    dialog.show()
    editor = next(child for child in dialog.findChildren(editor_type) if child.isVisible())
    for property_name, expected in properties.items():
        assert getattr(editor, property_name)() == expected
    QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok))
    assert dialog.result() == QDialog.Accepted
    for signal_kind, spy in selections.items():
        assert list(spy) == ([[selected]] if signal_kind == kind else [])


def test_input_dialog_reuses_text_when_switching_between_combo_and_line_edit(app):
    dialog = QInputDialog()
    dialog.setTextValue("second")
    changes = QSignalSpy(dialog.textValueChanged)
    dialog.show()
    app.processEvents()
    dialog.setComboBoxItems(["first", "second"])
    combo = dialog.findChild(QComboBox)
    assert combo.hasFocus()
    assert combo.currentText() == "second"
    dialog.setTextValue("first")
    dialog.setComboBoxItems([])
    line_edit = dialog.findChild(QLineEdit)
    assert line_edit.hasFocus()
    assert line_edit.text() == "first"
    assert combo.isHidden()
    assert list(changes) == [["first"]]
