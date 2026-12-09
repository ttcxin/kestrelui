# Custom painting

Override `paintEvent` when a widget needs to draw its own content. Build
the drawing from the current widget dimensions so it can be repainted at
any requested size. Use palette roles to let the drawing follow the
application theme.

```python
from kiteui.QtCore import QRectF
from kiteui.QtGui import QPainter, QPalette
from kiteui.QtWidgets import QApplication, QWidget


class ProgressCard(QWidget):
    def __init__(self):
        super().__init__()
        self._fraction = 0.0

    def set_fraction(self, fraction):
        self._fraction = min(1.0, max(0.0, fraction))
        self.update()

    def paintEvent(self, event):
        palette = self.palette()
        x, y = 16, 48
        width = max(0, self.width() - 32)
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), palette.color(QPalette.Window))
            painter.setPen(palette.color(QPalette.WindowText))
            painter.drawText(16, 32, f"Upload {self._fraction:.0%}")
            painter.fillRect(QRectF(x, y, width, 6), palette.color(QPalette.Mid))
            painter.fillRect(
                QRectF(x, y, width * self._fraction, 6),
                palette.color(QPalette.Highlight),
            )


app = QApplication([])
card = ProgressCard()
card.setWindowTitle("Upload progress")
card.resize(320, 88)
card.set_fraction(0.65)
card.show()
app.exec()
```

`update()` schedules a repaint. The next paint event reads the current
fraction, so several quick changes can share one repaint. Coordinates are
logical pixels. KiteUI scales the painter for the target device.

Next, [collect preferences in a dialog](05-dialogs-and-settings.md).
