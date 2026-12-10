"""Scan, preview or rewrite Qt binding imports without executing application code."""

import argparse
import ast
import difflib
from functools import cache
import importlib
import os
from pathlib import Path
import re
import sys
import tempfile
import tokenize

from ._port_rewrite import _ROOT_TARGETS, _STAR_MODULES, dynamic_import_argument, rewrite


_COMPAT_MODULES = frozenset({"QtCore", "QtGui", "QtNetwork", "QtPrintSupport", "QtSql", "QtSvg", "QtWidgets", "sip", "uic"})
_QT_NAME = re.compile(r"(?:Q[A-Z]\w*|Qt|pyqt\w+|q[A-Z]\w*|QT_VERSION_STR|PYQT_VERSION_STR)")


def _qt_path(path):
    return path.partition(".")[0] in _ROOT_TARGETS


def _supported(module):
    return module in _COMPAT_MODULES or module in {"Qt", "QtTest"} or (
        module == "uic" and importlib.util.find_spec("kestrelui.uic") is not None
    )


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
    return frozenset(importlib.import_module(module).__all__)


def _missing(path):
    parts = path.split(".")
    root = parts[0]
    if root in {"sip", "shiboken6"}:
        return _missing(f"kestrelui.{path}")
    if root in {"PyQt6", "PySide6"} or parts[:2] == ["kestrelui", "qt6"]:
        from .qt6._views import BINDING_MODULES

        if root == "kestrelui":
            binding = "PySide6" if parts[2:3] == ["pyside"] else "PyQt6"
            relevant = parts[3:] if binding == "PySide6" else parts[2:]
        else:
            binding, relevant = root, parts[1:]
        if not relevant:
            return None
        module, *names = relevant
        if module not in BINDING_MODULES[binding]:
            return None if module in {"__version__", "__version_info__"} else path
        prefix = _ROOT_TARGETS[binding]
        if module == "QtCore" and names == ["__version__"]:
            return None
        if names and names[0] not in _public_names(f"{prefix}.{module}"):
            return f"{binding}.{module}.{names[0]}"
        return None
    if len(parts) < 2:
        return None
    root, module, *names = parts
    if module == "shiboken6":
        if names and names[0] not in {"delete", "isValid", "wrapInstance", "getCppPointer"}:
            return f"shiboken6.{names[0]}"
        return None
    if not _supported(module):
        if root == "kestrelui" and (module == "__version__"
                                or importlib.util.find_spec(f"kestrelui.{module}") is not None):
            return None
        return ".".join([root if root == "PySide2" else "PyQt5", *parts[1:3]])
    if names and (names[0] not in _public_names(f"kestrelui.{module}")
                  or module == "sip" and names[0] in {"wrapinstance", "unwrapinstance"}):
        return f"{root if root == 'PySide2' else 'PyQt5'}.{module}.{names[0]}"
    return None


