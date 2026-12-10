"""Behavior regressions for the second PyQt5 member pass."""

from itertools import product
import math

import pytest

from kestrelui.QtCore import (
    QByteArray, QDataStream, QDate, QDateTime, QEvent, QFile, QIODevice, QMargins,
    QModelIndex, QPoint, QPointF, QRect, QSize, QSizeF, QSettings, QTime, Qt, QUrl,
)
from kestrelui.QtGui import (
    QBrush, QColor, QGradient, QImage, QLinearGradient, QPageSize, QPagedPaintDevice,
    QPainter, QPainterPath, QPen, QPixmap, QPolygon, QPolygonF, QRgba64, QRegion,
    QStandardItem, QStandardItemModel, QTextBlockFormat, QTextCharFormat, QTextFormat,
    QTextLength, QTransform,
)
from kestrelui.QtWidgets import QLineEdit, QSpinBox, QWidget
from kestrelui.gui.touch import QTouchDevice, QTouchEvent
from kestrelui.gui.windowevents import QFileOpenEvent
from kestrelui.test import QSignalSpy, QTest, offscreen


@pytest.mark.parametrize("preset", [p for p in QGradient.Preset if p != QGradient.NumPresets],
                         ids=lambda preset: preset.name)
def test_gradient_preset_has_ordered_opaque_stops_and_paints(preset):
    gradient = QGradient(preset)
    assert gradient.coordinateMode() == QGradient.ObjectMode
    assert gradient.spread() == QGradient.PadSpread
    stops = gradient.stops()
    offsets = [position for position, _ in stops]
    assert offsets == sorted(offsets)
    assert 0 <= offsets[0] < offsets[-1] <= 1
    assert all(color.alpha() == 255 for _, color in stops)
    brush = QBrush(gradient)
    assert isinstance(brush.gradient(), QLinearGradient)
    assert brush.gradient().stops() == stops
    target = QImage(12, 12, QImage.Format_RGB32)
    with QPainter(target) as painter:
        painter.fillRect(target.rect(), brush)
    pixels = {target.pixel(x, y) for x, y in product(range(12), repeat=2)}
    assert len(pixels) > 1
    assert {pixel >> 24 for pixel in pixels} == {255}


def test_warm_flame_preset_colors_and_geometry():
    brush = QBrush(QGradient(QGradient.WarmFlame))
    linear = brush.gradient()
    assert linear.start() == QPointF(0, 1)
    assert linear.finalStop() == QPointF(1, 0)
    assert [(offset, color.name()) for offset, color in linear.stops()] == [
        (0., "#ff9a9e"), (.99, "#fad0c4"), (1., "#fad0c4"),
    ]


@pytest.mark.parametrize("page_id", [p for p in QPageSize.PageSizeId if p != QPageSize.Custom],
                         ids=lambda page: page.name)
def test_legacy_page_format_selects_modern_layout(page_id):
    device = QPagedPaintDevice()
    device.setPageSize(getattr(QPagedPaintDevice, page_id.name))
    assert getattr(QPagedPaintDevice.PageSize, page_id.name) == page_id
    assert device.pageSize() == page_id
    assert device.pageSizeMM() == QPageSize(page_id).size(QPageSize.Millimeter)
    assert device.pageSizeMM().width() > 0
    assert device.pageSizeMM().height() > 0


def test_legacy_page_custom_size_and_margin_fields():
    device = QPagedPaintDevice()
    device.setPageSizeMM(QSizeF(153.4, 276.1))
    assert device.pageSize() == device.Custom
    assert device.pageSizeMM() == QSizeF(153.4, 276.1)
    margins = device.Margins()
    margins.left, margins.top, margins.right, margins.bottom = (17, 18, 19, 20)
    device.setMargins(margins)
    assert device.margins() == margins


