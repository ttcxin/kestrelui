"""Compare KestrelUI and PyQt5 in isolated offscreen benchmark processes."""

import argparse
import gc
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter_ns

from ..__main__ import _offscreen_env, measure, summarize

# Keep the controller free of GUI imports, including when requesting --help.
STARTUP = ("startup.form", "startup.native")
KESTRELUI_ONLY = {"startup.native"}

NAMES = (
    *STARTUP, "widgets.create", "view.list", "view.table", "view.tree_expand",
    "text.plain", "text.rich", "graphics.scene", "painter.image", "style.tree",
    "signals.direct", "signals.queued", "layout.resize", "layout.resize_paint",
)
BACKENDS = ("kestrelui", "pyqt5")
ROOT = Path(__file__).resolve().parents[3]
SCRATCH = ROOT / "tmp" / "pyqt5-venv"
REFERENCE = SCRATCH / "bin" / "python"


def child_env(backend):
    """Give each binding an isolated offscreen environment at DPR 1."""
    env = _offscreen_env()
    for key in tuple(env):
        if key.startswith("QT_") or key in {"PYTHONHOME", "XDG_SESSION_TYPE"}:
            env.pop(key)
    env.update(PYTHONNOUSERSITE="1", QT_QPA_PLATFORM="offscreen", QT_SCALE_FACTOR="1")
    if backend == "pyqt5":
        env.pop("PYTHONPATH", None)
    return env


def _worker(backend, name, warmup, runs, profile, started_ns):
    def start():
        if backend == "kestrelui":
            from kestrelui.compat import install
            install(qtpy=False)
        from PyQt5 import QtCore, sip
        from PyQt5.QtWidgets import QApplication

        app = QApplication([])
        app.setQuitOnLastWindowClosed(False)
        return app, sip, QtCore

    if backend == "pyqt5" and Path(sys.prefix).resolve() != SCRATCH.resolve():
        raise RuntimeError(f"reference must run in {SCRATCH}")

    if name in STARTUP:
        def first_frame():
            from ._startup import first_frame as show_form

            if name == "startup.native":
                from kestrelui import QtWidgets

                app = QtWidgets.QApplication([])
                return app, None, show_form(app, QtWidgets)
            app, _, qt = start()
            from PyQt5 import QtWidgets

            return app, qt, show_form(app, QtWidgets)

        if profile is None:
            app, qt, _form = first_frame()
            ms = (perf_counter_ns() - started_ns) / 1_000_000
        else:
            result = []
            ms = measure(lambda: result.extend(first_frame()), profile)
            app, qt, _form = result
        samples = [ms]
    else:
        app, sip, qt = start()
        from . import _workloads
        samples = []
        for i in range(warmup + runs + bool(profile)):
            gc.collect()
            operate, verify = _workloads.SCENARIOS[name](app)
            try:
                sample_profile = profile if i == warmup + runs else None
                ms = measure(operate, sample_profile)
                verify()
                if warmup <= i < warmup + runs:
                    samples.append(ms)
            finally:
                del operate, verify
                for window in app.topLevelWidgets():
                    if not sip.isdeleted(window):
                        sip.delete(window)
                app.processEvents()
    return {
        "samples_ms": samples,
        "python": platform.python_version(),
        "binding": (qt.PYQT_VERSION_STR if backend == "pyqt5" else
                    "KestrelUI runtime alias" if qt is not None else "KestrelUI native"),
        "qt": qt.qVersion() if backend == "pyqt5" else None,
    }


def _invoke(backend, name, warmup, runs, profile=None):
    python = sys.executable if backend == "kestrelui" else str(REFERENCE)
    command = [python, "-m", __package__, "--worker", backend, name, "--warmup",
               str(warmup), "--runs", str(runs)]
    if profile is not None:
        command += ["--profile", str(profile)]
    if name in STARTUP:
        command += ["--started-ns", str(perf_counter_ns())]
    output = subprocess.check_output(command, cwd=ROOT, env=child_env(backend), text=True,
                                     timeout=120 + (warmup + runs) * 30)
    return json.loads(output)


def run_backend(backend, name, warmup, runs, profile=None):
    """Collect unprofiled samples plus an optional separate KestrelUI profile."""
    if name not in STARTUP:
        return _invoke(backend, name, warmup, runs, profile)
    results = [_invoke(backend, name, 0, 1) for _ in range(warmup + runs)]
    if profile:
        _invoke(backend, name, 0, 1, profile)
    return results[-1] | {
        "samples_ms": [result["samples_ms"][0] for result in results[warmup:]],
    }


def _checked_summary(samples, runs):
    if len(samples) != runs or any(not math.isfinite(sample) or sample <= 0 for sample in samples):
        raise ValueError("worker returned missing or invalid timing samples")
    return summarize(samples)


def main(argv=None):
    """Print median, nearest-rank p95 and KestrelUI/PyQt5 median ratios."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--scenario", choices=NAMES, action="append")
    parser.add_argument("--backend", choices=BACKENDS, help="collect only one toolkit")
    parser.add_argument("--profile", type=Path, help="write one extra KestrelUI cProfile sample per scenario")
    parser.add_argument("--json", type=Path, help="write raw samples and summaries")
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    parser.add_argument("--started-ns", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.runs < 1 or args.warmup < 0:
        parser.error("--runs must be positive and --warmup must be nonnegative")
    if args.worker:
        backend, name = args.worker
        if backend not in BACKENDS or name not in NAMES or backend == "pyqt5" and name in KESTRELUI_ONLY:
            parser.error("invalid worker backend or workload")
        if name in STARTUP and args.started_ns is None:
            parser.error("startup worker requires a parent timestamp")
        print(json.dumps(_worker(backend, name, args.warmup, args.runs, args.profile, args.started_ns)))
        return 0
    names = tuple(dict.fromkeys(args.scenario or NAMES))
    backends = (args.backend,) if args.backend else BACKENDS
    shared = any(name not in KESTRELUI_ONLY for name in names)
    if not shared and args.backend == "pyqt5":
        parser.error("this workload is only available on KestrelUI")
    if "pyqt5" in backends and shared and not REFERENCE.is_file():
        parser.error(f"create the benchmark-only PyQt5 environment at {SCRATCH}")
    if args.profile and "kestrelui" in backends:
        args.profile.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 1, "platform": platform.platform(), "dpr": 1,
              "warmup": args.warmup, "runs": args.runs, "toolkits": {}, "scenarios": []}
    for name in names:
        row = {"name": name}
        fields = [f"{name:19}"]
        for backend in backends:
            if backend == "pyqt5" and name in KESTRELUI_ONLY:
                continue
            profile = args.profile.resolve() / f"{name}.prof" if args.profile and backend == "kestrelui" else None
            result = run_backend(backend, name, args.warmup, args.runs, profile)
            row[backend] = summary = _checked_summary(result.pop("samples_ms"), args.runs)
            report["toolkits"][backend] = result
            fields.append(f"{backend} {summary['median_ms']:9.3f} / {summary['p95_ms']:9.3f} ms")
        if {"kestrelui", "pyqt5"} <= row.keys():
            row["median_ratio"] = row["kestrelui"]["median_ms"] / row["pyqt5"]["median_ms"]
            fields.append(f"{row['median_ratio']:6.2f}x")
        if len(fields) > 1:
            report["scenarios"].append(row)
            print("  ".join(fields), flush=True)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
