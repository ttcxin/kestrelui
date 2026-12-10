"""Skia composites and graphics-layout allocation at both pixel ratios."""

import pytest

from kestrelui.QtCore import QRectF, QSizeF, Qt
from kestrelui.QtGui import QBrush, QColor, QPalette
from kestrelui.QtWidgets import (
    QGraphicsAnchorLayout, QGraphicsBlurEffect, QGraphicsColorizeEffect,
    QGraphicsDropShadowEffect, QGraphicsGridLayout, QGraphicsLinearLayout, QGraphicsOpacityEffect,
    QGraphicsScene, QGraphicsWidget, QPushButton, QWidget,
)
from kestrelui.test import QSignalSpy, QTest, grabWindow
from .test_view import show_view, viewport_pos


def _pixel(image, x, y):
    dpr = image.devicePixelRatio()
    return image.pixelColor(round(x*dpr), round(y*dpr))


def _color_widget(widget, color):
    palette = widget.palette()
    palette.setColor(QPalette.Window, QColor(color))
    widget.setPalette(palette)
    widget.setAutoFillBackground(True)


@pytest.mark.parametrize("opacity", [0, .25, .5, .75, 1.])
@pytest.mark.parametrize("nested", [False, True])
def test_opacity_effect_composites_widget_subtree_once(app, opacity, nested):
    parent = QWidget()
    parent.resize(140, 100)
    child = QWidget(parent)
    child.setGeometry(20, 20, 50, 40)
    _color_widget(parent, Qt.white)
    _color_widget(child, Qt.red)
    if nested:
        grandchild = QWidget(child)
        grandchild.setGeometry(10, 10, 18, 18)
        _color_widget(grandchild, Qt.blue)
    effect = QGraphicsOpacityEffect()
    effect.setOpacity(opacity)
    child.setGraphicsEffect(effect)
    parent.show()
    app.processEvents()
    image = grabWindow(parent)
    expected = round((1 - opacity) * 255)
    red = _pixel(image, 24, 24)
    assert red.red() == 255
    assert abs(red.green() - expected) <= 2 and abs(red.blue() - expected) <= 2
    if nested:
        blue = _pixel(image, 32, 32)
        assert blue.blue() == 255
        assert abs(blue.red() - expected) <= 2 and abs(blue.green() - expected) <= 2
    assert _pixel(image, 10, 10) == QColor(Qt.white)


@pytest.mark.parametrize("offset", [(30, 0), (0, 30), (-30, 0), (0, -30)])
@pytest.mark.parametrize("widget", [False, True])
def test_drop_shadow_outside_source_updates_and_cleans_damage(app, offset, widget):
    def shadow():
        effect = QGraphicsDropShadowEffect()
        effect.setOffset(*offset)
        effect.setBlurRadius(0)
        effect.setColor(Qt.black)
        return effect

    if widget:
        owner = QWidget()
        owner.resize(160, 150)
        _color_widget(owner, Qt.white)
        item = QWidget(owner)
        item.setGeometry(55, 55, 20, 20)
        _color_widget(item, Qt.red)
        item.setGraphicsEffect(shadow())
        owner.show()
        app.processEvents()

        def read(x, y):
            return _pixel(grabWindow(owner), x, y)
    else:
        scene = QGraphicsScene(0, 0, 160, 150)
        scene.setBackgroundBrush(Qt.white)
        item = scene.addRect(55, 55, 20, 20, Qt.NoPen, Qt.red)
        item.setGraphicsEffect(shadow())
        owner = show_view(app, scene, (160, 150))

        def read(x, y):
            point = owner.viewport().mapTo(owner, viewport_pos(owner, x, y))
            return _pixel(grabWindow(owner), point.x(), point.y())
    assert read(63, 63) == QColor(Qt.red)
    point = (63 + offset[0], 63 + offset[1])
    assert read(*point) == QColor(Qt.black)
    item.graphicsEffect().setOffset(-offset[0], -offset[1])
    app.processEvents()
    assert read(*point) == QColor(Qt.white)
    reversed_point = (63 - offset[0], 63 - offset[1])
    assert read(*reversed_point) == QColor(Qt.black)
    item.hide()
    app.processEvents()
    assert read(*reversed_point) == QColor(Qt.white)


@pytest.mark.parametrize("size", [6, 12, 24])
@pytest.mark.parametrize("radius", [0, 4])
def test_blur_zero_matches_original_and_positive_radius_softens(app, size, radius):
    scene = QGraphicsScene(0, 0, 96, 96)
    scene.setBackgroundBrush(Qt.white)
    item = scene.addRect(25, 25, size, size, Qt.NoPen, Qt.black)
    view = show_view(app, scene, (96, 96))
    plain = view.viewport().grab().toImage()
    effect = QGraphicsBlurEffect()
    effect.setBlurRadius(radius)
    item.setGraphicsEffect(effect)
    filtered = view.viewport().grab().toImage()
    point = viewport_pos(view, 24, 25)
    if radius:
        assert _pixel(filtered, point.x(), point.y()).red() < 255
    else:
        assert bytes(plain.constBits()) == bytes(filtered.constBits())


