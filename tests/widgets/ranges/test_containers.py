"""Viewport policies, pane geometry, and ownership across container changes."""

from itertools import product

import pytest

from kestrelui.core import QMargins, QPoint, QSize, Qt, delete
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import (
    QAbstractScrollArea, QGroupBox, QScrollArea, QSplitter, QStackedWidget, QWidget,
)

from ._input import wheel


_POLICIES = (Qt.ScrollBarAsNeeded, Qt.ScrollBarAlwaysOff, Qt.ScrollBarAlwaysOn)


def _scroll_area(width=1000, height=1000):
    area = QScrollArea()
    area.resize(200, 200)
    content = QWidget()
    content.resize(width, height)
    area.setWidget(content)
    return area, content


@pytest.mark.parametrize("horizontal,vertical", tuple(product(_POLICIES, repeat=2)))
@pytest.mark.parametrize("size", [(100, 100), (1000, 100), (100, 1000), (1000, 1000)])
def test_scroll_bar_visibility_and_viewport_reservation(offscreen, horizontal, vertical, size):
    area, content = _scroll_area(*size)
    area.setHorizontalScrollBarPolicy(horizontal)
    area.setVerticalScrollBarPolicy(vertical)
    area.show()
    shown_h = horizontal == Qt.ScrollBarAlwaysOn or horizontal == Qt.ScrollBarAsNeeded and size[0] > 200
    shown_v = vertical == Qt.ScrollBarAlwaysOn or vertical == Qt.ScrollBarAsNeeded and size[1] > 200
    hbar, vbar = area.horizontalScrollBar(), area.verticalScrollBar()
    viewport = area.viewport()
    assert hbar.isVisible() == shown_h
    assert vbar.isVisible() == shown_v
    width, height = area.contentsRect().width(), area.contentsRect().height()
    assert viewport.size() == QSize(width - 12 * shown_v, height - 12 * shown_h)
    if shown_h:
        assert not hbar.geometry().intersects(viewport.geometry())
    if shown_v:
        assert not vbar.geometry().intersects(viewport.geometry())
    assert hbar.maximum() == max(0, content.width() - viewport.width())
    assert vbar.maximum() == max(0, content.height() - viewport.height())


def test_one_scrollbar_can_make_the_other_necessary(offscreen):
    area, _ = _scroll_area(195, 200)
    area.show()
    assert area.verticalScrollBar().isVisible()
    assert area.horizontalScrollBar().isVisible()


@pytest.mark.parametrize("rtl", [False, True])
def test_ensure_visible_and_scroll_wheel_move_content(offscreen, rtl):
    area, content = _scroll_area()
    area.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
    area.show()
    area.ensureVisible(900, 900)
    viewport = area.viewport()
    assert viewport.rect().contains(content.mapTo(viewport, QPoint(900, 900)))
    previous = content.y()
    wheel(viewport, -1)
    assert content.y() == previous - 3


@pytest.mark.parametrize("width,height,axis", [(60, 70, Qt.Horizontal), (100, 20, Qt.Vertical)])
def test_resizable_child_fills_viewport_unless_bounded(offscreen, width, height, axis):
    area, content = _scroll_area(width, height)
    area.setWidgetResizable(True)
    area.show()
    assert content.size() == area.viewport().size()
    if axis == Qt.Horizontal:
        content.setFixedWidth(90)
    else:
        content.setFixedHeight(90)
    area.setAlignment(Qt.AlignCenter)
    expected = QSize(90, area.viewport().height()) if axis == Qt.Horizontal else QSize(area.viewport().width(), 90)
    assert content.size() == expected
    assert content.geometry().center() == area.viewport().rect().center()


