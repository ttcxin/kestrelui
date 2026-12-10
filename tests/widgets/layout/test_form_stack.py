"""Form row policies, label factories, stack placement, and signals."""

import pytest

from kestrelui.core import QRect, QSize, Qt, isDeleted
from kestrelui.widgets import QFormLayout, QSizePolicy, QStackedLayout, QVBoxLayout

from .conftest import FakeWidget


@pytest.mark.parametrize("growth, width, expanding", [
    (QFormLayout.FieldsStayAtSizeHint, 70, False),
    (QFormLayout.ExpandingFieldsGrow, 70, False),
    (QFormLayout.ExpandingFieldsGrow, 232, True),
    (QFormLayout.AllNonFixedFieldsGrow, 232, False),
])
def test_form_aligns_labels_and_applies_growth_policy(growth, width, expanding):
    form = QFormLayout()
    form.setFieldGrowthPolicy(growth)
    form.setLabelAlignment(Qt.AlignRight)
    a, b = FakeWidget(hint=(35, 20)), FakeWidget(hint=(60, 20))
    p = QSizePolicy(QSizePolicy.Expanding if expanding else QSizePolicy.Preferred, QSizePolicy.Preferred)
    field1, field2 = FakeWidget(hint=(70, 20), policy=p), FakeWidget(hint=(70, 20), policy=p)
    form.addRow(a, field1)
    form.addRow(b, field2)
    form.setGeometry(QRect(0, 0, 300, 100))
    assert (a.geometry().x(), a.geometry().width()) == (25, 35)
    assert b.geometry().width() == 60
    assert [f.geometry().x() for f in (field1, field2)] == [68, 68]
    assert [f.geometry().width() for f in (field1, field2)] == [width, width]


def test_form_wrap_all_rows_and_spanning_widget():
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.WrapAllRows)
    form.setVerticalSpacing(4)
    label, field, spanning = FakeWidget(), FakeWidget(), FakeWidget()
    form.addRow(label, field)
    form.addRow(spanning)
    form.setGeometry(QRect(0, 10, 200, 100))
    assert label.geometry() == QRect(0, 10, 50, 20)
    assert field.geometry() == QRect(0, 34, 200, 20)
    assert spanning.geometry() == QRect(0, 58, 200, 20)
    assert form.getWidgetPosition(spanning) == (1, form.SpanningRole)
    assert form.itemAt(0, form.LabelRole).widget() is label


@pytest.mark.parametrize("width, wrapped", [(99, True), (100, False), (150, False)])
def test_form_wrap_long_rows_threshold(width, wrapped):
    form = QFormLayout()
    form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    form.setSpacing(0)
    label = FakeWidget(hint=(40, 20))
    field = FakeWidget(hint=(80, 20), minimum_hint=(60, 0))
    form.addRow(label, field)
    form.setGeometry(QRect(0, 0, width, 100))
    assert form.heightForWidth(width) == (40 if wrapped else 20)
    assert field.geometry().topLeft().x() == (0 if wrapped else 40)
    assert field.geometry().topLeft().y() == (20 if wrapped else 0)


def test_form_moves_rows_and_finds_field_layouts():
    form = QFormLayout()
    label, field, middle = FakeWidget(), FakeWidget(), FakeWidget()
    form.addRow(label, field)
    form.insertRow(0, middle)
    inner = QVBoxLayout()
    form.addRow(FakeWidget(), inner)
    assert form.labelForField(field) is label
    assert form.getWidgetPosition(field) == (1, form.FieldRole)
    assert form.getLayoutPosition(inner) == (2, form.FieldRole)
    form.removeRow(middle)
    assert form.getWidgetPosition(field) == (0, form.FieldRole)
    assert form.itemAt(2, form.FieldRole) is None
    form.removeRow(inner)
    assert form.rowCount() == 1
    assert isDeleted(inner)