@pytest.mark.parametrize("strength", [0., .5, 1.])
@pytest.mark.parametrize("mode", ["colorize", "mask"])
def test_colorize_and_opacity_mask_filter_source_colors(app, strength, mode):
    scene = QGraphicsScene(0, 0, 100, 100)
    scene.setBackgroundBrush(Qt.white)
    item = scene.addRect(22, 22, 40, 40, Qt.NoPen, Qt.black)
    if mode == "colorize":
        effect = QGraphicsColorizeEffect()
        effect.setColor(Qt.red)
        effect.setStrength(strength)
    else:
        effect = QGraphicsOpacityEffect()
        effect.setOpacity(1.)
        mask = QColor(Qt.white)
        mask.setAlphaF(strength)
        effect.setOpacityMask(QBrush(mask))
    item.setGraphicsEffect(effect)
    view = show_view(app, scene, (100, 100))
    point = viewport_pos(view, 34, 34)
    pixel = _pixel(view.viewport().grab().toImage(), point.x(), point.y())
    expected = round(255 * (strength if mode == "colorize" else 1-strength))
    assert abs(pixel.red() - expected) <= 1
    if mode == "colorize":
        assert pixel.green() == pixel.blue() == 0
    else:
        assert pixel.red() == pixel.green() == pixel.blue()


def test_effects_transfer_and_replacement(app):
    scene = QGraphicsScene()
    item = scene.addRect(20, 20, 30, 30)
    widget = QWidget()
    effect = QGraphicsBlurEffect()
    deleted = QSignalSpy(effect.destroyed)
    item.setGraphicsEffect(effect)
    widget.setGraphicsEffect(effect)
    assert item.graphicsEffect() is None
    assert widget.graphicsEffect() is effect
    widget.setGraphicsEffect(QGraphicsOpacityEffect())
    assert len(deleted) == 1
    assert widget.graphicsEffect() is not effect


@pytest.mark.parametrize("orientation", [Qt.Horizontal, Qt.Vertical])
@pytest.mark.parametrize("stretch", [1, 2, 3])
@pytest.mark.parametrize("align", [False, True])
def test_linear_layout_stretch_and_alignment(orientation, stretch, align):
    host = QGraphicsWidget()
    layout = QGraphicsLinearLayout(orientation, host)
    layout.setContentsMargins(5, 5, 5, 5)
    layout.setSpacing(10)
    first, second = QGraphicsWidget(), QGraphicsWidget()
    for item in (first, second):
        item.setPreferredSize(20, 20)
        layout.addItem(item)
    layout.setStretchFactor(first, 1)
    layout.setStretchFactor(second, stretch)
    if align:
        alignment = Qt.AlignVCenter if orientation == Qt.Horizontal else Qt.AlignHCenter
        layout.setAlignment(second, alignment)
    host.resize(220, 220)
    extent = 200 / (1 + stretch)
    if orientation == Qt.Horizontal:
        assert first.size().width() == pytest.approx(extent, abs=.001)
        assert first.size().height() == 210
        assert second.geometry().getRect() == pytest.approx(
            (15 + extent, 100 if align else 5, 200 - extent, 20 if align else 210), abs=.001)
    else:
        assert first.size().height() == pytest.approx(extent, abs=.001)
        assert first.size().width() == 210
        assert second.geometry().getRect() == pytest.approx(
            (100 if align else 5, 15 + extent, 20 if align else 210, 200 - extent), abs=.001)
    assert first.parentItem() is host and second.parentLayoutItem() is layout


@pytest.mark.parametrize("stretch", [1, 2, 3])
@pytest.mark.parametrize("margin", [0, 5, 10])
def test_grid_layout_supports_spans_and_track_stretch(stretch, margin):
    host = QGraphicsWidget()
    layout = QGraphicsGridLayout(host)
    layout.setContentsMargins(margin, 4, margin, 4)
    layout.setColumnSpacing(0, 10)
    layout.setRowFixedHeight(0, 30)
    layout.setVerticalSpacing(6)
    left, right, span = QGraphicsWidget(), QGraphicsWidget(), QGraphicsWidget()
    for item in (left, right, span):
        item.setPreferredSize(10, 10)
    layout.addItem(left, 0, 0)
    layout.addItem(right, 0, 1)
    layout.addItem(span, 1, 0, 1, 2)
    layout.setColumnStretchFactor(0, 1)
    layout.setColumnStretchFactor(1, stretch)
    host.resize(220, 120)
    assert (layout.rowCount(), layout.columnCount()) == (2, 2)
    width = 220 - 2 * margin - 10
    assert layout.itemAt(1, 1) is span
    assert left.geometry().x() == margin
    assert left.geometry().width() == pytest.approx(width / (1 + stretch), abs=.001)
    assert right.geometry().height() == 30
    assert right.geometry().right() == pytest.approx(220 - margin, abs=.001)
    assert span.geometry().getRect() == pytest.approx((margin, 40, width + 10, 76), abs=.001)


