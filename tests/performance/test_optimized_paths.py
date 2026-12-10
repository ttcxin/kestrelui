"""Check that the optimized geometry, layout and text paths preserve output."""

from dataclasses import replace

import pytest

from kestrelui.QtCore import QRect, QRectF, Qt
from kestrelui.QtGui import QBrush, QColor, QFont, QFontMetrics, QImage, QPainter, QPen, QTransform
from kestrelui.QtWidgets import (
    QFormLayout, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QHBoxLayout,
    QLabel, QLineEdit, QVBoxLayout, QWidget,
)
from kestrelui.gui import fontmetrics
from kestrelui.gui.text import FontSpec
from kestrelui.gui.text.shaping import shape_text
from kestrelui.gui.text.layout import TextLayout
from kestrelui.test import grabWindow, offscreen


@pytest.mark.parametrize("text", ["Long header 123", "AV ffi", "123   ", "עברית 123", "A\tB", "left\nright"])
@pytest.mark.parametrize("align", [Qt.AlignLeft, Qt.AlignHCenter, Qt.AlignRight])
def test_painter_text_bounds_and_pixels_match_full_layout(text, align, monkeypatch):
    fontmetrics._cached_box.cache_clear()
    font = QFont()
    font.setItalic(True)
    flags = int(align | Qt.AlignVCenter) | int(Qt.TextSingleLine)

    def render():
        image = QImage(180, 70, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.white)
        with QPainter(image) as painter:
            painter.setFont(font)
            painter.setOpacity(.65)
            bounds = painter.drawText(QRect(8, 12, 93, 37), flags, text)
        return bounds, image

    actual, pixels = render()
    fontmetrics._cached_box.cache_clear()
    monkeypatch.setattr(TextLayout, "_prepare_ink", lambda layout, *_: layout.layout())
    try:
        expected, reference = render()
        assert actual == expected
        assert pixels.constBits() == reference.constBits()
    finally:
        fontmetrics._cached_box.cache_clear()


@pytest.mark.parametrize("text", ["AV x9", "office", "123. ", "X", "a  b"])
@pytest.mark.parametrize("letter_spacing", [-5.75, 0., 3.25])
def test_ascii_shaping_matches_general_cluster_grouping(text, letter_spacing, monkeypatch):
    from kestrelui.gui.text import shaping

    spec = replace(FontSpec(), word_spacing=1.75, letter_spacing=letter_spacing)
    original = shaping._shape_cached
    actual = shape_text(text, spec)

    class GeneralText(str):
        def isprintable(self):
            return False

    def shape(text, *args):
        return original.__wrapped__(GeneralText(text), *args)

    monkeypatch.setattr(shaping, "_shape_cached", shape)
    assert actual == shape_text(text, spec)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("mode", ["move", "resize", "scale", "remove-reinsert"])
def test_scene_rect_cache_follows_geometry_and_default_styles_are_independent(dpr, mode):
    class ReferenceRect(QGraphicsRectItem):
        def paint(self, painter, option, widget=None):
            painter.setPen(self.pen())
            painter.setBrush(self.brush())
            painter.drawRect(self.rect())

    def render(app, rect_type):
        scene = QGraphicsScene()
        scene.setSceneRect(0, 0, 100, 100)
        view = QGraphicsView(scene)
        view.resize(110, 110)
        item = rect_type(15, 20, 19, 23)
        scene.addItem(item)
        sibling = scene.addRect(75, 75, 10, 10)
        pen = item.pen()
        pen.setColor(QColor("red"))
        pen.setWidth(3)
        item.setPen(pen)
        brush = item.brush()
        brush.setColor(QColor("yellow"))
        brush.setStyle(Qt.SolidPattern)
        item.setBrush(brush)
        assert sibling.pen() == QPen() and sibling.brush() == QBrush()
        view.show()
        app.processEvents()
        if mode == "move":
            item.setPos(30, 15)
        elif mode == "resize":
            item.setRect(25, 30, 12, 13)
        elif mode == "scale":
            item.setTransform(QTransform.fromScale(2, 1.5))
        else:
            scene.removeItem(item)
            item.setPos(17, 18)
            scene.addItem(item)
        app.processEvents()
        assert scene.itemAt(item.mapToScene(item.boundingRect().center()), QTransform()) is item
        result = grabWindow(view)
        view.close()
        return bytes(result.constBits())

    with offscreen(dpr) as app:
        assert render(app, QGraphicsRectItem) == render(app, ReferenceRect)


