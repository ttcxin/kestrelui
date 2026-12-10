"""Kestrel chooser for installed fonts, styles and point sizes."""

from enum import IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import Qt, Signal
from kestrelui.gui import QFont, QFontDatabase

from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QHBoxLayout, QVBoxLayout
from .lineedit import QLineEdit
from .listwidget import QListWidget
from .spinbox import QSpinBox
from .widget import QWidget


def _weight(style):
    name = style.casefold().replace("-", " ")
    for text, value in (("extra light", QFont.ExtraLight), ("ultralight", QFont.ExtraLight),
                        ("extra bold", QFont.ExtraBold), ("ultrabold", QFont.ExtraBold),
                        ("semi bold", QFont.DemiBold), ("semibold", QFont.DemiBold),
                        ("demibold", QFont.DemiBold), ("black", QFont.Black), ("heavy", QFont.Black),
                        ("thin", QFont.Thin), ("light", QFont.Light), ("medium", QFont.Medium),
                        ("bold", QFont.Bold)):
        if text in name:
            return value
    return QFont.Normal


def _slant(style):
    name = style.casefold()
    return QFont.StyleItalic if "italic" in name else QFont.StyleOblique if "oblique" in name else QFont.StyleNormal


class QFontDialog(QDialog):
    """Choose an installed family, a style and a point size."""

    class FontDialogOption(IntFlag):
        """Configure dialog buttons and available families."""

        NoButtons = 0x01
        DontUseNativeDialog = 0x02
        ScalableFonts = 0x04
        NonScalableFonts = 0x08
        MonospacedFonts = 0x10
        ProportionalFonts = 0x20

    FontDialogOptions = FontDialogOption
    locals().update(FontDialogOption.__members__)

    currentFontChanged = Signal(QFont)
    fontSelected = Signal(QFont)
    _sizes = (6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 32, 36, 48, 72)

    def __init__(self, initial=None, parent=None):
        if isinstance(initial, QWidget):
            parent, initial = initial, None
        super().__init__(parent)
        type(self).setWindowTitle(self, "Choose Font")
        self._current = QFont()
        self._selected = QFont()
        self._initial = QFont(initial if initial is not None else type(self).font(self))
        self._updating = False
        self._options = self.FontDialogOption(0)
        self._installed_families = QFontDatabase.families()
        self._all_families = self._installed_families
        layout = QVBoxLayout(self)
        lists = QHBoxLayout()
        type(layout).addLayout(layout, lists, 1)
        self._filter = QLineEdit(self)
        type(self._filter).setObjectName(self._filter, "familyFilter")
        type(self._filter).setPlaceholderText(self._filter, "Filter families")
        self._family = self._make_list(lists, "Font &family", "familyList", self._filter, 2)
        self._style = self._make_list(lists, "Font &style", "styleList", None, 1)
        self._size = QSpinBox(self)
        type(self._size).setObjectName(self._size, "sizeSpinBox")
        type(self._size).setRange(self._size, 1, 512)
        self._size_list = self._make_list(lists, "&Size", "sizeList", self._size, 0)
        type(self._size_list).setFixedWidth(self._size_list, 88)
        type(self._size_list).addItems(self._size_list, [str(size) for size in self._sizes])

        self._preview = QLineEdit("Sphinx of black quartz, judge my vow.", self)
        type(self._preview).setObjectName(self._preview, "fontPreview")
        type(self._preview).setMinimumHeight(self._preview, 52)
        type(self._preview).setReadOnly(self._preview, True)
        type(layout).addWidget(layout, self._preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        _signal(buttons, "accepted").connect(_virtual(self, "accept"))
        _signal(buttons, "rejected").connect(_virtual(self, "reject"))
        _class_method(type(buttons).button(buttons, QDialogButtonBox.Ok), "setDefault")(True)
        type(layout).addWidget(layout, buttons)
        self._buttons = buttons

        _signal(self._filter, "textChanged").connect(self._filter_families)
        _signal(self._filter, "returnPressed").connect(_virtual(self, "accept"))
        _signal(self._family, "currentTextChanged").connect(self._family_changed)
        _signal(self._style, "currentTextChanged").connect(lambda _: self._update_font())
        _signal(self._size, "valueChanged").connect(self._size_changed)
        _signal(self._size_list, "currentTextChanged").connect(self._choose_size)
        _signal(type(self._size).lineEdit(self._size), "returnPressed").connect(_virtual(self, "accept"))
        type(self).setCurrentFont(self, self._initial)
        type(self).resize(self, 530, 350)

    def options(self):
        """Return the current font dialog options."""
        return self._options

    def setOptions(self, options):
        """Update the button visibility and family filters."""
        options = self.FontDialogOption(options)
        changed = self._options ^ options
        self._options = options
        if changed & self.NoButtons:
            self._buttons.setVisible(not type(self).testOption(self, self.NoButtons))
        filters = (self.ScalableFonts | self.NonScalableFonts |
                   self.MonospacedFonts | self.ProportionalFonts)
        if changed & filters:
            self._all_families = [
                family for family in self._installed_families
                if self._accept_family(family, self.ScalableFonts, self.NonScalableFonts, QFontDatabase.isScalable)
                and self._accept_family(family, self.MonospacedFonts, self.ProportionalFonts, QFontDatabase.isFixedPitch)
            ]
            self._filter_families(self._filter.text())

    def _accept_family(self, family, matching, other, predicate):
        mode = self._options & (matching | other)
        return mode not in (matching, other) or predicate(family) == (mode == matching)

    def setOption(self, option, on=True):
        """Set or clear an individual font dialog option."""
        type(self).setOptions(self, self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether the given option is enabled."""
        return bool(self._options & option)

    def _make_list(self, layout, text, name, editor, stretch):
        column = QVBoxLayout()
        type(layout).addLayout(layout, column, stretch)
        label = QLabel(text, self)
        view = QListWidget(self)
        type(view).setObjectName(view, name)
        type(view).setEditTriggers(view, view.NoEditTriggers)
        type(label).setBuddy(label, editor if editor is not None else view)
        type(column).addWidget(column, label)
        if editor is not None:
            type(column).addWidget(column, editor)
        else:
            type(column).addSpacing(column, 32)
        type(column).addWidget(column, view, 1)
        return view

    @staticmethod
    def _select(view, text):
        row = next((row for row in range(type(view).count(view)) if _class_method(type(view).item(view, row), "text")() == text), -1)
        type(view).setCurrentRow(view, row)
        if row >= 0:
            _virtual(view, "scrollTo")(type(view).currentIndex(view))

    def _replace_families(self, families, current):
        old = type(self._family).blockSignals(self._family, True)
        type(self._family).clear(self._family)
        type(self._family).addItems(self._family, families)
        self._select(self._family, current if current in families else families[0] if families else "")
        type(self._family).blockSignals(self._family, old)

    def _filter_families(self, text):
        families = [name for name in self._all_families if text.casefold() in name.casefold()]
        self._replace_families(families, self._current.family())
        item = self._family.currentItem()
        if item is not None:
            self._family_changed(item.text())
        else:
            self._style.clear()

    def _set_styles(self, family, reference):
        styles = QFontDatabase.styles(family) or ["Regular"]
        preferred = min(styles, key=lambda name: (
            _slant(name) != reference.style(), abs(_weight(name) - reference.weight()),
            name.casefold() not in ("regular", "normal", "book", "roman")))
        old = type(self._style).blockSignals(self._style, True)
        type(self._style).clear(self._style)
        type(self._style).addItems(self._style, styles)
        self._select(self._style, preferred)
        type(self._style).blockSignals(self._style, old)

    def _family_changed(self, family):
        if not family or self._updating:
            return
        self._set_styles(family, self._current)
        self._update_font()

    def _choose_size(self, size):
        if size:
            self._size.setValue(int(size))

    def _size_changed(self, size):
        old = type(self._size_list).blockSignals(self._size_list, True)
        self._select(self._size_list, str(size))
        type(self._size_list).blockSignals(self._size_list, old)
        self._update_font()

    def _update_font(self):
        family, style = type(self._family).currentItem(self._family), type(self._style).currentItem(self._style)
        if self._updating or family is None or style is None:
            return
        font = QFont(self._initial)
        font.setFamily(type(family).text(family))
        font.setPointSize(type(self._size).value(self._size))
        font.setWeight(_weight(type(style).text(style)))
        font.setStyle(_slant(type(style).text(style)))
        type(self._preview).setFont(self._preview, font)
        if font != self._current:
            self._current = font
            _signal(self, "currentFontChanged").emit(QFont(font))

    def setCurrentFont(self, font):
        """Select a family, the closest installed style, and a point size."""
        self._updating = True
        font = QFont(font)
        self._initial = font
        if type(self._filter).text(self._filter):
            old = self._filter.blockSignals(True)
            self._filter.clear()
            self._filter.blockSignals(old)
        family = font.family()
        families = self._all_families if self._installed_families else [family]
        self._replace_families(families, family)
        item = type(self._family).currentItem(self._family)
        if item is not None:
            self._set_styles(type(item).text(item), font)
        point_size = font.pointSize()
        if point_size <= 0:
            point_size = round(font.pixelSize() * .75) if font.pixelSize() > 0 else 10
        type(self._size).setValue(self._size, max(1, point_size))
        self._size_changed(type(self._size).value(self._size))
        self._updating = False
        self._update_font()

    def currentFont(self):
        """Return the font used in the preview."""
        return QFont(self._current)

    def selectedFont(self):
        """Return the accepted font."""
        return QFont(self._selected)

    def showEvent(self, event):
        """Focus the family filter on opening."""
        super().showEvent(event)
        type(self._filter).setFocus(self._filter)

    def accept(self):
        """Commit the point size and finish with the preview font."""
        if self._family.currentItem() is None:
            return
        self._size.interpretText()
        self._selected = type(self).currentFont(self)
        _signal(self, "fontSelected").emit(type(self).selectedFont(self))
        super().accept()

    @classmethod
    def getFont(cls, initial=None, parent=None, title=""):
        """Return the chosen font and a success flag, preserving initial on cancel."""
        if isinstance(initial, QWidget):
            parent, initial = initial, None
        dialog = cls(initial, parent)
        original = QFont(dialog._initial)
        if title:
            dialog.setWindowTitle(title)
        try:
            if dialog.exec_() == dialog.Accepted:
                return dialog.selectedFont(), True
            return original, False
        finally:
            dialog.deleteLater()
