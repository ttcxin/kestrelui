"""Pin benchmark sampling, comparison, and report output."""

import json

import pytest

from tools.bench import __main__ as bench


@pytest.mark.parametrize("samples,p95", [
    ([1.0], 1.0), ([1.0, 5.0], 5.0), ([1, 3, 2], 3),
    (list(range(1, 21)), 19), (list(reversed(range(1, 101))), 95),
])
def test_summary_uses_nearest_rank_and_preserves_raw_samples(samples, p95):
    report = bench.summarize(samples)
    assert report["p95_ms"] == p95
    assert report["samples_ms"] == samples
    ordered = sorted(samples)
    assert report["median_ms"] == (ordered[len(samples) // 2] + ordered[(len(samples) - 1) // 2]) / 2


def test_no_samples_is_an_error():
    with pytest.raises(ValueError):
        bench.summarize([])


@pytest.mark.parametrize("name,dpr", [
    ("startup.import", 1), ("startup.first_widget", 2), ("startup.first_tour", 1),
    ("paint.plain_open", 2), ("paint.plain_scroll", 1), ("paint.plain_type", 2),
    ("paint.table_scroll", 1), ("paint.tree_expand", 2), ("paint.hover_sweep", 1),
    ("paint.rich_load", 2), ("paint.rich_scroll", 1), ("text.mixed_layout", 2),
    ("style.apply", 1), ("style.switch", 2), ("signals.one_slot", 1),
    ("signals.ten_slots", 2), ("signals.queued", 1),
])
def test_cli_warmup_profiles_and_report(name, dpr, tmp_path, monkeypatch, capsys):
    calls = []

    def sample(scenario, scale, profile=None):
        calls.append((scenario, scale, profile))
        return float(len(calls))

    monkeypatch.setattr(bench, "_sample", sample)
    monkeypatch.setenv("DISPLAY", ":fixture")
    monkeypatch.setenv("WAYLAND_DISPLAY", "fixture")
    for key in ("KESTRELUI_PLATFORM", "SDL_VIDEODRIVER", "KESTRELUI_ANIMATIONS"):
        monkeypatch.setenv(key, "fixture")
    target = tmp_path / "out" / "run.json"
    baseline = tmp_path / "baseline.json"
    baseline.write_text(json.dumps({"scenarios": [
        {"name": name, "dpr": dpr, "median_ms": 4.0, "p95_ms": 4.0},
    ]}))
    assert bench.main([
        "--scenario", name, "--dpr", str(dpr), "--revision", "abc123", "--json", str(target),
        "--runs", "2", "--warmup", "2", "--profile", str(tmp_path), "--compare", str(baseline),
    ]) == 0
    assert calls == [(name, dpr, None)] * 4 + [(name, dpr, tmp_path / f"{name}-{dpr}x.prof")]
    report = json.loads(target.read_text())
    assert report["revision"] == "abc123"
    assert report["schema_version"] == 1
    assert report["scenarios"] == [{
        "name": name, "dpr": dpr, "median_ms": 3.5, "p95_ms": 4.0, "samples_ms": [3.0, 4.0],
    }]
    assert "-12.50%" in capsys.readouterr().out
    env = bench._offscreen_env()
    assert {"DISPLAY", "WAYLAND_DISPLAY"}.isdisjoint(env)
    assert env["KESTRELUI_PLATFORM"] == env["SDL_VIDEODRIVER"] == "offscreen"
    assert env["KESTRELUI_ANIMATIONS"] == "0"


@pytest.mark.parametrize("args", [["--runs", "0"], ["--dpr", "3"], ["--warmup", "-1"], ["--scenario", "wrong"]])
def test_invalid_arguments_exit(args):
    with pytest.raises(SystemExit, match="2"):
        bench.main(args)


def test_unmatched_scale_does_not_compare_to_other_scale():
    current = [{"name": "paint.hover_sweep", "dpr": 1, "median_ms": 1, "p95_ms": 2}]
    previous = [dict(current[0], dpr=2)]
    assert list(bench.comparison(current, previous))[0].endswith("no baseline")
