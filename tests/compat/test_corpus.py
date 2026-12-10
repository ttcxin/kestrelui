"""Run the original applications through both migration routes."""

import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


APPS = Path(__file__).resolve().parent / "apps"
SOURCES = sorted(APPS.glob("*.py"))
ROOT = APPS.parents[2]
ENV = {**os.environ, "KESTRELUI_PLATFORM": "offscreen", "KESTRELUI_ANIMATIONS": "0",
       "PYTHONPATH": str(ROOT / "src")}


def run(*arguments, overrides=None):
    return subprocess.run([sys.executable, *map(str, arguments)], cwd=ROOT,
                          env=ENV if overrides is None else ENV | overrides, capture_output=True, text=True, timeout=20)


@pytest.fixture(scope="module")
def rewritten_corpus(tmp_path_factory):
    directory = tmp_path_factory.mktemp("p10-corpus") / "apps"
    shutil.copytree(APPS, directory, ignore=shutil.ignore_patterns("__pycache__"))
    result = run("-m", "kestrelui.port", "--write", directory)
    assert result.returncode == 0, result.stderr
    assert result.stderr.partition("Unsupported names:\n")[2] == "  (none found)\n"
    assert run("-m", "kestrelui.port", "--check", directory).returncode == 0
    return directory


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
def test_original_app_runs_with_runtime_alias(source):
    result = run("-m", "kestrelui.run", source, "--frames", "3")
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
def test_rewritten_app_runs_without_runtime_alias(source, rewritten_corpus):
    target = rewritten_corpus / source.name
    assert target.read_bytes() != source.read_bytes()
    result = run(target, "--frames", "3")
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
def test_original_source_is_standalone_pyqt5(source):
    text = source.read_text(encoding="utf-8")
    assert 100 <= len(text.splitlines()) <= 400
    packages = {node.module.split(".")[0] for node in ast.walk(ast.parse(text))
                if isinstance(node, ast.ImportFrom)}
    assert "PyQt5" in packages and "kestrelui" not in packages
