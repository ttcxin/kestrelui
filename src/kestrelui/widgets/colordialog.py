"""Kestrel HSV and RGBA colour chooser."""

from enum import IntFlag

from kestrelui.core._dispatch import _class_method, _signal, _virtual
from kestrelui.core import Qt, Signal
from kestrelui.gui import QColor, QPainter

from .dialog import QDialog
from .dialogbuttonbox import QDialogButtonBox
from .label import QLabel
from .layout import QGridLayout, QHBoxLayout, QVBoxLayout
from .lineedit import QLineEdit
from .pushbutton import QPushButton
from .slider import QSlider
from .spinbox import QSpinBox
from .style import QStyle, QStyleOption
from .style.kestrel._extras import PE_ColorSquare, PE_ColorSwatch
from .widget import QWidget


class _ColorSquare(QWidget):
    changed = Signal(int, int)

    def __init__(self, parent):
        super().__init__(parent)
        self.hue, self.saturation, self.value = 0, 0, 0
        type(self).setMinimumSize(self, 240, 152)
        type(self).setFocusPolicy(self, Qt.StrongFocus)
        type(self).setObjectName(self, "colorSquare")

    def paintEvent(self, event):
        option = QStyleOption()
        option.initFrom(self)
        option.hsv = self.hue, self.saturation, self.value
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(PE_ColorSquare, option, painter, self)

    def _pick(self, pos):
        saturation = min(255, max(0, round(pos.x() * 255 / max(1, type(self).width(self) - 1))))
        value = 255 - min(255, max(0, round(pos.y() * 255 / max(1, type(self).height(self) - 1))))
        _signal(self, "changed").emit(saturation, value)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pick(event.pos())
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self._pick(event.pos())
            event.accept()
        else:
            event.ignore()

    def keyPressEvent(self, event):
        delta = {Qt.Key_Left: (-5, 0), Qt.Key_Right: (5, 0), Qt.Key_Up: (0, 5), Qt.Key_Down: (0, -5)}
        if event.key() not in delta:
            super().keyPressEvent(event)
            return
        ds, dv = delta[event.key()]
        _signal(self, "changed").emit(min(255, max(0, self.saturation + ds)), min(255, max(0, self.value + dv)))
        event.accept()


class _Swatch(QPushButton):
    def __init__(self, parent, interactive=True):
        super().__init__(parent)
        self.color = QColor()
        type(self).setFixedSize(self, 28, 28)
        type(self).setAutoDefault(self, False)
        if not interactive:
            type(self).setFocusPolicy(self, Qt.NoFocus)
            type(self).setAttribute(self, Qt.WA_TransparentForMouseEvents)

    def setColor(self, color):
        self.color = QColor(color)
        form = QColor.HexRgb if color.alpha() == 255 else QColor.HexArgb
        type(self).setToolTip(self, color.name(form) if color.isValid() else "Empty")
        self._request_update()

    def paintEvent(self, event):
        option = QStyleOption()
        option.initFrom(self)
        option.color = self.color
        if type(self).isDown(self):
            option.state |= QStyle.State_Sunken
        with QPainter(self) as painter:
            _virtual(type(self).style(self), "drawPrimitive")(PE_ColorSwatch, option, painter, self)


class _ColorSlider(QSlider):
    def __init__(self, parent, track):
        super().__init__(Qt.Horizontal, parent)
        self._track = track
        self.trackColor = QColor()

    def initStyleOption(self, option):
        """Describe the colour track alongside the normal slider handle."""
        super().initStyleOption(option)
        option.colorTrack = self._track
        option.trackColor = self.trackColor