@pytest.mark.parametrize("red,green,blue,alpha", tuple(product((0, 1, 127, 255), repeat=4)))
def test_cmyk_round_trips_rgb_for_dark_saturated_and_translucent_colors(red, green, blue, alpha):
    source = QColor(red, green, blue, alpha)
    cmyk = source.convertTo(QColor.Cmyk)
    assert cmyk.spec() == QColor.Cmyk
    assert cmyk.alpha() == alpha
    assert (cmyk.cyan(), cmyk.magenta(), cmyk.yellow(), cmyk.black(), cmyk.alpha()) == cmyk.getCmyk()
    assert cmyk.black() == 255 - max(red, green, blue)
    assert cmyk.toRgb().getRgb() == (red, green, blue, alpha)


@pytest.mark.parametrize("channels", tuple(product((0, 257, 32769, 65535), repeat=3)))
def test_rgba64_preserves_full_precision(channels):
    rgba = QRgba64(*channels, 12345)
    color = QColor.fromRgba64(*channels, 12345)
    assert color.rgba64() == rgba
    color.setRgba64(QRgba64(7, 15, 63, 65535))
    assert color.rgba64() == QRgba64(7, 15, 63, 65535)


@pytest.mark.parametrize("channel", [-.5, -.1, 0., .4, 1., 1.25])
def test_extended_color_conversion_retains_out_of_range_values(channel):
    color = QColor.fromRgbF(channel, .5, .25).toExtendedRgb()
    assert color.spec() == QColor.ExtendedRgb
    assert color.redF() == pytest.approx(channel, abs=.00025)
    assert color.toRgb().redF() == pytest.approx(max(0., min(channel, 1.)), abs=.00025)


@pytest.mark.parametrize("polygon_type,point_type", [(QPolygon, QPoint), (QPolygonF, QPointF)])
@pytest.mark.parametrize("start", [-12, -5, -2, 0, 2, 4, 6, 12])
@pytest.mark.parametrize("match", [0, 1, 2, 4, 9])
def test_polygon_vertex_search(polygon_type, point_type, start, match):
    vertices = [point_type(x, 1) for x in (1, 4, 0, 4, 2, 0)]
    shape = polygon_type(vertices)
    target = point_type(match, 1)
    expected = [index for index in range(len(vertices)) if vertices[index] == target]
    beginning = max(0, len(vertices) + start) if start < 0 else start
    end = len(vertices) + start if start < 0 else min(start, len(vertices) - 1)
    assert shape.indexOf(target, start) == min((i for i in expected if i >= beginning), default=-1)
    assert shape.lastIndexOf(target, start) == max((i for i in expected if i <= end), default=-1)
    assert shape.contains(target) == bool(expected)


@pytest.mark.parametrize("polygon_type,point_type", [(QPolygon, QPoint), (QPolygonF, QPointF)])
@pytest.mark.parametrize("start,length", tuple(product((-4, -1, 0, 2, 4, 7), (-1, 0, 1, 3, 9))))
def test_polygon_mid_and_copying_mutators(polygon_type, point_type, start, length):
    original = [point_type(i, -i) for i in range(6)]
    polygon = polygon_type(original)
    piece = polygon.mid(start, length)
    lo = max(0, start)
    hi = len(original) if length == -1 else lo + max(0, length + min(0, start))
    assert list(piece) == original[lo:hi]
    assert polygon.first() == original[0]
    assert polygon.last() == original[-1]
    assert polygon.value(-1, point_type(20, 3)) == point_type(20, 3)
    polygon.replace(0, point_type(19, 7))
    polygon.prepend(point_type(-9, 2))
    polygon.swap(piece)
    assert piece.first() == point_type(-9, 2)
    assert piece[1] == point_type(19, 7)
    assert list(polygon) == original[lo:hi]


def test_polygon_put_points_handles_self_overlap():
    polygon = QPolygon()
    polygon.setPoints(1, 2, 3, 4, 5, 6)
    polygon.putPoints(1, 2, polygon)
    polygon.putPoints(4, 7, 8)
    assert list(polygon) == [QPoint(1, 2), QPoint(1, 2), QPoint(3, 4), QPoint(), QPoint(7, 8)]


