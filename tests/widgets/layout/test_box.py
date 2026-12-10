"""Box placement, alignment, size bounds, and height for width."""

from math import ceil

import pytest

from kestrelui.core import QRect, QSize, Qt
from kestrelui.widgets import QBoxLayout, QHBoxLayout, QSizePolicy, QSpacerItem, QVBoxLayout

from .conftest import FakeWidget


@pytest.mark.parametrize("margins, spacing, old_x, new_x", [(0, 0, 0, 250), (16, 8, 16, 234)])
def test_stretch_keeps_two_widgets_at_box_edges(margins, spacing, old_x, new_x):
    host = FakeWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(*(margins,) * 4)
    layout.setSpacing(spacing)
    first, last = FakeWidget(), FakeWidget()
    layout.addWidget(first)
    layout.addStretch()
    layout.addWidget(last)
    assert layout.activate()
    assert (first.geometry().x(), first.geometry().width()) == (old_x, 50)
    assert (last.geometry().x(), last.geometry().width()) == (new_x, 50)


@pytest.mark.parametrize("retain", [False, True])
def test_hidden_item_spacing(retain):
    layout = QHBoxLayout()
    fixed = QSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    hidden = FakeWidget(hidden=True, policy=fixed)
    hidden.policy.setRetainSizeWhenHidden(retain)
    last = FakeWidget(policy=fixed)
    layout.addWidget(FakeWidget(policy=fixed))
    layout.addWidget(hidden)
    layout.addWidget(last)
    layout.setGeometry(QRect(0, 0, 250, 20))
    assert last.geometry().x() == (116 if retain else 58)
    assert layout.sizeHint() == QSize(166 if retain else 108, 20)
    assert layout.itemAt(1).isEmpty() is not retain


@pytest.mark.parametrize("direction, positions", [
    (QBoxLayout.LeftToRight, [(0, 10), (52, 10)]),
    (QBoxLayout.RightToLeft, [(50, 10), (-2, 10)]),
    (QBoxLayout.TopToBottom, [(25, 0), (25, 22)]),
    (QBoxLayout.BottomToTop, [(25, 20), (25, -2)]),
])
def test_box_directions_and_overflow(direction, positions):
    layout = QBoxLayout(direction)
    layout.setSpacing(2)
    policy = QSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    a, b = FakeWidget(policy=policy), FakeWidget(policy=policy)
    layout.addWidget(a)
    layout.addWidget(b)
    layout.setGeometry(QRect(0, 0, 100, 40))
    assert [(w.geometry().x(), w.geometry().y()) for w in (a, b)] == positions


def test_stretch_weights_from_widgets_and_layout_override():
    layout = QHBoxLayout()
    layout.setSpacing(0)
    a, b, c = FakeWidget(), FakeWidget(), FakeWidget()
    a.policy.setHorizontalStretch(1)
    b.policy.setHorizontalStretch(1)
    layout.addWidget(a)
    layout.addWidget(b)
    layout.addWidget(c)
    assert layout.setStretchFactor(b, 2)
    assert layout.stretch(1) == 2
    assert layout.expandingDirections() == Qt.Horizontal
    layout.setGeometry(QRect(0, 0, 350, 25))
    assert [w.geometry().width() for w in (a, b, c)] == [100, 200, 50]


def test_insertion_and_strut():
    layout = QHBoxLayout()
    layout.setSpacing(0)
    spacer = QSpacerItem(8, 7, QSizePolicy.Fixed, QSizePolicy.Fixed)
    layout.addSpacerItem(spacer)
    layout.insertSpacing(0, 3)
    layout.insertStretch(1)
    layout.addStrut(30)
    layout.addStrut(15)
    assert layout.count() == 3
    assert layout.itemAt(2) is spacer
    assert layout.sizeHint() == layout.minimumSize() == QSize(11, 30)
    layout.setDirection(QBoxLayout.TopToBottom)
    assert layout.sizeHint() == QSize(30, 7)


def test_alignment_for_unused_box_space():
    layout = QHBoxLayout()
    fixed = QSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    widget = FakeWidget(policy=fixed)
    layout.addWidget(widget, alignment=Qt.AlignTop)
    layout.setAlignment(Qt.AlignRight)
    layout.setGeometry(QRect(10, 20, 100, 90))
    assert widget.geometry() == QRect(60, 20, 50, 20)


@pytest.mark.parametrize("width", [50, 100, 125, 200])
@pytest.mark.parametrize("margin", [0, 10])
def test_vertical_height_for_width(width, margin):
    host = FakeWidget()
    layout = QVBoxLayout(host)
    layout.setContentsMargins(margin, margin, margin, margin)
    widget = FakeWidget(hfw=lambda w: ceil(10000 / max(1, w)))
    layout.addWidget(widget)
    expected = ceil(10000 / (width - 2 * margin)) + 2 * margin
    assert layout.hasHeightForWidth()
    assert layout.totalHeightForWidth(width) == layout.minimumHeightForWidth(width) == expected
    layout.setGeometry(QRect(0, 0, width, expected - 1))
    assert widget.geometry().height() == expected - 2 * margin


def test_horizontal_hfw_uses_allocated_widths_and_cross_strut():
    layout = QHBoxLayout()
    layout.setSpacing(10)
    a, b = FakeWidget(hfw=lambda w: 2000 // w), FakeWidget(hfw=lambda w: 5000 // w)
    layout.addWidget(a)
    layout.addWidget(b)
    assert layout.heightForWidth(210) == 50
    layout.addStrut(60)
    assert layout.heightForWidth(210) == 60
    layout.setGeometry(QRect(5, 10, 210, 70))
    assert [w.geometry().width() for w in (a, b)] == [100, 100]


def test_nested_hfw_can_go_below_the_static_hint():
    outer = QVBoxLayout()
    inner = QVBoxLayout()
    child = FakeWidget(hfw=lambda w: 2000 // max(1, w), minimum_hint=(0, 60))
    inner.addWidget(child)
    outer.addLayout(inner)
    assert outer.heightForWidth(200) == 10
    outer.setGeometry(QRect(0, 0, 200, 10))
    assert child.geometry().height() == 10
