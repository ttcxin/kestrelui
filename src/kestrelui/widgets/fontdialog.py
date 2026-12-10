"""Kestrel chooser for installed fonts, styles and point sizes."""

from enum import IntFlag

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
        self.setWindowTitle("Choose Font")
        self._current = QFont()
        self._selected = QFont()
        self._initial = QFont(initial if initial is not None else self.font())
        self._updating = False
        self._options = self.FontDialogOption(0)
        self._installed_families = QFontDatabase.families()
        self._all_families = self._installed_families
        layout = QVBoxLayout(self)
        lists = QHBoxLayout()
        layout.addLayout(lists, 1)
        self._filter = QLineEdit(self)
        self._filter.setObjectName("familyFilter")
        self._filter.setPlaceholderText("Filter families")
        self._family = self._make_list(lists, "Font &family", "familyList", self._filter, 2)
        self._style = self._make_list(lists, "Font &style", "styleList", None, 1)
        self._size = QSpinBox(self)
        self._size.setObjectName("sizeSpinBox")
        self._size.setRange(1, 512)
        self._size_list = self._make_list(lists, "&Size", "sizeList", self._size, 0)
        self._size_list.setFixedWidth(88)
        self._size_list.addItems([str(size) for size in self._sizes])

        self._preview = QLineEdit("Sphinx of black quartz, judge my vow.", self)
        self._preview.setObjectName("fontPreview")
        self._preview.setMinimumHeight(52)
        self._preview.setReadOnly(True)
        layout.addWidget(self._preview)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.Ok).setDefault(True)
        layout.addWidget(buttons)
        self._buttons = buttons

        self._filter.textChanged.connect(self._filter_families)
        self._filter.returnPressed.connect(self.accept)
        self._family.currentTextChanged.connect(self._family_changed)
        self._style.currentTextChanged.connect(lambda _: self._update_font())
        self._size.valueChanged.connect(self._size_changed)
        self._size_list.currentTextChanged.connect(self._choose_size)
        self._size.lineEdit().returnPressed.connect(self.accept)
        self.setCurrentFont(self._initial)
        self.resize(530, 350)

    def options(self):
        """Return the current font dialog options."""
        return self._options

    def setOptions(self, options):
        """Update the button visibility and family filters."""
        options = self.FontDialogOption(options)
        changed = self._options ^ options
        self._options = options
        if changed & self.NoButtons:
            self._buttons.setVisible(not self.testOption(self.NoButtons))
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
        self.setOptions(self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether the given option is enabled."""
        return bool(self._options & option)

    def _make_list(self, layout, text, name, editor, stretch):
        column = QVBoxLayout()
        layout.addLayout(column, stretch)
        label = QLabel(text, self)
        view = QListWidget(self)
        view.setObjectName(name)
        view.setEditTriggers(view.NoEditTriggers)
        label.setBuddy(editor if editor is not None else view)
        column.addWidget(label)
        if editor is not None:
            column.addWidget(editor)
        else:
            column.addSpacing(32)
        column.addWidget(view, 1)
        return view

    @staticmethod
    def _select(view, text):
        row = next((row for row in range(view.count()) if view.item(row).text() == text), -1)
        view.setCurrentRow(row)
        if row >= 0:
            view.scrollTo(view.currentIndex())

    def _replace_families(self, families, current):
        old = self._family.blockSignals(True)
        self._family.clear()
        self._family.addItems(families)
        self._select(self._family, current if current in families else families[0] if families else "")
        self._family.blockSignals(old)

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
        old = self._style.blockSignals(True)
        self._style.clear()
        self._style.addItems(styles)
        self._select(self._style, preferred)
        self._style.blockSignals(old)

    def _family_changed(self, family):
        if not family or self._updating:
            return
        self._set_styles(family, self._current)
        self._update_font()

    def _choose_size(self, size):
        if size:
            self._size.setValue(int(size))

    def _size_changed(self, size):
        old = self._size_list.blockSignals(True)
        self._select(self._size_list, str(size))
        self._size_list.blockSignals(old)
        self._update_font()

    def _update_font(self):
        family, style = self._family.currentItem(), self._style.currentItem()
        if self._updating or family is None or style is None:
            return
        font = QFont(self._initial)
        font.setFamily(family.text())
        font.setPointSize(self._size.value())
        font.setWeight(_weight(style.text()))
        font.setStyle(_slant(style.text()))
        self._preview.setFont(font)
        if font != self._current:
            self._current = font
            self.currentFontChanged.emit(QFont(font))

    def setCurrentFont(self, font):
        """Select a family, the closest installed style, and a point size."""
        self._updating = True
        font = QFont(font)
        self._initial = font
        if self._filter.text():
            old = self._filter.blockSignals(True)
            self._filter.clear()
            self._filter.blockSignals(old)
        family = font.family()
        families = self._all_families if self._installed_families else [family]
        self._replace_families(families, family)
        item = self._family.currentItem()
        if item is not None:
            self._set_styles(item.text(), font)
        point_size = font.pointSize()
        if point_size <= 0:
            point_size = round(font.pixelSize() * .75) if font.pixelSize() > 0 else 10
        self._size.setValue(max(1, point_size))
        self._size_changed(self._size.value())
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
        self._filter.setFocus()

    def accept(self):
        """Commit the point size and finish with the preview font."""
        if self._family.currentItem() is None:
            return
        self._size.interpretText()
        self._selected = self.currentFont()
        self.fontSelected.emit(self.selectedFont())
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
