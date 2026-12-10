"""Load and compile Qt Designer 4.x widget forms with KestrelUI."""

from importlib import import_module, machinery, util
from os import PathLike, fsdecode
from os.path import relpath
from pathlib import Path
from pprint import pformat
import re
import sys
from xml.etree import ElementTree as ET

from kestrelui import QtWidgets as W

from ._builder import Builder, _MIGRATION
from ._values import boolean


# --- p10_uic exports ---
__all__ = ["loadUi", "loadUiType", "compileUi", "compileUiDir"]


def _source_path(source):
    name = source if isinstance(source, (str, bytes, PathLike)) else getattr(source, "name", None)
    if isinstance(name, bytes):
        name = fsdecode(name)
    if isinstance(name, (str, PathLike)) and not str(name).startswith("<"):
        return Path(name).resolve()
    return None


def _read(source):
    path = _source_path(source)
    xml = ET.parse(source).getroot()
    return xml, path.parent if path is not None else Path.cwd()


def _class_name(xml):
    return "Ui_" + re.sub(r"\W", "_", xml.findtext("class", "Form").strip())


def _missing_module(error, name):
    return error.name is not None and (name == error.name or name.startswith(error.name + "."))


def _load_spec(spec):
    module = util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


def _local_import(name, directory):
    top = name.split(".")[0]
    if top not in sys.modules:
        spec = machinery.PathFinder.find_spec(top, [str(directory)])
        if spec is not None and spec.loader is not None:
            _load_spec(spec)
    return import_module(name)


class _Form:
    def __init__(self, xml, directory, package="", resource_suffix="_rc", source_directory=None):
        if xml.tag != "ui" or not xml.get("version", "4.0").startswith("4."):
            raise ValueError("Expected a Qt Designer 4.x <ui> document")
        self.xml = xml
        self.widget = xml.find("widget")
        if self.widget is None:
            raise ValueError("Designer form has no root <widget>")
        self.context = xml.findtext("class", self.widget.get("name", "Form"))
        self.directory = directory
        self.source_directory = source_directory or directory
        self.package = package
        self.resource_suffix = resource_suffix
        self.custom = {entry.findtext("class"): entry for entry in xml.findall("customwidgets/customwidget")}
        self.layout_defaults = _xml_attrs(xml, "layoutdefault")
        self.layout_functions = _xml_attrs(xml, "layoutfunction")
        self._classes = {"Line": W.QFrame, "QLayoutWidget": W.QWidget}

    def resolve(self, name):
        if name in self._classes:
            return self._classes[name]
        if name in self.custom:
            info = self.custom[name]
            header = info.findtext("header", "").strip()
            path = header.removesuffix(".h").replace("/", ".").replace("\\", ".")
            if not path:
                raise ImportError(f"Promoted widget {name} needs a Python module in its <customwidgets> header")
            try:
                module = self.import_custom(path)
                cls = getattr(module, name)
            except (ImportError, AttributeError) as error:
                raise ImportError(f"Cannot import promoted widget {name} from {header!r} (module {path!r})") from error
            extends = info.findtext("extends", "QWidget")
            base = getattr(W, extends, W.QWidget)
            if not isinstance(cls, type) or not issubclass(cls, base):
                raise TypeError(f"Promoted widget {name} from {path!r} must extend {extends}")
        else:
            cls = getattr(W, name or "", None)
            if not isinstance(cls, type) or not issubclass(cls, (W.QWidget, W.QLayout)):
                if name in _MIGRATION:
                    raise TypeError(f"KestrelUI does not provide {name}; {_MIGRATION[name]}")
                raise TypeError(f"Unknown Designer widget or layout {name!r}; declare promoted widgets in <customwidgets>")
        self._classes[name] = cls
        return cls

    def import_custom(self, name):
        if name.startswith("."):
            return import_module(name, self.package)
        if self.package:
            relative = f"{self.package}.{name}"
            try:
                return import_module(relative)
            except ModuleNotFoundError as error:
                if not _missing_module(error, relative):
                    raise
        try:
            return import_module(name)
        except ModuleNotFoundError as error:
            if not _missing_module(error, name):
                raise
            try:
                return _local_import(name, self.directory)
            except ModuleNotFoundError as local_error:
                if not _missing_module(local_error, name) or self.directory == self.source_directory:
                    raise
                return _local_import(name, self.source_directory)

    def page_method(self, name):
        entry = self.custom.get(name)
        if entry is not None and boolean(entry.findtext("container", "")):
            return entry.findtext("addpagemethod")
        return None

    def load_resources(self):
        for entry in self.xml.findall("resources/include"):
            location = entry.get("location") or (entry.text or "").strip()
            if not location:
                continue
            path = Path(location.replace("\\", "/"))
            name = path.stem + self.resource_suffix
            module_name = f"{self.package}.{name}" if self.package else name
            try:
                if not self.package:
                    for directory in dict.fromkeys((self.directory, self.source_directory)):
                        sibling = (directory / path.parent / (name + ".py")).resolve()
                        if sibling.is_file():
                            _load_resource_file(name, sibling)
                            break
                    else:
                        import_module(module_name)
                else:
                    import_module(module_name)
            except ImportError as error:
                raise ImportError(f"Cannot import Designer resource module {module_name!r} for {location!r}; "
                                  "compile the .qrc with python -m kestrelui.rcc") from error

    def base_class(self):
        cls = self.resolve(self.widget.get("class"))
        if not issubclass(cls, W.QWidget):
            raise TypeError(f"Designer root {cls.__name__} must be a QWidget")
        return cls

    def setup(self, base, target, *, compiled=False):
        cls = self.base_class()
        if not isinstance(base, cls):
            raise TypeError(f"Expected a {cls.__name__} base instance, got {type(base).__name__}")
        Builder(self, base, target).setup(compiled)


