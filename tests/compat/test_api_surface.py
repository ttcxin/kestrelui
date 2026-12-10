"""PyQt5 surface facts and exercised migration paths from the corpus."""

import ast
from importlib import import_module
import json
from pathlib import Path

import pytest

from kestrelui.QtCore import QDir, QMimeData, QModelIndex, QPersistentModelIndex, QPoint, QPointF, QRect, QSize, Qt, QTimer
from kestrelui.QtGui import (
    QBrush, QColor, QDrag, QEnterEvent, QFont, QImage, QPainter, QPainterPath, QPixmap, QRasterWindow,
    QStandardItem, QStandardItemModel, QTextCharFormat, QWheelEvent,
)
from kestrelui.QtWidgets import QComboBox, QListView, QListWidget, QListWidgetItem, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QWidget
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import QVBoxLayout
from tools.api_surface import CorpusVisitor, compare, declared_properties, describe, signal_arity


DATA = Path(__file__).resolve().parents[2] / "docs/api_surface"


def test_surface_tool_distinguishes_signals_from_method_descriptors():
    assert describe(QWidget.windowIconTextChanged, "windowIconTextChanged", False) == {"kind": "signal"}


def _facts(field):
    for path in sorted(DATA.glob("Qt*.json")):
        for name, values in json.loads(path.read_text(encoding="utf-8"))[field].items():
            yield pytest.param(name, values, id=name)


def _resolve(path):
    module, *parts = path.split(".")
    obj = import_module(f"kestrelui.{module}")
    for part in parts:
        obj = getattr(obj, part)
    return obj


@pytest.mark.parametrize(("path", "values"), tuple(_facts("enums")))
def test_scoped_enum_values(path, values):
    enum = _resolve(path)
    assert {name: int(enum[name]) for name in values} == values


@pytest.mark.parametrize(("path", "values"), tuple(_facts("enum_aliases")))
def test_flat_enum_values(path, values):
    owner = _resolve(path)
    assert {name: int(getattr(owner, name)) for name in values} == values


def test_screen_button_and_input_masks_keep_signed_qt_values():
    assert int(Qt.WindowFullscreenButtonHint | Qt.Window) == -2147483647
    assert int(Qt.KeyboardModifierMask | Qt.NoModifier) == -33554432
    assert int(Qt.ImPlatformData | Qt.ImEnabled) == -2147483647


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("part", [False, True])
def test_grab_window_captures_widget_pixels(dpr, part):
    with offscreen(dpr=dpr) as app:
        class ColorPanel(QWidget):
            def paintEvent(self, event):
                with QPainter(self) as painter:
                    painter.fillRect(self.rect(), QColor("#2468b5"))
                    painter.fillRect(QRect(0, 0, 10, 24), QColor("#bf4c26"))

        panel = ColorPanel()
        panel.resize(30, 24)
        panel.show()
        app.processEvents()
        screen = app.primaryScreen()
        window_id = panel.winId()
        pixmap = screen.grabWindow(window_id, 12, 3, 8, 7) if part else screen.grabWindow(window_id)
        assert pixmap.size() == (QSize(8, 7) if part else QSize(30, 24)) * dpr
        assert pixmap.devicePixelRatio() == dpr
        assert pixmap.toImage().pixelColor(0, 0).name() == ("#2468b5" if part else "#bf4c26")
        assert screen.grabWindow(window_id, 27, 22).size() == QSize(3, 2) * dpr
        assert screen.grabWindow(window_id, 0, 0, 0, 5).isNull()
        assert screen.grabWindow().isNull()
        assert screen.grabWindow(window_id + 100000).isNull()


@pytest.mark.parametrize("dpr", [1, 2])
def test_screen_size_lookup_and_dpi_accessors(dpr):
    with offscreen(dpr=dpr, screen_size=(768, 512)) as app:
        screen = app.primaryScreen()
        assert app.screenAt(screen.geometry().topLeft()) is screen
        assert app.screenAt(screen.geometry().bottomRight() + QPoint(1, 1)) is None
        assert screen.size() == screen.geometry().size()
        assert screen.availableSize() == screen.availableGeometry().size()
        assert screen.logicalDotsPerInchX() == screen.logicalDotsPerInchY() == screen.logicalDotsPerInch()
        assert screen.physicalDotsPerInchX() == screen.physicalDotsPerInchY() == screen.physicalDotsPerInch()


