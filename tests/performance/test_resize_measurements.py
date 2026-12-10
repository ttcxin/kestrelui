"""Geometry and paint regressions for repeated window resizing."""

from itertools import product

import pytest

from kestrelui.core import QRect, Qt
from kestrelui.gui import QColor, QFont, QImage, QPainter, QPalette, kestrelDarkPalette
from kestrelui.test import offscreen
from kestrelui.widgets import (
    QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QSpacerItem, QStyle, QStyleOption, QVBoxLayout, QWidget,
)
from kestrelui.widgets.style.kestrel._inputs import panel


class Field(QLineEdit):
    def __init__(self):
        super().__init__("Value")
        self.resize_events = []

    def resizeEvent(self, event):
        self.resize_events.append((event.oldSize(), event.size()))
        super().resizeEvent(event)


def _font(widget):
    font = QFont(widget.font())
    font.setPixelSize(30)
    return font


def _snapshot(root):
    return [widget.geometry().getRect() for widget in (root, *root.findChildren(QWidget))]


def _retain(label):
    policy = label.sizePolicy()
    policy.setRetainSizeWhenHidden(True)
    label.setSizePolicy(policy)
    label.hide()


def _set_style(label):
    from kestrelui.widgets import KestrelStyle

    class MetricsStyle(KestrelStyle):
        def pixelMetric(self, metric, option=None, widget=None):
            if metric == QStyle.PM_DefaultFrameWidth:
                return 6
            return super().pixelMetric(metric, option, widget)

    label.setStyle(MetricsStyle())
    label.setFrameStyle(label.Panel | label.Plain)


def _update_hint(widget):
    widget.label = "A much longer subclass-provided size hint"
    widget.updateGeometry()


class HintLabel(QLabel):
    label = ""

    def sizeHint(self):
        hint = super().sizeHint()
        if self.label:
            hint.setWidth(self.fontMetrics().horizontalAdvance(self.label))
        return hint


MUTATIONS = {
    "text": lambda root, form, label, field: label.setText("Shipping address and department name"),
    "direct-font": lambda root, form, label, field: label.setFont(_font(label)),
    "inherited-font": lambda root, form, label, field: root.setFont(_font(root)),
    "style": lambda root, form, label, field: _set_style(label),
    "stylesheet": lambda root, form, label, field: root.setStyleSheet("QLabel { padding: 12px; font-size: 22px; }"),
    "hide": lambda root, form, label, field: label.hide(),
    "retain": lambda root, form, label, field: _retain(label),
    "widget-margins": lambda root, form, label, field: field.setContentsMargins(13, 11, 7, 5),
    "layout-margins": lambda root, form, label, field: form.setContentsMargins(16, 9, 7, 12),
    "spacing": lambda root, form, label, field: form.setSpacing(19),
    "width-dependent": lambda root, form, label, field: label.setWordWrap(True),
    "update-geometry": lambda root, form, label, field: _update_hint(label),
    "bounds": lambda root, form, label, field: field.setMaximumWidth(166),
}


@pytest.mark.parametrize("mutation", MUTATIONS)
@pytest.mark.parametrize("container", (QHBoxLayout, QVBoxLayout, QGridLayout))
@pytest.mark.parametrize("wrap", (QFormLayout.DontWrapRows, QFormLayout.WrapLongRows, QFormLayout.WrapAllRows))
def test_changed_measurements_match_explicit_invalidation(container, wrap, mutation):
    with offscreen() as app:
        root = QWidget()
        outer = container(root)
        middle = QVBoxLayout()
        form = QFormLayout()
        form.setRowWrapPolicy(wrap)
        if container is QGridLayout:
            outer.addLayout(middle, 0, 0)
        else:
            outer.addLayout(middle)
        middle.addLayout(form)
        label = HintLabel("Account reference")
        field = Field()
        form.addRow(label, field)
        form.addRow("Code", QLineEdit("ABC"))
        middle.addSpacerItem(QSpacerItem(8, 12))
        root.resize(375, 240)
        root.show()
        app.processEvents()
        root.resize(385, 245)
        app.processEvents()
        MUTATIONS[mutation](root, form, label, field)
        for target in ((407, 269), (289, 248), (371, 245)):
            root.resize(*target)
            app.processEvents()
            actual = _snapshot(root)
            outer.invalidate()
            root.resize(*target)
            app.processEvents()
            assert _snapshot(root) == actual


