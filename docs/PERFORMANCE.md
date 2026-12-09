# KiteUI performance

## Run and compare

Run from the repository root with a Python environment that has KiteUI
installed. The benchmark runner uses the in-process offscreen backend at DPR 1
and 2, and disables animations. It does not require an SDL window or a desktop
session.

```sh
python -m tools.bench --json tmp/bench/current.json \
  --compare tools/bench/baselines/main-e502393.json
```

The comparison reports the percentage change in elapsed time for each scenario
and DPR. Negative values mean that the current run takes less time. JSON
includes the revision label, Python version, platform, total elapsed time,
raw samples, median, and nearest-rank p95 in milliseconds. Defaults are one
untimed warm-up and three samples per workload and DPR. With three samples
p95 is the slowest sample. Use more runs for analysis of tail latency.

The startup cases use a fresh interpreter for each sample, with time measured
inside that interpreter. First-frame measurements include imports,
application construction, window construction, and presentation. Other
scenarios prepare fresh state before each sample and time the operation
through the following paint where applicable. The plain text and rich text
load, scroll, and edit operations have distinct timings. The queued signal
case includes worker startup, delivery verification, and shutdown.

The committed baseline uses main at `e502393`. For comparisons on another
machine, use the same benchmark revision, installed dependencies, fonts,
Python interpreter, and otherwise idle host for both sets of measurements.

```sh
mkdir -p tmp/bench-main
git archive e502393 src | tar -x -C tmp/bench-main
PYTHONPATH=tmp/bench-main/src python -m tools.bench --revision e502393 \
  --json tmp/bench/main-local.json
PYTHONPATH=src python -m tools.bench --json tmp/bench/current.json \
  --compare tmp/bench/main-local.json
```

The Linux CI benchmark job uploads the same JSON as a non-blocking artifact.
The root-level [large documents example](../examples/large_documents.py)
exercises the editor and a virtual list interactively.

## Profile one workload

Use the same command with `--scenario` and `--dpr` to select a workload.
`--profile DIR` writes one separate cProfile sample after the timing
samples. Profiling overhead is excluded from the JSON metrics.

```sh
PYTHONPATH=src python -m tools.bench --scenario paint.table_scroll --dpr 1 \
  --profile tmp/bench/profile
python -m pstats tmp/bench/profile/paint.table_scroll-1x.prof
# At the pstats prompt, enter: sort time
# Then enter: stats 10
```

A queued-delivery profile records the emitting thread. The benchmark wall
time also includes work on the receiver thread.

## Design

- QtWidgets resolves and caches exports on first access. The export list
  drives wildcard imports and names are visible through `dir()`. CBOR, SVG
  and the regular-expression compiler load on demand. The first concrete
  widget import still initializes the widget package and its style registry.
- The text engine shares short, unstyled ASCII paragraphs between width
  probes and paint layout. It uses the single-run path only if the primary
  face covers printable ASCII and the bidi level is uniform. Other text
  follows the full itemization path. Width-only metrics reuse the shaping
  logic without allocating caret or paint geometry.
- The document index has a constant-time lookup inside its last block.
  Edits before that block adjust its start. Structural edits rebuild the
  prefix index. Text contents, cursor movement, and undo share the existing
  document edit path.
- Direct plain Python callables avoid the weak receiver and sender-context
  path. Snapshot ordering, argument trimming, signal blocking, and
  connection type semantics still apply.
- The paint kernel clips and merges its private damage region in place.
  Public operations on `QRegion` still produce independent results. Integer
  rectangle overlap tests avoid intermediate rectangle allocation on the
  common nonnegative-extents path.

## Test workers

Install `.[dev]` to use pytest-xdist. Use `SDL_VIDEODRIVER=offscreen` with
`KITEUI_PLATFORM` unset for the full suite so the SDL event tests exercise
the native dispatcher. Run `python -m pytest -n 0` for a single process or
`python -m pytest -n auto` for local workers.

