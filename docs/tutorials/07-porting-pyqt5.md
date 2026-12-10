# Port a PyQt5 app

Scan, rewrite and run a small status window that starts with a PyQt5 import.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Write a legacy app to a scratch directory

Keep the directory alive until the script is rewritten and run. This sample uses a familiar import and an exec_ event loop.

```python
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

legacy_source = (
    "from PyQt5.QtWidgets import QApplication, QLabel\n"
    "app = QApplication([])\n"
    "message = QLabel('The status window now runs on KestrelUI.')\n"
    "message.setWindowTitle('Status')\n"
    "message.resize(300, 80)\n"
    "message.show()\n"
    "app.exec_()\n"
)
scratch = TemporaryDirectory()
legacy = Path(scratch.name) / "status.py"
legacy.write_text(legacy_source, encoding="utf-8")
```

## Preview the scanner output

The scanner parses Python imports without running the app. Review the proposed import changes and any unsupported names before continuing.

```python
command = [sys.executable, "-m", "kestrelui.port"]
preview = subprocess.run(
    [*command, "--diff", str(legacy)], check=True, capture_output=True, text=True,
)
print(preview.stdout, end="")
assert "from kestrelui.QtWidgets import QApplication, QLabel" in preview.stdout
```

## Apply the rewrite

Use --write for files you intend to change. Review the resulting diff in version control when porting a project.

```python
subprocess.run([*command, "--write", str(legacy)], check=True)
assert legacy.read_text(encoding="utf-8").startswith("from kestrelui.QtWidgets")
```

## Check the migrated imports

Use --check as a migration check after writing the change. Dynamic imports and differences in runtime behavior also need interaction testing.

```python
subprocess.run([*command, "--check", str(legacy)], check=True)
```

## Start the migrated window

Run the rewritten file as a script and remove the temporary project after the application exits.

```python
try:
    runpy.run_path(str(legacy), run_name="__main__")
finally:
    scratch.cleanup()
```

## Complete listing

```python
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

legacy_source = (
    "from PyQt5.QtWidgets import QApplication, QLabel\n"
    "app = QApplication([])\n"
    "message = QLabel('The status window now runs on KestrelUI.')\n"
    "message.setWindowTitle('Status')\n"
    "message.resize(300, 80)\n"
    "message.show()\n"
    "app.exec_()\n"
)
scratch = TemporaryDirectory()
legacy = Path(scratch.name) / "status.py"
legacy.write_text(legacy_source, encoding="utf-8")

command = [sys.executable, "-m", "kestrelui.port"]
preview = subprocess.run(
    [*command, "--diff", str(legacy)], check=True, capture_output=True, text=True,
)
print(preview.stdout, end="")
assert "from kestrelui.QtWidgets import QApplication, QLabel" in preview.stdout

subprocess.run([*command, "--write", str(legacy)], check=True)
assert legacy.read_text(encoding="utf-8").startswith("from kestrelui.QtWidgets")

subprocess.run([*command, "--check", str(legacy)], check=True)

try:
    runpy.run_path(str(legacy), run_name="__main__")
finally:
    scratch.cleanup()
```

For an unchanged script, use `python -m kestrelui.run path/to/app.py` to install the runtime alias before its imports. See the [migration guide](../MIGRATING_FROM_PYQT5.md), then try [Qt Designer files](08-designer-files.md).
