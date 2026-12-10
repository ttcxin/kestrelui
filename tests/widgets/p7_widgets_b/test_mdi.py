"""Exercise document geometry and input through the offscreen event queue."""

from itertools import product

import pytest

from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtWidgets import QMdiArea, QMdiSubWindow, QPlainTextEdit, QTabBar
from kestrelui.test import QSignalSpy, QTest, offscreen


def documents(area, count=3):
    result = []
    for index in range(count):
        widget = QPlainTextEdit()
        widget.setWindowTitle(f"Document {index}")
        sub = area.addSubWindow(widget)
        sub.show()
        result.append(sub)
    return result


@pytest.mark.parametrize("width,height", [(360, 300), (601, 402), (744, 511)])
@pytest.mark.parametrize("count", range(1, 10))
def test_tiles_fill_without_overlap(width, height, count):
    with offscreen() as app:
        area = QMdiArea()
        area.resize(width, height)
        area.show()
        subs = documents(area, count)
        area.tileSubWindows()
        app.processEvents()
        rects = [sub.geometry() for sub in subs]
        assert all(area.viewport().rect().contains(rect) for rect in rects)
        assert sum(rect.width() * rect.height() for rect in rects) == width * height
        assert all(not rect.intersects(other) for n, rect in enumerate(rects) for other in rects[n + 1:])


@pytest.mark.parametrize("option", [0, QMdiSubWindow.RubberBandResize, QMdiSubWindow.RubberBandMove])
@pytest.mark.parametrize("mode", ["move", "resize"])
@pytest.mark.parametrize("dx,dy", [(16, 12), (33, 7), (54, 27)])
def test_document_drag(option, mode, dx, dy):
    with offscreen() as app:
        area = QMdiArea()
        area.resize(960, 700)
        area.show()
        sub = documents(area, 1)[0]
        sub.move(80, 80)
        sub.setOption(QMdiSubWindow.SubWindowOption(option))
        app.processEvents()
        before = sub.geometry()
        start = QPoint(102, 14) if mode == "move" else QPoint(sub.width() - 2, sub.height() - 2)
        delta = QPoint(dx, dy)
        anchor = sub.mapTo(area, start)
        QTest.mousePress(area, Qt.LeftButton, pos=anchor)
        QTest.mouseMove(area, anchor + delta)
        requested = (QMdiSubWindow.RubberBandMove if mode == "move" else QMdiSubWindow.RubberBandResize)
        if option == requested:
            assert sub.geometry() == before
        QTest.mouseRelease(area, Qt.LeftButton, pos=anchor + delta)
        expected = before.translated(delta) if mode == "move" else before.adjusted(0, 0, dx, dy)
        assert sub.geometry() == expected


@pytest.mark.parametrize("position,closable,movable", tuple(product(range(4), (False, True), (False, True))))
def test_tab_modes(position, closable, movable):
    with offscreen() as app:
        area = QMdiArea()
        area.resize(700, 460)
        area.show()
        subs = documents(area)
        area.setTabPosition(position)
        area.setTabsClosable(closable)
        area.setTabsMovable(movable)
        area.setViewMode(area.TabbedView)
        app.processEvents()
        bar = area.findChild(QTabBar)
        assert bar.documentMode() and bar.count() == 3
        assert bar.tabsClosable() == closable and bar.isMovable() == movable
        assert area.tabPosition() == position
        assert [sub.isVisible() for sub in subs] == [False, False, True]
        QTest.mouseClick(bar, Qt.LeftButton, pos=bar.tabRect(0).center())
        assert area.activeSubWindow() is subs[0]
        if closable:
            close = bar._close_rect(0)
            assert close.isValid()
            QTest.mouseClick(bar, Qt.LeftButton, pos=close.center())
            assert subs[0] not in area.subWindowList()
            assert bar.count() == 2


@pytest.mark.parametrize("direction", [1, -1])
@pytest.mark.parametrize("count", [2, 3, 6, 7])
def test_activation_shortcuts_and_cascade(direction, count):
    with offscreen() as app:
        area = QMdiArea()
        area.resize(800, 520)
        area.show()
        subs = documents(area, count)
        area.cascadeSubWindows()
        app.processEvents()
        assert [sub.pos() for sub in subs] == [QPoint(i * 28, i * 28) for i in range(count)]
        spy = QSignalSpy(area.subWindowActivated)
        for n in range(1, count + 2):
            mods = Qt.ControlModifier | (Qt.ShiftModifier if direction < 0 else Qt.NoModifier)
            QTest.keyClick(area, Qt.Key_F6, mods)
            assert area.activeSubWindow() is subs[(count - 1 + direction * n) % count]
            assert spy[-1] == [area.activeSubWindow()]


@pytest.mark.parametrize("state", ["minimized", "maximized", "shaded", "normal"])
def test_document_states(state):
    with offscreen() as app:
        area = QMdiArea()
        area.resize(650, 480)
        area.show()
        sub = documents(area, 1)[0]
        app.processEvents()
        initial = sub.geometry()
        changes = QSignalSpy(sub.windowStateChanged)
        getattr(sub, "show" + state.capitalize())()
        if state == "maximized":
            assert sub.geometry() == area.viewport().rect() and sub.isMaximized()
            assert changes[-1][1] & Qt.WindowMaximized
        elif state == "minimized":
            assert sub.height() == 28 and sub.geometry().bottom() == area.viewport().rect().bottom()
            assert not sub.widget().isVisible()
        elif state == "shaded":
            assert sub.height() == 28 and sub.pos() == initial.topLeft() and sub.isShaded()
        sub.showNormal()
        assert sub.geometry() == initial and sub.widget().isVisible()


def test_workspace_scroll_and_close_veto():
    class Protected(QPlainTextEdit):
        def closeEvent(self, event):
            event.ignore()

    with offscreen() as app:
        area = QMdiArea()
        area.resize(600, 440)
        area.show()
        sub = area.addSubWindow(Protected())
        sub.show()
        sub.move(700, 500)
        app.processEvents()
        assert area.horizontalScrollBar().maximum() > 0
        assert area.verticalScrollBar().maximum() > 0
        area.horizontalScrollBar().setValue(200)
        assert sub.x() == 500
        assert not sub.close() and area.activeSubWindow() is sub


def test_geometry_assigned_before_area_shows():
    with offscreen() as app:
        area = QMdiArea()
        area.resize(640, 480)
        first, second = documents(area, 2)
        first.setGeometry(45, 60, 240, 120)
        second.setGeometry(60, 75, 280, 140)
        first_geometry, second_geometry = first.geometry(), second.geometry()
        area.show()
        app.processEvents()
        assert first.geometry() == first_geometry
        assert second.geometry() == second_geometry
        area.setViewMode(area.TabbedView)
        area.setViewMode(area.SubWindowView)
        assert first.geometry() == first_geometry
        assert second.geometry() == second_geometry