@pytest.mark.parametrize("gap", [0, 5, 14])
@pytest.mark.parametrize("center", [False, True])
def test_graphics_simple_edge_and_center_anchors(gap, center):
    widget = QGraphicsWidget()
    layout = QGraphicsAnchorLayout(widget)
    child = QGraphicsWidget()
    child.setPreferredSize(30, 18)
    layout.addAnchor(layout, Qt.AnchorLeft, child, Qt.AnchorLeft).setSpacing(gap)
    if center:
        layout.addAnchor(layout, Qt.AnchorVerticalCenter, child, Qt.AnchorVerticalCenter)
    else:
        layout.addAnchor(child, Qt.AnchorBottom, layout, Qt.AnchorBottom).setSpacing(gap)
    widget.resize(90, 70)
    assert child.geometry() == QRectF(gap, 26 if center else 52-gap, 30, 18)


def test_proxy_button_clicks_and_follows_geometry(app):
    button = QPushButton("Embedded")
    scene = QGraphicsScene(0, 0, 250, 180)
    proxy = scene.addWidget(button)
    proxy.setPos(30, 40)
    proxy.resize(130, 32)
    assert button.size().width() == 130
    assert proxy.boundingRect().width() == 130
    view = show_view(app, scene, (250, 180))
    clicked = QSignalSpy(button.clicked)
    QTest.mouseClick(view.viewport(), pos=viewport_pos(view, 55, 51))
    assert len(clicked) == 1 and button.hasFocus()
    assert button.windowHandle() is None
    button.resize(110, 33)
    assert proxy.size() == QSizeF(110, 33)
    button.hide()
    assert not proxy.isVisible()
    button.show()
    assert proxy.isVisible()


def test_graphics_text_obeys_effective_opacity(app):
    scene = QGraphicsScene(0, 0, 140, 95)
    scene.setBackgroundBrush(Qt.white)
    parent = scene.addRect(0, 0, 140, 95, Qt.NoPen)
    text = scene.addText("Diagram text")
    text.setParentItem(parent)
    text.setPos(18, 18)
    parent.setOpacity(.5)
    view = show_view(app, scene, (156, 110))
    image = view.viewport().grab().toImage()
    dpr = image.devicePixelRatio()
    origin = viewport_pos(view, 18, 18)
    samples = [image.pixelColor(round(origin.x()*dpr+x), round(origin.y()*dpr+y)).red()
               for x in range(round(text.boundingRect().width()*dpr))
               for y in range(round(text.boundingRect().height()*dpr))]
    assert 125 <= min(samples) < 165


def test_custom_painted_legend_lays_out_new_label_ink_in_distinct_rows(app):
    """Layout requests must reach widgets that override paint without chaining."""
    class Legend(QGraphicsWidget):
        def paint(self, painter, option, widget=None):
            painter.fillRect(self.rect(), QBrush(Qt.white))

    class Label(QGraphicsWidget):
        def __init__(self, text):
            super().__init__()
            self.text = text
            self.setMinimumSize(75, 20)

        def paint(self, painter, option, widget=None):
            painter.setPen(Qt.black)
            painter.drawText(self.rect(), Qt.AlignCenter, self.text)

    scene = QGraphicsScene(0, 0, 150, 145)
    legend = Legend()
    legend.setPos(10, 12)
    legend.resize(95, 20)
    layout = QGraphicsGridLayout(legend)
    layout.setVerticalSpacing(4)
    scene.addItem(legend)
    view = show_view(app, scene, (150, 145))

    labels = [Label(text) for text in ("North", "East", "South", "West")]
    for row, label in enumerate(labels):
        layout.addItem(label, row, 0)
    app.processEvents()
    assert legend.size().height() >= 92
    image = view.viewport().grab().toImage()
    origin = view.mapFromScene(legend.scenePos())
    rows = [y for y in range(92)
            if any(_pixel(image, origin.x()+x, origin.y()+y).lightness() < 100 for x in range(5, 90))]
    starts = [y for y in rows if y - 1 not in rows]
    assert len(starts) == 4
    for row, y in enumerate(starts):
        assert row * 24 <= y < row * 24 + 20
