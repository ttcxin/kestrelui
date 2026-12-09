"""Run original gallery scripts in separate Qt processes."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from tools.ecosystem.examples import matplotlib_examples, pyqtgraph_examples, run_example


def test_matplotlib_qt_gallery(library):
    library("matplotlib")
    for path in matplotlib_examples():
        passed, output = run_example(path)
        assert passed, f"{path.name}\n{output}"


def test_pyqtgraph_example_suite(library):
    library("pyqtgraph")
    paths = pyqtgraph_examples()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip((path.name for path in paths), pool.map(run_example, paths)))
    failures = {name: output for name, (passed, output) in results.items() if not passed}
    share = 1 - len(failures) / len(paths)
    diagnostics = "\n\n".join(f"{name}\n{output}" for name, output in failures.items())
    assert share >= 0.85, f"{share:.1%} passed\n{diagnostics}"
