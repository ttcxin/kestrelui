"""Widget API, raw input, raster shape, and popup performance checks."""

from dataclasses import dataclass
from time import perf_counter

import pytest

from kestrelui.core import QPoint, QRect, QSize, Qt, delete, setAnimationsEnabled
from kestrelui.gui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPalette, QPixmap, kestrelDarkPalette, kestrelLightPalette
from kestrelui.test import QSignalSpy, QTest, offscreen
from kestrelui.widgets import (
    QCommandLinkButton, QDialog, QFontComboBox, QKeySequenceEdit, QLabel, QLCDNumber,
    QLineEdit, QPushButton, QToolBox, QVBoxLayout, QWidget,
)


@dataclass
class Clock:
    """A controllable dispatcher clock."""
    ms: int = 0

    def __call__(self):
        return self.ms / 1000


@pytest.fixture
def scene():
    clock = Clock()
    with offscreen(clock=clock) as app:
        yield app, clock


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("palette", [kestrelLightPalette, kestrelDarkPalette])
@pytest.mark.parametrize("text,lit", [
    ("0", "abcdef"), ("1", "bc"), ("2", "abged"), ("3", "abcdg"), ("4", "fgbc"),
    ("5", "afgcd"), ("6", "afegcd"), ("7", "abc"), ("8", "abcdefg"), ("9", "abfgcd"),
    ("A", "abcefg"), ("b", "cdefg"), ("C", "adef"), ("d", "bcdeg"), ("E", "adefg"),
    ("F", "aefg"), ("-", "g"), (" ", ""), (".", ""), (":", ""),
])
def test_lcd_segment_centers(dpr, palette, text, lit):
    with offscreen(dpr=dpr) as app:
        app.setPalette(palette())
        lcd = QLCDNumber(1)
        lcd.setSegmentStyle(lcd.Flat)
        lcd.resize(32, 40)
        lcd.display(text)
        lcd.show()
        image = lcd.grab().toImage()
        points = {"a": (16, 6), "b": (23, 13), "c": (23, 26), "d": (12, 33),
                  "e": (8, 26), "f": (8, 13), "g": (16, 20)}
        for segment, (x, y) in points.items():
            pixel = image.pixelColor(x * dpr, y * dpr)
            expected = QPalette.WindowText if segment in lit else QPalette.Window
            assert pixel == lcd.palette().color(expected), (segment, x, y, pixel)
        if text in ".:":
            x, y = (16, 33) if text == "." else (16, 15)
            assert image.pixelColor(x * dpr, y * dpr) == lcd.palette().color(QPalette.WindowText)


@pytest.mark.parametrize("mode,base", [(QLCDNumber.Dec, 10), (QLCDNumber.Hex, 16),
                                        (QLCDNumber.Oct, 8), (QLCDNumber.Bin, 2)])
@pytest.mark.parametrize("digits", [1, 2, 3, 5, 8])
@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("edge", [False, True])
def test_lcd_mode_overflow(scene, mode, base, digits, signed, edge):
    app, _ = scene
    lcd = QLCDNumber(digits)
    lcd.setMode(mode)
    overflow = QSignalSpy(lcd.overflow)
    limit = base ** (digits - int(signed))
    magnitude = limit if edge else limit - 1
    number = -magnitude if signed else magnitude
    assert lcd.checkOverflow(number) == edge
    lcd.display(number)
    assert len(overflow) == int(edge)
    assert lcd.intValue() == (0 if edge else number)


@pytest.mark.parametrize("dpr", [1, 2])
@pytest.mark.parametrize("style", [QLCDNumber.Outline, QLCDNumber.Filled, QLCDNumber.Flat])
@pytest.mark.parametrize("small", [False, True])
def test_lcd_fractional_and_palette(dpr, style, small):
    with offscreen(dpr=dpr):
        lcd = QLCDNumber(5)
        lcd.setSegmentStyle(style)
        lcd.setSmallDecimalPoint(small)
        lcd.resize(110, 48)
        palette = lcd.palette()
        palette.setColor(QPalette.WindowText, QColor("#d91a55"))
        lcd.setPalette(palette)
        lcd.show()
        lcd.display(12.5)
        first = lcd.grab().toImage()
        assert lcd.value() == 12.5
        assert lcd.intValue() == 13
        lcd.display("12:5")
        assert lcd.value() == 0
        assert first.constBits() != lcd.grab().toImage().constBits()


def _toolbox(app, direction):
    box = QToolBox()
    box.setLayoutDirection(direction)
    box.resize(260, 230)
    pages = [QLabel(f"Page {i}") for i in range(3)]
    for i, page in enumerate(pages):
        assert box.addItem(page, f"Section {i}") == i
    box.show()
    app.processEvents()
    return box, pages


