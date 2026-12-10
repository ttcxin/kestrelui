"""Run deterministic KestrelUI workloads and compare median and p95 timings."""

import argparse
import cProfile
import gc
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter_ns

from ._scenarios import SCENARIOS

STARTUP = ("startup.import", "startup.application", "startup.first_widget", "startup.first_tour")
DPRS = (1, 2)


def summarize(samples):
    """Return milliseconds and the nearest-rank 95th percentile."""
    if not samples:
        raise ValueError("at least one sample is required")
    ordered = sorted(samples)
    return {
        "median_ms": statistics.median(ordered),
        "p95_ms": ordered[math.ceil(0.95 * len(ordered)) - 1],
        "samples_ms": samples,
    }


def _offscreen_env():
    return {
        key: value for key, value in os.environ.items()
        if key not in {"DISPLAY", "WAYLAND_DISPLAY"}
    } | {"SDL_VIDEODRIVER": "offscreen", "KESTRELUI_PLATFORM": "offscreen", "KESTRELUI_ANIMATIONS": "0"}


def measure(operation, profile=None):
    """Measure a prepared operation, optionally writing its cProfile data."""
    start = perf_counter_ns()
    if profile is None:
        operation()
    else:
        profiler = cProfile.Profile()
        profiler.runcall(operation)
        profiler.dump_stats(str(profile))
    return (perf_counter_ns() - start) / 1_000_000


def _startup_child(name, dpr, profile):
    def operation():
        import kestrelui.QtWidgets as widgets

        if name != "startup.import":
            from kestrelui.platform.offscreen import OffscreenPlatform

            if name == "startup.application":
                # Exercise the normal platform selection through QApplication([]).
                os.environ["QT_SCALE_FACTOR"] = str(dpr)
                widgets.QApplication([])
                return
            app = widgets.QApplication([], platform=OffscreenPlatform(dpr=dpr))
            if name == "startup.first_widget":
                window = widgets.QPushButton("First frame")
                window.resize(320, 120)
            else:
                from examples.widgets_tour import WidgetsTour

                window = WidgetsTour()
            window.show()
            app.processEvents()
            if window.devicePixelRatio() != dpr:
                raise RuntimeError("unexpected device pixel ratio")

    print(measure(operation, profile))


def _sample(name, dpr, profile=None):
    if name in STARTUP:
        command = [sys.executable, "-m", "tools.bench", "--startup-child", name, str(dpr)]
        if profile is not None:
            command += ["--profile", str(profile)]
        result = subprocess.check_output(command, env=_offscreen_env(), text=True, timeout=60)
        return float(result.strip())

    from kestrelui.core import delete
    from kestrelui.QtWidgets import QApplication
    from kestrelui.platform.offscreen import OffscreenPlatform

    gc.collect()
    app = QApplication([], platform=OffscreenPlatform(dpr=dpr))
    app.setQuitOnLastWindowClosed(False)
    try:
        operate = SCENARIOS[name](app)
        return measure(operate, profile)
    finally:
        delete(app)


def comparison(rows, baseline):
    """Yield readable per-DPR deltas for each matching scenario."""
    indexed = {(row["name"], row["dpr"]): row for row in baseline}
    for row in rows:
        name, dpr = row["name"], row["dpr"]
        prior = indexed.get((name, dpr))
        if prior is None:
            yield f"{name:27} {dpr}x  no baseline"
            continue
        median = (row["median_ms"] / prior["median_ms"] - 1) * 100
        p95 = (row["p95_ms"] / prior["p95_ms"] - 1) * 100
        yield f"{name:27} {dpr}x  median {median:+7.2f}%  p95 {p95:+7.2f}%"


def main(argv=None):
    """Run the CLI and serialize results if requested."""
    parser = argparse.ArgumentParser(description=__doc__)
    names = (*STARTUP, *SCENARIOS)
    parser.add_argument("--json", type=Path, help="write the run as JSON")
    parser.add_argument("--compare", type=Path, help="report deltas against this JSON")
    parser.add_argument("--runs", type=int, default=3, help="measured runs per scenario and DPR")
    parser.add_argument("--warmup", type=int, default=1, help="discarded runs per scenario and DPR")
    parser.add_argument("--scenario", choices=names, action="append", help="run only this scenario (repeatable)")
    parser.add_argument("--dpr", choices=DPRS, type=int, action="append", help="run only this DPR (repeatable)")
    parser.add_argument("--revision", help="label the source revision being measured")
    parser.add_argument("--profile", type=Path, help="also write one extra cProfile sample per workload here")
    parser.add_argument("--startup-child", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.startup_child:
        name, dpr = args.startup_child
        _startup_child(name, int(dpr), args.profile)
        return 0
    if args.runs < 1 or args.warmup < 0:
        parser.error("--runs must be positive and --warmup must be nonnegative")
    baseline = json.loads(args.compare.read_text(encoding="utf-8"))["scenarios"] if args.compare else None
    os.environ.update(_offscreen_env())
    os.environ.pop("DISPLAY", None)
    os.environ.pop("WAYLAND_DISPLAY", None)
    if args.profile:
        args.profile.mkdir(parents=True, exist_ok=True)
    start = perf_counter_ns()
    rows = []
    for name in args.scenario or names:
        for dpr in args.dpr or DPRS:
            for _ in range(args.warmup):
                _sample(name, dpr)
            samples = [_sample(name, dpr) for _ in range(args.runs)]
            row = {"name": name, "dpr": dpr, **summarize(samples)}
            rows.append(row)
            print(f"{name:27} {dpr}x  median {row['median_ms']:10.3f} ms"
                  f"  p95 {row['p95_ms']:10.3f} ms", flush=True)
            if args.profile:
                _sample(name, dpr, args.profile / f"{name}-{dpr}x.prof")
    report = {
        "schema_version": 1, "revision": args.revision, "python": platform.python_version(),
        "platform": platform.platform(), "runs": args.runs, "warmup": args.warmup,
        "elapsed_s": (perf_counter_ns() - start) / 1e9, "scenarios": rows,
    }
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if baseline is not None:
        print("\nChange in time (negative is faster)")
        print("\n".join(comparison(rows, baseline)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
