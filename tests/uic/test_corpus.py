"""Structural verification against the original Designer XML corpus."""

import ast
from time import perf_counter
from xml.etree import ElementTree as ET

import pytest

from kestrelui import QtCore as C, QtGui as G, QtWidgets as W, uic
from kestrelui.test import QTest, grabWindow

from .conftest import CORPUS, compiled


_FORMS = sorted(CORPUS.glob("*.ui"))
assert len(_FORMS) >= 25
_NAMES = [file.stem for file in _FORMS]
_OBJECTS = {"widget", "layout", "action", "actiongroup", "buttongroup", "spacer"}
_BRIDGES = {"QTabWidget", "QScrollArea", "QWizard", "QToolBox", "QStackedWidget"}
_CLASSES = {"Line": W.QFrame, "QLayoutWidget": W.QWidget}


def _objects(xml):
    return [node for node in xml.iter() if node.tag in _OBJECTS]


def _class(element):
    kind = element.get("class")
    if kind:
        return _CLASSES.get(kind, getattr(W, kind, None))
    return {"action": W.QAction, "actiongroup": W.QActionGroup,
            "buttongroup": W.QButtonGroup, "spacer": W.QSpacerItem}.get(element.tag)


@pytest.mark.parametrize("source", _FORMS, ids=_NAMES)
def test_named_objects_match_xml(source, setup_form):
    root, owner = setup_form(source)
    xml = ET.parse(source).getroot()
    for node in _objects(xml):
        name = node.get("name")
        instance = getattr(owner, name)
        expected = _class(node)
        if expected is None:
            assert type(instance).__name__ == node.get("class")
        else:
            assert type(instance) is expected
        if isinstance(instance, C.QObject):
            assert instance.objectName() == name
    assert getattr(owner, xml.find("widget").get("name")) is root


@pytest.mark.parametrize("source", _FORMS, ids=_NAMES)
def test_qobject_ownership_matches_xml(source, setup_form):
    root, owner = setup_form(source)
    xml = ET.parse(source).getroot()
    parents = {child: element for element in xml.iter() for child in element}
    names = {node.get("name") for node in _objects(xml)}
    for node in _objects(xml):
        obj = getattr(owner, node.get("name"))
        if obj is root or not isinstance(obj, C.QObject):
            continue
        parent = parents[node]
        allowed = _OBJECTS - ({"layout"} if node.tag == "widget" else set())
        while parent.tag not in allowed and parent in parents:
            parent = parents[parent]
        expected = root if parent.tag == "ui" else getattr(owner, parent.get("name"))
        actual = obj.parent()
        if parent.get("class") in _BRIDGES:
            while actual is not None and actual.objectName() not in names:
                actual = actual.parent()
        assert actual is expected, (node.get("name"), parent.get("name"))


@pytest.mark.parametrize("source", _FORMS, ids=_NAMES)
def test_layout_positions_match_xml(source, setup_form):
    _, owner = setup_form(source)
    xml = ET.parse(source).getroot()
    for element in xml.iter("layout"):
        layout = getattr(owner, element.get("name"))
        items = element.findall("item")
        assert layout.count() == len(items)
        for index, entry in enumerate(items):
            if isinstance(layout, W.QGridLayout):
                expected = tuple(int(entry.get(key, default)) for key, default in (
                    ("row", "0"), ("column", "0"), ("rowspan", "1"), ("colspan", "1")))
                assert layout.getItemPosition(index) == expected
                target = layout.itemAtPosition(*expected[:2])
            elif isinstance(layout, W.QFormLayout):
                row = int(entry.get("row"))
                role = layout.SpanningRole if entry.get("colspan") == "2" else int(entry.get("column"))
                assert layout.getItemPosition(index) == (row, role)
                target = layout.itemAt(row, role)
            else:
                target = layout.itemAt(index)
            child = entry[0]
            get = {"widget": target.widget, "layout": target.layout, "spacer": target.spacerItem}[child.tag]
            assert get() is getattr(owner, child.get("name"))


_GETTERS = {"checkable": "isCheckable", "checked": "isChecked", "exclusive": "isExclusive",
            "widgetResizable": "widgetResizable", "geometry": "geometry"}


def _value(value):
    if isinstance(value, G.QCursor):
        return value.shape()
    if isinstance(value, G.QIcon):
        return tuple((mode, state, value.availableSizes(mode, state))
                     for mode in G.QIcon.Mode for state in G.QIcon.State)
    if isinstance(value, G.QPixmap):
        return value.toImage()
    if isinstance(value, C.QObject):
        return value.objectName()
    return value


