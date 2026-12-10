"""Exercise the comparison controller without the reference installation."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools.bench.vs_pyqt5 import __main__ as bench


@pytest.mark.parametrize("name", bench.NAMES)
@pytest.mark.parametrize("backend", bench.BACKENDS)
def test_invocation_uses_independent_interpreters(name, backend, monkeypatch):
    def run(command, **kwargs):
        assert command[:6] == [sys.executable if backend == "kestrelui" else str(bench.REFERENCE),
                              "-m", "tools.bench.vs_pyqt5", "--worker", backend, name]
        assert command[6:10] == ["--warmup", "1", "--runs", "3"]
        assert ("--started-ns" in command) == (name in bench.STARTUP)
        assert kwargs["cwd"] == bench.ROOT
        assert kwargs["env"]["SDL_VIDEODRIVER"] == "offscreen"
        assert kwargs["env"]["QT_QPA_PLATFORM"] == "offscreen"
        return '{"samples_ms": [1, 2, 3]}'

    monkeypatch.setattr(subprocess, "check_output", run)
    assert bench._invoke(backend, name, 1, 3) == {"samples_ms": [1, 2, 3]}


@pytest.mark.parametrize("backend", bench.BACKENDS)
def test_environment_scrubs_desktop_and_reference_import_path(backend, monkeypatch):
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "PYTHONHOME", "QT_PLUGIN_PATH", "XDG_SESSION_TYPE"):
        monkeypatch.setenv(key, "desktop")
    monkeypatch.setenv("QT_SCALE_FACTOR", "2")
    monkeypatch.setenv("PYTHONPATH", "custom")
    env = bench.child_env(backend)
    assert env["KESTRELUI_PLATFORM"] == env["QT_QPA_PLATFORM"] == "offscreen"
    assert env["QT_SCALE_FACTOR"] == "1"
    assert env["KESTRELUI_ANIMATIONS"] == "0"
    assert env["PYTHONNOUSERSITE"] == "1"
    assert env.get("PYTHONPATH") == ("custom" if backend == "kestrelui" else None)
    assert {"DISPLAY", "WAYLAND_DISPLAY", "PYTHONHOME", "QT_PLUGIN_PATH", "XDG_SESSION_TYPE"}.isdisjoint(env)


@pytest.mark.parametrize("warmup,runs,profile", [(0, 1, False), (1, 3, True), (2, 4, False)])
def test_startup_samples_launch_fresh_children(warmup, runs, profile, monkeypatch):
    calls = []
    target = Path("startup.prof") if profile else None

    def invoke(backend, name, discard, count, path=None):
        calls.append(path)
        assert (backend, name, discard, count) == ("kestrelui", "startup.form", 0, 1)
        return {"samples_ms": [len(calls)], "binding": backend}

    monkeypatch.setattr(bench, "_invoke", invoke)
    assert bench.run_backend("kestrelui", "startup.form", warmup, runs, target) == {
        "binding": "kestrelui", "samples_ms": list(range(warmup + 1, warmup + runs + 1)),
    }
    assert calls == [None] * (warmup + runs) + ([target] if profile else [])


@pytest.mark.parametrize("samples,runs", [([], 1), ([1, 2], 1), ([0], 1), ([-1], 1),
                                         ([float("inf")], 1), ([float("nan")], 1)])
def test_reject_invalid_timings(samples, runs):
    with pytest.raises(ValueError, match="missing or invalid"):
        bench._checked_summary(samples, runs)


@pytest.mark.parametrize("args", [
    ["--runs", "0"], ["--warmup", "-1"], ["--scenario", "unknown"], ["--backend", "unknown"],
    ["--worker", "other", "view.list"], ["--worker", "kestrelui", "other"],
    ["--worker", "kestrelui", "startup.form"],
])
def test_cli_rejects_invalid_arguments(args):
    with pytest.raises(SystemExit, match="2"):
        bench.main(args)


@pytest.mark.parametrize("backend", ["kestrelui", "pyqt5", None])
def test_report_includes_raw_samples_and_ratio(tmp_path, monkeypatch, backend):
    reference = tmp_path / "reference"
    reference.touch()
    monkeypatch.setattr(bench, "REFERENCE", reference)
    calls = []

    def run(binding, name, warmup, runs, profile):
        calls.append((binding, name, warmup, runs, profile))
        return {"samples_ms": [4, 2, 3] if binding == "kestrelui" else [2, 1, 1],
                "python": "3.12", "binding": binding}

    monkeypatch.setattr(bench, "run_backend", run)
    target = tmp_path / "report" / "result.json"
    args = ["--scenario", "view.table", "--scenario", "view.table", "--json", str(target),
            "--profile", str(tmp_path / "profiles")]
    if backend:
        args += ["--backend", backend]
    assert bench.main(args) == 0
    report = json.loads(target.read_text())
    assert report["dpr"] == 1 and report["runs"] == 3 and report["warmup"] == 1
    row, = report["scenarios"]
    backends = (backend,) if backend else bench.BACKENDS
    assert row["name"] == "view.table"
    assert set(report["toolkits"]) == set(backends)
    for binding, call in zip(backends, calls, strict=True):
        profile = tmp_path / "profiles" / "view.table.prof" if binding == "kestrelui" else None
        assert call == (binding, "view.table", 1, 3, profile)
        expected = {"median_ms": 3, "p95_ms": 4, "samples_ms": [4, 2, 3]} if binding == "kestrelui" else {
            "median_ms": 1, "p95_ms": 2, "samples_ms": [2, 1, 1],
        }
        assert row[binding] == expected
    assert row.get("median_ratio") == (None if backend else 3)


def test_reference_worker_refuses_the_normal_test_environment():
    if Path(sys.prefix).resolve() == bench.SCRATCH.resolve():
        pytest.fail("test suite must use the KestrelUI environment")
    with pytest.raises(RuntimeError, match="reference must run"):
        bench._worker("pyqt5", "view.table", 1, 3, None, None)


def test_missing_reference_is_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bench, "REFERENCE", tmp_path / "absent")
    with pytest.raises(SystemExit, match="2"):
        bench.main(["--scenario", "view.list"])
    assert "benchmark-only PyQt5 environment" in capsys.readouterr().err


@pytest.mark.parametrize("name", [*bench.STARTUP, "widgets.create", "view.tree_expand", "painter.image"])
def test_kestrelui_worker_executes_the_shared_api(name):
    result = bench.run_backend("kestrelui", name, 0, 1)
    expected = "KestrelUI native" if name == "startup.native" else "KestrelUI runtime alias"
    assert result["binding"] == expected
    assert bench._checked_summary(result["samples_ms"], 1)["median_ms"] > 0
