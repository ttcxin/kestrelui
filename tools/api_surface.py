"""Audit KestrelUI's public Qt compatibility modules against an isolated PyQt5.

Run with KestrelUI's development interpreter and PYTHONPATH=src. The reference
worker runs in tmp/pyqt5-venv. It never imports the corpus.
"""

import argparse
import ast
from collections import Counter, defaultdict
from enum import Enum
from functools import lru_cache
import importlib
from importlib import metadata
import inspect
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from textwrap import dedent
import tokenize


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "tmp/pyqt5-venv/bin/python"
OUTPUT = ROOT / "docs/api_surface"
COVERAGE = ROOT / "docs/API_COVERAGE.md"
BASELINE = "f2e187e839921804ebe5fcf5ebcd3944682cabee"
SUMMARY_START = "<!-- api-surface:start -->"
SUMMARY_END = "<!-- api-surface:end -->"
MODULES = ("QtCore", "QtGui", "QtWidgets", "QtSvg", "QtPrintSupport", "QtOpenGL", "QtNetwork", "QtSql")
CORPUS = {
    "guietta": ("guietta",),
    "magicgui": ("magicgui",),
    "matplotlib": ("matplotlib/backends",),
    "pyqt5-math-widget": ("math_widget", "pyqt5_math_widget"),
    "pyqtgraph": ("pyqtgraph",),
    "qdarkstyle": ("qdarkstyle",),
    "qtawesome": ("qtawesome",),
    "qtconsole": ("qtconsole",),
    "qtpynodeeditor": ("qtpynodeeditor",),
    "superqt": ("superqt",),
}


def public(obj):
    """Include public names and SIP's Python spellings of Qt keywords."""
    return (name for name in dir(obj) if not name.startswith("_"))


def sip_enum(obj):
    return isinstance(obj, type) and type(obj).__name__ == "enumtype"


def integer_enum(obj):
    return isinstance(obj, type) and (
        sip_enum(obj) or issubclass(obj, Enum)
    )


def signature_shape(parameters):
    """Count required and total positional arguments, including unbounded forms."""
    positional = [param for param in parameters if param.kind in (
        param.POSITIONAL_ONLY, param.POSITIONAL_OR_KEYWORD)]
    if positional and positional[0].name in {"self", "cls"}:
        positional.pop(0)
    required = sum(param.default is param.empty for param in positional)
    maximum = None if any(param.kind == param.VAR_POSITIONAL for param in parameters) else len(positional)
    return [required, maximum]


def sip_shapes(obj, name):
    """Extract arities from signature lines, discarding all text."""
    results = []
    for line in (getattr(obj, "__doc__", None) or "").splitlines():
        if not line.startswith(name + "("):
            break
        # Find the outer ')' while respecting nesting and quoted defaults.
        try:
            tokens = tokenize.generate_tokens(iter([line]).__next__)
            depth = 0
            for token in tokens:
                if token.type == tokenize.OP and token.string in "()":
                    depth += 1 if token.string == "(" else -1
                    if not depth:
                        end = token.end[1]
                        break
            else:
                continue
            args = ast.parse("def " + line[:end] + ": pass").body[0].args
        except (SyntaxError, tokenize.TokenError):
            continue
        count = len(args.posonlyargs) + len(args.args)
        if count and (args.posonlyargs + args.args)[0].arg in {"self", "cls"}:
            count -= 1
        results.append([count - len(args.defaults), None if args.vararg else count])
    return results


def signal_arity(signature):
    """Count signal arguments at the outer level of a SIP signature."""
    parameters = signature.split("(", 1)[1].removesuffix(")")
    if not parameters:
        return 0
    depth, count = 0, 1
    for char in parameters:
        if char in "<([":
            depth += 1
        elif char in ">)]":
            depth -= 1
        elif char == "," and depth == 0:
            count += 1
    return count


