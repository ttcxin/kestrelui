"""Size policy values, mutable copies, widget wrapping, and spacers."""

import pytest

from kestrelui.core import QRect, QSize, Qt
from kestrelui.widgets import QLayoutItem, QSizePolicy, QSpacerItem, QWidgetItem

from .conftest import FakeWidget


@pytest.mark.parametrize("policy, numeric, minimum, hint, maximum", [
    ("Fixed", 0, 50, 50, 50),
    ("Minimum", 1, 50, 50, 90),
    ("Maximum", 4, 15, 50, 50),
    ("Preferred", 5, 15, 50, 90),
    ("MinimumExpanding", 3, 50, 50, 90),
    ("Expanding", 7, 15, 50, 90),
    ("Ignored", 13, 0, 0, 90),
])
@pytest.mark.parametrize("vertical", [False, True])
def test_widget_axis_policy(policy, numeric, minimum, hint, maximum, vertical):
    member = getattr(QSizePolicy.Policy, policy)
    assert member == numeric == getattr(QSizePolicy, policy)
    item = QWidgetItem(FakeWidget(hint=(50, 50), minimum_hint=(15, 15), maximum=(90, 90),
                                  policy=QSizePolicy(member, member)))
    axis = QSize.height if vertical else QSize.width
    assert axis(item.minimumSize()) == minimum
    assert axis(item.sizeHint()) == hint
    assert axis(item.maximumSize()) == maximum


def test_size_policy_mutators_and_copy():
    policy = QSizePolicy()
    assert policy.horizontalPolicy() == policy.verticalPolicy() == QSizePolicy.Preferred
    policy.setHorizontalPolicy(QSizePolicy.Expanding)
    policy.setVerticalPolicy(QSizePolicy.Maximum)
    policy.setHorizontalStretch(300)
    policy.setVerticalStretch(2)
    policy.setHeightForWidth(True)
    policy.setRetainSizeWhenHidden(True)
    policy.setControlType(QSizePolicy.PushButton)
    copy = QSizePolicy(policy)
    assert copy == policy
    assert copy.horizontalStretch() == 255
    assert copy.expandingDirections() == Qt.Horizontal
    assert copy.controlType() == QSizePolicy.ControlType.PushButton
    assert copy.retainSizeWhenHidden()
    transposed = copy.transposed()
    assert transposed.verticalPolicy() == QSizePolicy.Expanding
    assert transposed.horizontalStretch() == 2
    assert transposed.hasWidthForHeight()
    assert not transposed.hasHeightForWidth()
    assert copy == policy
    transposed.transpose()
    assert transposed == policy


def test_size_policy_stretch_is_bounded_at_zero():
    policy = QSizePolicy()
    policy.setVerticalStretch(-1)
    assert policy.verticalStretch() == 0


@pytest.mark.parametrize("policy", list(QSizePolicy.Policy))
def test_explicit_minimum_is_bounded_by_explicit_maximum(policy):
    item = QWidgetItem(FakeWidget(minimum_hint=(90, 5), minimum=(15, 35), maximum=(10, 100),
                                  policy=QSizePolicy(policy, policy)))
    assert item.minimumSize() == QSize(10, 35)
    assert item.minimumSize().height() <= item.sizeHint().height() <= item.maximumSize().height()


def test_invalid_widget_hints_are_normalized():
    widget = FakeWidget(hint=(-1, -1), minimum_hint=(-1, -1), minimum=(7, 0))
    item = QWidgetItem(widget)
    assert item.minimumSize() == item.sizeHint() == QSize(7, 0)
    assert item.widget() is widget


def test_hidden_widget_item_reports_no_size_or_geometry_assignment():
    widget = FakeWidget(hidden=True, hfw=lambda w: w)
    item = QWidgetItem(widget)
    item.setGeometry(QRect(10, 20, 50, 60))
    assert item.isEmpty()
    assert not item.hasHeightForWidth()
    assert item.sizeHint() == item.minimumSize() == item.maximumSize() == QSize(0, 0)
    assert item.geometry() == QRect()
    widget.policy.setRetainSizeWhenHidden(True)
    item.setGeometry(QRect(10, 20, 50, 60))
    assert not item.isEmpty()
    assert item.hasHeightForWidth()
    assert item.geometry() == QRect(10, 20, 50, 60)


def test_item_alignment_and_width_dependent_geometry():
    widget = FakeWidget(hfw=lambda width: 1200 // width)
    item = QWidgetItem(widget)
    item.setAlignment(Qt.AlignRight | Qt.AlignBottom)
    item.setGeometry(QRect(5, 7, 100, 100))
    assert item.heightForWidth(100) == 24
    assert item.minimumHeightForWidth(100) == 24
    assert item.geometry() == QRect(55, 83, 50, 24)


def test_item_returns_geometry_copy_and_control_type():
    widget = FakeWidget(policy=QSizePolicy(type=QSizePolicy.LineEdit))
    item = QWidgetItem(widget)
    item.setGeometry(QRect(1, 2, 3, 4))
    rectangle = item.geometry()
    rectangle.setWidth(99)
    assert item.geometry() == QRect(1, 2, 3, 4)
    assert item.controlTypes() == QSizePolicy.LineEdit


def test_spacer_metrics_can_change():
    spacer = QSpacerItem(11, 22, QSizePolicy.Expanding, QSizePolicy.Fixed)
    assert spacer.sizeHint() == QSize(11, 22)
    assert spacer.minimumSize() == QSize(0, 22)
    assert spacer.maximumSize() == QSize(16777215, 22)
    assert spacer.expandingDirections() == Qt.Horizontal
    assert spacer.spacerItem() is spacer
    spacer.changeSize(3, 4, QSizePolicy.Fixed, QSizePolicy.MinimumExpanding)
    assert spacer.minimumSize() == QSize(3, 4)
    assert spacer.expandingDirections() == Qt.Vertical


def test_base_item_has_no_backing_widget_or_hfw():
    item = QLayoutItem()
    assert item.widget() is item.layout() is item.spacerItem() is None
    assert not item.hasHeightForWidth()
    assert item.heightForWidth(100) == item.minimumHeightForWidth(100) == -1
