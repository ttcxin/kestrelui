# Contributing to KestrelUI

Use Python 3.11 or later, SDL2 2.24 or newer in the 2.x series, and the
development extra. The commands below run from the repository root.

```sh
uv venv -p 3.12 .venv
uv pip install -p .venv/bin/python -e '.[dev]'
```

## Tests

Use SDL's offscreen video driver and leave `KESTRELUI_PLATFORM` unset for the
whole suite so native SDL event tests exercise the SDL backend. Supply the
Unicode 16 conformance fixtures via `KESTRELUI_UCD_DIR` if they are stored
outside the checkout's `tmp/text-ucd`.

```sh
env -u DISPLAY -u WAYLAND_DISPLAY -u KESTRELUI_PLATFORM SDL_VIDEODRIVER=offscreen \
    KESTRELUI_ANIMATIONS=0 .venv/bin/python -m pytest -n 0
env -u DISPLAY -u WAYLAND_DISPLAY -u KESTRELUI_PLATFORM SDL_VIDEODRIVER=offscreen \
    KESTRELUI_ANIMATIONS=0 .venv/bin/python -m pytest -n auto
```

Tests with timing budgets use the `perf` marker. Serial runs use the
original thresholds. An xdist worker or `KESTRELUI_PERF_TESTS=0` allows five
times the upper timing budget. Workloads, lower boundaries that check
timer semantics, and functional assertions still run. Use `-n 0 -m perf`
on an idle machine to check the original limits. See the
[performance guide](docs/PERFORMANCE.md#test-workers).

## Benchmarks and galleries

```sh
.venv/bin/python -m tools.bench --json tmp/bench/current.json
.venv/bin/python tools/docs/build.py --out tmp/site
.venv/bin/python tools/gallery/p12_release.py --out tmp/gallery/p12_release
```

The docs builder captures every runnable example offscreen. The release
gallery captures the featured examples in both palettes at DPR 1 and 2.
Pass `--update-docs` to refresh the committed README images and thumbnails.
Use the [performance guide](docs/PERFORMANCE.md) to compare benchmarks or
profile a workload.

## Clean room and dependency licensing

Use public API names, signatures, enum values and documented behavior as
reference. Write original code, tests, prose and art. The
[clean-room rules](docs/DESIGN.md#2-license-and-clean-room-rules-mandatory-for-every-contributor-and-every-agent)
and [dependency policy](docs/DESIGN.md#1-goals-and-non-goals) apply to all
contributions. Review the [third-party notices](THIRD_PARTY_NOTICES.md) when
checking dependencies.