def describe(obj, name, reference):
    if isinstance(obj, Enum) or sip_enum(type(obj)):
        return {"kind": "enum_member", "value": int(obj.value if isinstance(obj, Enum) else obj), "enum": type(obj).__name__}
    if integer_enum(obj):
        return {"kind": "enum"}
    if isinstance(obj, type):
        return {"kind": "class"}
    if any(base.__name__ in {"Signal", "pyqtSignal"} for base in type(obj).__mro__):
        fact = {"kind": "signal"}
        if reference and hasattr(obj, "signatures"):
            fact["arities"] = [[n, n] for n in sorted({signal_arity(line) for line in obj.signatures})]
        return fact
    if inspect.isroutine(obj) or callable(obj):
        fact = {"kind": "callable"}
        try:
            shapes = [signature_shape(list(inspect.signature(obj).parameters.values()))]
        except (ValueError, TypeError):
            shapes = sip_shapes(obj, name) if reference else []
        if shapes:
            fact["arities"] = shapes
        if reference:
            returns = []
            for line in (getattr(obj, "__doc__", None) or "").splitlines():
                if not line.startswith(name + "("):
                    break
                match = re.search(r" -> (?:Optional\[)?(Q[A-Z]\w*)\]?$", line)
                if match:
                    returns.append(match[1])
            if returns:
                fact["returns"] = sorted(set(returns))
        return fact
    if inspect.isdatadescriptor(obj):
        return {"kind": "property"}
    return {"kind": "value"}


def origin(cls, name):
    for base in cls.__mro__:
        if name in vars(base):
            return base.__name__
    return cls.__name__


@lru_cache(maxsize=None)
def declared_properties(cls):
    """Find KestrelUI instance fields declared directly in a constructor."""
    names = {key for key in vars(cls).get("_defaults", {}) if not key.startswith("_")}
    constructor = vars(cls).get("__init__")
    if inspect.isfunction(constructor):
        try:
            source = inspect.getsource(constructor)
        except OSError:
            return names
        tree = ast.parse(dedent(source))
        names.update(node.attr for node in ast.walk(tree)
                     if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                     and isinstance(node.value, ast.Name) and node.value.id == "self"
                     and not node.attr.startswith("_"))
    return names


def collect_class(cls, reference, package, seen=()):
    """Collect inherited API and recurse into visible enum and helper classes."""
    facts = {}
    flat = {}
    members = {}
    for name in public(cls):
        obj = getattr(cls, name, None)
        if obj is None and not hasattr(cls, name):
            continue
        fact = describe(obj, name, reference)
        fact["owner"] = origin(cls, name)
        if fact["kind"] == "enum_member":
            flat.setdefault(type(obj), {})[name] = fact["value"]
        members[name] = (obj, fact)
    for name, (obj, fact) in members.items():
        if fact["kind"] == "enum":
            fact["values"] = (
                flat.get(obj, {}) if sip_enum(obj) else
                {key: int(value.value) for key, value in obj.__members__.items()}
            )
            # A few SIP enums expose values directly on the enum type.
            if sip_enum(obj):
                fact["values"].update({
                    key: int(getattr(obj, key)) for key in public(obj)
                    if type(getattr(obj, key, None)) is obj
                })
        elif (fact["kind"] == "class" and obj not in (*seen, cls)
              and getattr(obj, "__module__", "").startswith(f"{package}.")):
            fact["members"] = collect_class(obj, reference, package, (*seen, cls))
        facts[name] = fact
    if not reference:
        for base in cls.__mro__:
            if not base.__module__.startswith(f"{package}."):
                continue
            for name in declared_properties(base):
                facts.setdefault(name, {"kind": "property", "owner": base.__name__})
    return facts


