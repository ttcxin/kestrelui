"""Pixel coverage for graphics window chrome and the LCD digit one."""

import pytest

from kestrelui.QtCore import QPointF, QRectF, Qt
from kestrelui.QtGui import QColor, QImage, QPainter, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QGraphicsScene, QGraphicsView, QGraphicsWidget, QLCDNumber
from kestrelui.test import QTest, offscreen


PALETTES = (kestrelLightPalette, kestrelDarkPalette)


def _window(flags=Qt.Window, widget_type=QGraphicsWidget):
    scene = QGraphicsScene(0, 0, 200, 130)
    view = QGraphicsView(scene)
    view.resize(224, 154)
    item = widget_type(None, flags)
    item.setWindowTitle("Survey")
    item.setGeometry(40, 45, 120, 60)
    item.setAutoFillBackground(True)
    scene.addItem(item)
    scene.setBackgroundBrush(QColor("#41885d"))
    view.show()
    return scene, view, item


def _render(drawable, dpr, width, height):
    image = QImage(width * dpr, height * dpr, QImage.Format_RGB32)
    image.setDevicePixelRatio(dpr)
    with QPainter(image) as painter:
        drawable.render(painter, QRectF(0, 0, width, height))
    return image


def _color(image, x, y):
    dpr = image.devicePixelRatio()
    return image.pixelColor(int(x * dpr), int(y * dpr))


@pytest.mark.parametrize("palette_factory", PALETTES)
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("rtl", [False, True])
def test_graphics_frame_chrome(palette_factory, dpr, active, rtl):
    with offscreen(dpr=dpr) as app:
        palette = palette_factory()
        app.setPalette(palette)
        scene, view, item = _window()
        item.setLayoutDirection(Qt.RightToLeft if rtl else Qt.LeftToRight)
        app.processEvents()
        scene.setActiveWindow(item if active else None)
        assert item.isActiveWindow() is active
        image = _render(scene, dpr, 200, 130)
        group = QPalette.Active if active else QPalette.Inactive
        edge = palette.color(group, QPalette.Dark if active else QPalette.Midlight)
        divider = palette.color(group, QPalette.Midlight)
        fill = palette.color(group, QPalette.Window)
        assert _color(image, 35, 69) == QColor("#41885d")
        assert _color(image, 36 + (dpr - 1) / dpr, 69) == edge
        assert _color(image, 37, 69) == fill
        assert _color(image, 163, 69) == edge
        assert _color(image, 100, 20) == edge
        assert _color(image, 100, 21) == fill
        assert _color(image, 100, 44) == divider
        assert _color(image, 100, 45) == fill
        assert _color(image, 100, 108) == edge
        glyph_x = 52 if rtl else 148
        glyph = palette.color(group, QPalette.PlaceholderText)
        assert any(_color(image, x, y) == glyph
                   for x in range(glyph_x - 2, glyph_x + 3) for y in range(30, 35))
        title_x = range(116, 156) if rtl else range(44, 85)
        heading = palette.color(group, QPalette.WindowText if active else QPalette.PlaceholderText)
        assert any(_color(image, x, y) == heading for x in title_x for y in range(24, 41))


@pytest.mark.parametrize("palette_factory", PALETTES)
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("active", [False, True])
@pytest.mark.parametrize("render", [False, True])
def test_graphics_frame_stylesheet(palette_factory, dpr, active, render):
    with offscreen(dpr=dpr) as app:
        app.setPalette(palette_factory())
        scene, view, item = _window()
        view.setStyleSheet("QGraphicsView { background-color: #695078; color: #ffe878; "
                           "border: 1px solid #f15384; font-weight: 600; }")
        app.processEvents()
        scene.setActiveWindow(item if active else None)
        viewport = view.viewport()
        if render:
            image = _render(view, dpr, viewport.width(), viewport.height())
        else:
            app.processEvents()
            image = viewport.grab().toImage()

        def at(x, y):
            point = view.mapFromScene(QPointF(x, y)).toPoint()
            return _color(image, point.x(), point.y())

        assert at(100, 25) == QColor("#695078")
        assert at(100, 20) == QColor("#f15384")
        assert at(100, 44) == QColor("#f15384")
        assert at(148, 32) == QColor("#ffe878")


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("result", ["close", "veto", "cancel", "no-hint"])
def test_graphics_close_button_interaction(direction, result):
    class Window(QGraphicsWidget):
        requests = 0

        def closeEvent(self, event):
            self.requests += 1
            if result == "veto":
                event.ignore()
            else:
                super().closeEvent(event)

    with offscreen() as app:
        flags = Qt.Window | Qt.WindowTitleHint if result == "no-hint" else Qt.Window
        scene, view, item = _window(flags, Window)
        item.setLayoutDirection(direction)
        viewport = view.viewport()
        app.processEvents()
        px = 52 if direction == Qt.RightToLeft else 148
        start = view.mapFromScene(QPointF(px, 32)).toPoint()
        before = viewport.grab().toImage()
        QTest.mousePress(viewport, pos=start)
        pressed = viewport.grab().toImage()
        if result != "no-hint":
            assert pressed.pixelColor(start.x() - 6, start.y()) != before.pixelColor(start.x() - 6, start.y())
        end = view.mapFromScene(QPointF(100, 32)).toPoint() if result == "cancel" else start
        QTest.mouseMove(viewport, end)
        QTest.mouseRelease(viewport, pos=end)
        assert item.requests == (result in ("close", "veto"))
        assert item.isVisible() is (result != "close")
        assert item.pos() == QPointF(40, 45)


@pytest.mark.parametrize("palette_factory", PALETTES)
@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("style", [QLCDNumber.Flat, QLCDNumber.Filled, QLCDNumber.Outline])
def test_lcd_one_uses_right_rail_with_fixed_cell_width(palette_factory, dpr, style):
    with offscreen(dpr=dpr) as app:
        app.setPalette(palette_factory())
        lcd = QLCDNumber(3)
        lcd.resize(72, 48)
        lcd.setSegmentStyle(style)
        lcd.show()
        lcd.display("818")
        image = lcd.grab().toImage()
        lcd.display("888")
        reference = lcd.grab().toImage()
        for left, right in ((6, 26), (46, 66)):
            for y in range(8, 41):
                for x in range(left, right):
                    assert _color(image, x, y) == _color(reference, x, y)
        bg = lcd.palette().color(QPalette.Window)
        for y in (16, 32):
            assert all(_color(image, x, y) == bg for x in range(27, 41))
            assert any(_color(image, x, y) != bg for x in (42, 43, 44))
            assert [_color(image, x, y) for x in (42, 43, 44)] == [
                _color(reference, x, y) for x in (42, 43, 44)]
        assert any(_color(image, 43, y) != bg for y in (23, 24, 25))
