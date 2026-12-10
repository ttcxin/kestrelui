"""Compare cold directory listings with the pre-PERF4 tree."""

import json
from pathlib import Path
import subprocess
import sys
from textwrap import dedent

import pytest


# Generated from git archive f9c63e1 src, importing each .py module or
# package (including private ones) by name in its own Python process.
SNAPSHOT = json.loads(
    Path(__file__).with_name("data").joinpath("dir-f9c63e1.json").read_text(encoding="utf-8")
)["modules"]


QT6_ADDITIONS = {
    "kestrelui.compat": {"BINDINGS", "os"},
    "kestrelui.core": {"ClassInfo", "QKeyCombination"},
    "kestrelui.core.metaobject": {"ClassInfo"},
    "kestrelui.core.textstream": {"QTextStreamManipulator"},
    "kestrelui.core.qt": {"EnumType", "QKeyCombination"},
    "kestrelui.gui": {"QPointerEvent", "QSinglePointEvent"},
    "kestrelui.gui.events": {"QPointerEvent", "QSinglePointEvent"},
    "kestrelui.gui.miscevents": {"QSinglePointEvent"},
    "kestrelui.gui.svg": {"QtSvg"},
}


@pytest.mark.parametrize("module_name", SNAPSHOT)
def test_fresh_directory_matches_main(module_name):
    expected = sorted(set(SNAPSHOT[module_name]) | QT6_ADDITIONS.get(module_name, set()))
    if module_name == "kestrelui.core":
        expected = sorted({*expected, "_dispatch"})
    if module_name == "kestrelui.Qt":
        audit = Path(__file__).resolve().parents[2] / "docs/api_surface/QtNetwork.json"
        networking = json.loads(audit.read_text(encoding="utf-8"))["shared_exports"]
        from kestrelui.QtSql import __all__ as sql_exports

        expected = sorted({*expected, "QtNetwork", *networking, "QtSql", *sql_exports})
    result = subprocess.check_output(
        [sys.executable, "-c", dedent("""
            from importlib import import_module
            import json
            from pathlib import Path
            import sys

            module = import_module(sys.argv[1])
            before = set(sys.modules)
            directory = dir(module)
            assert set(sys.modules) == before, "dir() imported a module"

            # Private implementation names can change. Include direct child
            # modules even when lazy and the snapshot's private module aliases.
            private_modules = set(json.loads(sys.argv[2]))
            for path in map(Path, getattr(module, "__path__", ())):
                private_modules.update(p.stem for p in path.glob("_*.py") if p.stem != "__init__")
                private_modules.update(p.name for p in path.glob("_*") if (p / "__init__.py").is_file())
            print(json.dumps([name for name in directory
                              if not name.startswith("_") or name in private_modules]))
        """), module_name, json.dumps([name for name in expected if name.startswith("_")])],
        text=True,
        timeout=30,
    )
    assert json.loads(result) == expected


def test_submodules_keep_their_cold_directory_and_import_behavior():
    subprocess.run([sys.executable, "-c", dedent("""
        from importlib import import_module
        import sys

        import kestrelui.core as core
        import kestrelui.gui as gui

        assert "bitarray" in dir(core)
        assert "kestrelui.core.bitarray" not in sys.modules
        assert core.bitarray is import_module("kestrelui.core.bitarray")

        assert "glyphs" not in dir(gui)
        assert "kestrelui.gui.glyphs" not in sys.modules
        from kestrelui.gui import glyphs
        assert gui.glyphs is glyphs is import_module("kestrelui.gui.glyphs")
        assert "glyphs" in dir(gui)
    """)], check=True, timeout=30)