class QColorDialog(QDialog):
    """Choose a colour using HSV controls, the hex field, or swatches."""

    class ColorDialogOption(IntFlag):
        """Show the alpha controls or customize dialog acceptance."""

        ShowAlphaChannel = 1
        NoButtons = 2
        DontUseNativeDialog = 4

    ColorDialogOptions = ColorDialogOption
    ShowAlphaChannel, NoButtons, DontUseNativeDialog = ColorDialogOption

    currentColorChanged = Signal(QColor)
    colorSelected = Signal(QColor)

    _custom = [QColor() for _ in range(8)]
    _basic_colors = (
        ("#242331", "#da3446", "#e88b27", "#d8b51d", "#34a853", "#18a69d", "#287ce0", "#9b4bda"),
        ("#ffffff", "#f7bcc3", "#fad8b2", "#f6e8a9", "#bde9c7", "#b4e9e5", "#bfdaf8", "#e1c8f5"),
    )

    def __init__(self, initial=None, parent=None):
        if isinstance(initial, QWidget):
            parent, initial = initial, None
        super().__init__(parent)
        type(self).setWindowTitle(self, "Choose Colour")
        self._options = self.ColorDialogOption(0)
        self._selected = QColor()
        self._color = QColor()
        initial = QColor("white") if initial is None else QColor(initial)
        self._initial = initial if initial.isValid() else QColor("white")
        self._custom_row = 0
        self._hue_value = 0
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        type(layout).addLayout(layout, top, 1)
        controls = QVBoxLayout()
        type(top).addLayout(top, controls, 1)
        self._square = _ColorSquare(self)
        _signal(self._square, "changed").connect(self._square_changed)
        type(controls).addWidget(controls, self._square, 1)
        self._hue = _ColorSlider(self, "hue")
        type(self._hue).setObjectName(self._hue, "hueSlider")
        type(self._hue).setRange(self._hue, 0, 359)
        _signal(self._hue, "valueChanged").connect(self._hue_changed)
        tracks = QGridLayout()
        type(tracks).setColumnStretch(tracks, 1, 1)
        type(controls).addLayout(controls, tracks)
        self._add_field(tracks, 0, "&Hue", self._hue)
        self._alpha = _ColorSlider(self, "alpha")
        type(self._alpha).setObjectName(self._alpha, "alphaSlider")
        type(self._alpha).setRange(self._alpha, 0, 255)
        _signal(self._alpha, "valueChanged").connect(lambda value: self._channels[3].setValue(value))
        self._alpha_label = self._add_field(tracks, 1, "&Opacity", self._alpha)

        fields = QGridLayout()
        type(top).addLayout(top, fields)
        self._hex = QLineEdit(self)
        type(self._hex).setObjectName(self._hex, "hexEdit")
        type(self._hex).setFixedWidth(self._hex, 116)
        type(self._hex).setMaxLength(self._hex, 9)
        _signal(self._hex, "textEdited").connect(self._hex_edited)
        _signal(self._hex, "returnPressed").connect(_virtual(self, "accept"))
        self._add_field(fields, 0, "He&x", self._hex)
        self._channels = []
        for row, title in enumerate(("&Red", "&Green", "&Blue", "&Alpha"), 1):
            spin = QSpinBox(self)
            type(spin).setObjectName(spin, title[1:].lower() + "SpinBox")
            type(spin).setRange(spin, 0, 255)
            _signal(spin, "valueChanged").connect(self._channels_changed)
            self._channels.append(spin)
            label = self._add_field(fields, row, title, spin)
            if row == 4:
                self._channel_alpha_label = label

        previews = QHBoxLayout()
        self._old = _Swatch(self, interactive=False)
        self._preview = _Swatch(self, interactive=False)
        type(self._old).setObjectName(self._old, "oldColorPreview")
        type(self._preview).setObjectName(self._preview, "currentColorPreview")
        type(self._old).setColor(self._old, self._initial)
        for text, swatch in (("Old", self._old), ("New", self._preview)):
            type(previews).addWidget(previews, QLabel(text, self))
            type(previews).addWidget(previews, swatch)
        type(fields).addLayout(fields, previews, 5, 0, 1, 2)
        type(fields).setRowStretch(fields, 6, 1)

        self._make_swatches(layout)
        self._buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, self)
        _signal(self._buttons, "accepted").connect(_virtual(self, "accept"))
        _signal(self._buttons, "rejected").connect(_virtual(self, "reject"))
        _class_method(type(self._buttons).button(self._buttons, QDialogButtonBox.Ok), "setDefault")(True)
        type(layout).addWidget(layout, self._buttons)
        type(self).setOptions(self, self._options)
        type(self).setCurrentColor(self, self._initial)
        type(self).resize(self, 490, 410)

    def _add_field(self, layout, row, title, widget):
        label = QLabel(title, self)
        type(label).setBuddy(label, widget)
        type(layout).addWidget(layout, label, row, 0)
        type(layout).addWidget(layout, widget, row, 1)
        return label

    def _make_swatches(self, layout):
        palette = QHBoxLayout()
        type(palette).addWidget(palette, QLabel("Basic colours", self))
        type(layout).addLayout(layout, palette)
        chips = QGridLayout()
        type(palette).addLayout(palette, chips)
        type(palette).addStretch(palette, 1)
        for row, colors in enumerate(self._basic_colors):
            for column, color in enumerate(colors):
                chip = _Swatch(self)
                type(chip).setObjectName(chip, f"basicColor{row * len(colors) + column}")
                type(chip).setColor(chip, QColor(color))
                _signal(chip, "clicked").connect(lambda checked, chip=chip: type(self).setCurrentColor(self, chip.color))
                type(chips).addWidget(chips, chip, row, column)
        custom = QHBoxLayout()
        type(custom).addWidget(custom, QLabel("Custom", self))
        self._custom_chips = []
        for color in self._custom:
            chip = _Swatch(self)
            type(chip).setColor(chip, color)
            _signal(chip, "clicked").connect(lambda checked, index=len(self._custom_chips): self._choose_custom(index))
            self._custom_chips.append(chip)
            type(custom).addWidget(custom, chip)
        type(custom).addStretch(custom, 1)
        add = QPushButton("Add current", self)
        type(add).setAutoDefault(add, False)
        _signal(add, "clicked").connect(self._store_custom)
        type(custom).addWidget(custom, add)
        type(layout).addLayout(layout, custom)

    def _choose_custom(self, index):
        self._custom_row = index
        color = self._custom_chips[index].color
        if color.isValid():
            type(self).setCurrentColor(self, color)

    def _store_custom(self, checked=False):
        index = self._custom_row
        self._custom[index] = type(self).currentColor(self)
        self._custom_chips[index].setColor(self._custom[index])
        self._custom_row = (index + 1) % len(self._custom)

    def _channels_changed(self, value):
        type(self).setCurrentColor(self, QColor(*(spin.value() for spin in self._channels)))

    def _hue_changed(self, hue):
        self._hue_value = hue
        self._square_changed(self._square.saturation, self._square.value)

    def _square_changed(self, saturation, value):
        self._set_color(QColor.fromHsv(self._hue_value, saturation, value, self._color.alpha()),
                        hue=self._hue_value)

    def _read_hex(self, text):
        digits = text.strip().removeprefix("#")
        if len(digits) == 6 or (len(digits) == 8 and type(self).testOption(self, self.ShowAlphaChannel)):
            return QColor("#" + digits)
        return QColor()

    def _hex_edited(self, text):
        color = self._read_hex(text)
        self._hex.setProperty("invalid", not color.isValid())
        if color.isValid():
            self._set_color(color, preserve_hex=True)

    def _format(self):
        return QColor.HexArgb if type(self).testOption(self, self.ShowAlphaChannel) else QColor.HexRgb

    def _set_color(self, color, *, preserve_hex=False, hue=None):
        if not color.isValid():
            return
        color = QColor(color)
        if not type(self).testOption(self, self.ShowAlphaChannel):
            color.setAlpha(255)
        before, self._color = self._color, color
        h, s, v, alpha = color.getHsv()
        if hue is not None:
            self._hue_value = hue
        elif h >= 0:
            self._hue_value = h
        self._square.hue, self._square.saturation, self._square.value = self._hue_value, s, v
        type(self._square).update(self._square)
        type(self._preview).setColor(self._preview, color)
        opaque = QColor(color)
        opaque.setAlpha(255)
        if opaque != self._alpha.trackColor:
            self._alpha.trackColor = opaque
            type(self._alpha).update(self._alpha)
        for control, value in zip((self._hue, self._alpha, *self._channels),
                                  (self._hue_value, alpha, *color.getRgb())):
            old = type(control).blockSignals(control, True)
            type(control).setValue(control, value)
            type(control).blockSignals(control, old)
        if not preserve_hex:
            type(self._hex).setText(self._hex, color.name(self._format()))
            type(self._hex).setProperty(self._hex, "invalid", False)
        if before != color:
            _signal(self, "currentColorChanged").emit(QColor(color))

    def currentColor(self):
        """Return the colour currently shown in the preview."""
        return QColor(self._color)

    def setCurrentColor(self, color):
        """Set the preview and synchronize the colour editors."""
        self._set_color(QColor(color))

    def selectedColor(self):
        """Return the accepted colour, or an invalid colour before acceptance."""
        return QColor(self._selected)

    def setOption(self, option, on=True):
        """Enable or disable a single option."""
        type(self).setOptions(self, self._options | option if on else self._options & ~option)

    def testOption(self, option):
        """Return whether an option is enabled."""
        return bool(self._options & option)

    def setOptions(self, options):
        """Set the alpha and button visibility options."""
        self._options = self.ColorDialogOption(options)
        alpha = type(self).testOption(self, self.ShowAlphaChannel)
        for widget in (self._alpha, self._alpha_label, self._channels[3], self._channel_alpha_label):
            _virtual(widget, "setVisible")(alpha)
        _virtual(self._buttons, "setVisible")(not type(self).testOption(self, self.NoButtons))
        self._set_color(self._color)

    def options(self):
        """Return the enabled dialog options."""
        return self._options

    def showEvent(self, event):
        """Focus and select the hex value for immediate replacement."""
        super().showEvent(event)
        self._selected = QColor()
        type(self._hex).setFocus(self._hex)
        type(self._hex).selectAll(self._hex)

    def accept(self):
        """Accept the current colour after validating any pending hex input."""
        if not self._read_hex(self._hex.text()).isValid():
            self._hex.setFocus()
            return
        for control in self._channels:
            control.interpretText()
        self._selected = type(self).currentColor(self)
        _signal(self, "colorSelected").emit(type(self).selectedColor(self))
        super().accept()

    @classmethod
    def getColor(cls, initial=None, parent=None, title="", options=ColorDialogOption(0)):
        """Return the chosen colour, or an invalid colour on cancellation."""
        dialog = cls(None, parent)
        if title:
            dialog.setWindowTitle(title)
        dialog.setOptions(options)
        if initial is not None and QColor(initial).isValid():
            dialog._old.setColor(QColor(initial))
            dialog.setCurrentColor(initial)
        try:
            return dialog.selectedColor() if dialog.exec_() == dialog.Accepted else QColor()
        finally:
            dialog.deleteLater()
