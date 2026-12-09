"""Report PyQt5 import rewrites and unavailable names without running the input."""

import argparse
import ast
from functools import cache
import importlib
from pathlib import Path
import re
import sys
import tokenize


_COMPAT_MODULES = frozenset({"QtCore", "QtGui", "QtPrintSupport", "QtSvg", "QtWidgets", "sip", "uic"})
_QT_NAME = re.compile(r"(?:Q[A-Z]\w*|Qt|pyqt\w+|q[A-Z]\w*|QT_VERSION_STR|PYQT_VERSION_STR)")


def _qt_path(path):
    return path == "PyQt5" or path.startswith("PyQt5.")


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return [node.id, *reversed(parts)]
    return []


@cache
def _public_names(module):
    return frozenset(importlib.import_module(f"kiteui.{module}").__all__)


def _missing(path):
    parts = path.split(".")
    if len(parts) < 2:
        return None
    _, module, *names = parts
    if module not in _COMPAT_MODULES:
        return ".".join(parts[:3])
    if names and (names[0] not in _public_names(module)
                  or module == "sip" and names[0] in {"wrapinstance", "unwrapinstance"}):
        return f"PyQt5.{module}.{names[0]}"
    return None


def _scan(tree):
    rewrites = {}
    missing = set()
    bindings = {}
    stars = set()
    defined = set()

    def record(path):
        unsupported = _missing(path)
        if unsupported:
            missing.add(unsupported)

    def bind(name, path):
        bindings.setdefault(name, set()).add(path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            defined.add(node.id)
        elif isinstance(node, ast.arg):
            defined.add(node.arg)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            defined.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            defined.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
        if isinstance(node, ast.Import):
            if not any(_qt_path(alias.name) for alias in node.names):
                continue
            names = []
            for alias in node.names:
                name = alias.name
                replacement = name
                local = alias.asname
                if _qt_path(name):
                    record(name)
                    replacement = "kiteui" + name.removeprefix("PyQt5")
                    if alias.asname:
                        bind(alias.asname, name)
                    else:
                        bind("PyQt5", "PyQt5")
                        if name == "PyQt5":
                            local = "PyQt5"
                names.append(replacement + (f" as {local}" if local else ""))
            if any(_qt_path(a.name) and "." in a.name and not a.asname for a in node.names):
                names.append("kiteui as PyQt5")
            rewrite = "import " + ", ".join(names)
        elif isinstance(node, ast.ImportFrom) and not node.level and _qt_path(node.module or ""):
            for alias in node.names:
                if alias.name == "*":
                    record(node.module)
                    stars.add(node.module)
                else:
                    path = f"{node.module}.{alias.name}"
                    record(path)
                    bind(alias.asname or alias.name, path)
            names = ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in node.names)
            rewrite = f"from kiteui{node.module.removeprefix('PyQt5')} import {names}"
        else:
            continue
        rewrites.setdefault(node.lineno, []).append(rewrite)

    wildcard = next(iter(stars)) if len(stars) == 1 else None
    for node in ast.walk(tree):
        if (wildcard and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                and node.id not in defined and _QT_NAME.fullmatch(node.id)):
            record(f"{wildcard}.{node.id}")
        if not isinstance(node, ast.Attribute) or not isinstance(node.ctx, ast.Load):
            continue
        parts = _dotted(node)
        if parts:
            base, *suffix = parts
            for path in bindings.get(base, ()):
                record(".".join([path, *suffix]))

    return rewrites, missing, stars


def main(argv=None):
    """Scan a Python file or directory, printing import rewrites and missing names."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    options = parser.parse_args(argv)
    path = options.path
    if path.is_dir():
        files = sorted(file for file in path.rglob("*.py") if not any(
            part.startswith(".") or part == "__pycache__" for part in file.relative_to(path).parts
        ))
    elif path.is_file():
        files = [path]
    else:
        parser.error(f"path does not exist: {path}")

    all_missing = set()
    failed = False
    translation_catalogs = False
    for file in files:
        try:
            with tokenize.open(file) as source:
                tree = ast.parse(source.read(), filename=str(file))
        except (OSError, SyntaxError, UnicodeError) as error:
            print(f"{file}: {error}", file=sys.stderr)
            failed = True
            continue
        rewrites, missing, stars = _scan(tree)
        if rewrites:
            translation_catalogs |= any(
                (isinstance(node, ast.alias) and node.name == "QTranslator")
                or (isinstance(node, ast.Attribute) and node.attr == "QTranslator")
                or (isinstance(node, ast.Constant) and isinstance(node.value, str)
                    and node.value.endswith(".qm"))
                for node in ast.walk(tree)
            )
        all_missing.update(missing)
        for line, imports in sorted(rewrites.items()):
            for rewrite in imports:
                print(f"{file}:{line}: {rewrite}")
        for module in sorted(stars):
            print(f"{file}: use explicit imports to check names from {module}.*")
    print("Unsupported names:")
    for name in sorted(all_missing):
        print(f"  {name}")
    if not all_missing:
        print("  (none found)")
    if translation_catalogs:
        print("Translations: load the Qt Linguist .ts file directly or use a Kite JSON catalog. "
              "Running lrelease is unnecessary. Binary .qm files are unsupported.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