@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("target", [0, 1, 2])
@pytest.mark.parametrize("method", ["click", "space", "enter", "program"])
def test_toolbox_open_single_page(scene, direction, target, method):
    app, _ = scene
    box, pages = _toolbox(app, direction)
    change = QSignalSpy(box.currentChanged)
    buttons = box.findChildren(QPushButton)
    before = buttons[target].grab().toImage()
    if method == "program":
        box.setCurrentWidget(pages[target])
    elif method == "click":
        QTest.mouseClick(buttons[target])
        QTest.mouseMove(box, QPoint(100, box.height() - 2))
    else:
        buttons[0].setFocus()
        for _ in range(target):
            QTest.keyClick(box, Qt.Key_Tab)
        assert buttons[target].hasFocus()
        QTest.keyClick(box, Qt.Key_Space if method == "space" else Qt.Key_Return)
    app.processEvents()
    assert box.currentIndex() == target
    assert box.currentWidget() is pages[target]
    assert [page.isVisible() for page in pages] == [i == target for i in range(3)]
    assert len(change) == int(target != 0)
    if target:
        assert change[0] == [target]
        assert before.constBits() != buttons[target].grab().toImage().constBits()


@pytest.mark.parametrize("remove", [0, 1, 2])
@pytest.mark.parametrize("destroy", [False, True])
@pytest.mark.parametrize("current", [0, 1, 2])
def test_toolbox_remove_and_destroy(scene, remove, destroy, current):
    app, _ = scene
    box, pages = _toolbox(app, Qt.LeftToRight)
    box.setCurrentIndex(current)
    if destroy:
        delete(pages[remove])
    else:
        box.removeItem(remove)
        assert not pages[remove].isVisible()
        assert pages[remove].parentWidget() is box
    app.processEvents()
    assert box.count() == 2
    assert box.indexOf(pages[remove]) == -1
    assert box.currentWidget().isVisible()
    if remove != current:
        assert box.currentWidget() is pages[current]


@pytest.mark.parametrize("index", [-1, 0, 1, 2, 3, 100])
def test_toolbox_insert_metadata(scene, index):
    app, _ = scene
    box, pages = _toolbox(app, Qt.LeftToRight)
    box.setCurrentIndex(1)
    page = QLabel("Inserted")
    pixmap = QPixmap(16, 16)
    pixmap.fill(QColor("red"))
    icon = QIcon(pixmap)
    actual = box.insertItem(index, page, icon, "Extra")
    assert actual == (index if 0 <= index < 3 else 3)
    assert box.currentWidget() is pages[1]
    assert box.itemText(actual) == "Extra"
    assert not box.itemIcon(actual).isNull()
    box.setItemIcon(actual, QIcon())
    box.setItemText(actual, "Updated")
    box.setItemToolTip(actual, "Page information")
    box.setItemEnabled(actual, False)
    assert (box.itemText(actual), box.itemToolTip(actual)) == ("Updated", "Page information")
    assert box.itemIcon(actual).isNull()
    assert not box.isItemEnabled(actual)
    assert not page.isVisible()


@pytest.mark.parametrize("leader", [0, 1, 2])
def test_toolbox_active_disable(scene, leader):
    app, _ = scene
    box, pages = _toolbox(app, Qt.LeftToRight)
    box.setCurrentIndex(leader)
    box.setItemEnabled(leader, False)
    assert box.currentIndex() == (leader + 1 if leader < 2 else 1)


def test_toolbox_chevron_interpolates(scene):
    app, clock = scene
    box, _ = _toolbox(app, Qt.LeftToRight)
    from kestrelui.core.animation import _AnimationDriver
    try:
        _AnimationDriver.setClock(clock)
        setAnimationsEnabled(True)
        header = box.findChildren(QPushButton)[1]
        before = header.grab().toImage()
        QTest.mouseClick(header)
        clock.ms += 60
        app.processEvents()
        assert 0 < header.angle < 90
        during = header.grab().toImage()
        clock.ms += 80
        app.processEvents()
        assert header.angle == 90
        assert before.constBits() != during.constBits() != header.grab().toImage().constBits()
    finally:
        _AnimationDriver.setClock(None)
        setAnimationsEnabled(False)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("mode", [Qt.NoModifier, Qt.ControlModifier, Qt.ShiftModifier,
                                  Qt.ControlModifier | Qt.ShiftModifier, Qt.AltModifier])
@pytest.mark.parametrize("key,name", [(Qt.Key_K, "K"), (Qt.Key_Escape, "Esc"), (Qt.Key_Backspace, "Backspace")])
def test_shortcut_edit_records_chords(scene, count, mode, key, name):
    app, clock = scene
    edit = QKeySequenceEdit(QKeySequence("F2"))
    edit.show()
    app.processEvents()
    finished = QSignalSpy(edit.editingFinished)
    changed = QSignalSpy(edit.keySequenceChanged)
    prefix = ("Ctrl+" if mode & Qt.ControlModifier else "") + ("Alt+" if mode & Qt.AltModifier else "") + (
        "Shift+" if mode & Qt.ShiftModifier else "")
    for _ in range(count):
        QTest.keyClick(edit, key, mode)
    text = ", ".join([prefix + name] * count)
    assert edit.keySequence().toString() == text
    assert len(finished) == int(count == 4)
    if count < 4:
        clock.ms += 999
        app.processEvents()
        assert len(finished) == 0
        clock.ms += 2
        app.processEvents()
    assert len(finished) == 1
    assert changed[0][0] == edit.keySequence()
    edit.clear()
    assert edit.keySequence().isEmpty()
    assert len(changed) == 2 and len(finished) == 1