def collect(package, exports=None):
    reference = exports is not None
    result = {}
    for name in MODULES:
        try:
            module = importlib.import_module(f"{package}.{name}")
        except ModuleNotFoundError as error:
            if error.name != f"{package}.{name}":
                raise
            result[name] = {}
            continue
        names = exports[name] if reference else module.__all__
        result[name] = {}
        for symbol in sorted(set(names)):
            if not hasattr(module, symbol):
                continue
            obj = getattr(module, symbol)
            fact = describe(obj, symbol, reference)
            if fact["kind"] == "class":
                fact["members"] = collect_class(obj, reference, package)
            elif fact["kind"] == "enum":
                if sip_enum(obj):
                    fact["values"] = {
                        key: int(getattr(module, key)) for key in public(module)
                        if type(getattr(module, key, None)) is obj
                    }
                else:
                    fact["values"] = {key: int(value.value) for key, value in obj.__members__.items()}
            result[name][symbol] = fact
    return result


def compare(kestrel, reference, path, gaps, extensions, enums, aliases):
    # PyQt5 publishes enum constants on the owner and KestrelUI also scopes them.
    enum_names = {key for key, fact in kestrel.items() if fact["kind"] == "enum"}
    flat = {key: fact["value"] for key, fact in reference.items()
            if fact["kind"] == "enum_member" and fact["enum"] in enum_names}
    if flat:
        aliases[path] = flat
    for name in reference.keys() - kestrel.keys():
        fact = reference[name]
        gaps[name] = {key: value for key, value in fact.items() if key not in {"members", "returns"}}
    for name in kestrel.keys() - reference.keys():
        fact = kestrel[name]
        extensions[name] = {key: value for key, value in fact.items() if key not in {"members", "returns"}}
    shared = {}
    for name in sorted(reference.keys() & kestrel.keys()):
        expected, actual = reference[name], kestrel[name]
        qualified = f"{path}.{name}"
        expected_kind = expected["kind"]
        if expected_kind == "enum" and actual["kind"] == "enum":
            values = expected["values"]
            enums[qualified] = values
            missing = {key: value for key, value in values.items() if key not in actual["values"]}
            wrong = {key: [value, actual["values"][key]] for key, value in values.items()
                     if key in actual["values"] and value != actual["values"][key]}
            extra = {key: value for key, value in actual["values"].items() if key not in values}
            if missing or wrong:
                shared[name] = {"enum_missing": missing, "enum_mismatches": wrong}
            if extra:
                shared.setdefault(name, {})["enum_extensions"] = extra
        elif expected_kind == "enum_member" and actual["kind"] == "enum_member":
            if expected["value"] != actual["value"]:
                shared[name] = {"value_mismatch": [expected["value"], actual["value"]]}
        elif "members" in expected and "members" in actual:
            missing, extra = {}, {}
            children = compare(actual["members"], expected["members"], qualified, missing, extra, enums, aliases)
            shared[name] = {"missing": missing, "extensions": extra, "shared": children}
        elif expected_kind != actual["kind"] and not (
            expected_kind == "class" and not expected.get("members") and actual["kind"] == "enum"
        ):
            shared[name] = {"kind_mismatch": [expected_kind, actual["kind"]]}
    return shared


def corpus_files(distribution, prefixes):
    for entry in distribution.files:
        path = entry.as_posix()
        if entry.suffix != ".py" or not path.startswith(tuple(prefix + "/" for prefix in prefixes)):
            continue
        if distribution.metadata["Name"].lower() == "matplotlib":
            filename = entry.name
            qt_backend = filename.startswith(("_backend_qt", "backend_qt", "qt_")) or "qt_editor" in entry.parts
            if not qt_backend:
                continue
        yield distribution.locate_file(entry)


