"""Font family picker using the virtualized combo popup."""

from enum import IntFlag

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
        self.setEditable(True)
        self.setInsertPolicy(self.NoInsert)
        self.setSizeAdjustPolicy(self.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(20)
        self.currentTextChanged.connect(self._family_changed)
        self._populate()

    def _populate(self):
        previous = self.currentFont()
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
        blocked = self.blockSignals(True)
        try:
            self.clear()
            self.addItems(families)
            index = self.findText(previous.family())
            if index >= 0:
                self.setCurrentIndex(index)
            self._current_font = previous
        finally:
            self.blockSignals(blocked)
        self._family_changed(self.currentText())

    def itemData(self, index, role=Qt.UserRole):
        """Return the requested role, using a lazy preview font for the font role."""
        data = super().itemData(index, role)
        if role == Qt.FontRole and data is None and 0 <= index < self.count():
            font = self.font()
            font.setFamily(self.itemText(index))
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
        index = self.findText(font.family())
        if index < 0 and self.count():
            index = max(0, self.currentIndex())
        if index >= 0:
            font.setFamily(self.itemText(index))
        old = self._current_font
        self._current_font = font
        self.setCurrentIndex(index)
        if self._current_font != old:
            self.currentFontChanged.emit(self.currentFont())

    def _family_changed(self, family):
        if family != self._current_font.family():
            self._current_font.setFamily(family)
            self.currentFontChanged.emit(self.currentFont())
