"""Viewport clipping and the cost of scrolling a long list of widgets."""

from statistics import median
from time import perf_counter, process_time

import pytest

from kestrelui.core import QPoint, QRect
from kestrelui.gui import QPainter, QPalette
from kestrelui.test import QTest
from kestrelui.widgets import QScrollArea, QVBoxLayout, QWidget

from ._input import wheel


class _Row(QWidget):
    visits = 0
    paints = 0

    def _draw_subtree(self, *args, **kwargs):
        _Row.visits += 1
        super()._draw_subtree(*args, **kwargs)

    def paintEvent(self, event):
        _Row.paints += 1
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), self.palette().color(QPalette.Base))


def _long_area(count):
    area = QScrollArea()
    area.resize(260, 200)
    content = QWidget()
    layout = QVBoxLayout(content)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    for _ in range(count):
        row = _Row()
        row.setFixedHeight(20)
        layout.addWidget(row)
    content.resize(200, count * 20)
    area.setWidget(content)
    area.show()
    QTest.qWait(0)
    return area, content


def test_clipped_rows_are_culled_before_canvas_traversal(offscreen):
    area, content = _long_area(100)
    for scroll in (0, 9, 49, 600, 1409):
        area.verticalScrollBar().setValue(scroll)
        QTest.qWait(0)
        _Row.visits = _Row.paints = 0
        area.repaint()
        viewport = QRect(-content.x(), -content.y(), area.viewport().width(), area.viewport().height())
        visible = sum(child.geometry().intersects(viewport) for child in content.children() if isinstance(child, _Row))
        assert _Row.visits == _Row.paints == visible


@pytest.mark.perf
def test_scroll_1000_child_budget(offscreen, record_property, pytestconfig, perf_budget):
    # Workers share CPU caches and memory bandwidth. Keep the 300 ms wall
    # budget in the serial suite and check CPU time with headroom on workers.
    parallel = hasattr(pytestconfig, "workerinput")
    clock = process_time if parallel else perf_counter
    area, content = _long_area(1000)
    viewport = area.viewport()
    point = QPoint(30, 30)
    samples = []
    max_paints = max_visits = 0
    for _ in range(3):
        area.verticalScrollBar().setValue(0)
        QTest.qWait(0)
        start = clock()
        for i in range(100):
            _Row.visits = _Row.paints = 0
            wheel(viewport, -1, pos=point)
            max_paints = max(max_paints, _Row.paints)
            max_visits = max(max_visits, _Row.visits)
        samples.append((clock() - start) * 1000)
        assert area.verticalScrollBar().value() == 300
        assert content.y() == -300
    record_property("duration_ms", samples)
    record_property("max_child_paints", max_paints)
    print(f"100 wheel events and frames: {samples!r} ms, max {max_paints} child paints")
    assert max_paints <= (viewport.height() + 19) // 20 + 2
    assert max_visits == max_paints
    assert median(samples) <= 300 * perf_budget
