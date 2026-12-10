"""Re-run original and rewritten advanced workflows across display scales."""

import ast
from pathlib import Path
import shutil

import pytest

from tests.compat.test_corpus import run

APPS = Path(__file__).resolve().parent / "apps2"
SOURCES = sorted(APPS.glob("*.py"))
SCALES = [
    pytest.param(str(scale), id=f"dpr-{scale}")
    for scale in (1, 1.25, 1.5, 1.75, 2, 3)
]


@pytest.fixture(scope="module")
def rewritten_corpus(tmp_path_factory):
    """Rewrite a fresh copy and validate its imports and idempotence."""
    directory = tmp_path_factory.mktemp("p11-corpus") / "apps2"
    shutil.copytree(APPS, directory, ignore=shutil.ignore_patterns("__pycache__"))
    result = run("-m", "kestrelui.port", "--write", directory)
    assert result.returncode == 0, result.stderr
    assert result.stderr.partition("Unsupported names:\n")[2] == "  (none found)\n"
    assert run("-m", "kestrelui.port", "--check", directory).returncode == 0
    return directory


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
def test_advanced_source_is_standalone_pyqt5(source):
    text = source.read_text(encoding="utf-8")
    assert 100 <= len(text.splitlines()) <= 400
    modules = {node.module.split(".")[0] for node in ast.walk(ast.parse(text))
               if isinstance(node, ast.ImportFrom)}
    assert "PyQt5" in modules and "kestrelui" not in modules


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
@pytest.mark.parametrize("scale", SCALES)
def test_advanced_original_with_runtime_alias(source, scale):
    result = run("-m", "kestrelui.run", source, "--frames", "3",
                 overrides={"QT_SCALE_FACTOR": scale})
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr


@pytest.mark.parametrize("source", SOURCES, ids=lambda source: source.stem)
@pytest.mark.parametrize("scale", SCALES)
def test_advanced_rewrite_without_runtime_alias(source, rewritten_corpus, scale):
    target = rewritten_corpus / source.name
    assert target.read_bytes() != source.read_bytes()
    result = run(target, "--frames", "3",
                 overrides={"QT_SCALE_FACTOR": scale})
    assert result.returncode == 0 and "Traceback" not in result.stderr, result.stderr
