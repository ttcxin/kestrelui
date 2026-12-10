# Load Qt Designer files with uic and rcc

Build a help window from a Designer form and place its help message in a resource bundle.

Run the steps in order in one Python file, or copy the complete listing at the end.

## Write a minimal Designer form

Designer saves widget classes, layout, object names, and properties as XML. A scratch project here keeps the sample self-contained.

```python
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from kestrelui import rcc, uic
from kestrelui.QtCore import QFile, QResource
from kestrelui.QtWidgets import QApplication, QWidget

scratch = TemporaryDirectory()
folder = Path(scratch.name)
form_path = folder / "help.ui"
form_path.write_text("""<ui version="4.0">
  <class>HelpForm</class>
  <widget class="QWidget" name="HelpForm">
    <property name="windowTitle"><string>Field guide</string></property>
    <layout class="QVBoxLayout" name="layout">
      <item><widget class="QLabel" name="message"/></item>
    </layout>
  </widget>
  <resources/><connections/>
</ui>""", encoding="utf-8")
```

## Declare the help text as a resource

A resource collection maps a source file to a virtual path. The prefix and alias together give this message the path :/help/message.txt.

```python
(folder / "help.txt").write_text("Enter a notebook name to begin.", encoding="utf-8")
collection = folder / "help.qrc"
collection.write_text("""<RCC><qresource prefix="/help">
  <file alias="message.txt">help.txt</file>
</qresource></RCC>""", encoding="utf-8")
bundle = folder / "help.rcc"
rcc.compileQrc(collection, bundle, binary=True)
```

## Register the bundle and load the form

Register the bundle before opening its virtual path. loadUi builds the widget tree and exposes named children on the root.

```python
app = QApplication([])
assert QResource.registerResource(str(bundle))
window = uic.loadUi(form_path)
resource = QFile(":/help/message.txt")
assert resource.open(QFile.ReadOnly)
message = bytes(resource.readAll()).decode("utf-8")
resource.close()
window.message.setText(message)
```

## Check the compiled form route

compileUi generates Python when you prefer generating forms at build time. Its setupUi method receives an existing widget and constructs the same children.

```python
generated = io.StringIO()
uic.compileUi(form_path, generated)
namespace = {}
exec(compile(generated.getvalue(), str(form_path), "exec"), namespace)
compiled_window = QWidget()
compiled_form = namespace["Ui_HelpForm"]()
compiled_form.setupUi(compiled_window)
assert compiled_form.message.objectName() == window.message.objectName()
```

## Show the help text

Run the dynamically loaded window. Unregister the resource after the event loop exits.

```python
window.resize(340, 80)
window.show()
try:
    app.exec()
finally:
    QResource.unregisterResource(str(bundle))
    scratch.cleanup()
```

## Complete listing

```python
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from kestrelui import rcc, uic
from kestrelui.QtCore import QFile, QResource
from kestrelui.QtWidgets import QApplication, QWidget

scratch = TemporaryDirectory()
folder = Path(scratch.name)
form_path = folder / "help.ui"
form_path.write_text("""<ui version="4.0">
  <class>HelpForm</class>
  <widget class="QWidget" name="HelpForm">
    <property name="windowTitle"><string>Field guide</string></property>
    <layout class="QVBoxLayout" name="layout">
      <item><widget class="QLabel" name="message"/></item>
    </layout>
  </widget>
  <resources/><connections/>
</ui>""", encoding="utf-8")

(folder / "help.txt").write_text("Enter a notebook name to begin.", encoding="utf-8")
collection = folder / "help.qrc"
collection.write_text("""<RCC><qresource prefix="/help">
  <file alias="message.txt">help.txt</file>
</qresource></RCC>""", encoding="utf-8")
bundle = folder / "help.rcc"
rcc.compileQrc(collection, bundle, binary=True)

app = QApplication([])
assert QResource.registerResource(str(bundle))
window = uic.loadUi(form_path)
resource = QFile(":/help/message.txt")
assert resource.open(QFile.ReadOnly)
message = bytes(resource.readAll()).decode("utf-8")
resource.close()
window.message.setText(message)

generated = io.StringIO()
uic.compileUi(form_path, generated)
namespace = {}
exec(compile(generated.getvalue(), str(form_path), "exec"), namespace)
compiled_window = QWidget()
compiled_form = namespace["Ui_HelpForm"]()
compiled_form.setupUi(compiled_window)
assert compiled_form.message.objectName() == window.message.objectName()

window.resize(340, 80)
window.show()
try:
    app.exec()
finally:
    QResource.unregisterResource(str(bundle))
    scratch.cleanup()
```

For a project with .ui and .qrc files on disk, see the [Designer example](../../examples/designer_app/app.py) and the [Designer migration notes](../MIGRATING_FROM_PYQT5.md#qt-designer-files). Continue with [Style sheets](09-style-sheets.md).
