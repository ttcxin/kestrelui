# Styling with palettes and fonts

Build a work-log panel with a large heading and a switch between light and dark palettes.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Create an appearance panel

Start with the application default palette and build a small panel to preview changes.

```python
from kestrelui.QtGui import QColor, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QApplication, QCheckBox, QLabel, QLineEdit, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Appearance")
layout = QVBoxLayout(window)
```

## Change the heading font

Copy the label's current font and modify only its size and weight. Other widgets retain the application default.

```python
heading = QLabel("Work log")
font = heading.font()
font.setBold(True)
font.setPointSize(16)
heading.setFont(font)
layout.addWidget(heading)
```

## Add a palette preview

Use a text field to preview how the palette affects editable text and selection, then add a switch.

```python
note = QLineEdit("Inspect sample selection")
note.setAccessibleName("Sample note")
layout.addWidget(note)
dark = QCheckBox("Dark palette")
layout.addWidget(dark)
```

## Switch the application palette

Start from Kestrel's complete light or dark palette to keep background and foreground roles paired. Change the dark selection accent through the Highlight role.

```python
def apply_palette(enabled):
    palette = kestrelDarkPalette() if enabled else kestrelLightPalette()
    if enabled:
        palette.setColor(QPalette.Highlight, QColor("#76A0FF"))
    app.setPalette(palette)


dark.toggled.connect(apply_palette)
dark.setChecked(True)
```

## Check both palettes

Toggle the checkbox and select text in each palette. Compare heading contrast, editable text and the keyboard focus cue.

```python
window.resize(320, 142)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtGui import QColor, QPalette, kestrelDarkPalette, kestrelLightPalette
from kestrelui.QtWidgets import QApplication, QCheckBox, QLabel, QLineEdit, QVBoxLayout, QWidget

app = QApplication([])
window = QWidget()
window.setWindowTitle("Appearance")
layout = QVBoxLayout(window)

heading = QLabel("Work log")
font = heading.font()
font.setBold(True)
font.setPointSize(16)
heading.setFont(font)
layout.addWidget(heading)

note = QLineEdit("Inspect sample selection")
note.setAccessibleName("Sample note")
layout.addWidget(note)
dark = QCheckBox("Dark palette")
layout.addWidget(dark)

def apply_palette(enabled):
    palette = kestrelDarkPalette() if enabled else kestrelLightPalette()
    if enabled:
        palette.setColor(QPalette.Highlight, QColor("#76A0FF"))
    app.setPalette(palette)


dark.toggled.connect(apply_palette)
dark.setChecked(True)

window.resize(320, 142)
window.show()
app.exec()
```

See the [Kestrel style guide](../STYLE.md) for roles and metrics. Continue with [Port a PyQt5 app](07-porting-pyqt5.md) or apply [style sheets](09-style-sheets.md) to individual controls.
