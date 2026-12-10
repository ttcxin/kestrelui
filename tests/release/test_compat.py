"""Check the documented import surface and its identity with the original API."""

from importlib import import_module
from pathlib import Path
import re

import pytest

from kestrelui import QtCore, QtGui, QtWidgets, __version__, sip
from kestrelui.core import Property, Signal, Slot
from kestrelui.test import offscreen


def _coverage():
    module = None
    path = Path(__file__).resolve().parents[2] / "docs" / "API_COVERAGE.md"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            module = line[3:]
        match = re.match(r"\| `(\w+)` \| (implemented|partial|missing) \|", line)
        if match:
            yield pytest.param(module, *match.groups(), id=f"{module}.{match[1]}")


@pytest.mark.parametrize("module,name,status", list(_coverage()))
def test_coverage_entry_matches_public_namespace(module, name, status):
    namespace = import_module(f"kestrelui.{module}")
    if status == "missing":
        assert not hasattr(namespace, name)
        assert name not in namespace.__all__
    else:
        imported = {}
        exec(f"from kestrelui.{module} import {name}", imported)
        assert imported[name] is getattr(namespace, name)
        assert name in namespace.__all__
        for other in (QtCore, QtGui, QtWidgets):
            if other is not namespace:
                assert name not in other.__all__


@pytest.mark.parametrize("enum,member", [
    ("AlignmentFlag", "AlignRight"), ("MouseButton", "MiddleButton"),
    ("KeyboardModifier", "ControlModifier"), ("Key", "Key_Tab"),
    ("FocusReason", "TabFocusReason"), ("WindowType", "Dialog"),
    ("ItemFlag", "ItemIsEnabled"), ("CursorShape", "IBeamCursor"),
    ("Orientation", "Horizontal"), ("SortOrder", "DescendingOrder"),
    ("Modifier", "CTRL"), ("ScrollPhase", "ScrollUpdate"),
])
def test_flat_and_scoped_enums(enum, member):
    assert getattr(getattr(QtCore.Qt, enum), member) is getattr(QtCore.Qt, member)


def test_signal_slot_property_and_versions():
    assert (QtCore.pyqtSignal, QtCore.pyqtSlot, QtCore.pyqtProperty) == (Signal, Slot, Property)
    assert QtCore.PYQT_VERSION_STR == QtCore.QT_VERSION_STR == QtCore.qVersion() == __version__

    class Counter(QtCore.QObject):
        changed = QtCore.pyqtSignal(int)

        def __init__(self):
            super().__init__()
            self._value = 0

        @QtCore.pyqtSlot(int)
        def set_value(self, value):
            self._value = value

        @QtCore.pyqtProperty(int)
        def value(self):
            return self._value

    counter = Counter()
    assert isinstance(counter.changed, QtCore.pyqtBoundSignal)
    counter.changed.connect(counter.set_value)
    counter.changed.emit(7)
    assert counter.value == 7


def test_sip_deletion_cascades_and_reports_state():
    parent = QtCore.QObject()
    child = QtCore.QObject(parent)
    destroyed = []
    parent.destroyed.connect(lambda: destroyed.append(True))
    assert not sip.isdeleted(parent)
    sip.delete(parent)
    assert destroyed == [True] and sip.isdeleted(parent) and sip.isdeleted(child)


@pytest.mark.parametrize("function,args", [
    (sip.wrapinstance, (0, QtCore.QObject)),
    (sip.unwrapinstance, (None,)),
])
def test_sip_pointer_operations_are_explicitly_unsupported(function, args):
    with pytest.raises(NotImplementedError, match="native Qt pointer"):
        function(*args)


@pytest.mark.parametrize("owner", [
    QtCore.QCoreApplication, QtCore.QEventLoop, QtCore.QThread, QtGui.QGuiApplication,
    QtWidgets.QApplication, QtWidgets.QDialog, QtWidgets.QMenu, QtWidgets.QFileDialog,
    QtWidgets.QColorDialog, QtWidgets.QFontDialog, QtWidgets.QMessageBox,
])
def test_legacy_exec_alias(owner):
    assert owner.exec_ is owner.exec


def test_gui_and_core_model_classes_interoperate():
    source = QtGui.QStandardItemModel(0, 1)
    source.appendRow(QtGui.QStandardItem("red"))
    source.appendRow(QtGui.QStandardItem("blue"))
    proxy = QtCore.QSortFilterProxyModel()
    assert isinstance(proxy, QtCore.QAbstractProxyModel)
    proxy.setSourceModel(source)
    proxy.setFilterFixedString("blue")
    assert proxy.rowCount() == 1 and proxy.index(0, 0).data() == "blue"


def test_event_and_regular_expression_placement_and_use():
    regex = QtCore.QRegularExpression("[a-z]+")
    assert isinstance(regex.match("text"), QtCore.QRegularExpressionMatch)
    assert regex.match("text").hasMatch()
    event = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_A, QtCore.Qt.NoModifier, "a")
    assert isinstance(event, QtCore.QEvent)
    assert event.text() == "a"


def test_widget_import_reaches_the_application_event_loop():
    with offscreen() as app:
        dialog = QtWidgets.QDialog()
        QtCore.QTimer.singleShot(0, dialog.accept)
        assert dialog.exec_() == QtWidgets.QDialog.Accepted
        QtCore.QTimer.singleShot(0, app.quit)
        assert app.exec_() == 0
