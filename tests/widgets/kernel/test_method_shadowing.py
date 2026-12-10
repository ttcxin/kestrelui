"""Instance attributes introduced by applications leave widget dispatch intact."""

import pytest

from kestrelui.QtCore import QPoint, Qt
from kestrelui.QtGui import QColor, QFont, QPalette
from kestrelui.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFrame, QLabel, QLineEdit, QProgressBar, QPushButton,
    QStyleOption, QTabWidget, QVBoxLayout, QWidget,
)
from kestrelui.test import QTest, grabWindow


@pytest.mark.parametrize("auto_fill", [True, False])
def test_paint_and_style_option_use_palette_class_method(offscreen, auto_fill):
    window = QWidget()
    window.palette = QComboBox(window)
    color = QColor("#42648a")
    palette = QPalette()
    palette.setColor(QPalette.Window, color)
    window.setPalette(palette)
    window.setAutoFillBackground(auto_fill)
    window.resize(240, 120)
    window.show()
    offscreen.processEvents()
    option = QStyleOption()
    option.initFrom(window)
    assert option.palette.color(QPalette.Window) == color
    assert grabWindow(window).pixelColor(180, 80) == color


def test_paint_device_and_metrics_ignore_font_attribute(offscreen):
    window = QFrame()
    window.font = QLabel("Font picker", window)
    window.setFont(QFont("monospace", 19))
    window.font.adjustSize()
    window.show()
    offscreen.processEvents()
    assert window.fontMetrics().height() > 19
    assert not grabWindow(window).isNull()


def test_stylesheet_metric_and_color_ignore_shadowing_attributes(offscreen):
    window = QWidget()
    window.font = QLabel(window)
    window.palette = QComboBox(window)
    window.setStyleSheet("QWidget { font-size: 20px; color: #3a6782; }")
    window.show()
    offscreen.processEvents()
    assert QWidget.font(window).pixelSize() == 20
    assert QWidget.palette(window).color(QPalette.WindowText) == QColor("#3a6782")


def test_layout_attribute_can_refer_to_installed_layout(offscreen):
    old = QWidget()
    new = QWidget()
    old.layout = QVBoxLayout(old)
    new.layout = QVBoxLayout(new)
    label = QLabel("Transferred")
    old.layout.addWidget(label)
    old.show()
    new.show()
    offscreen.processEvents()
    assert label.isVisible()
    new.layout.addWidget(label)
    label.setText("Transferred with a longer line")
    offscreen.processEvents()
    assert old.layout.count() == 0
    assert new.layout.count() == 1 and label.isVisible()


def test_dialog_internal_show_and_hide_dispatch_at_class_level(offscreen):
    dialog = QDialog()
    dialog.show = QPushButton(dialog)
    dialog.hide = QPushButton(dialog)
    dialog.open()
    offscreen.processEvents()
    assert dialog.isVisible()
    dialog.accept()
    assert dialog.result() == QDialog.Accepted and not dialog.isVisible()


@pytest.mark.parametrize("widget_type,mutate,check", [
    (QFrame, lambda w: w.setAutoFillBackground(True), lambda w: w.autoFillBackground()),
    (QLabel, lambda w: w.setText("Active"), lambda w: w.text() == "Active"),
    (QLineEdit, lambda w: w.setPlaceholderText("Active"), lambda w: w.placeholderText() == "Active"),
    (QComboBox, lambda w: w.addItems(["Active", "Idle"]), lambda w: w.currentText() == "Active"),
    (QProgressBar, lambda w: w.setValue(42), lambda w: w.value() == 42),
    (QCheckBox, lambda w: QTest.mouseClick(w, Qt.LeftButton, pos=QPoint(10, w.height() // 2)), lambda w: w.isChecked()),
    (QTabWidget, lambda w: w.addTab(QWidget(), "Active"), lambda w: w.tabText(0) == "Active"),
])
def test_control_update_method_is_not_replaced_by_app_attribute(offscreen, widget_type, mutate, check):
    window = widget_type()
    window.update = QLabel("Update state", window)
    window.update.hide()
    if isinstance(window, QCheckBox):
        window.setText("Active")
    window.resize(240, 120)
    window.show()
    offscreen.processEvents()
    mutate(window)
    offscreen.processEvents()
    assert check(window)
    assert not grabWindow(window).isNull()


@pytest.mark.parametrize("delay", [-1, 1])
def test_qttest_key_input_targets_the_supplied_widget(offscreen, delay):
    from kestrelui.QtTest import QTest as CompatibilityQTest

    window = QWidget()
    layout = QVBoxLayout(window)
    first, second = QLineEdit(), QLineEdit()
    layout.addWidget(first)
    layout.addWidget(second)
    window.show()
    offscreen.processEvents()
    first.setFocus()
    CompatibilityQTest.keyClicks(second, "trial", delay=delay)
    CompatibilityQTest.keyClick(second, Qt.Key_Backspace)
    assert first.text() == "" and second.text() == "tria"
    assert offscreen.focusWidget() is first
    QTest.keyClicks(window, "focused")
    assert first.text() == "focused"