def _xml_attrs(xml, tag):
    node = xml.find(tag)
    return node.attrib if node is not None else {}


def _load_resource_file(name, path):
    registered = sys.modules.get(name)
    if _source_path(getattr(registered, "__file__", None)) == path:
        return
    if registered is None:
        spec = machinery.PathFinder.find_spec(name)
        if spec is not None and _source_path(spec.origin) == path:
            import_module(name)
            return
    # Qualify the cache by file so unrelated forms may use the same qrc basename.
    key = f"_kestrelui_resource_{path}"
    if key not in sys.modules:
        _load_spec(util.spec_from_file_location(key, path))


class _CompiledUi:
    def setupUi(self, widget):
        """Create the form inside a compatible widget and connect its slots."""
        self._kestrelui_uic_form.setup(widget, self, compiled=True)

    def retranslateUi(self, widget):
        """Apply the current application translations to the existing form."""
        self._kestrelui_uic_translation(widget)


def loadUi(uifile, baseinstance=None, package="", resource_suffix="_rc"):
    """Load a Designer file path or XML stream and populate the returned widget.

    Child objects can be accessed by their Designer names. A supplied base
    instance must inherit the form's root widget class. The optional package
    qualifies imports of compiled resource modules.
    """
    return _load_ui(uifile, baseinstance, package, resource_suffix)


def _load_ui(uifile, baseinstance=None, package="", resource_suffix="_rc", parent=None):
    xml, directory = _read(uifile)
    form = _Form(xml, directory, package, resource_suffix)
    base = baseinstance
    if base is None:
        cls = form.base_class()
        base = cls() if parent is None else cls(parent=parent)
    form.load_resources()
    form.setup(base, base)
    return base


def _resource_package(from_imports, import_from, package):
    if import_from != ".":
        if import_from.startswith("."):
            if not package:
                raise ImportError("Relative Designer imports require a package")
            return util.resolve_name(import_from, package)
        return import_from
    return package if from_imports else ""


