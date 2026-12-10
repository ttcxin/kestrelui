"""Shared tracks, spanning, and width-dependent grid rows."""

from math import ceil

import pytest

from kestrelui.core import QRect, QSize, Qt
from kestrelui.widgets import QGridLayout, QSizePolicy, QVBoxLayout

from .conftest import FakeWidget


@pytest.mark.parametrize("stretch, widths", [(0, [150, 150]), (1, [50, 250])])
def test_two_by_two_preferred_grid(stretch, widths):
    grid = QGridLayout()
    grid.setSpacing(0)
    widgets = [FakeWidget() for _ in range(4)]
    for i, widget in enumerate(widgets):
        grid.addWidget(widget, i // 2, i % 2)
    grid.setColumnStretch(1, stretch)
    grid.setGeometry(QRect(0, 0, 300, 100))
    assert (grid.rowCount(), grid.columnCount()) == (2, 2)
    assert [grid.cellRect(0, i).width() for i in range(2)] == widths
    assert [w.geometry() for w in widgets] == [
        QRect(0 if i % 2 == 0 else widths[0], 50 if i >= 2 else 0, widths[i % 2], 50)
        for i in range(4)
    ]


@pytest.mark.parametrize("stretch, widths", [(0, [150, 150]), (2, [50, 250])])
def test_grid_span_deficit_uses_track_stretch(stretch, widths):
    grid = QGridLayout()
    grid.setSpacing(0)
    span = FakeWidget(hint=(300, 20), minimum_hint=(300, 0))
    grid.addWidget(span, 0, 0, 1, 2)
    grid.addWidget(FakeWidget(), 1, 0)
    grid.addWidget(FakeWidget(), 1, 1)
    grid.setColumnStretch(1, stretch)
    assert grid.sizeHint() == QSize(300, 40)
    assert grid.minimumSize().width() == 300
    grid.setGeometry(QRect(0, 0, 300, 100))
    assert [grid.cellRect(0, i).width() for i in range(2)] == widths
    assert span.geometry() == QRect(0, 0, 300, 50)
    assert grid.getItemPosition(0) == (0, 0, 1, 2)
    assert grid.itemAtPosition(0, 1).widget() is span


def test_spanning_hint_counts_internal_spacing():
    grid = QGridLayout()
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(7)
    grid.addWidget(FakeWidget(hint=(100, 20)), 0, 0, 1, 2)
    grid.addWidget(FakeWidget(hint=(20, 20)), 1, 0)
    grid.addWidget(FakeWidget(hint=(20, 20)), 1, 1)
    assert grid.spacing() == -1
    assert grid.sizeHint() == QSize(100, 47)
    grid.setGeometry(QRect(10, 20, 100, 47))
    assert grid.cellRect(1, 0) == QRect(10, 47, 44, 20)
    assert grid.cellRect(1, 1) == QRect(66, 47, 44, 20)
    grid.setSpacing(6)
    assert grid.horizontalSpacing() == grid.verticalSpacing() == grid.spacing() == 6


def test_grid_open_ended_span_and_track_settings():
    grid = QGridLayout()
    grid.setColumnMinimumWidth(2, 20)
    grid.setRowMinimumHeight(3, 12)
    grid.setRowStretch(3, 10)
    widget = FakeWidget()
    grid.addWidget(widget, 0, 0, -1, -1)
    assert grid.getItemPosition(0) == (0, 0, 4, 3)
    assert grid.itemAtPosition(3, 2).widget() is widget
    assert grid.rowMinimumHeight(3) == 12
    assert grid.columnMinimumWidth(2) == 20
    assert grid.rowStretch(3) == 10
    assert grid.expandingDirections() == Qt.Vertical


def test_grid_skips_hidden_tracks_and_spacing_until_retained():
    grid = QGridLayout()
    grid.setSpacing(10)
    hidden = FakeWidget(hidden=True)
    grid.addWidget(FakeWidget(), 0, 0)
    grid.addWidget(hidden, 0, 1)
    grid.addWidget(FakeWidget(), 0, 2)
    assert grid.sizeHint().width() == 110
    hidden.policy.setRetainSizeWhenHidden(True)
    assert grid.sizeHint().width() == 170


def test_grid_width_for_spanning_item_includes_gaps_and_margins():
    grid = QGridLayout()
    grid.setContentsMargins(5, 6, 5, 7)
    grid.setHorizontalSpacing(20)
    grid.setVerticalSpacing(5)
    widget = FakeWidget(hfw=lambda w: ceil(10000 / max(1, w)))
    grid.addWidget(widget, 0, 0, 1, 2)
    grid.addWidget(FakeWidget(hint=(10, 17)), 1, 0)
    grid.addWidget(FakeWidget(hint=(10, 17)), 1, 1)
    assert grid.heightForWidth(110) == 100 + 17 + 5 + 13
    assert grid.minimumHeightForWidth(110) == 100 + 5 + 13
    grid.setGeometry(QRect(0, 0, 110, 135))
    assert widget.geometry() == QRect(5, 6, 100, 100)
    grid.invalidate()
    assert grid.cellRect(0, 0) == QRect()


def test_grid_hfw_uses_aligned_widget_width():
    grid = QGridLayout()
    grid.addWidget(FakeWidget(hfw=lambda w: 5000 // w), 0, 0, Qt.AlignHCenter)
    assert grid.heightForWidth(200) == 100


def test_grid_add_layout_with_alignment():
    grid = QGridLayout()
    stack = QVBoxLayout()
    widget = FakeWidget()
    stack.addWidget(widget)
    grid.addLayout(stack, 0, 0, alignment=Qt.AlignRight | Qt.AlignBottom)
    grid.setGeometry(QRect(0, 0, 200, 100))
    assert widget.geometry() == QRect(150, 80, 50, 20)


def test_grid_minimum_override_does_not_give_fixed_widgets_growth():
    grid = QGridLayout()
    fixed = QSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    widget = FakeWidget(policy=fixed)
    grid.setColumnMinimumWidth(0, 20)
    grid.addWidget(widget, 0, 0)
    grid.setGeometry(QRect(0, 0, 250, 100))
    assert grid.cellRect(0, 0) == QRect(0, 0, 50, 20)
    assert widget.geometry() == QRect(0, 0, 50, 20)