def test_focus_scrolling_from_raw_tab_traversal(offscreen):
    area, content = _scroll_area()
    first = QWidget(content)
    last = QWidget(content)
    first.setFocusPolicy(Qt.StrongFocus)
    last.setFocusPolicy(Qt.StrongFocus)
    first.setGeometry(15, 15, 50, 20)
    last.setGeometry(900, 900, 50, 20)
    area.show()
    first.setFocus()
    QTest.keyClick(first, Qt.Key_Tab)
    assert last.hasFocus()
    assert area.viewport().rect().contains(last.mapTo(area.viewport(), QPoint(25, 10)))
    QTest.keyClick(last, Qt.Key_Tab, Qt.ShiftModifier)
    assert first.hasFocus()
    assert area.viewport().rect().contains(first.mapTo(area.viewport(), QPoint(25, 10)))


def test_viewport_replacement_preserves_content_and_ownership(offscreen):
    area, content = _scroll_area()
    old = area.viewport()
    viewport = QWidget()
    area.show()
    area.setViewport(viewport)
    QTest.qWait(0)
    assert old._deleted and area.viewport() is viewport
    assert content.parentWidget() is viewport and content.isVisible()
    assert area.takeWidget() is content
    assert content.parentWidget() is None and not content.isVisible()
    assert not area.verticalScrollBar().isVisible()
    area.setWidget(content)
    replacement = QWidget()
    area.setWidget(replacement)
    assert content._deleted and area.widget() is replacement


def test_scroll_area_detects_external_detach_and_deletion(offscreen):
    area, content = _scroll_area()
    area.show()
    content.setParent(None)
    assert area.widget() is None
    assert not area.horizontalScrollBar().isVisible()
    area.setWidget(content)
    delete(content)
    assert area.widget() is None


def test_scroll_area_margins_corner_and_bar_widgets(offscreen):
    area, content = _scroll_area()
    area.setViewportMargins(QMargins(5, 7, 9, 11))
    corner = QWidget()
    header = QWidget()
    header.setMinimumWidth(28)
    footer = QWidget()
    footer.setMinimumHeight(32)
    area.setCornerWidget(corner)
    area.addScrollBarWidget(header, Qt.AlignLeft)
    area.addScrollBarWidget(footer, Qt.AlignBottom)
    area.show()
    assert area.viewportMargins() == QMargins(5, 7, 9, 11)
    assert area.viewport().pos() == area.contentsRect().topLeft() + QPoint(5, 7)
    assert area.maximumViewportSize() == area.contentsRect().size() - QSize(14, 18)
    assert corner.isVisible() and corner.size() == QSize(12, 12)
    assert area.scrollBarWidgets(Qt.AlignLeft) == [header]
    assert header.width() == 28 and footer.height() == 32
    assert not header.geometry().intersects(area.horizontalScrollBar().geometry())
    assert not footer.geometry().intersects(area.verticalScrollBar().geometry())


@pytest.mark.parametrize("policy", [QAbstractScrollArea.AdjustIgnored, QAbstractScrollArea.AdjustToContentsOnFirstShow,
                                    QAbstractScrollArea.AdjustToContents])
def test_scroll_area_size_adjustment(offscreen, policy):
    area, content = _scroll_area(280, 300)
    area.setSizeAdjustPolicy(policy)
    area.show()
    initial = area.sizeHint()
    content.resize(310, 320)
    if policy == area.AdjustToContents:
        assert area.sizeHint() == initial + QSize(30, 20)
    else:
        assert area.sizeHint() == initial


def test_base_scroll_area_hooks_receive_wheel_and_delta(offscreen):
    class Area(QAbstractScrollArea):
        def __init__(self):
            self.deltas = []
            super().__init__()

        def scrollContentsBy(self, dx, dy):
            self.deltas.append((dx, dy))
            super().scrollContentsBy(dx, dy)

    area = Area()
    area.resize(160, 130)
    area.verticalScrollBar().setRange(0, 100)
    area.show()
    wheel(area.viewport(), -1)
    assert area.deltas == [(0, -3)]


