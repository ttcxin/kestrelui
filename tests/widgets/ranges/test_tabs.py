"""Tab lookup, keyboard navigation, close targets, drag reordering and overflow."""

from itertools import product

import pytest

from kestrelui.core import QPoint, QSize, Qt
from kestrelui.gui import QIcon, QPixmap
from kestrelui.test import QSignalSpy, QTest
from kestrelui.widgets import QTabBar, QTabWidget, QWidget


def _tabs(count=3, width=300, direction=Qt.LeftToRight):
    widget = QTabWidget()
    widget.setLayoutDirection(direction)
    widget.resize(width, 180)
    pages = []
    for i in range(count):
        page = QWidget()
        page.setFocusPolicy(Qt.StrongFocus)
        widget.addTab(page, f"Page {i + 1}")
        pages.append(page)
    widget.show()
    QTest.qWait(0)
    return widget, widget.tabBar(), pages


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("shortcut,step", [
    (Qt.ControlModifier, 1), (Qt.ControlModifier | Qt.ShiftModifier, -1),
])
def test_tab_widget_cycles_with_ctrl_tab_from_inside_page(offscreen, direction, shortcut, step):
    widget, bar, pages = _tabs(direction=direction)
    widget.setCurrentIndex(1)
    pages[1].setFocus()
    spy = QSignalSpy(widget.currentChanged)
    bar_spy = QSignalSpy(bar.currentChanged)
    QTest.keyClick(pages[1], Qt.Key_Tab, shortcut)
    assert widget.currentWidget() is pages[1 + step]
    assert spy == bar_spy == [[1 + step]]
    widget.setCurrentWidget(pages[1 + step])
    widget.setCurrentIndex(-1)
    assert spy == [[1 + step]]


@pytest.mark.parametrize("direction,key", tuple(product(
    [Qt.LeftToRight, Qt.RightToLeft], [Qt.Key_Left, Qt.Key_Right],
)))
def test_tab_bar_arrows_skip_disabled_and_hidden_tabs(offscreen, direction, key):
    widget, bar, pages = _tabs(5, direction=direction)
    widget.setCurrentIndex(2)
    bar.setTabEnabled(1, False)
    bar.setTabVisible(3, False)
    bar.setFocus()
    QTest.keyClick(bar, key)
    forward = (key == Qt.Key_Right) ^ (direction == Qt.RightToLeft)
    assert widget.currentWidget() is pages[4 if forward else 0]


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_close_click_only_requests_removal(offscreen, direction):
    widget, bar, pages = _tabs(direction=direction)
    widget.setTabsClosable(True)
    spy = QSignalSpy(widget.tabCloseRequested)
    bar_spy = QSignalSpy(bar.tabCloseRequested)
    changed = QSignalSpy(widget.currentChanged)
    QTest.mouseMove(bar, bar.tabRect(1).center())
    QTest.mouseClick(bar, pos=bar._close_rect(1).center())
    assert spy == bar_spy == [[1]]
    assert changed == [] and widget.currentIndex() == 0
    assert widget.count() == 3 and widget.widget(1) is pages[1]


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_tab_drag_reorders_pages_and_preserves_selection(offscreen, direction):
    widget, bar, pages = _tabs(direction=direction)
    widget.setMovable(True)
    moved = QSignalSpy(widget.tabMoved)
    start = bar.tabRect(0).center()
    target = bar.tabRect(1).center() + QPoint(3 if direction == Qt.LeftToRight else -3, 0)
    QTest.mousePress(bar, pos=start)
    QTest.mouseMove(bar, target)
    QTest.mouseRelease(bar, pos=target)
    assert moved == [[0, 1]]
    assert [widget.widget(i) for i in range(3)] == [pages[1], pages[0], pages[2]]
    assert widget.currentWidget() is pages[0] and widget.currentIndex() == 1


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
def test_tab_overflow_chevrons_reveal_next_tab(offscreen, direction):
    widget, bar, pages = _tabs(20, direction=direction)
    rtl = direction == Qt.RightToLeft
    backward, forward = (bar._right, bar._left) if rtl else (bar._left, bar._right)
    assert backward.isVisible() and forward.isVisible()
    assert not backward.isEnabled() and forward.isEnabled()
    index = next(i for i in range(bar.count()) if not bar._clip.contains(bar.tabRect(i)))
    QTest.mouseClick(forward)
    assert bar._clip.contains(bar.tabRect(index))
    assert backward.isEnabled()
    widget.setCurrentIndex(19)
    assert bar._clip.contains(bar.tabRect(19))
    assert not forward.isEnabled()
    widget.setUsesScrollButtons(False)
    assert backward.isHidden() and forward.isHidden()
    assert bar._clip.contains(bar.tabRect(19), False)