@pytest.mark.parametrize("from_pixmap", [False, True])
@pytest.mark.parametrize("mode", ["Clipboard", "Selection"])
def test_clipboard_image_round_trip_and_change_signal(from_pixmap, mode):
    with offscreen() as app:
        clipboard = app.clipboard()
        mode = getattr(clipboard, mode)
        signal = QSignalSpy(clipboard.changed)
        assert clipboard.image(mode).isNull()
        assert clipboard.pixmap(mode).isNull()
        source = QImage(8, 4, QImage.Format_ARGB32)
        source.fill(QColor("#bf4c26"))
        if from_pixmap:
            clipboard.setPixmap(QPixmap.fromImage(source), mode)
        else:
            clipboard.setImage(source, mode)
        source.fill(QColor("#2468b5"))
        result = clipboard.image(mode)
        assert result.size() == QSize(8, 4)
        assert result.pixelColor(3, 1).name() == "#bf4c26"
        assert clipboard.pixmap(mode).toImage().pixelColor(3, 1).name() == "#bf4c26"
        assert clipboard.mimeData(mode).hasImage()
        assert clipboard.text(mode) == ""
        assert list(signal) == [[mode]]
        result.fill(QColor("black"))
        assert clipboard.image(mode).pixelColor(3, 1).name() == "#bf4c26"


@pytest.mark.parametrize("setter", ["setItemDelegate", "view"])
def test_combo_paints_the_item_delegate_and_preserves_keyboard_selection(setter):
    with offscreen() as app:
        combo = QComboBox()
        combo.addItems(["Orange", "Blue"])
        combo.resize(170, 32)
        combo.show()
        assert isinstance(combo.view(), QListView)
        assert combo.view().model() is combo.model()
        assert combo.view().itemDelegate() is combo.itemDelegate()

        class Delegate(QStyledItemDelegate):
            def paint(self, painter, option, index):
                painter.fillRect(option.rect, QColor("#bf4c26" if index.row() == 0 else "#2468b5"))

        delegate = Delegate()
        if setter == "view":
            combo.view().setItemDelegate(delegate)
        else:
            combo.setItemDelegate(delegate)
        assert combo.itemDelegate() is combo.view().itemDelegate() is delegate
        assert delegate.parent() is None
        combo.showPopup()
        app.processEvents()
        popup = app.activePopupWidget()
        image = popup.grab().toImage()
        assert image.pixelColor(12, 16).name() == "#bf4c26"
        assert image.pixelColor(12, 44).name() == "#2468b5"
        QTest.keyClick(popup, Qt.Key_Down)
        QTest.keyClick(popup, Qt.Key_Return)
        assert combo.currentIndex() == 1
        assert app.activePopupWidget() is None


@pytest.mark.parametrize("kind", ["list", "table"])
def test_item_mime_only_exposes_live_items(kind):
    with offscreen() as app:
        seen = []

        class Receiver(QWidget):
            def dragEnterEvent(self, event):
                event.acceptProposedAction()

            def dropEvent(self, event):
                seen.extend(widget.items(event.mimeData()))
                event.acceptProposedAction()

        if kind == "list":
            widget, item = QListWidget(), QListWidgetItem("Region")
            widget.addItem(item)
        else:
            widget, item = QTableWidget(1, 1), QTableWidgetItem("Region")
            widget.setItem(0, 0, item)
        window = QWidget()
        layout = QVBoxLayout(window)
        receiver = Receiver()
        receiver.setAcceptDrops(True)
        receiver.setFixedSize(120, 52)
        layout.addWidget(widget)
        layout.addWidget(receiver)
        window.show()
        app.processEvents()

        mime = widget.model().mimeData([widget.indexFromItem(item)])
        assert widget.items(mime) == []
        assert widget.items(QMimeData()) == []
        assert widget.items(None) == []
        drag = QDrag(widget)
        drag.setMimeData(mime)

        def drop():
            target = receiver.rect().center()
            QTest.mouseMove(receiver, target)
            QTest.mouseRelease(receiver, pos=target)

        QTest.mousePress(widget.viewport(), pos=widget.visualItemRect(item).center())
        QTimer.singleShot(0, drop)
        assert drag.exec_(Qt.CopyAction) == Qt.CopyAction
        assert seen == [item]
        assert widget.items(mime) == []


@pytest.mark.parametrize(("hint", "strategy"), [
    (QFont.Monospace, QFont.PreferDefault),
    (QFont.Serif, QFont.PreferMatch),
])
def test_text_character_font_style_and_strategy(hint, strategy):
    fmt = QTextCharFormat()
    assert fmt.fontStyleHint() == QFont.Helvetica
    assert fmt.fontStyleStrategy() == QFont.PreferDefault
    fmt.setFontStyleHint(hint, strategy)
    assert fmt.fontStyleHint() == fmt.font().styleHint() == hint
    assert fmt.fontStyleStrategy() == fmt.font().styleStrategy() == strategy
    fmt.setFontStyleStrategy(QFont.PreferQuality)
    assert fmt.fontStyleStrategy() == fmt.font().styleStrategy() == QFont.PreferQuality