def _scan(tree, *, rewritten=False):
    rewrites = {}
    missing = set()
    bindings = {}
    stars = set()
    defined = set()

    def qt_path(path):
        return _qt_path(path) or rewritten and path.partition(".")[0] == "kestrelui"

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
            if not any(qt_path(alias.name) or alias.name == "sip" for alias in node.names):
                continue
            names = []
            for alias in node.names:
                name = alias.name
                replacement = name
                local = alias.asname
                if name == "sip":
                    bind(local or "sip", "kestrelui.sip")
                    replacement = "kestrelui.sip"
                    local = local or "sip"
                elif name == "shiboken6":
                    replacement = "kestrelui.shiboken6"
                    bind(local or name, replacement)
                    local = local or name
                elif qt_path(name):
                    root, dot, module = name.partition(".")
                    record(name)
                    replacement = _ROOT_TARGETS.get(root, root) + dot + module
                    bind(local or root, name if local else root)
                    if root != "kestrelui" and not dot and not local:
                        local = root
                names.append(replacement + (f" as {local}" if local else ""))
            roots = dict.fromkeys(a.name.partition(".")[0] for a in node.names
                                  if _qt_path(a.name) and "." in a.name and not a.asname)
            names.extend(f"{_ROOT_TARGETS[root]} as {root}" for root in roots)
            rewrite = "import " + ", ".join(names)
        elif isinstance(node, ast.ImportFrom) and not node.level and qt_path(node.module or ""):
            for alias in node.names:
                if alias.name == "*":
                    record(node.module)
                    stars.add(node.module)
                else:
                    path = f"{node.module}.{alias.name}"
                    record(path)
                    bind(alias.asname or alias.name, path)
            names = ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in node.names)
            root, dot, module = node.module.partition(".")
            rewrite = f"from {_ROOT_TARGETS.get(root, root)}{dot}{module} import {names}"
        else:
            if (argument := dynamic_import_argument(node)) is not None and qt_path(argument.value):
                record(argument.value)
            if isinstance(node, ast.Assign) and (argument := dynamic_import_argument(node.value)):
                if qt_path(argument.value):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            bind(target.id, argument.value)
            continue
        rewrites.setdefault(node.lineno, []).append(rewrite)

    wildcard = next(iter(stars)) if len(stars) == 1 else None
    if {module.partition(".")[2] for module in stars} == set(_STAR_MODULES):
        wildcard = "kestrelui.Qt"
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


def _print_diff(file, original, rewritten, encoding):
    before = original.decode(encoding).splitlines(keepends=True)
    after = rewritten.decode(encoding).splitlines(keepends=True)
    for line in difflib.unified_diff(before, after, str(file), str(file)):
        if line.endswith("\n"):
            sys.stdout.write(line)
        elif line.endswith("\r"):
            sys.stdout.write(line + "\n")
        else:
            sys.stdout.write(line + "\n\\ No newline at end of file\n")


def _replace_file(file, data):
    target = file.resolve()
    staged = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            staged = Path(stream.name)
            stream.write(data)
        staged.chmod(target.stat().st_mode & 0o7777)
        os.replace(staged, target)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def _apply(files, options):
    dirty = False
    failed = False
    unsupported = set()
    for file in files:
        try:
            original = file.read_bytes()
            rewritten, encoding, _ = rewrite(original, str(file))
            tree = ast.parse(rewritten, filename=str(file))
            _, missing, _ = _scan(tree, rewritten=True)
            unsupported.update(missing)
            if rewritten == original:
                continue
            dirty = True
            if options.diff:
                _print_diff(file, original, rewritten, encoding)
            elif options.write:
                _replace_file(file, rewritten)
            else:
                print(file, file=sys.stderr)
        except (OSError, SyntaxError, UnicodeError, tokenize.TokenError) as error:
            print(f"{file}: {error}", file=sys.stderr)
            failed = True
    print("Unsupported names:", file=sys.stderr)
    for name in sorted(unsupported) or ["(none found)"]:
        print(f"  {name}", file=sys.stderr)
    if failed:
        return 2
    return int(options.check and dirty)


def main(argv=None):
    """Scan, check, preview or write migrations for a Python file or directory."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="rewrite imports in place")
    mode.add_argument("--diff", action="store_true", help="print a unified diff")
    mode.add_argument("--check", action="store_true", help="exit 1 if imports need rewriting")
    parser.add_argument("path", type=Path)
    options = parser.parse_args(argv)
    path = options.path
    apply = options.write or options.diff or options.check
    if path.is_dir():
        files = sorted(file for file in path.rglob("*.py") if file.is_file() and (apply or not any(
            part.startswith(".") or part == "__pycache__" for part in file.relative_to(path).parts
        )))
    elif path.is_file():
        files = [path]
    else:
        parser.error(f"path does not exist: {path}")

    if apply:
        return _apply(files, options)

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
        print("Translations: load the Qt Linguist .ts file directly or use a Kestrel JSON catalog. "
              "Running lrelease is unnecessary. Binary .qm catalogs that retain source and context are also supported.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
