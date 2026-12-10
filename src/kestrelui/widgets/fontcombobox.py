"""Font family picker using the virtualized combo popup."""

from enum import IntFlag

from kestrelui.core._dispatch import _signal
from kestrelui.core import Qt, Signal
from kestrelui.gui import QFont, QFontDatabase

from ._buttons_properties import _ButtonProperties as _WidgetProperties
from .combobox import QComboBox


class QFontComboBox(_WidgetProperties, QComboBox):
    """Select installed fonts and preview each visible row in its own family."""

    _property_readers = {"currentFont": None, "fontFilters": None, "writingSystem": None}

    class FontFilter(IntFlag):
        """Restrict the selectable families by scalability and spacing."""
        AllFonts = 0
        ScalableFonts = 1
        NonScalableFonts = 2
        MonospacedFonts = 4
        ProportionalFonts = 8

    FontFilters = FontFilter
    AllFonts, ScalableFonts, NonScalableFonts, MonospacedFonts, ProportionalFonts = (
        FontFilter.AllFonts, FontFilter.ScalableFonts, FontFilter.NonScalableFonts,
        FontFilter.MonospacedFonts, FontFilter.ProportionalFonts,
    )
    currentFontChanged = Signal(QFont)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._writing_system = QFontDatabase.Any
        self._filters = self.AllFonts
        self._current_font = QFont()
        type(self).setEditable(self, True)
        type(self).setInsertPolicy(self, self.NoInsert)
        type(self).setSizeAdjustPolicy(self, self.AdjustToMinimumContentsLengthWithIcon)
        type(self).setMinimumContentsLength(self, 20)
        _signal(self, "currentTextChanged").connect(self._family_changed)
        self._populate()

    def _populate(self):
        previous = type(self).currentFont(self)
        families = QFontDatabase.families() if self._writing_system == QFontDatabase.Any else (
            QFontDatabase.families(self._writing_system))
        scaling = self._filters & (self.ScalableFonts | self.NonScalableFonts)
        spacing = self._filters & (self.MonospacedFonts | self.ProportionalFonts)
        if scaling in (self.ScalableFonts, self.NonScalableFonts):
            families = [name for name in families
                        if QFontDatabase.isScalable(name) == (scaling == self.ScalableFonts)]
        if spacing in (self.MonospacedFonts, self.ProportionalFonts):
            families = [name for name in families
                        if QFontDatabase.isFixedPitch(name) == (spacing == self.MonospacedFonts)]
        blocked = type(self).blockSignals(self, True)
        try:
            type(self).clear(self)
            type(self).addItems(self, families)
            index = type(self).findText(self, previous.family())
            if index >= 0:
                type(self).setCurrentIndex(self, index)
            self._current_font = previous
        finally:
            type(self).blockSignals(self, blocked)
        self._family_changed(type(self).currentText(self))

    def itemData(self, index, role=Qt.UserRole):
        """Return the requested role, using a lazy preview font for the font role."""
        data = super().itemData(index, role)
        if role == Qt.FontRole and data is None and 0 <= index < type(self).count(self):
            font = type(self).font(self)
            font.setFamily(type(self).itemText(self, index))
            return font
        return data

    def writingSystem(self):
        """Return the selected writing-system filter."""
        return self._writing_system

    def setWritingSystem(self, writingSystem):
        """Restrict available families to a writing system."""
        system = QFontDatabase.WritingSystem(writingSystem)
        if system != self._writing_system:
            self._writing_system = system
            self._populate()

    def fontFilters(self):
        """Return the active family filters."""
        return self._filters

    def setFontFilters(self, filters):
        """Choose filters for font scalability and pitch."""
        filters = self.FontFilters(filters)
        if filters != self._filters:
            self._filters = filters
            self._populate()

    def currentFont(self):
        """Return the selected font, including its programmatically set attributes."""
        return QFont(self._current_font)

    def setCurrentFont(self, font):
        """Select the nearest available family and store the font's other attributes."""
        font = QFont(font)
        index = type(self).findText(self, font.family())
        if index < 0 and type(self).count(self):
            index = max(0, type(self).currentIndex(self))
        if index >= 0:
            font.setFamily(type(self).itemText(self, index))
        old = self._current_font
        self._current_font = font
        type(self).setCurrentIndex(self, index)
        if self._current_font != old:
            _signal(self, "currentFontChanged").emit(type(self).currentFont(self))

    def _family_changed(self, family):
        if family != self._current_font.family():
            self._current_font.setFamily(family)
            _signal(self, "currentFontChanged").emit(type(self).currentFont(self))