def test_text_character_properties_survive_copy_and_resolve():
    fmt = QTextCharFormat()
    assert fmt.fontFamilies() is None
    fmt.setFontFamilies(["Lab Sans", "Lab Serif"])
    fmt.setToolTip("Measured sample")
    fmt.setUnderlineColor(QColor("blue"))
    fmt.setFontUnderline(True)
    copy = QTextCharFormat(fmt)
    assert copy.fontFamilies() == copy.font().families() == ["Lab Sans", "Lab Serif"]
    assert copy.toolTip() == "Measured sample"
    assert copy.underlineColor() == QColor("blue")
    assert copy.underlineStyle() == copy.SingleUnderline
    assert copy.fontUnderline()
    copy.setUnderlineStyle(copy.DashUnderline)
    assert copy.underlineStyle() == copy.DashUnderline
    assert not copy.fontUnderline()
    assert fmt.underlineStyle() == fmt.SingleUnderline


def test_painter_path_reserve_and_clear_preserve_the_fill_rule():
    path = QPainterPath()
    assert path.capacity() == 0
    path.setFillRule(Qt.WindingFill)
    path.reserve(-1)
    assert path.elementCount() == 0
    path.reserve(17)
    path.reserve(1)
    assert path.capacity() == 17
    assert path.elementCount() == 1
    assert path.isEmpty()
    path.moveTo(3, 4)
    path.lineTo(5, 6)
    assert not path.isEmpty()
    path.clear()
    assert path.isEmpty()
    assert path.elementCount() == 1
    assert path.capacity() == 17
    assert path.fillRule() == Qt.WindingFill
    assert path.currentPosition() == QPointF()


def test_rgbx8888_conversion_and_painting_preserve_opaque_byte_order():
    source = QImage(3, 1, QImage.Format_RGBA8888)
    source.fill(QColor(18, 43, 95, 199))
    image = source.convertToFormat(QImage.Format_RGBX8888)
    assert image.depth() == 32
    assert not image.hasAlphaChannel()
    assert image.pixelColor(0, 0).getRgb() == (18, 43, 95, 255)
    assert image.pixelFormat().alphaSize() == 8
    assert image.bits().asstring(4) == b"\x12\x2b\x5f\xff"
    image.setPixelColor(1, 0, QColor(11, 86, 33, 90))
    assert image.pixelColor(1, 0).getRgb() == (11, 86, 33, 255)
    with QPainter(image) as painter:
        painter.fillRect(QRect(2, 0, 1, 1), QColor("red"))
    assert image.pixelColor(2, 0).getRgb() == (255, 0, 0, 255)
    assert image.bits().asstring(12)[-4:] == b"\xff\x00\x00\xff"