@pytest.mark.parametrize("check_first", [False, True])
def test_group_box_gate_preserves_explicit_disabled_state(offscreen, check_first):
    box = QGroupBox("&Options")
    box.setCheckable(True)
    ready, disabled = QWidget(box), QWidget(box)
    ready.move(box.contentsRect().topLeft())
    disabled.move(box.contentsRect().topLeft() + QPoint(0, 30))
    disabled.setEnabled(False)
    box.show()
    toggled, clicked = QSignalSpy(box.toggled), QSignalSpy(box.clicked)
    if check_first:
        box.setChecked(True)
    box.setChecked(False)
    box.setChecked(False)
    assert box.isEnabled() and not ready.isEnabled() and not disabled.isEnabled()
    assert toggled == [[False]] and clicked == []
    QTest.mouseClick(box, pos=box._title_rect().center())
    assert box.isChecked() and ready.isEnabled() and not disabled.isEnabled()
    assert toggled == [[False], [True]] and clicked == [[True]]


def test_group_box_mnemonic_focuses_first_enabled_child(offscreen):
    box = QGroupBox("&Options")
    box.resize(230, 130)
    box.setCheckable(True)
    before, first, second = [QWidget(box) for _ in range(3)]
    for child in (before, first, second):
        child.setFocusPolicy(Qt.StrongFocus)
    before.setEnabled(False)
    box.show()
    box.setFocus()
    QTest.keyClick(box, Qt.Key_O, Qt.AltModifier)
    assert first.hasFocus() and not second.hasFocus()
    box.setTitle("&Settings")
    second.setFocus()
    QTest.keyClick(second, Qt.Key_O, Qt.AltModifier)
    assert second.hasFocus()
    QTest.keyClick(second, Qt.Key_S, Qt.AltModifier)
    assert first.hasFocus()


def test_group_box_applies_gate_to_added_and_releases_removed_child(offscreen):
    box = QGroupBox()
    box.setCheckable(True)
    box.setChecked(False)
    child = QWidget(box)
    assert not child.isEnabled()
    child.setParent(None)
    assert child.isEnabled()


@pytest.mark.parametrize("remove", [0, 1, 2])
def test_stacked_widget_signals_and_current_page(offscreen, remove):
    stack = QStackedWidget()
    stack.resize(220, 130)
    current, removed = QSignalSpy(stack.currentChanged), QSignalSpy(stack.widgetRemoved)
    pages = [QWidget() for _ in range(3)]
    for i, page in enumerate(pages):
        assert stack.addWidget(page) == i
    stack.show()
    stack.setCurrentWidget(pages[1])
    stack.setCurrentIndex(1)
    assert [page.isVisible() for page in pages] == [False, True, False]
    stack.removeWidget(pages[remove])
    assert current == ([[0], [1], [1]] if remove == 1 else [[0], [1]])
    assert removed == [[remove]]
    assert pages[remove].isHidden() and pages[remove].parentWidget() is stack
    assert stack.currentWidget() is pages[2 if remove == 1 else 1]
    assert stack.count() == 2 and stack.indexOf(pages[remove]) == -1
    assert stack.widget(-1) is None


def test_stacked_widget_inserting_before_current_preserves_page(offscreen):
    stack = QStackedWidget()
    active = QWidget()
    stack.addWidget(active)
    current = QSignalSpy(stack.currentChanged)
    assert stack.insertWidget(0, QWidget()) == 0
    assert stack.currentIndex() == 1 and stack.currentWidget() is active and current == []


def _splitter(axis=Qt.Horizontal, minimum=80):
    splitter = QSplitter(axis)
    splitter.resize(400, 180) if axis == Qt.Horizontal else splitter.resize(180, 400)
    first, second = QWidget(), QWidget()
    if axis == Qt.Horizontal:
        first.setMinimumWidth(minimum)
    else:
        first.setMinimumHeight(minimum)
    splitter.addWidget(first)
    splitter.addWidget(second)
    splitter.setSizes([100, 294])
    splitter.show()
    return splitter, first, second


