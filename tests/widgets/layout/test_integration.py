"""Layout integration through only the fake widget's public protocol and hooks."""

import pytest

from kestrelui.core import QObject, QMargins, QRect, QSize, Qt, delete, isDeleted
from kestrelui.widgets import (
    QGridLayout, QHBoxLayout, QLayout, QStackedLayout, QVBoxLayout,
    setDefaultLayoutMetrics,
)

from .conftest import FakeWidget


class _QObjectHost(QObject, FakeWidget):
    def __init__(self):
        QObject.__init__(self)
        FakeWidget.__init__(self)


def test_install_existing_nested_layout_registers_widgets_and_uses_contents_rect():
    host = _QObjectHost()
    host.contents = QRect(6, 10, 90, 80)
    outer, inner = QVBoxLayout(), QHBoxLayout()
    child, hidden = FakeWidget(), FakeWidget(hidden=True)
    inner.addWidget(child)
    inner.addWidget(hidden)
    outer.addLayout(inner)
    assert outer.parentWidget() is inner.parentWidget() is None
    host.setLayout(outer)
    assert host.layout() is outer
    assert outer.parent() is host
    assert inner.parent() is outer
    assert inner.parentWidget() is child.parentWidget() is hidden.parentWidget() is host
    assert host.added == [child, hidden]
    assert host.show_queue == [child]
    assert outer.activate()
    assert child.geometry() == QRect(22, 26, 58, 48)


def test_constructor_attaches_and_exposes_style_metrics_and_nested_inheritance():
    setDefaultLayoutMetrics(top_level_margin=14, spacing=7)
    try:
        host = FakeWidget()
        root = QGridLayout(host)
        child = QHBoxLayout()
        root.addLayout(child, 0, 0)
        assert host.layout() is root
        assert root.contentsMargins() == QMargins(14, 14, 14, 14)
        assert child.contentsMargins() == QMargins(0, 0, 0, 0)
        assert child.spacing() == 7
        root.setHorizontalSpacing(9)
        assert child.spacing() == -1
        child.addWidget(FakeWidget())
        child.addWidget(FakeWidget())
        assert child.sizeHint().width() == 109
        root.setContentsMargins(QMargins(1, 2, 3, 4))
        assert root.getContentsMargins() == (1, 2, 3, 4)
        root.unsetContentsMargins()
        assert root.getContentsMargins() == (14, 14, 14, 14)
    finally:
        setDefaultLayoutMetrics()


def test_invalidation_and_resize_use_root_activation_and_constraints():
    host = FakeWidget()
    layout = QVBoxLayout(host)
    child = QHBoxLayout()
    layout.addLayout(child)
    widget = FakeWidget()
    child.addWidget(widget)
    assert host.changes >= 1
    assert layout.activate()
    assert not layout.activate()
    host.contents = QRect(4, 8, 200, 120)
    assert child.activate()
    assert widget.geometry() == QRect(20, 24, 168, 88)
    child.update()
    assert layout.activate()
    layout.setEnabled(False)
    assert not layout.activate()
    layout.setEnabled(True)
    layout.setSizeConstraint(QLayout.SetMinAndMaxSize)
    assert layout.sizeConstraint() == QLayout.SizeConstraint.SetMinAndMaxSize
    assert layout.activate()
    assert layout.totalMinimumSize() == QSize(32, 32)
    assert layout.totalSizeHint() == QSize(82, 52)


def test_moving_widget_between_hosts_and_into_populated_nested_layout():
    old_host, new_host = FakeWidget(), FakeWidget()
    old, new = QHBoxLayout(old_host), QHBoxLayout(new_host)
    widget = FakeWidget()
    old.addWidget(widget)
    new.addWidget(widget)
    assert old.count() == 0
    assert new.count() == 1
    assert widget.parentWidget() is new_host
    nested = QVBoxLayout()
    nested.addWidget(widget)
    new.addLayout(nested)
    assert new.count() == 1 and new.itemAt(0) is nested
    assert nested.count() == 1
    assert nested.itemAt(0).widget() is widget


def test_find_replace_and_take_preserve_grid_metadata_and_widget_parenting():
    host = FakeWidget()
    root = QGridLayout(host)
    inner = QGridLayout()
    root.addLayout(inner, 0, 0)
    a, b = FakeWidget(), FakeWidget()
    inner.addWidget(a, 1, 2, 2, 3, Qt.AlignRight)
    assert root.replaceWidget(a, b, Qt.FindDirectChildrenOnly) is None
    previous = root.replaceWidget(a, b)
    assert previous.widget() is a
    assert inner.getItemPosition(0) == (1, 2, 2, 3)
    assert inner.itemAt(0).alignment() == Qt.AlignRight
    assert b.parentWidget() is host
    assert a.parentWidget() is host
    assert root.setAlignment(inner, Qt.AlignBottom)
    assert not root.setAlignment(b, Qt.AlignRight)
    assert root.takeAt(0) is inner
    assert inner.parent() is inner.parentWidget() is None
    assert root.takeAt(0) is None


def test_qobject_removal_and_layout_cycle_validation():
    parent = QVBoxLayout()
    child = QHBoxLayout(parent)
    parent.addLayout(child)
    assert parent.children() == [child]
    with pytest.raises(ValueError, match="cycle"):
        child.addLayout(parent)
    assert parent.count() == 1
    delete(child)
    assert parent.count() == 0
    replacement = QVBoxLayout()
    parent.addLayout(replacement)
    delete(parent)
    assert isDeleted(replacement)


def test_ancestor_widget_cannot_be_adopted():
    host = FakeWidget()
    layout = QVBoxLayout(host)
    with pytest.raises(ValueError, match="ancestor"):
        layout.addWidget(host)
    assert layout.count() == 0


def test_install_stack_with_existing_pages():
    host = FakeWidget()
    stack = QStackedLayout()
    first, second = FakeWidget(), FakeWidget()
    stack.addWidget(first)
    stack.addWidget(second)
    stack.setCurrentWidget(second)
    host.setLayout(stack)
    assert host.added == [first, second]
    assert host.show_queue == [second]
    assert stack.activate()
    assert first.geometry() == QRect()
    assert second.geometry() == QRect(16, 16, 268, 68)


def test_many_nested_layouts_measure_and_refresh_hidden_children():
    root = current = QVBoxLayout()
    for _ in range(15):
        child = QVBoxLayout()
        current.addLayout(child)
        current = child
    widget = FakeWidget()
    current.addWidget(widget)
    assert root.sizeHint() == QSize(50, 20)
    widget.setVisible(False)
    assert root.sizeHint() == QSize(0, 0)
