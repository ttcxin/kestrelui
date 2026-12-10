# Custom painting

Draw a small upload meter that uses the current palette and redraws when progress changes.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Import painting and layout types

QPainter handles painting on a widget. QRectF keeps fractional bar widths until the painter maps them to the device.

```python
from kestrelui.QtCore import QRectF, Qt
from kestrelui.QtGui import QPainter, QPalette
from kestrelui.QtWidgets import QApplication, QSlider, QVBoxLayout, QWidget
```

## Define the painted meter

Clamp progress to the valid range and call update to schedule a repaint. Compute the bar width inside paintEvent so resizing works at any DPR.

```python
class ProgressCard(QWidget):
    def __init__(self):
        super().__init__()
        self._fraction = 0.0
        self.setMinimumHeight(64)

    def set_fraction(self, fraction):
        self._fraction = min(1.0, max(0.0, fraction))
        self.update()

    def paintEvent(self, event):
        palette = self.palette()
        width = max(0, self.width() - 32)
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), palette.color(QPalette.Window))
            painter.setPen(palette.color(QPalette.WindowText))
            painter.drawText(16, 28, f"Upload {self._fraction:.0%}")
            painter.fillRect(QRectF(16, 40, width, 6), palette.color(QPalette.Mid))
            painter.fillRect(
                QRectF(16, 40, width * self._fraction, 6),
                palette.color(QPalette.Highlight),
            )
```

## Place the meter in a window

A plain container lays out the custom drawing and the interactive control. The paint region is local to the meter.

```python
app = QApplication([])
window = QWidget()
window.setWindowTitle("Upload progress")
layout = QVBoxLayout(window)
card = ProgressCard()
layout.addWidget(card)
```

## Drive progress from a slider

Map the integer range to a fraction. Quick changes can share one repaint because the meter reads the latest value when it draws.

```python
slider = QSlider(Qt.Horizontal)
slider.setRange(0, 100)
slider.setAccessibleName("Upload percentage")
slider.valueChanged.connect(lambda value: card.set_fraction(value / 100))
slider.setValue(65)
layout.addWidget(slider)
```

## Run and resize

Move the slider with the arrow keys and resize the window. The bar follows both the value and the available area.

```python
window.resize(320, 130)
window.show()
app.exec()
```

## Complete listing

```python
from kestrelui.QtCore import QRectF, Qt
from kestrelui.QtGui import QPainter, QPalette
from kestrelui.QtWidgets import QApplication, QSlider, QVBoxLayout, QWidget

class ProgressCard(QWidget):
    def __init__(self):
        super().__init__()
        self._fraction = 0.0
        self.setMinimumHeight(64)

    def set_fraction(self, fraction):
        self._fraction = min(1.0, max(0.0, fraction))
        self.update()

    def paintEvent(self, event):
        palette = self.palette()
        width = max(0, self.width() - 32)
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), palette.color(QPalette.Window))
            painter.setPen(palette.color(QPalette.WindowText))
            painter.drawText(16, 28, f"Upload {self._fraction:.0%}")
            painter.fillRect(QRectF(16, 40, width, 6), palette.color(QPalette.Mid))
            painter.fillRect(
                QRectF(16, 40, width * self._fraction, 6),
                palette.color(QPalette.Highlight),
            )

app = QApplication([])
window = QWidget()
window.setWindowTitle("Upload progress")
layout = QVBoxLayout(window)
card = ProgressCard()
layout.addWidget(card)

slider = QSlider(Qt.Horizontal)
slider.setRange(0, 100)
slider.setAccessibleName("Upload percentage")
slider.valueChanged.connect(lambda value: card.set_fraction(value / 100))
slider.setValue(65)
layout.addWidget(slider)

window.resize(320, 130)
window.show()
app.exec()
```

Continue with [Dialogs and settings](05-dialogs-and-settings.md).