@pytest.mark.parametrize("axis,opaque", tuple(product([Qt.Horizontal, Qt.Vertical], [True, False])))
def test_splitter_drag_moves_panes_and_emits_handle_position(offscreen, axis, opaque):
    splitter, first, second = _splitter(axis)
    splitter.setOpaqueResize(opaque)
    assert splitter.sizes() == [100, 294]
    handle = splitter.handle(1)
    assert splitter.handle(0).isHidden() and splitter.indexOf(handle) == 1
    spy = QSignalSpy(splitter.splitterMoved)
    start = handle.geometry().center()
    end = start + (QPoint(50, 0) if axis == Qt.Horizontal else QPoint(0, 50))
    QTest.mousePress(splitter, pos=start)
    QTest.mouseMove(splitter, end)
    assert splitter.sizes() == ([150, 244] if opaque else [100, 294])
    QTest.mouseRelease(splitter, pos=end)
    assert splitter.sizes() == [150, 244]
    assert spy == [[156, 1]]


@pytest.mark.parametrize("collapsible,target,want", [
    (True, 60, 60), (True, 45, 60), (True, 29, 0), (True, -10, 0),
    (False, 29, 60), (False, -10, 60),
])
def test_splitter_collapse_threshold_and_minima(offscreen, collapsible, target, want):
    splitter, first, second = _splitter(minimum=60)
    splitter.setCollapsible(0, collapsible)
    start = splitter.handle(1).geometry().center()
    end = start + QPoint(target - 100, 0)
    QTest.mousePress(splitter, pos=start)
    QTest.mouseMove(splitter, end)
    QTest.mouseRelease(splitter, pos=end)
    assert splitter.sizes() == [want, 394 - want]
    assert first.isVisible() == bool(want)
    if not want:
        splitter.moveSplitter(106, 1)
        assert splitter.sizes() == [100, 294]
        assert first.isVisible()


@pytest.mark.parametrize("axis", [Qt.Horizontal, Qt.Vertical])
def test_splitter_stretch_deltas_and_state_round_trip(offscreen, axis):
    splitter, first, second = _splitter(axis)
    splitter.setStretchFactor(0, 1)
    splitter.setStretchFactor(1, 2)
    splitter.resize(490, 180) if axis == Qt.Horizontal else splitter.resize(180, 490)
    assert splitter.sizes() == [130, 354]
    splitter.setOpaqueResize(False)
    splitter.setChildrenCollapsible(False)
    state = splitter.saveState()
    splitter.setOpaqueResize(True)
    splitter.setChildrenCollapsible(True)
    splitter.setHandleWidth(10)
    assert splitter.restoreState(state)
    assert splitter.sizes() == [130, 354]
    assert not splitter.opaqueResize() and not splitter.childrenCollapsible()
    assert splitter.handleWidth() == 6


@pytest.mark.parametrize("corruption", [b"", b"KSP\x02", b"invalid bytes", bytes(range(20)), None])
def test_splitter_rejects_malformed_state_without_mutating(offscreen, corruption):
    splitter, first, second = _splitter()
    original = splitter.saveState()
    assert not splitter.restoreState(corruption)
    assert splitter.saveState() == original


def test_splitter_replace_and_reorder_panes(offscreen):
    splitter, first, second = _splitter()
    replacement = QWidget()
    assert splitter.replaceWidget(0, replacement) is first
    assert first.parentWidget() is None and replacement.isVisible()
    assert splitter.widget(0) is replacement and splitter.sizes() == [100, 294]
    splitter.insertWidget(0, second)
    assert splitter.widget(0) is second and splitter.widget(1) is replacement
    assert splitter.sizes() == [294, 100]
    second.setParent(None)
    assert splitter.count() == 1 and replacement.width() == 400