def test_button_groups_form_paints_with_metric_child(app):
    root = uic.loadUi(CORPUS / "19_button_groups.ui")
    root.resize(430, 250)
    root.show()
    app.processEvents()
    assert app.focusWidget() is root.metric
    before = grabWindow(root)
    QTest.keyClick(root, C.Qt.Key_Tab)
    assert app.focusWidget() is root.imperial
    radio = root.imperial
    option = W.QStyleOptionButton()
    radio.initStyleOption(option)
    indicator = radio.style().subElementRect(W.QStyle.SE_RadioButtonIndicator, option, radio)
    point = radio.mapTo(root, C.QPoint(indicator.left() - 2, indicator.center().y()))
    after = grabWindow(root)
    assert after.pixelColor(point) != before.pixelColor(point)
    assert after.pixelColor(point) == root.grab().toImage().pixelColor(point)


def _snapshot(source, owner):
    xml = ET.parse(source).getroot()
    result = []
    for node in _objects(xml):
        instance = getattr(owner, node.get("name"))
        getters = []
        for prop in node.findall("property"):
            name = prop.get("name")
            getter = getattr(instance, _GETTERS.get(name, name), None)
            if callable(getter):
                getters.append((name, _value(getter())))
        if isinstance(instance, W.QLayout):
            getters.extend((("margins", instance.getContentsMargins()), ("spacing", instance.spacing())))
        if isinstance(instance, W.QComboBox):
            getters.append(("items", [instance.itemText(i) for i in range(instance.count())]))
        if isinstance(instance, W.QListWidget):
            getters.append(("items", [(instance.item(i).text(), instance.item(i).flags(),
                                       instance.item(i).checkState()) for i in range(instance.count())]))
        if isinstance(instance, W.QTableWidget):
            getters.append(("cells", [item.text() if item else None
                                      for row in range(instance.rowCount())
                                      for column in range(instance.columnCount())
                                      for item in [instance.item(row, column)]]))
        if isinstance(instance, W.QTreeWidget):
            getters.append(("branches", [[instance.topLevelItem(i).text(j)
                                          for j in range(instance.columnCount())]
                                         for i in range(instance.topLevelItemCount())]))
        result.append((type(instance), node.get("name"), getters))
    return result


@pytest.mark.parametrize("source", _FORMS, ids=_NAMES)
def test_generated_form_matches_direct_values_and_imports(source, app):
    direct = uic.loadUi(source)
    form_type, base = uic.loadUiType(source)
    generated, code = compiled(source)
    tree = ast.parse(code, feature_version=(3, 11))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module.split(".")[0] == "kestrelui"
        elif isinstance(node, ast.Import):
            assert all(name.name.split(".")[0] == "kestrelui" for name in node.names)
    assert generated.__name__ == form_type.__name__
    root, owner = base(), generated()
    owner.setupUi(root)
    assert _snapshot(source, direct) == _snapshot(source, owner)


@pytest.mark.perf
def test_corpus_compile_budget(record_property, perf_budget):
    from io import StringIO

    start = perf_counter()
    for path in _FORMS:
        uic.compileUi(path, StringIO())
    elapsed = perf_counter() - start
    record_property("compile_corpus_ms", elapsed * 1000)
    print(f"compile {len(_FORMS)} forms: {elapsed * 1000:.2f} ms")
    assert elapsed <= 3 * perf_budget


@pytest.mark.perf
def test_300_widget_load_budget(app, record_property, perf_budget):
    from io import StringIO

    widgets = "".join(f'<item><widget class="QPushButton" name="entry{i}">'
                      f'<property name="text"><string>Entry {i}</string></property>'
                      '</widget></item>' for i in range(300))
    source = ('<ui version="4.0"><class>LargePanel</class><widget class="QMainWindow" name="root">'
              '<widget class="QWidget" name="body"><layout class="QGridLayout" name="entries">'
              + widgets + '</layout></widget></widget></ui>')
    # Give every grid element a distinct position.
    for row in range(300):
        source = source.replace("<item>", f'<item row="{row // 10}" column="{row % 10}">', 1)
    timings = []
    for _ in range(3):
        start = perf_counter()
        window = uic.loadUi(StringIO(source))
        timings.append(perf_counter() - start)
        assert window.entries.count() == 300
        C.delete(window)
    record_property("load_300_widgets_ms", min(timings) * 1000)
    print(f"load 300 widgets: {min(timings) * 1000:.2f} ms best of 3")
    assert min(timings) <= .150 * perf_budget