@pytest.mark.parametrize("sx,sy,skew,origin", tuple(product((1, 2, 7, 19), (1, 5, 8), (0, .5, 1.5), (-6, 0, 11))))
def test_quad_projective_mapping_and_inverse(sx, sy, skew, origin):
    square = QPolygonF([(0, 0), (1, 0), (1, 1), (0, 1)])
    quad = QPolygonF([(origin, -origin), (origin + sx, -origin + skew),
                      (origin + sx + .5, sy - origin + skew), (origin, sy - origin)])
    mapped, inverse = QTransform(), QTransform()
    assert QTransform.quadToQuad(square, quad, mapped)
    assert QTransform.quadToSquare(quad, inverse)
    for start, finish in zip(square, quad):
        actual = mapped.map(start)
        assert (actual.x(), actual.y()) == pytest.approx((finish.x(), finish.y()))
        restored = inverse.map(finish)
        assert (restored.x(), restored.y()) == pytest.approx((start.x(), start.y()))
    assert mapped.transposed().transposed() == mapped
    assert mapped.isScaling() and mapped.isTranslating()


@pytest.mark.parametrize("year,month,offset", tuple(product((1968, 1970, 2000, 2024, 2100), range(1, 13), (-3600, 0, 7200))))
def test_date_day_boundaries_include_last_millisecond(year, month, offset):
    date = QDate(year, month, 1)
    start = date.startOfDay(Qt.OffsetFromUTC, offset)
    end = date.endOfDay(Qt.OffsetFromUTC, offset)
    assert start.date() == end.date() == date
    assert start.time() == QTime(0, 0)
    assert end.time() == QTime(23, 59, 59, 999)
    assert end.toMSecsSinceEpoch() - start.toMSecsSinceEpoch() == 86_399_999
    assert start.offsetFromUtc() == end.offsetFromUtc() == offset
    copy = QDateTime()
    copy.setOffsetFromUtc(offset)
    copy.setMSecsSinceEpoch(end.toMSecsSinceEpoch())
    assert copy == end


@pytest.mark.parametrize("width,height", tuple(product((1, 2, 5, 9), (1, 3, 6))))
@pytest.mark.parametrize("format", [QImage.Format_RGB32, QImage.Format_ARGB32, QImage.Format_RGBA8888])
def test_image_masks_inversion_and_metadata(width, height, format):
    image = QImage(width, height, format)
    color = QColor(45, 100, 190, 255)
    image.fill(color)
    image.setText("Caption", "some  words")
    image.setOffset(QPoint(-2, 4))
    image.setDotsPerMeterX(4000)
    image.setDotsPerMeterY(3760)
    assert image.metric(image.PdmDepth) == image.depth()
    assert image.logicalDpiX() == 102
    assert image.logicalDpiY() == 96
    assert image.text() == "Caption: some words"
    assert image.text("Caption") == "some  words"
    assert image.textKeys() == ["Caption"]
    assert image.copy().offset() == QPoint(-2, 4)
    mode = Qt.MaskOutColor if format == QImage.Format_RGBA8888 else Qt.MaskInColor
    mask = image.createMaskFromColor(color.rgba(), mode)
    assert mask.format() == QImage.Format_MonoLSB
    assert all(mask.pixelIndex(x, y) == 1 for x, y in product(range(width), range(height)))
    assert image.rgbSwapped().pixelColor(0, 0).getRgb() == (190, 100, 45, 255)
    image.invertPixels()
    assert image.pixelColor(0, 0).getRgb() == (210, 155, 65, 255)
    assert image.transformed(QTransform().rotate(90)).size() == QSize(height, width)


@pytest.mark.parametrize("columns,rows,to_move", tuple(product((1, 2, 4), (0, 1, 3), (0, 2, 5))))
def test_item_model_inserts_and_takes_columns_with_notification(columns, rows, to_move):
    model = QStandardItemModel(rows, columns)
    add, remove = QSignalSpy(model.columnsInserted), QSignalSpy(model.columnsRemoved)
    new = [QStandardItem(str(row)) for row in range(to_move)]
    model.appendColumn(new)
    assert add == [[QModelIndex(), columns, columns]]
    assert model.columnCount() == columns + 1
    assert model.rowCount() == max(rows, to_move)
    for row, item in enumerate(new):
        assert model.item(row, columns) is item
        assert item.model() is model
        assert item.column() == columns
    assert model.takeColumn(columns) == new + [None] * max(0, rows - to_move)
    assert remove == [[QModelIndex(), columns, columns]]
    assert all(item.model() is None for item in new)