@pytest.mark.parametrize("cls", [QEnterEvent, QWheelEvent])
def test_event_coordinate_accessors_keep_their_rounding_rules(cls):
    p, g = QPointF(1.6, -2.6), QPointF(-3.6, 4.6)
    if cls is QEnterEvent:
        event = cls(p, p, g)
        expected = (2, -3, -4, 5)
    else:
        event = cls(p, g, QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        assert event.posF() == p
        assert event.globalPosF() == g
        expected = (1, -2, -3, 4)
    assert (event.x(), event.y(), event.globalX(), event.globalY()) == expected


@pytest.mark.parametrize("patterns", [["*.txt", "*.py"], "*.txt;*.py", "*.txt *.py", []])
def test_directory_match_patterns(patterns):
    assert QDir.match(patterns, "code.PY") == bool(patterns)
    assert not QDir.match(patterns, "code.rst")


def test_directory_filter_order_count_path_and_remove(tmp_path):
    (tmp_path / "src").mkdir()
    for name in ("a.txt", "b.txt", "c.py"):
        (tmp_path / "src" / name).write_text(name, encoding="utf-8")
    d = QDir()
    assert d.nameFilters() == ["*"]
    d.setPath(tmp_path / "src")
    d.setFilter(QDir.Files)
    d.setSorting(QDir.Name | QDir.Reversed)
    d.setNameFilters(["*.txt"])
    assert d.path() == str(tmp_path / "src")
    assert d.nameFilters() == ["*.txt"]
    assert d.filter() == QDir.Files
    assert d.sorting() == QDir.Reversed
    assert d.entryList() == ["b.txt", "a.txt"]
    assert d.count() == 2
    assert d.remove("a.txt")
    assert d.count() == 1
    assert not d.remove("a.txt")
    assert not d.remove(".")


@pytest.mark.parametrize("index_class", [QModelIndex, QPersistentModelIndex])
def test_model_index_child_uses_the_attached_model(index_class):
    model = QStandardItemModel()
    outer = QStandardItem("Outer")
    outer.appendRow(QStandardItem("Child"))
    model.appendRow(outer)
    index = index_class(outer.index())
    assert index.child(0, 0).data() == "Child"
    assert not index.child(1, 0).isValid()
    assert not index_class().child(0, 0).isValid()


@pytest.mark.parametrize("cls", [QStandardItem, QListWidgetItem, QTableWidgetItem])
@pytest.mark.parametrize(("getter", "setter", "role", "value"), [
    ("font", "setFont", Qt.FontRole, QFont("Lab", 16)),
    ("foreground", "setForeground", Qt.ForegroundRole, QBrush(QColor("red"))),
    ("background", "setBackground", Qt.BackgroundRole, QBrush(QColor("blue"))),
    ("sizeHint", "setSizeHint", Qt.SizeHintRole, QSize(90, 24)),
    ("textAlignment", "setTextAlignment", Qt.TextAlignmentRole, Qt.AlignRight),
    ("statusTip", "setStatusTip", Qt.StatusTipRole, "Reading"),
    ("whatsThis", "setWhatsThis", Qt.WhatsThisRole, "Reading value"),
])
def test_item_conveniences_read_and_write_the_same_role(cls, getter, setter, role, value):
    item = cls()
    getattr(item, setter)(value)
    assert item.data(role) == getattr(item, getter)() == value


def test_corpus_visitor_keeps_unrelated_attribute_names_in_raw_counts_only():
    classes = {"QtGui.QImage": {"setText": {"kind": "callable", "owner": "QImage"}}}
    visitor = CorpusVisitor(classes)
    visitor.types["QImage"] = ("QtGui.QImage",)
    visitor.visit(ast.parse("""
from PyQt5.QtGui import QImage as Image

class View(Image):
    def set_label(self):
        self.setText("key", "value")

def update(source: Image):
    source.setText("key", "value")
    image = Image()
    image.setText("key", "value")
    source = Unrelated()
    source.setText("label")
"""))
    assert visitor.raw["setText"] == 4
    assert visitor.bound[("QtGui.QImage", "setText")] == 3


def test_compare_preserves_gaps_extensions_and_enum_mismatches():
    reference = {"Member": {"kind": "enum", "values": {"One": 1, "Two": 2}},
                 "put": {"kind": "callable", "arities": [[1, 2]]}}
    kestrel = {"Member": {"kind": "enum", "values": {"One": -1, "Zero": 0}},
            "other": {"kind": "property"}}
    gaps, extensions, enums, aliases = {}, {}, {}, {}
    result = compare(kestrel, reference, "QtCore.Owned", gaps, extensions, enums, aliases)
    assert gaps == {"put": reference["put"]}
    assert extensions == {"other": kestrel["other"]}
    assert result["Member"] == {
        "enum_missing": {"Two": 2}, "enum_mismatches": {"One": [1, -1]},
        "enum_extensions": {"Zero": 0},
    }
    assert enums == {"QtCore.Owned.Member": {"One": 1, "Two": 2}}


def test_raster_window_capture_uses_its_presented_backing_store():
    with offscreen(dpr=2) as app:
        class ColorWindow(QRasterWindow):
            def paintEvent(self, event):
                with QPainter(self) as painter:
                    painter.fillRect(QRect(0, 0, self.width(), self.height()), QColor("#36b079"))

        window = ColorWindow()
        window.resize(48, 32)
        window.show()
        app.processEvents()
        result = app.primaryScreen().grabWindow(window.winId(), 4, 5, 6, 7)
        assert result.size() == QSize(12, 14)
        assert result.devicePixelRatio() == 2
        assert result.toImage().pixelColor(0, 0).name() == "#36b079"


def test_constructor_properties_include_public_fields_and_declared_defaults():
    class Option:
        _defaults = {"rect": QRect(), "_reserved": None}

        def __init__(self):
            self.styleObject = None
            self._cache = {}

    assert declared_properties(Option) == {"rect", "styleObject"}


@pytest.mark.parametrize(("signature", "count"), [
    ("changed()", 0),
    ("changed(QMap<int,QVector<qreal>>,int)", 2),
    ("destroyed(QObject*)", 1),
])
def test_signal_arity_ignores_template_commas(signature, count):
    assert signal_arity(signature) == count
