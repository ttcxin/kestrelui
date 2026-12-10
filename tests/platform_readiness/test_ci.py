"""Structure and link checks for CI's YAML subset, without external tools."""

import ast
from pathlib import Path
import re

import pytest


WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/ci.yml"


@pytest.fixture
def workflow():
    source = WORKFLOW.read_text(encoding="utf-8")
    header, jobs = source.split("\njobs:\n", 1)
    by_job = re.split(r"(?m)^  ([\w-]+):\s*$", jobs)
    assert not by_job[0].strip()
    assert len(set(by_job[1::2])) == len(by_job[1::2])
    return header, dict(zip(by_job[1::2], by_job[2::2]))


def _steps(job):
    before, after = job.split("\n    steps:\n", 1)
    chunks = re.split(r"(?m)^      - ", after)
    assert not chunks[0].strip()
    steps = {}
    for chunk in chunks[1:]:
        first, _, rest = chunk.partition("\n")
        label, sep, value = first.partition(": ")
        assert sep and label in {"name", "uses"} and value and value not in steps
        step = {label: value}
        lines = iter(rest.splitlines())
        for line in lines:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = re.fullmatch(r"        ([\w-]+):\s*(.*)", line)
            assert match, f"unsupported workflow indentation or step key: {line!r}"
            key, content = match.groups()
            assert key not in step
            if key == "run" and content == "|":
                content = "\n".join(block[10:] for block in lines)
            elif key == "with":
                assert not content
                content = dict(line.strip().split(": ", 1) for line in lines if line.strip())
            step[key] = content
        assert ("run" in step) != ("uses" in step)
        steps[value] = step
    return before, steps


def test_matrix_runner_and_python_refs(workflow):
    header, jobs = workflow
    assert '"on":\n  push:\n  pull_request:' in header
    assert "SDL_VIDEODRIVER: offscreen" in header and "KESTRELUI_PLATFORM" not in header
    assert {"test", "license-audit", "benchmarks"} <= jobs.keys()
    matrix, steps = _steps(jobs["test"])
    assert "runs-on: ${{ matrix.os }}" in matrix
    assert "fail-fast: false" in matrix
    assert re.search(r"os: \[ubuntu-latest, macos-latest, windows-latest\]", matrix)
    versions = re.search(r"python-version: (\[.*\])", matrix)
    assert ast.literal_eval(versions[1]) == ["3.11", "3.12", "3.13"]
    assert all("uv" in steps[label]["run"] and "${{ matrix.python-version }}" in steps[label]["run"]
               for label in ("Install Python", "Install KestrelUI and test dependencies"))
    assert "python -m pytest -n auto" in steps["Run the offscreen suite"]["run"]
    assert "uv build --wheel --sdist" in steps["Build wheel and sdist"]["run"]
    for job in jobs.values():
        _, entries = _steps(job)
        assert all(re.fullmatch(r"[\w-]+/[\w-]+@v\d+", step["uses"])
                   for step in entries.values() if "uses" in step)


@pytest.mark.parametrize("platform,fragments", [
    ("Linux", ["libsdl2-2.0-0", "at-spi2-core"]),
    ("macOS", ["brew install sdl2-compat", "libSDL2.dylib", "KESTRELUI_SDL2_LIBRARY", '"$GITHUB_ENV"']),
    ("Windows", ["win32-x64.zip", "Get-FileHash", "Expand-Archive", "SDL2.dll",
                 "KESTRELUI_SDL2_LIBRARY", "$env:GITHUB_ENV"]),
])
def test_os_conditioned_sdl_install(workflow, platform, fragments):
    _, steps = _steps(workflow[1]["test"])
    install = next(step for label, step in steps.items() if label.startswith("Install SDL2") and platform in label)
    assert install["if"] == f"runner.os == '{platform}'"
    assert all(fragment in install["run"] for fragment in fragments)
    assert list(steps).index(install["name"]) < list(steps).index("Run the offscreen suite")
    if platform == "Windows":
        assert install["shell"] == "pwsh"
        assert re.search(r'\$checksum = "[0-9a-f]{64}"', install["run"])


def _embedded_python(step):
    assert step["shell"] == "bash"
    start = "uv run --no-project python - <<'PY'"
    lines = step["run"].splitlines()
    assert lines[0] == start and lines[-1] == "PY"
    source = "\n".join(lines[1:-1])
    compile(source, "<workflow fixture step>", "exec")
    assert re.search(r'"[0-9a-f]{64}"', source)
    return source


def test_unicode_cache_and_download(workflow):
    header, jobs = workflow
    _, steps = _steps(jobs["test"])
    cache = steps["Cache Unicode 16 test data"]
    data = steps["Download Unicode 16 test data"]
    assert cache["uses"] == "actions/cache@v4"
    assert cache["with"]["path"] == "tmp/text-ucd"
    assert f"KESTRELUI_UCD_DIR: {cache['with']['path']}" in header
    assert cache["with"]["key"].startswith("ucd-16.0.0-conformance-")
    assert data["if"] == f"steps.{cache['id']}.outputs.cache-hit != 'true'"
    source = _embedded_python(data)
    assert all(word in source for word in ("BidiCharacterTest.txt", "auxiliary/", "Grapheme", "Word", "Sentence", "Line"))
    assert list(steps).index(cache["name"]) < list(steps).index(data["name"]) < list(steps).index(
        "Run the offscreen suite")


def test_windows_timezone_data_are_extracted_without_installing_a_package(workflow):
    _, steps = _steps(workflow[1]["test"])
    step = steps["Prepare IANA timezone fixtures (Windows)"]
    assert step["if"] == "runner.os == 'Windows'"
    assert "uv pip" not in step["run"]
    source = _embedded_python(step)
    assert all(word in source for word in ("GITHUB_ENV", "PYTHONTZPATH", "Europe/Berlin", "Europe/Stockholm"))