def test_standard_item_stream_and_accessible_roles():
    item = QStandardItem("abc")
    item.setAccessibleText("Name")
    item.setAccessibleDescription("Description")
    item.setDragEnabled(False)
    item.setUserTristate(True)
    buffer = QByteArray()
    item.write(QDataStream(buffer, QIODevice.WriteOnly))
    read = QStandardItem()
    read.read(QDataStream(buffer, QIODevice.ReadOnly))
    assert read.text() == "abc"
    assert read.accessibleText() == "Name"
    assert read.accessibleDescription() == "Description"
    assert not read.isDragEnabled()
    assert read.isUserTristate()


def test_index_check_flags_apply_to_parent_and_bounds():
    model = QStandardItemModel(1, 1)
    parent = QStandardItem("parent")
    child = QStandardItem("child")
    parent.appendRow(child)
    model.setItem(0, parent)
    option = model.CheckIndexOption
    assert model.checkIndex(child.index())
    assert not model.checkIndex(child.index(), option.ParentIsInvalid)
    assert model.checkIndex(child.index(), option.DoNotUseParent | option.ParentIsInvalid)
    assert not model.checkIndex(QModelIndex(), option.IndexIsValid)
    assert not model.checkIndex(model.createIndex(200, 0, model.invisibleRootItem()))


def test_format_properties_respect_type_and_copy_mutable_values():
    format = QTextFormat()
    for key, value in enumerate((True, 12, 1.5, "test", QColor("red"), QBrush(QColor("blue")),
                                 QPen(QColor("yellow")), QTextLength(QTextLength.FixedLength, 25))):
        format.setProperty(key, value)
    assert format.boolProperty(0) and not format.boolProperty(1)
    assert format.intProperty(0) == 0 and format.intProperty(1) == 12
    assert format.doubleProperty(1) == 0 and format.doubleProperty(2) == 1.5
    assert format.stringProperty(3) == "test"
    format.colorProperty(4).setRed(0)
    assert format.colorProperty(4).name() == "#ff0000"
    assert format.brushProperty(5).color().name() == "#0000ff"
    assert format.penProperty(6).color().name() == "#ffff00"
    assert format.lengthProperty(7).rawValue() == 25
    empty = QTextFormat()
    format.swap(empty)
    assert format.isEmpty() and empty.intProperty(1) == 12


def test_character_and_block_format_properties():
    char = QTextCharFormat()
    char.setFontWordSpacing(2.75)
    char.setFontFixedPitch(True)
    char.setFontKerning(False)
    char.setFontOverline(True)
    char.setVerticalAlignment(char.AlignSuperScript)
    char.setTableCellColumnSpan(3)
    assert char.font().wordSpacing() == 2.75
    assert char.font().fixedPitch()
    assert not char.font().kerning()
    assert char.font().overline()
    assert char.verticalAlignment() == char.AlignSuperScript
    assert char.tableCellColumnSpan() == 3
    char.setTableCellColumnSpan(0)
    assert char.tableCellColumnSpan() == 1
    block = QTextBlockFormat()
    block.setLeftMargin(3)
    block.setRightMargin(4)
    block.setTextIndent(2)
    block.setNonBreakableLines(True)
    assert (block.leftMargin(), block.rightMargin(), block.textIndent()) == (3., 4., 2.)
    assert block.nonBreakableLines()


def test_path_length_parameter_edit_and_swap():
    path = QPainterPath(QPointF(0, 0))
    path.lineTo(10, 0)
    path.lineTo(10, 20)
    assert path.percentAtLength(6) == .2
    assert math.isinf(path.slopeAtPercent(.75))
    path.setElementPositionAt(2, 20, 10)
    assert path.length() == pytest.approx(10 + math.sqrt(200))
    assert path.slopeAtPercent(.75) == 1
    other = QPainterPath()
    path.swap(other)
    assert path.isEmpty()
    assert other.currentPosition() == QPointF(20, 10)