The docs-site fixture builds once in the test session's temporary directory.
Workers acquire a shared lock and consume the completed build after the
readiness marker is published. Each worker caches its fixture result.
Tests that assert timing budgets use the `perf` marker and shared
`perf_budget` fixture. The serial suite uses the original thresholds.
Within xdist workers or with `KITEUI_PERF_TESTS=0`, the fixture multiplies
upper bounds by five to accommodate scheduling and cache contention. The
workloads, minimum timer delays and functional assertions still run. The
scrolling and hover tests measure wall time in serial and process CPU time
in workers. Run `python -m pytest -n 0 -m perf` on an idle host for an
unscaled check.

pytest-xdist 3.8.0 is MIT-licensed and appears only in the `dev` extra.
[Upstream license](https://github.com/pytest-dev/pytest-xdist/blob/v3.8.0/LICENSE)

| Full-suite mode | Tests passed | Wall time |
| --- | ---: | ---: |
| `-n 0` | 17,008 | 124.60 s |
| `-n auto`, run 1 | 17,008 | 35.01 s |
| `-n auto`, run 2 | 17,008 | 35.73 s |
| `-n auto`, run 3 | 17,008 | 37.44 s |

These runs used Python 3.12.16 on Linux with 16 local xdist workers and the
Unicode 16 conformance files. Median parallel wall time was 35.73 s, a
3.49× speedup over the single-process run.

## Full benchmark run

The committed main run took 123.10 s and the branch run took 92.60 s on
Linux with an AMD Ryzen 7 9700X and Python 3.12.16. The runs used Skia 144.1
and uharfbuzz 0.57.0. The table shows medians in milliseconds. The
suite recorded the p95 and individual samples for both scales in JSON.

Host activity varied between the two full runs. Several workloads were
measured again with adjacent main and branch samples, as shown below.

| Scenario | Main 1× | Current 1× (change) | Main 2× | Current 2× (change) |
| --- | ---: | ---: | ---: | ---: |
| startup.import | 204.706 | 0.166 (-99.9%) | 205.517 | 0.170 (-99.9%) |
| startup.first_widget | 232.208 | 203.929 (-12.2%) | 230.434 | 230.847 (+0.2%) |
| startup.first_tour | 263.806 | 272.166 (+3.2%) | 264.715 | 251.976 (-4.8%) |
| layout.grid_resize | 305.248 | 273.636 (-10.4%) | 339.352 | 333.684 (-1.7%) |
| layout.nested_boxes | 8.836 | 9.184 (+3.9%) | 9.103 | 9.411 (+3.4%) |
| layout.form_resize | 146.973 | 168.660 (+14.8%) | 189.529 | 206.716 (+9.1%) |
| paint.tour_repaint | 2.216 | 2.290 (+3.3%) | 2.590 | 2.812 (+8.6%) |
| paint.hover_sweep | 104.369 | 102.394 (-1.9%) | 108.960 | 109.119 (+0.1%) |
| paint.table_scroll | 348.447 | 303.273 (-13.0%) | 383.486 | 323.731 (-15.6%) |
| paint.tree_expand | 5.373 | 5.339 (-0.6%) | 6.356 | 7.283 (+14.6%) |
| paint.plain_open | 140.647 | 159.822 (+13.6%) | 143.282 | 156.940 (+9.5%) |
| paint.plain_scroll | 2.288 | 2.431 (+6.2%) | 3.332 | 3.361 (+0.9%) |
| paint.plain_type | 30.784 | 31.010 (+0.7%) | 32.124 | 31.809 (-1.0%) |
| paint.rich_load | 19.155 | 23.166 (+20.9%) | 20.786 | 24.544 (+18.1%) |
| paint.rich_scroll | 22.400 | 20.934 (-6.5%) | 28.031 | 29.774 (+6.2%) |
| paint.graphics_pan_zoom | 19.484 | 19.967 (+2.5%) | 21.113 | 23.860 (+13.0%) |
| text.mixed_layout | 2893.525 | 3282.291 (+13.4%) | 2857.156 | 3268.637 (+14.4%) |
| text.horizontal_advance | 6909.652 | 2531.524 (-63.4%) | 6849.805 | 2703.182 (-60.5%) |
| style.apply | 10.141 | 9.488 (-6.4%) | 10.712 | 10.255 (-4.3%) |
| style.switch | 3.756 | 3.693 (-1.7%) | 4.232 | 4.281 (+1.2%) |
| signals.one_slot | 249.339 | 204.864 (-17.8%) | 248.843 | 197.375 (-20.7%) |
| signals.ten_slots | 113.211 | 54.549 (-51.8%) | 112.898 | 54.932 (-51.3%) |
| signals.queued | 449.158 | 501.017 (+11.5%) | 462.730 | 496.591 (+7.3%) |

## Targeted profiles

The table lists the top three functions by self-time for each scenario's
separate cProfile sample at DPR 1. Native raster work can appear under its
Python caller. For queued signals these are emitter-thread measurements.

| Workload at DPR 1 | Main top self-times (ms) | Current top self-times (ms) |
| --- | --- | --- |
| paint.hover_sweep | `painter.py:begin` 22.7, `layout.py:_draw_ink` 20.9, `geometry.py:__init__` 13.2 | `painter.py:begin` 24.0, `layout.py:_draw_ink` 21.8, `geometry.py:__init__` 14.1 |
| paint.plain_open | `<string>:__init__` 68.9, `_textdoc_blocks.py:__init__` 40.9, `region.py:united` 13.1 | `<string>:__init__` 83.3, `_textdoc_blocks.py:__init__` 44.7, `_paint.py:update` 13.5 |
| paint.plain_scroll | `fonts.py:_skia_font` 0.5, `color.py:<genexpr>` 0.4, `geometry.py:__init__` 0.2 | `color.py:<genexpr>` 0.5, `fonts.py:_skia_font` 0.4, `geometry.py:__init__` 0.2 |
| paint.plain_type | `layout.py:_place_line` 2.8, `linebreak.py:line_breaks` 2.6, `_textedit_view.py:_paragraph_geometry` 2.5 | `layout.py:_place_line` 2.7, `_textedit_view.py:_paragraph_geometry` 2.6, `linebreak.py:line_breaks` 2.6 |
| paint.table_scroll | `fonts.py:__init__` 57.5, `enum.py:__and__` 42.7, `enum.py:_get_value` 39.0 | `enum.py:__and__` 43.9, `enum.py:_get_value` 40.5, `fonts.py:_skia_font` 28.8 |
| signals.one_slot | `signals.py:_emit` 439.2, `signals.py:emit` 196.2, `signals.py:_invoke` 124.6 | `signals.py:_emit` 408.3, `signals.py:emit` 158.3, `eventloop.py:_current_data` 96.3 |
| signals.queued | `signals.py:_emit` 480.1, `object.py:_filter_event` 107.6, `eventloop.py:_post` 73.3 | `signals.py:_emit` 479.3, `object.py:_filter_event` 112.4, `eventloop.py:_post` 73.3 |
| signals.ten_slots | `signals.py:_emit` 218.8, `signals.py:_invoke` 117.1, `builtins.len` 42.1 | `signals.py:_emit` 161.7, `_scenarios.py:slot` 38.0, `signals.py:emit` 24.6 |
| startup.first_tour | `_imp.exec_dynamic` 32.1, `fonts.py:_system_named` 31.2, `marshal.loads` 29.5 | `fonts.py:_system_named` 38.2, `fonts.py:_skia_font` 33.1, `marshal.loads` 29.9 |
| startup.first_widget | `marshal.loads` 27.0, `_imp.exec_dynamic` 19.5, `builtins.exec` 16.4 | `marshal.loads` 27.3, `builtins.exec` 16.7, `fonts.py:_metrics` 15.9 |
| startup.import | `marshal.loads` 25.5, `builtins.exec` 17.4, `_imp.exec_dynamic` 15.5 | `marshal.loads` 0.0, `posix.stat` 0.0, `posix.listdir` 0.0 |

## Adjacent measurements

Each row below uses runs of main and the branch back-to-back on the same
host, with their order reversed at DPR 2. These runs repeated the slow
readings from the full run and the hot paths with smaller or variable
changes.

| Scenario | Samples per DPR | Main → current at 1× (ms) | Main → current at 2× (ms) |
| --- | ---: | ---: | ---: |
| layout.form_resize | 7 | 151.220 → 157.194 (+4.0%) | 194.426 → 192.538 (-1.0%) |
| paint.tour_repaint | 7 | 2.262 → 2.272 (+0.4%) | 2.718 → 2.990 (+10.0%) |
| paint.hover_sweep | 7 | 107.479 → 100.436 (-6.6%) | 123.960 → 115.235 (-7.0%) |
| paint.table_scroll | 7 | 370.956 → 307.616 (-17.1%) | 390.044 → 332.998 (-14.6%) |
| paint.tree_expand | 7 | 5.391 → 5.397 (+0.1%) | 5.844 → 5.778 (-1.1%) |
| paint.plain_open | 7 | 121.029 → 121.943 (+0.8%) | 121.450 → 121.681 (+0.2%) |
| paint.plain_scroll | 7 | 2.246 → 2.295 (+2.2%) | 3.189 → 3.262 (+2.3%) |
| paint.plain_type | 7 | 31.650 → 24.507 (-22.6%) | 32.841 → 25.979 (-20.9%) |
| paint.rich_load | 7 | 19.300 → 19.958 (+3.4%) | 19.944 → 20.128 (+0.9%) |
| paint.rich_scroll | 7 | 23.161 → 20.528 (-11.4%) | 27.293 → 27.618 (+1.2%) |
| paint.graphics_pan_zoom | 3 | 18.212 → 18.304 (+0.5%) | 22.726 → 23.101 (+1.7%) |
| text.mixed_layout | 3 | 3065.476 → 2925.578 (-4.6%) | 2995.904 → 2978.102 (-0.6%) |
| signals.one_slot | 7 | 273.386 → 202.646 (-25.9%) | 270.247 → 192.834 (-28.6%) |
| signals.queued | 7 | 407.366 → 401.368 (-1.5%) | 413.123 → 424.824 (+2.8%) |

The 2× tour repaint showed a 10.0% increase in the seven-sample rerun.
Two follow-up comparisons pinned both versions to the same logical CPU
and used 30 samples per version. Medians were 3.234 → 3.024 ms (−6.5%)
and 3.083 → 2.984 ms (−3.2%). Their p95 values were 4.711 → 3.599 ms
and 3.692 → 3.628 ms. The increase did not reproduce in these follow-ups.

The cold QtWidgets import and both direct-signal workloads reached their
speed targets. The first-frame workloads still load
the widget package, initialize fonts, and render the frame, so deferring the
namespace imports leaves most of their end-to-end cost in place.

Plain-text typing improved by 20.9–22.6% in the adjacent runs. Line breaking,
line placement and paragraph geometry still account for much of the edit
cost. Scrolling already lays out the visible blocks and renders them at the
new offset. The final-block index shortcut helps cursor lookup during edits
while contributing little to a paint-heavy jump to the end.

Table scrolling improved by 14.6–17.1%. Reusing shaped paragraphs removes
some font work, and rectangle checks avoid intermediate geometry. Each new
page still queries the model and draws the visible delegates and headers.

The hover sweep improved by 6.6–7.0%. Coalescing and clipping damage in place
reduces event work. Painter setup and drawing text and chrome for the two
affected buttons dominate the remaining time.

Queued emission continues through the cross-thread event queue and affinity
checks. The direct-call optimization leaves that dispatch path intact.
