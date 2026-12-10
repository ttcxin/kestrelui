"""Pin behavior shared by optimized and general event, text, and paint paths."""

import os
import subprocess
import sys

import pytest

from kestrelui import QtWidgets
from kestrelui.core import QObject, QRect, Qt, Signal
from kestrelui.gui import QColor, QFont, QFontMetricsF, QPainter, QRegion
from kestrelui.gui.text import FontResolver, FontSpec, TextLayout, defaultLocale
from kestrelui.gui.text.bidi import resolve_bidi
from kestrelui.gui.text.graphemes import grapheme_boundaries
from kestrelui.gui.text import shaping
from kestrelui.test import QTest, offscreen


@pytest.mark.parametrize("name", QtWidgets.__all__)
def test_qtwidgets_export_identity(name):
    from kestrelui import widgets

    assert name in dir(QtWidgets)
    assert getattr(QtWidgets, name) is getattr(widgets, name)


def test_cold_import_defers_implementations_and_star_resolves_every_name():
    script = """
import sys
from kestrelui import QtWidgets
deferred = {
    'kestrelui.widgets', 'kestrelui.gui.printer', 'kestrelui.widgets.printdialog',
    'kestrelui.gui.svg', 'kestrelui.core.cbor', 'kestrelui.uic', 'kestrelui.rcc',
    'kestrelui.core._pcre', 'kestrelui.core._regex_unicode', 'tools.docs.build',
}
assert deferred.isdisjoint(sys.modules), deferred.intersection(sys.modules)
assert set(QtWidgets.__all__) <= set(dir(QtWidgets))
namespace = {}
exec('from kestrelui.QtWidgets import *', namespace)
assert set(namespace) - {'__builtins__'} == set(QtWidgets.__all__)
assert deferred.intersection(sys.modules) == {
    'kestrelui.widgets', 'kestrelui.gui.printer',
}, deferred.intersection(sys.modules)
from kestrelui.QtPrintSupport import QPrintDialog
assert 'kestrelui.widgets.printdialog' in sys.modules
from kestrelui.core import QCborValue, QCborStreamWriter, QRegularExpression
from kestrelui.gui import QSvgRenderer
assert QRegularExpression('word').match('word').hasMatch()
assert QCborValue(3).toInteger() == 3
assert QCborStreamWriter.__module__.endswith('.cborstream')
assert QSvgRenderer.__module__.endswith('.svg')
"""
    subprocess.run([sys.executable, "-c", script], env=os.environ.copy(), check=True, timeout=15)


@pytest.mark.parametrize("text", ["", "abc", " 123-45 ", "A, (b)!", "123.98", "fi office", "a\tb",
                                  "foo\nbar", "A العربية", "中文", "e\u0301", "👩\u200d🔬"])
@pytest.mark.parametrize("level", [None, 0, 1])
def test_itemization_matches_general_path(text, level, monkeypatch):
    bidi = resolve_bidi(text, level)
    args = text, grapheme_boundaries(text), bidi.levels, bidi.paragraph_level, FontSpec(), defaultLocale()
    result = shaping._itemize(*args)
    monkeypatch.setattr(shaping, "_covers_printable_ascii", lambda _face: False)
    assert result == shaping._itemize(*args)


@pytest.mark.parametrize("text", ["", "table 007", "a\tb", "a\r\nb", "中文 y",
                                  "123 العربية", "e\u0301 office", "x " * 128])
@pytest.mark.parametrize("capitalization", [QFont.MixedCase, QFont.AllUppercase, QFont.Capitalize])
def test_advance_matches_full_layout(text, capitalization):
    from kestrelui.gui.font import _capitalize
    from kestrelui.gui.fontmetrics import _EOL

    font = QFont()
    font.setCapitalization(capitalization)
    display = _capitalize(_EOL.sub(" ", text), capitalization)
    assert QFontMetricsF(font).horizontalAdvance(text) == TextLayout(display, font._spec()).naturalWidth


@pytest.mark.parametrize("mode", [Qt.AutoConnection, Qt.DirectConnection])
@pytest.mark.parametrize("blocked", [False, True])
def test_direct_plain_slots_keep_order_and_argument_limits(mode, blocked):
    class Sender(QObject):
        pair = Signal(int, str)

    sender = Sender()
    calls = []
    sender.pair.connect(lambda: calls.append("start"), mode)
    sender.pair.connect(lambda value: calls.append(value), mode)
    sender.pair.connect(lambda *values: calls.append(values), mode)
    sender.blockSignals(blocked)
    sender.pair.emit(42, "done")
    assert calls == ([] if blocked else ["start", 42, (42, "done")])


def test_direct_slot_mutation_preserves_emission_snapshot():
    class Sender(QObject):
        pulse = Signal()

    sender = Sender()
    seen = []

    def first():
        seen.append("first")
        sender.pulse.disconnect(later)
        sender.pulse.connect(lambda: seen.append("new"))

    sender.pulse.connect(first)
    later = sender.pulse.connect(lambda: seen.append("later"))
    sender.pulse.emit()
    assert seen == ["first"]
    sender.pulse.disconnect(first)
    sender.pulse.emit()
    assert seen == ["first", "new"]