@pytest.mark.parametrize("native", ["kde", "mac", "windows"])
def test_shortcut_native_display_and_tab_commit(scene, monkeypatch, native):
    from kestrelui.gui import keysequence
    app, _ = scene
    monkeypatch.setattr(keysequence, "_platform_override", native)
    host = QWidget()
    layout = QVBoxLayout(host)
    edit, following = QKeySequenceEdit(), QLineEdit()
    layout.addWidget(edit)
    layout.addWidget(following)
    host.show()
    app.processEvents()
    QTest.keyClick(host, Qt.Key_K, Qt.ControlModifier)
    assert edit.findChild(QLineEdit).text() == ("⌘K" if native == "mac" else "Ctrl+K")
    finished = QSignalSpy(edit.editingFinished)
    QTest.keyClick(host, Qt.Key_Tab)
    assert following.hasFocus()
    assert len(finished) == 1


@pytest.mark.parametrize("description", ["", "Choose how the report is saved"])
@pytest.mark.parametrize("direction", [Qt.LeftToRight, Qt.RightToLeft])
@pytest.mark.parametrize("default", [False, True])
def test_command_link_size_default_and_keyboard(scene, description, direction, default):
    app, _ = scene
    dialog = QDialog()
    layout = QVBoxLayout(dialog)
    entry = QLineEdit()
    action = QCommandLinkButton("Save report", description)
    action.setDefault(default)
    layout.addWidget(entry)
    layout.addWidget(action)
    dialog.setLayoutDirection(direction)
    dialog.show()
    app.processEvents()
    assert action.sizeHint().height() >= (48 if description else 32)
    assert action.description() == description
    clicks = QSignalSpy(action.clicked)
    QTest.keyClick(dialog, Qt.Key_Return)
    assert len(clicks) == int(default)
    QTest.keyClick(dialog, Qt.Key_Tab)
    QTest.keyClick(dialog, Qt.Key_Space)
    assert len(clicks) == int(default) + 1
    action.setDescription("Save a local copy")
    assert action.description() == "Save a local copy"


@pytest.mark.parametrize("filter_name,predicate", [
    ("AllFonts", lambda name: True),
    ("MonospacedFonts", QFontDatabase.isFixedPitch),
    ("ProportionalFonts", lambda name: not QFontDatabase.isFixedPitch(name)),
    ("ScalableFonts", QFontDatabase.isScalable),
    ("NonScalableFonts", lambda name: not QFontDatabase.isScalable(name)),
])
@pytest.mark.parametrize("script", [QFontDatabase.Any, QFontDatabase.Latin, QFontDatabase.Greek])
def test_font_filter_and_preview(scene, filter_name, predicate, script):
    combo = QFontComboBox()
    combo.setFontFilters(getattr(combo, filter_name))
    combo.setWritingSystem(script)
    expected = [name for name in QFontDatabase.families(script) if predicate(name)]
    assert [combo.itemText(i) for i in range(combo.count())] == expected
    for i, name in enumerate(expected[:3]):
        assert combo.itemData(i, Qt.FontRole).family() == name


@pytest.mark.perf
def test_font_combo_popup_previews_only_visible_rows(scene, monkeypatch, perf_budget):
    app, _ = scene
    real = QFontDatabase.families()
    names = [f"Test Family {i:03}" for i in range(500)]
    names[:len(real)] = real
    monkeypatch.setattr(QFontDatabase, "families", lambda: names)
    combo = QFontComboBox()
    combo.show()
    app.processEvents()
    original = combo.itemData
    layout_rows = []

    def observe(row, role):
        if role == Qt.FontRole:
            layout_rows.append(row)
        return original(row, role)

    monkeypatch.setattr(combo, "itemData", observe)
    times = []
    for _ in range(3):
        layout_rows.clear()
        start = perf_counter()
        combo.showPopup()
        app.processEvents()
        times.append(perf_counter() - start)
        assert 0 < len(set(layout_rows)) <= combo.maxVisibleItems()
        combo.hidePopup()
        app.processEvents()
    assert min(times) < .060 * perf_budget
    assert combo.count() == 500
    change = QSignalSpy(combo.currentFontChanged)
    desired = QFont(names[-1], 18)
    combo.setCurrentFont(desired)
    assert combo.currentFont() == desired
    assert len(change) == 1


def test_lcd_meta_properties_and_large_python_integer(scene):
    lcd = QLCDNumber(18)
    lcd.setProperty("intValue", 9007199254740993)
    assert lcd.property("intValue") == 9007199254740993
    assert lcd.setProperty("segmentStyle", lcd.Flat)
    assert lcd.property("segmentStyle") == lcd.Flat
    assert lcd.checkOverflow(10 ** 10000)


def test_font_database_exposes_writing_system_aliases(scene):
    assert QFontDatabase.WritingSystem.Other == QFontDatabase.WritingSystem.Symbol
    assert QFontDatabase.Other == QFontDatabase.Symbol
    assert QFontDatabase.WritingSystem.Latin == QFontDatabase.Latin
