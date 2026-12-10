"""Tooltip API, routing, lifetime, and deterministic event-loop timers."""

import numpy as np
import pytest

from kestrelui.core import QPoint, QRect, QTimer, Qt
from kestrelui.gui import QColor, QFont, QPalette
from kestrelui.platform.base import WindowKind
from kestrelui.test import QTest, offscreen
from kestrelui.widgets import QToolTip, QWidget


def target(host):
    widget = QWidget(host)
    widget.setGeometry(24, 24, 120, 30)
    widget.show()
    return widget


@pytest.mark.parametrize("dismiss", ["leave", "mouse", "key", "timeout", "hide"])
@pytest.mark.parametrize("delay", [-1, 1400])
def test_hover_tooltip(scene, dismiss, delay):
    app, host, clock = scene
    widget = target(host)
    widget.setToolTip("hi")
    widget.setToolTipDuration(delay)
    QTest.mouseMove(widget)
    clock.ms = 699
    app.processEvents()
    assert not QToolTip.isVisible()
    clock.ms = 700
    app.processEvents()
    assert QToolTip.isVisible() and QToolTip.text() == "hi"
    bubble = next(w for w in app.topLevelWidgets() if w.windowType() == Qt.ToolTip and w.isVisible())
    assert bubble._platform_window.kind == WindowKind.TOOLTIP
    assert bubble.y() == widget.mapToGlobal(widget.rect().center()).y() + 16
    assert app.activeWindow() is host
    if dismiss == "leave":
        QTest.mouseMove(host, QPoint(2, 2))
    elif dismiss == "mouse":
        QTest.mouseClick(widget)
    elif dismiss == "key":
        QTest.keyClick(host, Qt.Key_X)
    elif dismiss == "hide":
        widget.hide()
    else:
        lifetime = 10_000 if delay < 0 else delay
        clock.ms += lifetime - 1
        app.processEvents()
        assert QToolTip.isVisible()
        clock.ms += 1
        app.processEvents()
    assert not QToolTip.isVisible()
    assert QToolTip.text() == ""


@pytest.mark.parametrize("length", [1, 300, 600])
def test_tip_duration_and_maximum_width(scene, length):
    app, _, clock = scene
    QToolTip.showText(QPoint(100, 100), "x" * length)
    bubble = next(w for w in app.topLevelWidgets() if w.windowType() == Qt.ToolTip)
    assert bubble.width() <= 360
    clock.ms = max(10_000, 40 * length) - 1
    app.processEvents()
    assert QToolTip.isVisible()
    clock.ms += 1
    app.processEvents()
    assert not QToolTip.isVisible()


def test_public_tooltip_appearance_and_dismiss(scene):
    app, host, _ = scene
    palette = QToolTip.palette()
    palette.setColor(QPalette.Inactive, QPalette.ToolTipBase, QColor("red"))
    QToolTip.setPalette(palette)
    font = QFont()
    font.setPixelSize(20)
    QToolTip.setFont(font)
    assert QToolTip.font().pixelSize() == 12
    assert QToolTip.palette().currentColorGroup() == QPalette.Inactive
    QToolTip.showText(host.mapToGlobal(QPoint(2, 2)), "Tooltip")
    bubble = next(w for w in app.topLevelWidgets() if w.windowType() == Qt.ToolTip)
    assert bubble.grab().toImage().pixelColor(7, 7) == QColor("red")
    QToolTip.hideText()
    assert not QToolTip.isVisible()


@pytest.mark.parametrize("presentation", ["direct", "hover", "wrapped", "rich"])
def test_tooltip_font_size_and_ink_at_both_dprs(presentation):
    text = {
        "direct": "Hamburg",
        "hover": "Hamburg",
        "wrapped": "Hamburg " * 30,
        "rich": '<span style="font-size: 24px">Hamburg</span>',
    }[presentation]
    ink_heights = []
    for dpr in (1, 2):
        clock = [0.]
        with offscreen(dpr, clock=lambda: clock[0]) as app:
            app_font = app.font()
            app_font.setPixelSize(18)
            app.setFont(app_font)
            widget = QWidget()
            widget.resize(180, 90)
            widget.show()
            app.processEvents()
            if presentation == "hover":
                widget.setToolTip(text)
                QTest.mouseMove(widget)
                clock[0] += .701
                app.processEvents()
            else:
                QToolTip.showText(widget.mapToGlobal(QPoint(10, 10)), text, widget)
            bubble = next(w for w in app.topLevelWidgets() if w.windowType() == Qt.ToolTip and w.isVisible())
            assert QToolTip.font().pixelSize() == bubble.font().pixelSize() == 12
            pixmap = bubble.grab()
            assert pixmap.devicePixelRatio() == dpr
            image = pixmap.toImage()._rgba()
            bg = QToolTip.palette().color(QPalette.ToolTipBase).getRgb()
            content = image[6 * dpr:-6 * dpr, 8 * dpr:-8 * dpr]
            ink_rows = np.flatnonzero(np.any(content != bg, axis=(1, 2)))
            line_breaks = np.flatnonzero(np.diff(ink_rows) > 1)
            if presentation == "wrapped":
                assert len(line_breaks) >= 1
            end = line_breaks[0] if len(line_breaks) else len(ink_rows) - 1
            ink_heights.append((ink_rows[end] - ink_rows[0] + 1) / dpr)
    assert 8 <= ink_heights[0] <= 13
    assert ink_heights[1] == pytest.approx(ink_heights[0], abs=2)


def test_area_tooltip_leaves_its_rectangle(scene):
    _, host, _ = scene
    widget = target(host)
    QTest.mouseMove(widget, QPoint(5, 5))
    QToolTip.showText(widget.mapToGlobal(QPoint(5, 5)), "Rectangle", widget, QRect(0, 0, 10, 10))
    assert QToolTip.isVisible()
    QTest.mouseMove(widget, QPoint(15, 5))
    assert not QToolTip.isVisible()


def test_hover_request_uses_injected_timer_clock(scene):
    app, _, clock = scene
    received = []
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(lambda: received.append(clock.ms))
    timer.start(123)
    clock.ms = 122
    app.processEvents()
    assert timer.remainingTime() == 1 and received == []
    clock.ms = 123
    app.processEvents()
    assert received == [123]


def test_hover_can_pick_up_tooltip_assigned_under_pointer(scene):
    app, host, clock = scene
    widget = target(host)
    QTest.mouseMove(widget)
    widget.setToolTip("New text")
    QTest.mouseMove(widget, QPoint(6, 6))
    clock.ms = 700
    app.processEvents()
    assert QToolTip.text() == "New text"
