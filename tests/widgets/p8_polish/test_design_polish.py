"""Exercise the design-review fixes using layout geometry and offscreen pixels."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

from kestrelui.core import QPoint, Qt, delete
from kestrelui.gui import QColor, QIcon, QPalette, QPixmap, keysequence, kestrelDarkPalette, kestrelLightPalette
from kestrelui.gui.tokens import tokenColor
from kestrelui.test import QTest, grabWindow, offscreen
from kestrelui.widgets import (
    QColorDialog, QDialog, QLabel, QMdiArea, QPushButton, QSlider, QTabBar, QTabWidget, QToolBox, QWidget,
)
from kestrelui.widgets.style import QStyle, QStyleOptionSlider
from kestrelui.widgets.style.kestrel import KestrelStyle


@pytest.fixture(params=[1, 2], ids=["1x", "2x"])
def dpr(request):
    return request.param


@pytest.fixture(params=[False, True], ids=["light", "dark"])
def dark(request):
    return request.param


@pytest.fixture(params=[Qt.LeftToRight, Qt.RightToLeft], ids=["ltr", "rtl"])
def direction(request):
    return request.param


def show(app, widget, dark=False):
    app.setPalette(kestrelDarkPalette() if dark else kestrelLightPalette())
    widget.show()
    app.processEvents()


def pixel(widget, x, y):
    dpr = widget.devicePixelRatio()
    return widget.grab().toImage().pixelColor(round(x * dpr), round(y * dpr))


def tabs(parent=None):
    widget = QTabWidget(parent)
    widget.resize(460, 160)
    for title in ("One", "Two"):
        widget.addTab(QWidget(), title)
    return widget


@pytest.mark.parametrize("platform", ["linux", "win32", "darwin"])
@pytest.mark.parametrize("document", [False, True])
def test_tab_widget_uses_natural_width_and_platform_alignment(monkeypatch, platform, document, direction):
    monkeypatch.setattr(keysequence, "_platform_override", platform)
    with offscreen() as app:
        dialog = QDialog()
        dialog.resize(460, 220)
        widget = tabs(dialog)
        widget.setLayoutDirection(direction)
        widget.setDocumentMode(document)
        show(app, dialog)
        bar = widget.tabBar()
        natural = QTabBar()
        for title in ("One", "Two"):
            natural.addTab(title)
        natural.resize(natural.sizeHint())
        natural.show()
        if document:
            assert bar.x() == 0 and bar.width() == 460
            assert [bar.tabRect(i).width() for i in (0, 1)] == [230, 230]
        else:
            assert [bar.tabRect(i).width() for i in (0, 1)] == [natural.tabRect(i).width() for i in (0, 1)]
            slack = 460 - natural.sizeHint().width()
            expected = slack // 2 if platform == "darwin" else slack if direction == Qt.RightToLeft else 0
            assert bar.x() == expected
            first = bar.tabRect(0).translated(bar.pos())
            if direction == Qt.LeftToRight:
                assert first.left() == expected
            else:
                assert first.right() == expected + bar.width() - 1


def test_tab_baseline_remains_full_width_at_natural_size(monkeypatch, dpr, dark):
    monkeypatch.setattr(keysequence, "_platform_override", "darwin")
    with offscreen(dpr=dpr) as app:
        widget = tabs()
        show(app, widget, dark)
        bar = widget.tabBar()
        y = bar.geometry().bottom()
        assert pixel(widget, 20, y) == tokenColor("divider", dark)
        assert pixel(widget, 440, y) == tokenColor("divider", dark)
        assert pixel(widget, bar.x() + 14, y) == tokenColor("accent", dark)
        bar.setDrawBase(False)
        app.processEvents()
        assert grabWindow(widget).pixelColor(20 * dpr, y * dpr) == tokenColor("window", dark)


def test_tab_layout_responds_to_direct_bar_and_document_changes(direction):
    with offscreen() as app:
        widget = tabs()
        widget.setLayoutDirection(direction)
        show(app, widget)
        bar = widget.tabBar()
        original = bar.width()
        bar.setTabText(0, "A longer tab")
        assert original < bar.width() == bar.sizeHint().width()
        bar.setTabsClosable(True)
        assert bar.width() == bar.sizeHint().width()
        bar.setTabVisible(1, False)
        assert bar.width() == bar.tabRect(0).width()
        widget.setDocumentMode(True)
        assert bar.width() == widget.width()
        widget.setDocumentMode(False)
        assert bar.width() == bar.sizeHint().width()


def test_tab_alignment_respects_custom_hint_and_corner_widgets(direction):
    class RightAligned(KestrelStyle):
        def styleHint(self, hint, option=None, widget=None, returnData=None):
            if hint == QStyle.SH_TabBar_Alignment:
                return Qt.AlignRight | Qt.AlignAbsolute
            return super().styleHint(hint, option, widget, returnData)

    with offscreen() as app:
        widget = tabs()
        widget.setLayoutDirection(direction)
        left, right = QWidget(), QWidget()
        left.setFixedSize(55, 26)
        right.setFixedSize(72, 26)
        widget.setCornerWidget(left, Qt.TopLeftCorner)
        widget.setCornerWidget(right, Qt.TopRightCorner)
        show(app, widget)
        widget.setStyle(RightAligned())
        assert widget.tabBar().geometry().right() == right.geometry().left() - 1
        widget.resize(200, 160)
        assert widget.tabBar().geometry().left() >= left.geometry().right() + 1


def test_standalone_tab_bar_expands_and_can_opt_out(direction):
    with offscreen() as app:
        bar = QTabBar()
        bar.setLayoutDirection(direction)
        bar.addTab("One")
        bar.addTab("Two")
        bar.resize(460, 34)
        show(app, bar)
        assert bar.tabRect(0).width() == 230
        bar.setExpanding(False)
        assert sum(bar.tabRect(i).width() for i in (0, 1)) == bar.sizeHint().width()


def toolbox(direction):
    box = QToolBox()
    box.resize(280, 230)
    box.setLayoutDirection(direction)
    for title in ("Reports", "Settings", "History"):
        label = QLabel(title)
        label.setAlignment(Qt.AlignLeading | Qt.AlignVCenter)
        box.addItem(label, title)
    return box


def test_toolbox_content_aligns_with_title_and_dividers(dpr, dark, direction):
    with offscreen(dpr=dpr) as app:
        box = toolbox(direction)
        show(app, box, dark)
        headers = box.findChildren(QPushButton)
        assert box.widget(0).x() == (12 if direction == Qt.LeftToRight else 0)
        assert box.widget(0).width() == box.width() - 12
        image = box.grab().toImage()
        window, divider = tokenColor("window", dark), tokenColor("divider", dark)
        x = 140 * dpr
        for i, header in enumerate(headers):
            y = header.y() * dpr
            assert image.pixelColor(x, y) == (window if i == 0 else divider)
            assert image.pixelColor(x, y + dpr - 1) == (window if i == 0 else divider)
            assert image.pixelColor(x, y + dpr) == window
            assert image.pixelColor(x, (header.geometry().bottom() + 1) * dpr - 1) == window

        def ink_edges(rect):
            start, end = ((10, 120) if direction == Qt.LeftToRight else (160, 270))
            xs = [x for x in range(start * dpr, end * dpr)
                  if any(image.pixelColor(x, y) != window
                         for y in range((rect.top() + 2) * dpr, rect.bottom() * dpr))]
            return min(xs), max(xs)

        assert ink_edges(headers[0].geometry()) == ink_edges(box.widget(0).geometry())


def test_toolbox_header_flat_button_fills_and_switching(dpr, dark, direction):
    with offscreen(dpr=dpr) as app:
        box = toolbox(direction)
        app.setEffectEnabled(Qt.UI_General, False)
        show(app, box, dark)
        header = box.findChildren(QPushButton)[1]
        assert pixel(header, 130, 20) == tokenColor("window", dark)
        point = QPoint(130, 20)
        QTest.mouseMove(header, point)
        assert pixel(header, 130, 20) == tokenColor("hover", dark)
        QTest.mousePress(header, Qt.LeftButton, pos=point)
        assert pixel(header, 130, 20) == tokenColor("pressed", dark)
        assert pixel(header, 130, 0) == tokenColor("divider", dark)
        QTest.mouseRelease(header, Qt.LeftButton, pos=point)
        assert box.currentIndex() == 1 and box.widget(1).isVisible()


def test_toolbox_first_separator_tracks_insert_remove_and_destroy(direction):
    with offscreen() as app:
        box = toolbox(direction)
        show(app, box)
        first = QLabel("Inserted")
        box.insertItem(0, first, "Inserted")
        app.processEvents()
        original = next(button for button in box.findChildren(QPushButton) if button.text() == "Reports")
        assert pixel(original, 130, 0) == tokenColor("divider")
        box.setCurrentIndex(0)
        delete(first)
        app.processEvents()
        assert box.count() == 3 and box.currentIndex() == 0
        assert pixel(original, 130, 0) == tokenColor("window")
        removed = box.currentWidget()
        box.removeItem(0)
        assert removed.parentWidget() is box and removed.isHidden()


def test_toolbox_icon_changes_page_inset_and_direction(direction):
    with offscreen() as app:
        box = toolbox(direction)
        show(app, box)
        pixmap = QPixmap(16, 16)
        pixmap.fill(QColor("red"))
        box.setItemIcon(0, QIcon(pixmap))
        app.processEvents()
        page = box.widget(0)
        header = box.findChildren(QPushButton)[0]
        inset = 12 + header.iconSize().width() + 8
        assert page.width() == box.width() - inset
        assert page.x() == (inset if direction == Qt.LeftToRight else 0)
        box.setLayoutDirection(Qt.RightToLeft if direction == Qt.LeftToRight else Qt.LeftToRight)
        app.processEvents()
        assert page.x() == (0 if direction == Qt.LeftToRight else inset)
        box.setItemIcon(0, QIcon())
        app.processEvents()
        assert page.width() == box.width() - 12


def test_toolbox_page_insets_follow_inherited_direction(dpr):
    with offscreen(dpr=dpr) as app:
        parent = QWidget()
        parent.resize(340, 250)
        box = toolbox(Qt.LayoutDirectionAuto)
        box.setParent(parent)
        show(app, parent)
        box.show()
        app.processEvents()
        assert box.currentWidget().x() == 12
        parent.setLayoutDirection(Qt.RightToLeft)
        app.processEvents()
        assert box.currentWidget().x() == 0
        assert box.currentWidget().width() == box.width() - 12
        box.setLayoutDirection(Qt.LeftToRight)
        app.processEvents()
        assert box.currentWidget().x() == 12
        box.unsetLayoutDirection()
        app.processEvents()
        assert box.currentWidget().x() == 0


def test_color_dialog_track_endpoints_and_alpha_toggle(dpr, dark, direction):
    with offscreen(dpr=dpr) as app:
        dialog = QColorDialog(QColor("#803d73cf"))
        dialog.setLayoutDirection(direction)
        show(app, dialog, dark)
        hue = dialog.findChild(QSlider, "hueSlider")
        alpha = dialog.findChild(QSlider, "alphaSlider")
        assert not alpha.isVisible()
        dialog.setOption(QColorDialog.ShowAlphaChannel, True)
        dialog.setCurrentColor(QColor("#803d73cf"))
        app.processEvents()
        assert alpha.isVisible()

        def groove(slider):
            option = QStyleOptionSlider()
            slider.initStyleOption(option)
            return slider.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderGroove, slider)

        for width in (490, 590):
            dialog.resize(width, 410)
            app.processEvents()
            hue_track = groove(hue).translated(hue.pos())
            alpha_track = groove(alpha).translated(alpha.pos())
            assert hue_track.left() == alpha_track.left()
            assert hue_track.right() == alpha_track.right()
            image = dialog.grab().toImage()
            for track in (hue_track, alpha_track):
                y = track.center().y() * dpr
                for x in (track.left() + 2, track.right() - 2):
                    assert image.pixelColor(x * dpr, y) != tokenColor("window", dark)
                    beyond = track.left() - 2 if x < track.center().x() else track.right() + 2
                    assert image.pixelColor(beyond * dpr, y) == tokenColor("window", dark)
        dialog.setOption(QColorDialog.ShowAlphaChannel, False)
        app.processEvents()
        assert not alpha.isVisible()


def test_mdi_frame_pixels_with_opaque_document_and_activation(dpr, dark, direction):
    with offscreen(dpr=dpr) as app:
        area = QMdiArea()
        area.resize(610, 310)
        area.setLayoutDirection(direction)
        show(app, area, dark)

        def document(x):
            body = QWidget()
            body.setWindowTitle("Draft")
            body.setBackgroundRole(QPalette.Base)
            body.setAutoFillBackground(True)
            sub = area.addSubWindow(body)
            sub.setGeometry(x, 12, 270, 160)
            sub.show()
            return sub

        first, second = document(12), document(310)
        area.setActiveSubWindow(first)
        app.processEvents()
        origin = first.mapTo(area, QPoint())
        for active in (True, False):
            assert first.isActiveWindow() is active
            outline = tokenColor("border-strong" if active else "divider", dark)
            frame = area.grab().toImage()

            def sample(x, y):
                return frame.pixelColor((origin.x() + x) * dpr, (origin.y() + y) * dpr)

            for x, y in ((135, 0), (0, 14), (269, 14), (135, 159)):
                assert sample(x, y) == outline
            assert sample(135, 27) == tokenColor("divider", dark)
            assert sample(135, 26) == tokenColor("window", dark)
            assert sample(135, 28) == tokenColor("surface", dark)
            assert sample(1, 158).rgba() == area.background().color().rgba()
            title = first._title_rect
            ink = tokenColor("text" if active else "text-secondary", dark).lightness()
            background = tokenColor("window", dark).lightness()
            levels = [sample(x, y).lightness() for x in range(title.left(), title.right())
                      for y in range(6, 22)]
            strongest = max(levels, key=lambda value: abs(value - background))
            assert abs(strongest - ink) <= abs(background - ink) * 0.2
            area.setActiveSubWindow(second)
            app.processEvents()


def test_mdi_maximized_keeps_slim_window_colored_strip(dpr, dark):
    with offscreen(dpr=dpr) as app:
        area = QMdiArea()
        area.resize(460, 260)
        show(app, area, dark)
        child = QWidget()
        child.setBackgroundRole(QPalette.Base)
        child.setAutoFillBackground(True)
        doc = area.addSubWindow(child)
        doc.setWindowTitle("Draft")
        doc.showMaximized()
        app.processEvents()
        assert child.y() == 24
        assert pixel(doc, 190, 23) == tokenColor("window", dark)
        assert pixel(doc, 190, 24) == tokenColor("surface", dark)


def test_default_table_editor_has_no_horizontal_scrollbar(dpr, dark):
    path = Path(__file__).resolve().parents[3] / "examples/pyqt5_style/table_editor.py"
    spec = spec_from_file_location("table_editor", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    with offscreen(dpr=dpr) as app:
        editor = module.TableEditor()
        show(app, editor, dark)
        table = editor.table
        header = table.horizontalHeader()
        assert header.stretchLastSection()
        assert header.length() == table.viewport().width()
        for column in range(header.count() - 1):
            assert header.sectionSize(column) == header.sectionSizeFromContents(column).width()
            for row in range(editor.proxy.rowCount()):
                index = editor.proxy.index(row, column)
                text = index.data()
                width = table.visualRect(index).width() - 16
                assert table.fontMetrics().elidedText(text, Qt.ElideRight, width) == text
        assert not table.horizontalScrollBar().isVisible()
        assert table.horizontalScrollBar().maximum() == 0
        spot = table.viewport().mapTo(editor, QPoint(table.viewport().width() - 6, 12))
        assert pixel(editor, spot.x(), spot.y()) == tokenColor("surface", dark)
