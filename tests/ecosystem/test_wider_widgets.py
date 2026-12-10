"""Exercise third-party widget behavior with the original libraries and QTest."""

from datetime import date
from pathlib import Path

import pytest

from kestrelui.core import QPoint, Qt
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.mark.parametrize("class_name", ["QRangeSlider", "QLabeledRangeSlider"])
def test_range_handle_drag(library, class_name):
    sqt = library("superqt")
    from kestrelui.widgets import QStyle, QStyleOptionSlider

    with offscreen(2) as app:
        slider = getattr(sqt, class_name)(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue((30, 65))
        slider.resize(520, 60)
        slider.show()
        app.processEvents()
        track = slider if class_name == "QRangeSlider" else slider.findChild(sqt.QRangeSlider)
        option = QStyleOptionSlider()
        option.initFrom(track)
        option.orientation = Qt.Horizontal
        option.minimum, option.maximum, option.sliderPosition = 0, 100, 30
        style = track.style()
        start = style.subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, track).center()
        end = start + QPoint(25, 0)
        changes = QSignalSpy(slider.valueChanged)
        QTest.mousePress(track, Qt.LeftButton, pos=start)
        QTest.mouseMove(track, end)
        QTest.mouseRelease(track, Qt.LeftButton, pos=end)
        assert 30 < slider.value()[0] < 65
        assert slider.value()[1] == 65
        assert tuple(changes[-1][0]) == slider.value()


def test_superqt_controls(library):
    sqt = library("superqt")
    library("qtawesome")
    from examples.ecosystem_widgets import Interval, superqt_showcase
    from kestrelui.widgets import QPushButton, QStyle

    with offscreen(2) as app:
        window = superqt_showcase()
        window.show()
        app.processEvents()
        panel = window.findChild(sqt.QCollapsible)
        signal = QSignalSpy(panel.toggled)
        panel.setDuration(0)
        button = panel.toggleButton()

        def check_arrow(arrow):
            pixmap = button.icon().pixmap(button.iconSize(), devicePixelRatio=2)
            reference = button.style().standardPixmap(arrow, None, button)
            assert pixmap.devicePixelRatio() == 2 and pixmap.size() == reference.size()
            assert bytes(pixmap.toImage().constBits()) == bytes(reference.toImage().constBits())

        check_arrow(QStyle.SP_ArrowDown)
        QTest.mouseClick(button)
        assert not panel.isExpanded()
        check_arrow(QStyle.SP_ArrowUp)
        panel.toggleButton().setFocus()
        QTest.keyClick(panel.toggleButton(), Qt.Key_Space)
        assert panel.isExpanded()
        assert [list(args) for args in signal] == [[False], [True]]

        search = window.findChild(sqt.QSearchableComboBox)
        search.lineEdit().setFocus()
        search.lineEdit().selectAll()
        QTest.keyClicks(search.lineEdit(), "east")
        assert search.completer().completionCount() == 1
        assert search.completer().currentCompletion() == "East station"
        QTest.keyClick(search.lineEdit(), Qt.Key_Escape)

        enum = window.findChild(sqt.QEnumComboBox)
        enum.setCurrentEnum(Interval.Weekly)
        enum.setFocus()
        QTest.keyClick(enum, Qt.Key_Down)
        assert enum.currentEnum() == Interval.Monthly

        count = window.findChild(sqt.QLargeIntSpinBox)
        count.lineEdit().setFocus()
        QTest.keyClick(count.lineEdit(), Qt.Key_Up)
        assert count.value() == 2**40 + 1

        label = window.findChild(sqt.QElidingLabel)
        assert label.text().startswith("River observations")
        assert label.text().endswith("…")
        assert label.fontMetrics().horizontalAdvance(label.text()) <= label.width()
        mark = next(button for button in window.findChildren(QPushButton)
                    if button.text() == "Flag recording")
        assert len(set(bytes(mark.icon().pixmap(32, 32).toImage().constBits()))) > 5


def test_magicgui_form(library, tmp_path):
    library("magicgui")
    from examples.ecosystem_widgets import Interval, magicgui_form

    calls = []
    with offscreen(2) as app:
        form = magicgui_form(lambda *values: calls.append(values))
        form.show(run=False)
        app.processEvents()
        assert form.native.isVisible()
        assert form.native.layout().count() >= 7
        assert form.layout == "vertical"
        assert form.start.value == date(2025, 4, 6)
        assert isinstance(form.output.value, Path)

        target = tmp_path / "samples.txt"
        form.samples.value = 42
        form.gain.value = 2.5
        form.site.value = "East"
        QTest.mouseClick(form["enabled"].native, pos=QPoint(8, form["enabled"].native.height() // 2))
        form.interval.value = Interval.Monthly
        form.output.value = target
        form.start.value = date(2026, 5, 7)
        assert len(calls) >= 7
        assert calls[-1] == (42, 2.5, "East", False, Interval.Monthly, target, date(2026, 5, 7))


def test_qdarktheme_showcase(library):
    library("qdarktheme")
    from examples.ecosystem_widgets import build_scenario
    from kestrelui.gui import QPalette
    from kestrelui.widgets import QStyle

    with offscreen(2) as app:
        window = build_scenario("qdarktheme", app, "dark")
        app.processEvents()
        palette = app.palette()
        assert palette.color(QPalette.Window).lightness() < 128
        assert "QPushButton" in app.styleSheet()
        icon = app.style().standardIcon(QStyle.SP_DialogCloseButton, None, window)
        assert len(set(bytes(icon.pixmap(32, 32).toImage().constBits()))) > 5
        capture = window.grab()
        assert capture.devicePixelRatio() == 2
        assert len(set(bytes(capture.toImage().constBits()))) > 80