@pytest.mark.parametrize("x", [-2, -1, 0, 1, 2, 5, 7, 8])
@pytest.mark.parametrize("dim", [-3, 0, 1, 3])
def test_integer_intersection_matches_rect_geometry(x, dim):
    a = QRect(1, 1, 4, 4)
    b = QRect(x, x, dim, dim)
    assert a.intersects(b) == a.intersected(b).isValid()
    assert b.intersects(a) == b.intersected(a).isValid()


def test_region_algebra_leaves_both_operands_intact():
    left = QRegion(QRect(0, 0, 4, 4))
    right = QRegion(QRect(2, 2, 4, 4))
    assert left.intersected(right).boundingRect() == QRect(2, 2, 2, 2)
    assert right.subtracted(left).boundingRect() == QRect(2, 2, 4, 4)
    assert left.xored(right).intersected(left.intersected(right)).isEmpty()
    assert left.united(QRect(6, 6, 2, 2)).rectCount() == 2
    assert left == QRegion(QRect(0, 0, 4, 4))
    assert right == QRegion(QRect(2, 2, 4, 4))


@pytest.mark.parametrize("dpr", [1, 2])
def test_clipped_child_damage_keeps_its_holes_and_input_region(dpr):
    class Child(QtWidgets.QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.paints = []

        def paintEvent(self, event):
            self.paints.append(event.region().rects())
            with QPainter(self) as painter:
                painter.fillRect(event.rect(), QColor("red"))

    with offscreen(dpr) as app:
        parent = QtWidgets.QWidget()
        parent.resize(50, 50)
        child = Child(parent)
        child.setGeometry(40, 5, 20, 30)
        parent.show()
        app.processEvents()
        child.paints.clear()
        region = QRegion(QRect(1, 1, 15, 2)).united(QRect(1, 8, 3, 2))
        child.update(region)
        child.update(region)
        app.processEvents()
        assert child.paints == [[QRect(1, 1, 9, 2), QRect(1, 8, 3, 2)]]
        assert region.rects() == [QRect(1, 1, 15, 2), QRect(1, 8, 3, 2)]


@pytest.mark.parametrize("dpr", [1, 2])
def test_plain_editor_end_typing_updates_live_cursors_and_can_undo(dpr):
    with offscreen(dpr) as app:
        edit = QtWidgets.QPlainTextEdit()
        edit.resize(360, 240)
        text = "line\n" * 100_000 + "end"
        edit.setPlainText(text)
        edit.show()
        edit.setFocus()
        app.processEvents()
        earlier = edit.textCursor()
        earlier.setPosition(5)
        QTest.keyClick(edit, Qt.Key_End, Qt.ControlModifier)
        QTest.keyClicks(edit, "abc")
        assert earlier.position() == 5
        assert edit.document().lastBlock().text() == "endabc"
        assert edit.textCursor().position() == len(text) + 3
        assert edit.firstVisibleBlock().blockNumber() > 99_900
        edit.undo()
        assert edit.toPlainText() == text
        edit.redo()
        assert edit.toPlainText() == text + "abc"


@pytest.mark.parametrize("values", [(2,), (1, 2), (2, 1, 3), tuple(range(1, 18))])
def test_position_tail_tracks_changes_before_and_inside_last_block(values):
    from kestrelui.gui._textdoc_blocks import BlockRecord, Paragraph, Positions

    lengths = list(values)
    positions = Positions([BlockRecord(i, Paragraph("a" * length)) for i, length in enumerate(lengths)])
    for index in range(len(lengths)):
        positions.shift(index, 2)
        lengths[index] += 2
        offset = 0
        for block, length in enumerate(lengths):
            for local in range(length + 1):
                assert positions.locate(offset + local) == (block, local)
            offset += length + 1


@pytest.mark.parametrize("dpr", [1, 2])
def test_table_page_repaint_keeps_delegate_and_live_model_roles(dpr):
    from kestrelui.QtCore import QAbstractTableModel

    class TableModel(QAbstractTableModel):
        def rowCount(self, parent=None):
            return 10_000

        def columnCount(self, parent=None):
            return 2

        def data(self, index, role=Qt.DisplayRole):
            if role == Qt.DisplayRole:
                return f"Row {index.row()} column {index.column()}"

    class Delegate(QtWidgets.QStyledItemDelegate):
        def __init__(self, parent):
            super().__init__(parent)
            self.painted = set()

        def paint(self, painter, option, index):
            self.painted.add((index.row(), index.column(), index.data()))
            super().paint(painter, option, index)

    with offscreen(dpr) as app:
        view = QtWidgets.QTableView()
        view.setModel(TableModel(view))
        delegate = Delegate(view)
        view.setItemDelegate(delegate)
        view.resize(280, 260)
        view.show()
        app.processEvents()
        assert (0, 0, "Row 0 column 0") in delegate.painted
        delegate.painted.clear()
        bar = view.verticalScrollBar()
        bar.setValue(bar.pageStep())
        app.processEvents()
        row = view.rowAt(2)
        assert row > 0
        assert (row, 0, f"Row {row} column 0") in delegate.painted
        assert all(index_row >= row for index_row, _, _ in delegate.painted)