@pytest.mark.parametrize("behavior,expected", [
    (QTabBar.SelectLeftTab, 1), (QTabBar.SelectRightTab, 3), (QTabBar.SelectPreviousTab, 0),
])
def test_tab_removal_selection_policy(offscreen, behavior, expected):
    widget, bar, pages = _tabs(4)
    bar.setSelectionBehaviorOnRemove(behavior)
    widget.setCurrentIndex(2)
    change = QSignalSpy(widget.currentChanged)
    widget.removeTab(2)
    assert widget.currentWidget() is pages[expected]
    assert change == [[widget.currentIndex()]]
    assert pages[2].isHidden()
    widget.clear()
    assert widget.currentIndex() == -1 and widget.currentWidget() is None
    assert widget.count() == 0 and change[-1] == [-1]


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("mode", [Qt.ElideLeft, Qt.ElideMiddle, Qt.ElideRight, Qt.ElideNone])
def test_tab_geometry_and_style_options(offscreen, direction, mode):
    bar = QTabBar()
    bar.setLayoutDirection(direction)
    bar.resize(240, 34)
    bar.setElideMode(mode)
    bar.setExpanding(False)
    bar.setUsesScrollButtons(False)
    pix = QPixmap(10, 10)
    pix.fill(Qt.red)
    assert bar.addTab(QIcon(pix), "Tools") == 0
    assert bar.insertTab(40, "Color") == 1
    bar.setTabData(0, {"id": 22})
    bar.setTabToolTip(0, "Tool settings")
    bar.show()
    QTest.mouseMove(bar, bar.tabRect(0).center())
    assert bar.toolTip() == "Tool settings"
    assert bar.tabIcon(0).isNull() is False
    assert bar.tabData(0) == {"id": 22}
    assert bar.elideMode() == mode
    assert bar.tabAt(bar.tabRect(0).center()) == 0
    assert bar.tabAt(bar.tabRect(1).center()) == 1
    bar.setTabVisible(0, False)
    assert bar.tabRect(0).isEmpty() and bar.currentIndex() == 1
    bar.setTabText(1, "Different tools")
    assert bar.tabText(1) == "Different tools"


@pytest.mark.parametrize("corner", [Qt.TopLeftCorner, Qt.TopRightCorner])
@pytest.mark.parametrize("mode", [False, True])
def test_tab_widget_corner_documents_and_stored_shape(offscreen, corner, mode):
    widget, bar, pages = _tabs()
    adornment = QWidget()
    adornment.setFixedSize(30, 24)
    widget.setCornerWidget(adornment, corner)
    widget.setTabPosition(widget.West)
    widget.setTabShape(widget.Triangular)
    widget.setDocumentMode(mode)
    assert widget.cornerWidget(corner) is adornment
    assert adornment.isVisible()
    assert not adornment.geometry().intersects(bar.geometry())
    assert widget.documentMode() is bar.documentMode() is mode
    assert widget.tabPosition() == widget.West
    assert bar.shape() == bar.TriangularWest
    assert widget.currentWidget().size().expandedTo(QSize(1, 1)) == widget.currentWidget().size()


def test_tab_click_and_double_click_signals_relay(offscreen):
    widget, bar, pages = _tabs()
    clicked = QSignalSpy(widget.tabBarClicked)
    double = QSignalSpy(widget.tabBarDoubleClicked)
    QTest.mouseDClick(bar, pos=bar.tabRect(2).center())
    assert clicked[0] == [2]
    assert double == [[2]]
    assert widget.currentWidget() is pages[2]


def test_tab_widget_tracks_externally_reparented_page(offscreen):
    widget, bar, pages = _tabs()
    pages[0].setParent(None)
    assert widget.count() == bar.count() == 2
    assert widget.currentWidget() is pages[1]