def test_lineedit_margins_cursor_and_style_override():
    with offscreen() as app:
        class Editor(QLineEdit):
            calls = 0

            def initStyleOption(self, option):
                super().initStyleOption(option)
                self.calls += 1

        editor = Editor()
        editor.resize(200, 50)
        editor.show()
        editor.setFocus()
        app.processEvents()
        old = editor.cursorRect()
        editor.setTextMargins(QMargins(13, 3, 7, 1))
        assert editor.getTextMargins() == (13, 3, 7, 1)
        assert editor.cursorRect().x() == old.x() + 13
        assert editor.cursorPositionAt(editor.cursorRect().center()) == 0
        editor.grab()
        assert editor.calls
        assert not editor.isModified()
        QTest.keyClicks(editor, "abc")
        assert editor.isModified()
        editor.setText("def")
        assert not editor.isModified()


def test_widget_icon_text_signal_and_tablet_virtual_dispatch():
    with offscreen() as app:
        class Widget(QWidget):
            events = []

            def tabletEvent(self, event):
                self.events.append(event.type())
                event.accept()

        widget = Widget()
        caption = QSignalSpy(widget.windowIconTextChanged)
        widget.setWindowIconText("Draft")
        widget.setWindowIconText("Draft")
        widget.setWindowIconText("Sent")
        assert caption == [["Draft"], ["Sent"]]
        widget.setTabletTracking(True)
        assert widget.hasTabletTracking()
        assert app.sendEvent(widget, QEvent(QEvent.TabletMove))
        assert widget.events == [QEvent.TabletMove]


def test_spinbox_alignment_delegates_to_visible_editor():
    with offscreen():
        spin = QSpinBox()
        spin.setAlignment(Qt.AlignRight)
        assert spin.alignment() == Qt.AlignRight
        assert spin.lineEdit().alignment() == Qt.AlignRight


def test_settings_fallback_precedence_codec_and_atomic_options(tmp_path, monkeypatch):
    monkeypatch.setattr(QSettings, "_paths", {})
    fmt = QSettings.IniFormat
    QSettings.setPath(fmt, QSettings.UserScope, tmp_path / "user")
    QSettings.setPath(fmt, QSettings.SystemScope, tmp_path / "system")
    system = QSettings(fmt, QSettings.SystemScope, "Surface", "App")
    system.setIniCodec("latin1")
    system.setAtomicSyncRequired(False)
    assert not system.isAtomicSyncRequired()
    system.setValue("label", "café")
    system.sync()
    assert b"caf\xe9" in (tmp_path / "system/Surface/App.ini").read_bytes()
    user = QSettings(fmt, QSettings.UserScope, "Surface", "App")
    user.setIniCodec("latin1")
    assert bytes(user.iniCodec().name()) == b"ISO-8859-1"
    assert user.format() == fmt and user.scope() == QSettings.UserScope
    assert user.value("label") == "café"
    user.setValue("label", "custom")
    assert user.value("label") == "custom"
    user.remove("label")
    assert user.contains("label")
    user.setFallbacksEnabled(False)
    assert not user.contains("label")
    user.sync()


def test_url_lists_idna_and_parent():
    locations = QUrl.fromStringList(["https://example.org/base", "https://example.org/base/leaf?q=1"])
    assert locations[0].isParentOf(locations[1])
    assert not locations[0].isParentOf(QUrl("https://example.org/baseboard"))
    assert QUrl.toStringList(locations, QUrl.RemoveQuery)[1] == "https://example.org/base/leaf"
    assert bytes(QUrl.toAce("bücher.de")) == b"xn--bcher-kva.de"
    assert QUrl.fromAce(QByteArray(b"xn--bcher-kva.de")) == "bücher.de"
    locations[0].swap(locations[1])
    assert locations[1].isParentOf(locations[0])


