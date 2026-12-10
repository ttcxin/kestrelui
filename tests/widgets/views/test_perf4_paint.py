"""Compare cached item drawing with the general style path after live changes."""

from pathlib import Path

import pytest

from kestrelui.core import Qt
from kestrelui.gui import (QBrush, QColor, QFont, QFontDatabase, QPalette, QStandardItemModel,
                        kestrelDarkPalette)
from kestrelui.gui.text import FontResolver, defaultLocale, setDefaultLocale
from kestrelui.test import offscreen
from kestrelui.widgets import KestrelStyle, QTableView
from kestrelui.widgets.style.kestrel._item_text import _item_ink


class _ReferenceStyle(KestrelStyle):
    """Retain the inherited renderer and bypass the exact-style shortcuts."""


def _pixels(view):
    image = view.grab().toImage()
    return bytes(image.constBits())


def _model(view):
    model = QStandardItemModel(3, 3, view)
    for row in range(model.rowCount()):
        for column in range(model.columnCount()):
            model.setData(model.index(row, column), f"Field {row}:{column}")
    view.setModel(model)
    view.resize(390, 180)
    view.show()
    return model


@pytest.mark.parametrize("dpr", [1, 1.5, 2])
@pytest.mark.parametrize("change", [
    "display", "numeric", "unicode", "trailing space", "elide", "foreground", "background",
    "font", "features", "capitalization", "decoration", "alignment", "rtl", "palette",
    "sheet", "checked", "selection", "grid alpha", "column width",
])
def test_item_pixels_match_general_path(dpr, change):
    with offscreen(dpr) as app:
        view = QTableView()
        model = _model(view)
        index = model.index(1, 1)
        view.setFocus()
        app.processEvents()
        base = _pixels(view)

        if change == "display":
            model.setData(index, "NEW", Qt.DisplayRole)
        elif change == "numeric":
            model.setData(index, 98154, Qt.DisplayRole)
        elif change == "unicode":
            model.setData(index, "日本語 한국어", Qt.DisplayRole)
        elif change == "trailing space":
            model.setData(index, "Left      ", Qt.DisplayRole)
        elif change == "elide":
            model.setData(index, "More text than fits inside one cell", Qt.DisplayRole)
        elif change == "foreground":
            model.setData(index, QBrush(QColor("#df1060")), Qt.ForegroundRole)
        elif change == "background":
            model.setData(index, QColor("#f0c060"), Qt.BackgroundRole)
        elif change in {"font", "features", "capitalization", "decoration"}:
            font = QFont("DejaVu Sans")
            font.setPointSize(15)
            if change == "features":
                font.setKerning(False)
                font.setLetterSpacing(QFont.AbsoluteSpacing, 1.25)
            elif change == "capitalization":
                font.setCapitalization(QFont.AllUppercase)
            elif change == "decoration":
                font.setUnderline(True)
            model.setData(index, font, Qt.FontRole)
        elif change == "alignment":
            model.setData(index, Qt.AlignRight | Qt.AlignBottom, Qt.TextAlignmentRole)
        elif change == "rtl":
            view.setLayoutDirection(Qt.RightToLeft)
        elif change == "palette":
            palette = kestrelDarkPalette()
            palette.setColor(QPalette.Text, QColor("#f2aa47"))
            view.setPalette(palette)
        elif change == "sheet":
            view.setStyleSheet("QTableView::item { color: #d24855; padding-left: 6px; }")
        elif change == "checked":
            model.setData(index, Qt.Checked, Qt.CheckStateRole)
        elif change == "selection":
            view.setCurrentIndex(index)
        elif change == "grid alpha":
            view.setStyleSheet("QTableView { gridline-color: rgba(40, 80, 100, 90); }")
        elif change == "column width":
            view.setColumnWidth(1, 140)

        app.processEvents()
        cached = _pixels(view)
        assert cached != base
        app.setStyle(_ReferenceStyle())
        app.processEvents()
        assert _pixels(view) == cached


@pytest.mark.parametrize("locale", ["en-US", "ja-JP", "zh-Hant-TW", "ar-EG"])
def test_locale_is_in_item_shaping_cache_key(locale):
    previous = defaultLocale()
    try:
        setDefaultLocale("und")
        with offscreen() as app:
            view = QTableView()
            _model(view)
            app.processEvents()
            base = _pixels(view)
            before = _item_ink.cache_info().misses
            setDefaultLocale(locale)
            cached = _pixels(view)
            assert cached
            assert _item_ink.cache_info().misses > before
            app.setStyle(_ReferenceStyle())
            assert _pixels(view) == cached
            setDefaultLocale("und")
            assert _pixels(view) == base
    finally:
        setDefaultLocale(previous)


@pytest.mark.parametrize("dpr", [1, 2])
def test_running_table_uses_registered_face_and_reverts_on_removal(dpr):
    path = Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
    if not path.exists():
        pytest.skip("requires an installed DejaVu Sans Mono fixture")
    with offscreen(dpr) as app:
        font = QFont("DejaVu Sans Mono")
        resolver = FontResolver()
        old_id = resolver.primary(font._spec()).uniqueID()
        view = QTableView()
        view.setFont(font)
        _model(view)
        app.processEvents()
        baseline = _pixels(view)
        before = _item_ink.cache_info().misses
        font_id = QFontDatabase.addApplicationFontFromData(path.read_bytes())
        assert font_id >= 0
        try:
            assert resolver.primary(font._spec()).uniqueID() != old_id
            registered = _pixels(view)
            assert _item_ink.cache_info().misses > before
            app.setStyle(_ReferenceStyle())
            assert _pixels(view) == registered
        finally:
            assert QFontDatabase.removeApplicationFont(font_id)
        app.setStyle(KestrelStyle())
        assert resolver.primary(font._spec()).uniqueID() == old_id
        assert _pixels(view) == baseline


def test_header_paint_section_instance_override_is_used():
    with offscreen() as app:
        view = QTableView()
        header = view.horizontalHeader()
        original = header.paintSection
        sections = []

        def paint_section(painter, rect, logical_index):
            sections.append(logical_index)
            original(painter, rect, logical_index)

        header.paintSection = paint_section
        _model(view)
        app.processEvents()
        assert set(sections) == {0, 1, 2}