def test_form_string_labels_create_buddies(monkeypatch):
    class Label(FakeWidget):
        def __init__(self, text):
            super().__init__()
            self.text = text

        def setBuddy(self, buddy):
            self.buddy = buddy

    monkeypatch.setattr(QFormLayout, "_labelFactory", Label)
    form = QFormLayout()
    field = FakeWidget()
    form.addRow("&Name", field)
    label = form.labelForField(field)
    assert label.text == "&Name"
    assert label.buddy is field


def test_form_string_labels_fail_clearly_without_factory():
    form = QFormLayout()
    with pytest.raises(RuntimeError, match="QLabel factory"):
        form.addRow("Name", FakeWidget())
    assert form.rowCount() == 0


def test_form_alignment_and_hidden_field_spacing():
    form = QFormLayout()
    form.setFormAlignment(Qt.AlignRight | Qt.AlignBottom)
    form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
    label, field = FakeWidget(), FakeWidget(hidden=True)
    form.addRow(label, field)
    form.setGeometry(QRect(0, 0, 150, 100))
    assert label.geometry() == QRect(100, 80, 50, 20)
    assert field.geometry() == QRect()


def test_stack_updates_visibility_once_per_current_change():
    layout = QStackedLayout()
    widgets = [FakeWidget() for _ in range(3)]
    signals = []
    layout.currentChanged.connect(signals.append)
    assert [layout.addWidget(widget) for widget in widgets] == [0, 1, 2]
    assert signals == [0]
    for widget in widgets:
        widget.visibility.clear()
    layout.setCurrentIndex(1)
    layout.setCurrentIndex(1)
    layout.setCurrentIndex(-2)
    assert signals == [0, 1]
    assert [widget.visibility for widget in widgets] == [[False], [True], [False]]
    assert layout.currentIndex() == 1
    assert layout.currentWidget() is layout.widget(1) is widgets[1]


def test_stack_insertion_and_removal_preserve_the_current_widget_when_possible():
    layout = QStackedLayout()
    current, extra, last = FakeWidget(), FakeWidget(), FakeWidget()
    changes, removals = [], []
    layout.currentChanged.connect(changes.append)
    layout.widgetRemoved.connect(removals.append)
    layout.addWidget(current)
    layout.insertWidget(0, extra)
    layout.addWidget(last)
    assert layout.currentIndex() == 1
    assert layout.currentWidget() is current
    assert layout.takeAt(0).widget() is extra
    assert layout.currentIndex() == 0
    assert changes == [0]
    layout.removeWidget(current)
    assert layout.currentWidget() is last
    assert current.isHidden()
    layout.removeWidget(last)
    assert layout.currentWidget() is None
    assert changes == [0, 0, -1]
    assert removals == [0, 0, 0]


def test_stack_all_layers_pages_and_uses_hidden_page_hints():
    layout = QStackedLayout()
    a = FakeWidget(hint=(30, 40), minimum_hint=(10, 20))
    b = FakeWidget(hint=(90, 20), minimum_hint=(80, 3))
    layout.addWidget(a)
    layout.addWidget(b)
    assert layout.sizeHint() == QSize(90, 40)
    assert layout.minimumSize() == QSize(80, 20)
    rect = QRect(1, 2, 100, 200)
    layout.setGeometry(rect)
    assert a.geometry() == rect
    assert b.geometry() == QRect()
    layout.setStackingMode(layout.StackAll)
    layout.setCurrentWidget(b)
    layout.setGeometry(rect)
    assert a.geometry() == b.geometry() == rect
    assert b.raises == 1
    assert a.isVisible() and b.isVisible()
    layout.setStackingMode(layout.StackOne)
    assert not a.isVisible() and b.isVisible()


def test_unwrapped_labels_yield_width_to_field_minimum():
    form = QFormLayout()
    form.setSpacing(0)
    form.setLabelAlignment(Qt.AlignBottom)
    label = FakeWidget(hint=(80, 15), minimum_hint=(20, 0))
    field = FakeWidget(hint=(80, 40), minimum_hint=(40, 0))
    form.addRow(label, field)
    form.setGeometry(QRect(0, 0, 70, 110))
    assert label.geometry() == QRect(0, 25, 30, 15)
    assert field.geometry() == QRect(30, 0, 40, 40)