def test_file_open_event_uses_file_and_touch_event_replaces_device(tmp_path):
    path = tmp_path / "opened"
    path.write_bytes(b"file open event")
    file = QFile()
    assert QFileOpenEvent(str(path)).openFile(file, QIODevice.ReadOnly)
    assert bytes(file.readAll()) == b"file open event"
    file.close()
    event = QTouchEvent(QEvent.TouchBegin)
    device = QTouchDevice()
    event.setDevice(device)
    assert event.device() is device


def test_paint_objects_swap_their_observable_values():
    brush, other_brush = QBrush(QColor("red")), QBrush(QColor("blue"))
    brush.swap(other_brush)
    assert brush.color().name() == "#0000ff"
    pen, other_pen = QPen(QColor("blue")), QPen(QColor("red"), 4)
    pen.swap(other_pen)
    assert pen.width() == 4 and pen.color().name() == "#ff0000"
    region, other_region = QRegion(QRect(0, 0, 4, 4)), QRegion(QRect(4, 5, 3, 3))
    region.swap(other_region)
    assert region.boundingRect() == QRect(4, 5, 3, 3)


def test_pixmap_scroll_preserves_overlap_and_reports_exposure():
    pixmap = QPixmap(5, 3)
    pixmap.fill(QColor("white"))
    with QPainter(pixmap) as painter:
        painter.fillRect(QRect(1, 0, 1, 3), QColor("red"))
    exposed = pixmap.scroll(2, 0, pixmap.rect())
    assert exposed.boundingRect() == QRect(0, 0, 2, 3)
    assert pixmap.toImage().pixelColor(3, 1).name() == "#ff0000"


def test_quad_conversion_rejects_degenerate_corners():
    impossible = QPolygonF([(0, 0), (1, 3), (1.5, 4), (0, 1)])
    result = QTransform.fromTranslate(4, 2)
    assert not QTransform.squareToQuad(impossible, result)
    assert result == QTransform.fromTranslate(4, 2)


def test_model_notifications_and_keyboard_dispatch_to_view_subclass():
    from kestrelui.QtWidgets import QListView

    with offscreen() as app:
        class View(QListView):
            events = []

            def dataChanged(self, first, last, roles=()):
                self.events.append(("data", first.row()))
                super().dataChanged(first, last, roles)

            def rowsInserted(self, parent, first, last):
                self.events.append(("rows", first, last))
                super().rowsInserted(parent, first, last)

            def moveCursor(self, action, modifiers):
                self.events.append(("move", action))
                return super().moveCursor(action, modifiers)

        view = View()
        model = QStandardItemModel()
        view.setModel(model)
        view.show()
        app.processEvents()
        model.appendRow(QStandardItem("First"))
        model.appendRow(QStandardItem("Second"))
        model.item(1).setText("Changed")
        view.setCurrentIndex(model.index(0, 0))
        QTest.keyClick(view, Qt.Key_Down)
        assert view.currentIndex() == model.index(1, 0)
        assert ("rows", 1, 1) in view.events
        assert ("data", 1) in view.events
        assert ("move", view.MoveDown) in view.events


def test_header_swap_emits_both_moves_and_exchanges_logical_sections():
    from kestrelui.QtWidgets import QHeaderView

    with offscreen():
        header = QHeaderView(Qt.Horizontal)
        model = QStandardItemModel(2, 4)
        header.setModel(model)
        moved = QSignalSpy(header.sectionMoved)
        header.swapSections(0, 3)
        assert [header.logicalIndex(i) for i in range(4)] == [3, 1, 2, 0]
        assert moved == [[0, 0, 3], [3, 3, 0]]


def test_application_display_direction_font_and_focus_signals():
    from kestrelui.QtGui import QFont
    from kestrelui.QtWidgets import QApplication

    with offscreen() as app:
        name = QApplication.applicationDisplayName()
        display = QSignalSpy(app.applicationDisplayNameChanged)
        direction = QSignalSpy(app.layoutDirectionChanged)
        font = QSignalSpy(app.fontChanged)
        focus = QSignalSpy(app.focusObjectChanged)
        window = QWidget()
        editor = QLineEdit(window)
        window.show()
        try:
            QApplication.setApplicationDisplayName("Surface regression")
            QApplication.setApplicationDisplayName("Surface regression")
            QApplication.setLayoutDirection(Qt.RightToLeft)
            assert window.isRightToLeft() and editor.isRightToLeft()
            QApplication.setFont(QFont("test font", 15))
            QTest.mouseClick(editor, pos=editor.rect().center())
            assert display == [[]]
            assert direction == [[Qt.RightToLeft]]
            assert len(font) == 1 and font[0][0].pointSize() == 15
            assert QApplication.focusObject() is editor
            assert not focus or focus[-1] == [editor]
        finally:
            QApplication.setApplicationDisplayName(name)
            QApplication.setLayoutDirection(Qt.LeftToRight)