@pytest.mark.parametrize("dpr", (1, 2))
def test_resize_delivers_only_changed_sizes_and_still_paints(dpr):
    with offscreen(dpr=dpr) as app:
        class ObservedField(Field):
            paint_count = 0

            def paintEvent(self, event):
                self.paint_count += 1
                super().paintEvent(event)

        root = QWidget()
        form = QFormLayout(root)
        field = ObservedField()
        form.addRow("Field", field)
        root.resize(300, 130)
        root.show()
        app.processEvents()
        field.resize_events.clear()
        initial = field.size()
        paints = field.paint_count
        root.resize(350, 140)
        app.processEvents()
        assert field.resize_events == [(initial, field.size())]
        assert field.paint_count > paints
        field.resize_events.clear()
        root.resize(350, 180)
        app.processEvents()
        assert field.resize_events == []


class ReferencePainter(QPainter):
    """Exercise the generic style path with a derived painter."""


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("state", (QStyle.State_Enabled, QStyle.State_ReadOnly, QStyle.State_HasFocus, QStyle.State_None))
@pytest.mark.parametrize("dark", (False, True))
def test_input_panel_preserves_reference_raster(dpr, state, dark):
    with offscreen(dpr=dpr):
        edit = QLineEdit()
        if dark:
            edit.setPalette(kestrelDarkPalette())
        option = QStyleOption._from_widget(edit)
        option.rect = QRect(3, 3, 83, 32)
        option.state = state
        rasters = []
        for painter_type in (QPainter, ReferencePainter):
            image = QImage(90 * dpr, 40 * dpr, QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(dpr)
            image.fill(QColor(0, 0, 0, 0))
            with painter_type(image) as painter:
                panel(edit.style(), option, painter, edit)
            rasters.append(bytes(image.constBits()))
        assert rasters[0] == rasters[1]


def test_stylesheet_palette_tracks_new_rule_base_and_state():
    with offscreen() as app:
        label = QLabel("Label")
        label.setStyleSheet("QLabel { color: palette(link) } QLabel:disabled { color: red }")
        for color in ("red", "blue", "green"):
            palette = label.palette()
            palette.setColor(QPalette.Link, QColor(color))
            label.setPalette(palette)
            assert label.palette().color(QPalette.Text) == QColor(color)
            label.setDisabled(True)
            assert label.palette().color(QPalette.Text) == QColor("red")
            label.setEnabled(True)
        label.setStyleSheet("color: black")
        assert label.palette().color(QPalette.Text) == QColor("black")


@pytest.mark.parametrize("dpr", (1, 2))
@pytest.mark.parametrize("widget_type", (QLabel, QLineEdit))
@pytest.mark.parametrize("dark", (False, True))
def test_builtin_widget_paint_matches_subclass_after_changes(dpr, widget_type, dark):
    with offscreen(dpr=dpr) as app:
        class Reference(widget_type):
            pass

        if dark:
            app.setPalette(kestrelDarkPalette())
        root = QWidget()
        widgets = widget_type(root), Reference(root)
        for i, widget in enumerate(widgets):
            widget.setGeometry(5, i * 42 + 5, 120, 32)
            widget.setFocusPolicy(Qt.NoFocus)
        root.resize(150, 100)
        root.show()
        for width, text in ((120, ""), (113, "A long &test label with ink"), (96, "")):
            for widget in widgets:
                widget.resize(width, 32)
                widget.setText(text)
                widget.setFont(_font(widget))
                widget.setLayoutDirection(Qt.RightToLeft)
                widget.setEnabled(width != 113)
            app.processEvents()
            fast, reference = (widget.grab().toImage() for widget in widgets)
            assert bytes(fast.constBits()) == bytes(reference.constBits())


@pytest.mark.parametrize("pen_width", (0, 1, 2.5))
@pytest.mark.parametrize("negative", (False, True))
def test_scene_rectangle_reindexes_geometry_and_keeps_returned_bounds(pen_width, negative):
    from kestrelui.core import QPointF
    from kestrelui.gui import QPen
    from kestrelui.widgets import QGraphicsScene

    with offscreen():
        scene = QGraphicsScene()
        item = scene.addRect(10, 10, 30, 20)
        original = item.boundingRect()
        held = item.boundingRect()
        held.translate(123, 456)
        assert item.boundingRect() == original
        item.setPen(QPen(QColor("blue"), pen_width))
        item.setRect(20, 20, -10 if negative else 10, 20)
        item.setPos(70, 40)
        point = QPointF(85 if negative else 95, 65)
        assert scene.items(point) == [item]
        assert scene.items(QPointF(33, 16)) == []
        assert original.getRect() == (9.5, 9.5, 31., 21.)