@pytest.mark.parametrize("change", ["font", "minimum", "visibility", "height-for-width"])
def test_nested_layout_recomputes_after_widget_geometry_changes(change):
    with offscreen() as app:
        root = QWidget()
        outer = QHBoxLayout(root)
        column = QVBoxLayout()
        outer.addLayout(column)
        form = QFormLayout()
        column.addLayout(form)
        label = QLabel("Short label")
        field = QLineEdit()
        form.addRow(label, field)
        root.resize(420, 200)
        root.show()
        app.processEvents()
        previous = label.size(), field.geometry()
        if change == "font":
            font = label.font()
            font.setPixelSize(32)
            label.setFont(font)
        elif change == "minimum":
            label.setMinimumWidth(label.width() + 40)
        elif change == "visibility":
            label.hide()
        else:
            label.setText("A very long label with wrapping " * 15)
            label.setWordWrap(True)
        app.processEvents()
        root.resize(430, 210)
        app.processEvents()
        if change == "visibility":
            assert label.isHidden()
            assert field.x() < previous[1].x()
        elif change == "height-for-width":
            assert label.height() > previous[0].height()
        else:
            assert label.width() > previous[0].width()
            assert field.x() > previous[1].x()
        assert field.isVisible()


@pytest.mark.parametrize("method", ["minLeftBearing", "minRightBearing", "leftBearing", "rightBearing"])
def test_lazy_bearing_font_uses_the_original_font_value(method):
    font = QFont()
    font.setPixelSize(18)
    metrics = QFontMetrics(font)
    clone = QFontMetrics(metrics)
    font.setPixelSize(40)
    args = ("A",) if not method.startswith("min") else ()
    assert getattr(metrics, method)(*args) == getattr(clone, method)(*args)
    assert clone.height() < QFontMetrics(font).height()


@pytest.mark.parametrize("rect_type", [QRect, QRectF])
@pytest.mark.parametrize("values", [(1.5, 2.25, 4.75, 6), (-1, -2, 0, -3), (False, True, 5, 6)])
def test_geometry_construction_preserves_numeric_conversion_and_copy(rect_type, values):
    convert = int if rect_type is QRect else float
    rect = rect_type(*values)
    other = rect_type(rect)
    rect.setWidth(11)
    assert other.getRect() == tuple(map(convert, values))


@pytest.mark.parametrize("initial", [QTransform(), QTransform(1, 0, 0, 1, 0, 0)])
def test_identity_classification_follows_mutation(initial):
    transform = QTransform(initial)
    assert transform.isIdentity()
    transform.translate(10, 5)
    assert transform.type() == QTransform.TxTranslate
    assert initial.isIdentity()
    transform.reset()
    assert transform.isIdentity()


@pytest.mark.parametrize("text", ["A…", "עברית 123.", "東京 Café", "a\u0301 ❤", "لاتيني 42"])
def test_cached_short_paragraph_matches_full_itemization(text):
    from kestrelui.gui.text import FontResolver, LayoutOptions, defaultLocale
    from kestrelui.gui.text.layout import _build_layout

    class UncachedText(str):
        def isprintable(self):
            return False

    args = FontSpec(), LayoutOptions(width=145), defaultLocale(), FontResolver()._revision
    assert _build_layout(text, *args) == _build_layout(UncachedText(text), *args)


def test_scene_paint_uses_indexed_rectangle_until_next_pass():
    class EditOtherItem(QGraphicsRectItem):
        def paint(self, painter, option, widget=None):
            target.setRect(65, 50, 10, 10)

    with offscreen():
        scene = QGraphicsScene(0, 0, 100, 100)
        scene.addItem(EditOtherItem(1, 1, 10, 10))
        target = scene.addRect(15, 50, 10, 10, brush=QBrush(QColor("yellow")))

        def render():
            image = QImage(100, 100, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.white)
            with QPainter(image) as painter:
                scene.render(painter)
            return image

        first = render()
        assert first.pixelColor(20, 55) == QColor("yellow")
        assert first.pixelColor(70, 55) == QColor("white")
        next_frame = render()
        assert next_frame.pixelColor(20, 55) == QColor("white")
        assert next_frame.pixelColor(70, 55) == QColor("yellow")