def annotation_type(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.rsplit(".", 1)[-1]
    return None


class CorpusVisitor(ast.NodeVisitor):
    """Resolve direct Qt references from constructors, annotations and bases."""

    def __init__(self, classes):
        self.classes = classes
        self.raw = Counter()
        self.bound = Counter()
        self.env = {}
        self.types = {}
        self.instances = {}
        self.base = ()
        self.receiver = None

    def type_of(self, node):
        if isinstance(node, ast.Name):
            return self.env.get(node.id, self.types.get(node.id, ()))
        if isinstance(node, ast.Attribute):
            if isinstance(node.value, ast.Name):
                prefix = node.value.id
                if prefix == self.receiver and node.attr in self.instances:
                    return self.instances[node.attr]
                qualified = f"{prefix}.{node.attr}"
                if qualified in self.classes:
                    return (qualified,)
            return tuple(f"{key}.{node.attr}" for key in self.type_of(node.value)
                         if f"{key}.{node.attr}" in self.classes)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "super":
                return self.base
            types = self.type_of(node.func)
            if types:
                return types
            if isinstance(node.func, ast.Attribute):
                out = set()
                for key in self.type_of(node.func.value):
                    out.update(self.classes[key].get(node.func.attr, {}).get("returns", ()))
                return tuple(key for name in sorted(out) for key in self.types.get(name, ()))
        return ()

    def visit_ImportFrom(self, node):
        root = (node.module or "").rsplit(".", 1)[-1]
        for item in node.names:
            key = f"{root}.{item.name}"
            matches = (key,) if key in self.classes else self.types.get(item.name, ())
            if matches:
                self.env[item.asname or item.name] = matches

    def visit_Assign(self, node):
        self.generic_visit(node)
        inferred = self.type_of(node.value)
        for target in node.targets:
            self.bind(target, inferred)

    def annotation(self, node):
        name = annotation_type(node)
        return self.type_of(node) or self.env.get(name, self.types.get(name, ()))

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        self.bind(node.target, self.type_of(node.value) or self.annotation(node.annotation))

    def bind(self, target, inferred):
        if isinstance(target, ast.Name):
            self.env[target.id] = inferred
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            if target.value.id == self.receiver:
                self.instances[target.attr] = inferred

    def visit_ClassDef(self, node):
        for expr in node.bases:
            self.visit(expr)
        bases = tuple(key for expr in node.bases for key in self.type_of(expr))
        self.env[node.name] = bases
        old = self.env, self.instances, self.base
        self.env, self.instances, self.base = self.env.copy(), {}, bases
        for stmt in node.body:
            if isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__":
                self.visit(stmt)
        for stmt in node.body:
            if not isinstance(stmt, ast.FunctionDef) or stmt.name != "__init__":
                self.visit(stmt)
        self.env, self.instances, self.base = old

    def visit_FunctionDef(self, node):
        old_env, old_receiver = self.env, self.receiver
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        self.env = self.env.copy()
        annotations = {arg.arg: self.annotation(arg.annotation) for arg in args}
        self.env.update(annotations)
        self.receiver = None
        if args and args[0].arg in {"self", "cls"}:
            self.receiver = args[0].arg
            self.env[self.receiver] = self.base
        self.generic_visit(node)
        self.env, self.receiver = old_env, old_receiver

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self.raw[node.attr] += 1
            keys = [key for key in self.type_of(node.value) if node.attr in self.classes[key]]
            if len(keys) == 1:
                self.bound[(keys[0], node.attr)] += 1
        self.generic_visit(node)


def surface_classes(surface):
    """Index declarations including nested classes and scoped enum values."""
    classes = {}

    def walk(path, fact):
        if "members" in fact:
            classes[path] = fact["members"]
            for name, member in fact["members"].items():
                walk(f"{path}.{name}", member)
        elif fact["kind"] == "enum":
            classes[path] = {
                name: {"kind": "enum_member", "owner": path.rsplit(".", 1)[-1], "value": value}
                for name, value in fact.get("values", {}).items()
            }

    for module, symbols in surface.items():
        for name, fact in symbols.items():
            walk(f"{module}.{name}", fact)
    return classes


def corpus(reference):
    """Count attribute loads and the subset with a resolved PyQt5 owner."""
    classes = surface_classes(reference)
    visitor = CorpusVisitor(classes)
    for key in classes:
        name = key.rsplit(".", 1)[-1]
        visitor.types.setdefault(name, ())
        visitor.types[name] += (key,)
    for package, prefixes in CORPUS.items():
        distribution = metadata.distribution(package)
        files = sorted(set(corpus_files(distribution, prefixes)))
        if not files:
            raise RuntimeError(f"No corpus files found in {package}")
        for path in files:
            with tokenize.open(path) as stream:
                tree = ast.parse(stream.read(), filename=str(path))
            visitor.env = {}
            visitor.visit(tree)
    return dict(visitor.raw), [[owner, name, count] for (owner, name), count in sorted(visitor.bound.items())]

def reference_worker():
    exports = json.load(sys.stdin)
    reference = collect("PyQt5", exports)
    counts, qualified = corpus(reference)
    print(json.dumps({
        "surface": reference,
        "counts": counts,
        "qualified": qualified,
    }, sort_keys=True))


def reference_snapshot(exports):
    if not REFERENCE.is_file():
        raise SystemExit(f"Install the reference and corpus in {REFERENCE.parent.parent} first.")
    environment = os.environ.copy()
    for name in ("PYTHONPATH", "DISPLAY", "WAYLAND_DISPLAY"):
        environment.pop(name, None)
    environment["QT_QPA_PLATFORM"] = "offscreen"
    process = subprocess.run(
        [str(REFERENCE), "-I", __file__, "--reference-worker"],
        input=json.dumps(exports), text=True, check=True, stdout=subprocess.PIPE,
        env=environment,
    )
    return json.loads(process.stdout)


def ranking(kestrel, reference, snapshot):
    """Rank gaps once per declaring class, including inherited names once."""
    missing = {}
    counts = Counter()
    qualified = {(owner, name): count for owner, name, count in snapshot["qualified"]}
    kestrel_classes = surface_classes(kestrel)
    for path, members in surface_classes(reference).items():
        if path not in kestrel_classes:
            continue
        actual = kestrel_classes[path]
        for name, fact in members.items():
            if name not in actual:
                key = (fact["owner"], name)
                candidate = (not path.endswith(f".{fact['owner']}"), f"{path}.{name}")
                missing[key] = min(candidate, missing.get(key, candidate))
                counts[key] += qualified.get((path, name), 0)
    rows = [
        [path, counts[owner, name], snapshot["counts"].get(name, 0)]
        for (owner, name), (_, path) in missing.items()
    ]
    return sorted(rows, key=lambda row: (-row[1], -row[2], row[0]))


def baseline_surface():
    """Load the task's starting surface using Git and the KestrelUI interpreter."""
    archive = subprocess.check_output(["git", "archive", BASELINE, "src"], cwd=ROOT)
    with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as files:
            files.extractall(directory, filter="data")
        archived_src = Path(directory) / "src"
        # Use the import name at the baseline revision, before any package rename.
        package, = (path.parent.name for path in archived_src.glob("*/__init__.py"))
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(archived_src)
        result = subprocess.check_output(
            [sys.executable, __file__, "--baseline-worker", package], env=environment, text=True)
    return json.loads(result)


def count_members(symbols):
    gaps = extensions = 0
    for fact in symbols.values():
        gaps += len(fact.get("missing", {})) + len(fact.get("enum_missing", {}))
        extensions += len(fact.get("extensions", {})) + len(fact.get("enum_extensions", {}))
        child_gaps, child_extensions = count_members(fact.get("shared", {}))
        gaps += child_gaps
        extensions += child_extensions
    return gaps, extensions


def update_summary(files, check):
    lines = [
        "| Module | Shared exports | KestrelUI-only exports | Missing members | KestrelUI-only members | Matched enums |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for module in MODULES:
        data = files[f"{module}.json"]
        gaps, extensions = count_members(data["symbols"])
        lines.append(f"| {module} | {len(data['shared_exports']):,} | "
                     f"{len(data['extensions']):,} | {gaps:,} | {extensions:,} | "
                     f"{len(data['enums']):,} |")
    original = COVERAGE.read_text(encoding="utf-8")
    before, rest = original.split(SUMMARY_START, 1)
    _, after = rest.split(SUMMARY_END, 1)
    updated = f"{before}{SUMMARY_START}\n\n" + "\n".join(lines) + f"\n\n{SUMMARY_END}{after}"
    if check:
        return updated == original
    COVERAGE.write_text(updated, encoding="utf-8")
    return True


def write_json(path, payload, check):
    rendered = json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
    if check:
        return path.is_file() and path.read_text(encoding="utf-8") == rendered
    path.write_text(rendered, encoding="utf-8")
    return True


QT6_REFERENCE = ROOT / "tmp/qt6-reference/bin/python"
QT6_COVERAGE = ROOT / "docs/API_COVERAGE_QT6.md"
QT6_MODULES = (
    "QtCore", "QtGui", "QtNetwork", "QtOpenGL", "QtOpenGLWidgets", "QtPrintSupport",
    "QtSql", "QtStateMachine", "QtSvg", "QtSvgWidgets", "QtTest", "QtUiTools", "QtWidgets",
)
QT6_NAMES = re.compile(r"^(?:Q[A-Z_]\w*|Qt\w*|q[A-Z]\w*|(?:PYQT|QT)_VERSION(?:_STR)?|"
                       r"Signal(?:Instance)?|Slot|Property|ClassInfo|pyqt\w+|loadUiType)$")


def qt6_reference(package, requested):
    """Collect names, enum facts and signature arities from one installed binding."""
    result = {}
    for name in QT6_MODULES:
        try:
            module = importlib.import_module(f"{package}.{name}")
        except ModuleNotFoundError as error:
            if error.name != f"{package}.{name}":
                raise
            continue
        facts = {}
        for symbol in sorted(filter(QT6_NAMES.fullmatch, dir(module))):
            obj = getattr(module, symbol)
            fact = describe(obj, symbol, True)
            if fact["kind"] == "class" and symbol in requested.get(name, ()):
                fact["members"] = collect_class(obj, True, package)
            facts[symbol] = fact
        result[name] = facts
    core = importlib.import_module(f"{package}.QtCore")
    version = core.PYQT_VERSION_STR if package == "PyQt6" else core.__version__
    corpus = ROOT / "tmp/qt6-corpus"
    manifest = json.loads((ROOT / "tools/gallery/p22_qt6_corpus.json").read_text(encoding="utf-8"))
    sources = {corpus / path for program in manifest for path in program["hashes"]
               if path.endswith(".py")}
    paths = [
        *corpus_files(metadata.distribution("pyqtgraph"), ("pyqtgraph",)),
        *(ROOT / "examples/qt6_style").glob("*.py"),
        *sources,
    ]
    exports, members = qt6_frequency(paths, result)
    return {
        "modules": result, "version": version, "qt": core.qVersion(),
        "exports": dict(exports), "members": [[*key, count] for key, count in members.items()],
    }


def qt6_frequency(paths, surface):
    """Count exported names and member uses with a resolved receiver."""
    classes = surface_classes(surface)
    visitor = CorpusVisitor(classes)
    for path in classes:
        name = path.rsplit(".", 1)[-1]
        visitor.types[name] = (*visitor.types.get(name, ()), path)
    counts = Counter()
    for path in sorted(paths):
        with tokenize.open(path) as stream:
            tree = ast.parse(stream.read(), filename=str(path))
        visitor.env = {}
        visitor.visit(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                counts[node.id] += 1
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
                counts[node.attr] += 1
            elif isinstance(node, ast.ImportFrom):
                counts.update(alias.name for alias in node.names)
    return counts, visitor.bound


def qt6_snapshot(package, exports):
    if not QT6_REFERENCE.is_file():
        raise SystemExit(f"Set up the isolated reference in {QT6_REFERENCE.parent.parent} first.")
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"PYTHONPATH", "DISPLAY", "WAYLAND_DISPLAY"}}
    environment["QT_QPA_PLATFORM"] = "offscreen"
    process = subprocess.run(
        [str(QT6_REFERENCE), "-I", __file__, "--qt6-reference-worker", package],
        input=json.dumps(exports), text=True, check=True, stdout=subprocess.PIPE, env=environment,
    )
    return json.loads(process.stdout)


def qt6_enum_audit(modules):
    """Audit each reachable class once and require Python enum access for flat members."""
    classes = set()
    enums = set()
    checked = 0
    gaps = []

    def walk(cls):
        nonlocal checked
        if cls in classes or issubclass(cls, Enum) or not cls.__module__.startswith("kestrelui"):
            return
        classes.add(cls)
        exposed = {name: getattr(cls, name) for name in public(cls)}
        scoped = {}
        for name, obj in exposed.items():
            if isinstance(obj, type):
                if issubclass(obj, Enum):
                    scoped.setdefault(obj, []).append(name)
                    enums.add(obj)
                else:
                    walk(obj)
        for name, member in exposed.items():
            if not isinstance(member, Enum):
                continue
            checked += 1
            if not any(getattr(getattr(cls, alias), member.name, None) is member
                       for alias in scoped.get(type(member), ())):
                gaps.append(f"{cls.__module__}.{cls.__qualname__}.{name}")

    for module in modules.values():
        for name in module.__all__:
            obj = getattr(module, name)
            if isinstance(obj, type):
                if issubclass(obj, Enum):
                    enums.add(obj)
                else:
                    walk(obj)
    return {
        "classes": len(classes), "enums": len(enums),
        "scoped_members": sum(len(enum.__members__) for enum in enums),
        "flat_members": checked, "gaps": sorted(gaps),
    }


def qt6_report(check):
    from kestrelui import compat
    from kestrelui.qt6._views import BINDING_MODULES

    compat.install(("PyQt6", "PySide6"), qtpy=False)
    lines = [
        "# Qt 6 API coverage",
        "",
        "This audit compares public names on Linux and signature shapes where the",
        "binding exposes them. Implemented means all surveyed public member names",
        "are present. Partial includes shared classes with missing member names or",
        "known compatibility limits. Counts measure API shape, not behavioral parity.",
        "The ranking counts export name occurrences and member accesses with a resolved",
        "receiver across the original examples, 28 pinned third-party programs and their",
        "Python support files, and the PyQtGraph 0.14.0 wheel. A dash means the corpus",
        "did not provide a ranked match.",
        "",
    ]
    for package, supported in BINDING_MODULES.items():
        modules = {name: importlib.import_module(f"{package}.{name}")
                   for name in QT6_MODULES if name in supported}
        reference = qt6_snapshot(package, {name: module.__all__ for name, module in modules.items()})
        frequency = Counter(reference["exports"])
        bound = {(owner, name): count for owner, name, count in reference["members"]}
        lines.extend([
            f"## {package} {reference['version']} with Qt {reference['qt']}", "",
            "| Module | Implemented | Partial | Missing | Most frequent missing names (uses) |",
            "| --- | ---: | ---: | ---: | --- |",
        ])
        for name, expected in reference["modules"].items():
            actual = modules[name].__all__ if name in modules else ()
            missing = expected.keys() - set(actual)
            shared = expected.keys() & set(actual)
            partial = 0
            gaps = Counter({symbol: frequency[symbol] for symbol in missing if frequency[symbol]})
            for symbol in sorted(shared):
                obj = getattr(modules[name], symbol)
                fact = expected[symbol]
                actual_fact = describe(obj, symbol, False)
                members = fact.get("members", {})
                member_gaps = members.keys() - set(dir(obj))
                for member in member_gaps:
                    uses = bound.get((f"{name}.{symbol}", member), 0)
                    if uses:
                        owner = members[member]["owner"]
                        gaps[f"{owner}.{member}"] += uses
                if (member_gaps or actual_fact["kind"] != fact["kind"]
                        or symbol in {"QKeyCombination", "QPointerEvent", "QSinglePointEvent", "QUiLoader"}):
                    partial += 1
            ranked = sorted(gaps, key=lambda symbol: (-gaps[symbol], symbol))[:6]
            top = ", ".join(f"`{symbol}` ({gaps[symbol]})" for symbol in ranked) or "—"
            lines.append(f"| {name} | {len(shared) - partial} | {partial} | {len(missing)} | {top} |")
        extra = {name: importlib.import_module(f"{package}.{name}")
                 for name in supported - modules.keys()}
        audit = qt6_enum_audit(modules | extra)
        print(package, json.dumps(audit))
        if audit["gaps"]:
            raise RuntimeError(f"{package}: flat enum members without a scoped spelling")
        lines.extend(["", f"Enum walk: {audit['classes']} classes, {audit['enums']} enum types, "
                      f"{audit['scoped_members']} scoped member spellings and "
                      f"{audit['flat_members']} flat member occurrences.", ""])
    lines.extend([
        "## Corpus compatibility notes",
        "",
        "- The previous `QtSvg` count of six came from five imports of the module",
        "  and one module qualifier in PyQtGraph. The exporter uses the existing",
        "  `QSvgGenerator`. The nested Qt 6 `QtSvg.QtSvg` namespace was a real",
        "  unexercised gap and is now exported with `Option`. The renderer retains",
        "  KestrelUI's static SVG parser and resource policy.",
        "- The Qt for Python anchor-layout example exposes a behavioral gap.",
        "  The anchor layout derives host size from individual child hints.",
        "  Its solver does not include aggregate minimum sizes along constrained",
        "  chains, so an automatically sized host can clip and overlap items.",
        "",
    ])
    contents = "\n".join(lines)
    if check:
        return QT6_COVERAGE.read_text(encoding="utf-8") != contents
    QT6_COVERAGE.write_text(contents, encoding="utf-8")
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare with committed audit files")
    parser.add_argument("--reference-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--baseline-worker", metavar="PACKAGE", help=argparse.SUPPRESS)
    parser.add_argument("--qt6", action="store_true", help="audit Qt 6 layouts using tmp/qt6-reference")
    parser.add_argument("--qt6-reference-worker", choices=["PyQt6", "PySide6"], help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.qt6_reference_worker:
        print(json.dumps(qt6_reference(args.qt6_reference_worker, json.load(sys.stdin)), sort_keys=True))
        return 0
    if args.qt6:
        return qt6_report(args.check)
    if args.baseline_worker:
        print(json.dumps(collect(args.baseline_worker), sort_keys=True))
        return 0
    if args.reference_worker:
        reference_worker()
        return 0
    kestrel = collect("kestrelui")
    snapshot = reference_snapshot({module: sorted(symbols) for module, symbols in kestrel.items()})
    reference = snapshot["surface"]
    files = {}
    for module in MODULES:
        missing, extensions, enums, aliases = {}, {}, {}, {}
        shared = compare(kestrel[module], reference[module], module, missing, extensions, enums, aliases)
        files[f"{module}.json"] = {
            "extensions": extensions, "symbols": shared, "enums": enums,
            "shared_exports": sorted(reference[module]), "enum_aliases": aliases,
        }
        print(f"{module}: {len(reference[module])} shared exports, {len(extensions)} KestrelUI exports, {len(enums)} matched enums")
    files["ranking.json"] = ranking(baseline_surface(), reference, snapshot)
    files["remaining_ranking.json"] = ranking(kestrel, reference, snapshot)
    stale = [name for name, payload in files.items() if not write_json(OUTPUT / name, payload, args.check)]
    if not update_summary(files, args.check):
        stale.append("docs/API_COVERAGE.md")
    if stale:
        print("Stale: " + ", ".join(stale), file=sys.stderr)
    return bool(stale)


if __name__ == "__main__":
    raise SystemExit(main())
