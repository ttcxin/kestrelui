# Styling with palettes, fonts and style sheets

A palette assigns colors to roles such as window text, input backgrounds
and selections. Use the bundled dark palette to start with a consistent
set of roles, then update the roles that matter to your app. You can also
set the font on a single heading and leave the rest of the interface at
the application default.

## Style sheets (requires 0.2)

The style sheet uses the button's object name to limit the rule to one
control. A hover rule changes the border color. Call `setStyleSheet()`
on a widget to apply rules to it and its descendants, or on the
application to use rules throughout the interface. The example uses the
palette and font on earlier releases and applies the sheet when the
widget API is available.

```python
from kiteui.QtGui import QColor, QPalette, kiteDarkPalette
from kiteui.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

app = QApplication([])
palette = kiteDarkPalette()
palette.setColor(QPalette.Highlight, QColor("#76A0FF"))
app.setPalette(palette)

window = QWidget()
window.setWindowTitle("Appearance")
layout = QVBoxLayout(window)
heading = QLabel("Work log")
font = heading.font()
font.setBold(True)
font.setPointSize(16)
heading.setFont(font)
layout.addWidget(heading)

close_button = QPushButton("Close")
close_button.setObjectName("finish")
close_button.clicked.connect(window.close)
layout.addWidget(close_button)

sheet = """
QPushButton#finish {
    min-width: 100px;
    padding: 4px 12px;
    border: 1px solid #50555F;
    border-radius: 6px;
    background-color: #25282D;
    color: #E8EAED;
}
QPushButton#finish:hover {
    border-color: #5B8DFF;
}
"""
if hasattr(window, "setStyleSheet"):
    window.setStyleSheet(sheet)

window.resize(300, 120)
window.show()
app.exec()
```

Check text and focus cues in both palettes when you introduce custom colors.
Use the [Kite style guide](../STYLE.md) for the control metrics and colors.

Next, [scan a PyQt5 application](07-porting-pyqt5.md).