def loadUiType(uifile, from_imports=False, resource_suffix="_rc", import_from="."):
    """Return a form class exposing setupUi/retranslateUi and its base widget class."""
    xml, directory = _read(uifile)
    form = _Form(xml, directory, _resource_package(from_imports, import_from, ""), resource_suffix)
    base = form.base_class()
    form.load_resources()
    ui = type(_class_name(xml), (_CompiledUi,), {"_kestrelui_uic_form": form, "__module__": __name__})
    return ui, base


def _freeze(node):
    return node.tag, node.attrib, node.text, tuple(_freeze(child) for child in node)


def _thaw(data):
    tag, attributes, value, children = data
    node = ET.Element(tag, attributes)
    node.text = value
    node.extend(_thaw(child) for child in children)
    return node


def _compiled_form(data, namespace, directory, from_imports, import_from, suffix):
    package = _resource_package(from_imports, import_from, namespace.get("__package__") or "")
    path = _source_path(namespace.get("__file__"))
    anchor = path.parent if path is not None else Path.cwd()
    source_directory = (anchor / directory).resolve()
    form = _Form(_thaw(data), anchor if path is not None else source_directory,
                 package, suffix, source_directory)
    form.load_resources()
    return form


def compileUi(uifile, pyfile, execute=False, indent=4, from_imports=False,
              resource_suffix="_rc", import_from=".", *, pyqt5_imports=False):
    """Write a Python form class to a text stream, with optional runnable preview code."""
    xml, directory = _read(uifile)
    _Form(xml, directory)
    if not isinstance(indent, int) or indent < 0:
        raise ValueError("indent must be a nonnegative integer")
    padding = " " * indent if indent else "\t"
    name = _class_name(xml)
    namespace = "PyQt5" if pyqt5_imports else "kestrelui"
    destination = _source_path(pyfile)
    if destination is None:
        fallback = str(directory)
    else:
        try:
            fallback = relpath(directory, destination.parent)
        except ValueError:  # Cross-drive Windows paths cannot be relative.
            fallback = str(directory)
    data = pformat(_freeze(xml), width=100, sort_dicts=False)
    pyfile.write(
        "# Generated by kestrelui.uic. Changes will be overwritten.\n"
        f"from {namespace} import QtWidgets\n"
        "from kestrelui import uic as _uic\n\n"
        f"_DATA = {data}\n\n\n"
        f"class {name}(_uic._CompiledUi):\n"
        f"{padding}\"\"\"Compiled Designer form.\"\"\"\n\n"
        f"{padding}_kestrelui_uic_form = _uic._compiled_form(\n"
        f"{padding * 2}_DATA, globals(), {fallback!r}, {from_imports!r}, {import_from!r}, {resource_suffix!r})\n"
    )
    if execute:
        pyfile.write(
            "\n\nif __name__ == '__main__':\n"
            f"{padding}app = QtWidgets.QApplication([])\n"
            f"{padding}ui = {name}()\n"
            f"{padding}widget = ui._kestrelui_uic_form.base_class()()\n"
            f"{padding}ui.setupUi(widget)\n"
            f"{padding}widget.show()\n"
            f"{padding}raise SystemExit(app.exec())\n"
        )


def compileUiDir(dir, recurse=False, map=None, **compileUi_args):
    """Compile .ui files in a directory, optionally walking subdirectories.

    The optional map callback receives the output directory and filename and
    returns the replacement pair. Output directories are created as needed.
    """
    root = Path(dir)
    if not root.is_dir():
        raise NotADirectoryError(root)
    files = root.rglob("*.ui") if recurse else root.glob("*.ui")
    for source in sorted(files):
        directory, filename = str(source.parent), source.with_suffix(".py").name
        if map is not None:
            directory, filename = map(directory, filename)
        target = Path(directory) / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as stream:
            compileUi(source, stream, **compileUi_args)