def test_document_base_url_notifications_clone_and_live_cursor_positions():
    from kestrelui.QtGui import QTextCursor, QTextDocument

    document = QTextDocument("abc\ndef")
    changes = QSignalSpy(document.baseUrlChanged)
    url = QUrl("file:///tmp/document.html")
    document.setBaseUrl(url)
    document.setBaseUrl(url)
    assert changes == [[url]]
    editor = QTextCursor(document)
    pinned = QTextCursor(document)
    pinned.setKeepPositionOnInsert(True)
    editor.insertText("X")
    assert pinned.position() == 0
    assert editor.position() == 1
    fmt = QTextCharFormat()
    fmt.setFontOverline(True)
    pinned.setBlockCharFormat(fmt)
    assert pinned.blockCharFormat().fontOverline()
    document.setMetaInformation(document.DocumentTitle, "Surface")
    duplicate = document.clone()
    assert duplicate.metaInformation(duplicate.DocumentTitle) == "Surface"
    assert duplicate.toRawText() == "Xabc\u2029def"
    duplicate.setPlainText("replacement")
    assert document.toPlainText() == "Xabc\ndef"


def test_search_paths_and_file_info_cache(tmp_path, monkeypatch):
    from kestrelui.QtCore import QDir, QFileInfo

    monkeypatch.setattr(QDir, "_search_paths", {})
    path = tmp_path / "report.v1.txt"
    path.write_bytes(b"one")
    QDir.addSearchPath("docs", tmp_path)
    file = QFile("docs:report.v1.txt")
    assert file.open(QIODevice.ReadOnly)
    assert bytes(file.readAll()) == b"one"
    assert QDir(str(tmp_path)).entryInfoList(["*.txt"], QDir.Files)[0].completeBaseName() == "report.v1"
    info = QFileInfo(file)
    assert info.isFile() and info.size() == 3
    path.write_bytes(b"longer")
    assert info.size() == 3
    info.refresh()
    assert info.size() == 6
    assert info.canonicalFilePath() == str(path)


@pytest.mark.parametrize("name,family,segments", [
    ("AndroidJellyBean", "Android", (4, 1, -1)),
    ("AndroidOreo", "Android", (8, 0, -1)),
    ("MacOSBigSur", "MacOS", (10, 16, -1)),
    ("OSXElCapitan", "MacOS", (10, 11, -1)),
    ("Windows7", "Windows", (6, 1, -1)),
    ("Windows10", "Windows", (10, -1, -1)),
])
def test_operating_system_version_constants_are_comparable(name, family, segments):
    from kestrelui.QtCore import QOperatingSystemVersion

    version = getattr(QOperatingSystemVersion, name)
    assert version == QOperatingSystemVersion(getattr(QOperatingSystemVersion, family), *segments)
    assert version > QOperatingSystemVersion(version.type(), version.majorVersion() - 1)


@pytest.mark.parametrize("name,rgba", [
    ("Color0", (0, 0, 0, 255)), ("Color1", (255, 255, 255, 255)),
    ("Gray", (160, 160, 164, 255)), ("DarkCyan", (0, 128, 128, 255)),
    ("Transparent", (0, 0, 0, 0)), ("Magenta", (255, 0, 255, 255)),
])
def test_basic_color_constants_return_independent_values(name, rgba):
    from kestrelui.QtGui import QColorConstants

    color = getattr(QColorConstants, name)
    assert color.getRgb() == rgba
    color.setAlpha(21)
    assert getattr(QColorConstants, name).getRgb() == rgba
