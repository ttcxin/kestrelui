# Port a PyQt5 app

Run `python -m kiteui.port path/to/app.py` or give it a package directory.
The scanner reads the import statements and reports replacements and
unsupported names. It can scan a checkout with PyQt5 absent because it
parses the source without executing it.

In this example, the temporary legacy file uses `QLabel` and imports
`QOpenGLWidget`. Run the scanner, look at both parts of the report and
apply the supported import to a small KiteUI window.

```python
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from kiteui.QtWidgets import QApplication, QLabel

with TemporaryDirectory() as directory:
    legacy = Path(directory) / "legacy.py"
    legacy.write_text(
        "from PyQt5.QtWidgets import QApplication, QLabel, QOpenGLWidget\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-m", "kiteui.port", str(legacy)],
        check=True,
        capture_output=True,
        text=True,
    )
    print(result.stdout, end="")
    assert "from kiteui.QtWidgets import QApplication, QLabel, QOpenGLWidget" in result.stdout
    assert "QtWidgets.QOpenGLWidget" in result.stdout

app = QApplication([])
message = QLabel("The label now runs on KiteUI.")
message.setWindowTitle("First migrated widget")
message.resize(280, 80)
message.show()
app.exec()
```

The suggested line preserves the imported names. Review the unsupported
list before applying it. Here the label can move independently, while the
OpenGL widget needs an architectural decision. Once the imports work, test
the app's interactions and use the [migration guide](../MIGRATING_FROM_PYQT5.md)
to check runtime behavior that the scanner cannot see.
