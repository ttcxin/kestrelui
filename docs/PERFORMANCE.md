# KestrelUI performance

## Run and compare

Run from the repository root with a Python environment that has KestrelUI
installed. The benchmark runner uses the in-process offscreen backend at DPR 1
and 2, and disables animations. It does not require an SDL window or a desktop
session.

```sh
python -m tools.bench --json tmp/bench/current.json \
  --compare tools/bench/baselines/p17-perf4-a6708a3.json
```

The comparison reports the percentage change in elapsed time for each scenario
and DPR. Negative values mean that the current run takes less time. JSON
includes the revision label, Python version, platform, total elapsed time,
raw samples, median, and nearest-rank p95 in milliseconds. Defaults are one
untimed warm-up and three samples per workload and DPR. With three samples
p95 is the slowest sample. Use more runs for analysis of tail latency.

The standard startup cases use a fresh interpreter for each sample, with time
measured inside that interpreter. `startup.application` measures the
QtWidgets import and construction of `QApplication([])`. First-frame
measurements include imports,
application construction, window construction, and presentation. Other
scenarios prepare fresh state before each sample and time the operation
through the following paint where applicable. The plain text and rich text
load, scroll, and edit operations have distinct timings. The queued signal
case includes worker startup, delivery verification, and shutdown.

The current committed baseline records `a6708a3`. Baselines at
`72fa759`, `270d914`, `b255957`, and `e502393` support the historical comparisons below. Use the same
benchmark revision, installed dependencies, fonts, Python interpreter, and
otherwise idle host for both sets of measurements when comparing locally.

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

- QtWidgets and the core, GUI and widget packages resolve exports on first
  access. Wildcard imports resolve the existing names, and `dir()` lists
  deferred exports. KestrelStyle loads the registered renderer for each requested
  control or metric. An alias install registers the finder before the first
  binding import. QApplication construction defers system font discovery,
  generated Unicode tables and inline HTML parsing.
- The font resolver caches named system matches and explicit style lookups
  against Skia's process font manager. Registering or removing an application
  font advances the resolver revision and clears primary and fallback-cluster
  choices. Locale and resolved face identity participate in the text cache keys.
- Unwrapped, left-aligned printable ASCII item labels can draw a cached
  HarfBuzz/Skia glyph blob within the normal cell clip. Cache keys retain the
  font specification, resolved face and locale. The run shaper keys by text,
  font features, script and direction. Item roles, style and palette are read
  during painting. Built-in header painting reuses a style option across
  visible sections, and opaque solid grid dividers use one Skia path.
- The text engine shares short, printable, unstyled paragraphs between width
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
`KESTRELUI_PLATFORM` unset for the full suite so the SDL event tests exercise
the native dispatcher. Run `python -m pytest -n 0` for a single process or
`python -m pytest -n auto` for local workers.

The docs-site fixture builds once in the test session's temporary directory.
Workers acquire a shared lock and consume the completed build after the
readiness marker is published. Each worker caches its fixture result.
Tests that assert timing budgets use the `perf` marker and shared
`perf_budget` fixture. The serial suite uses the original thresholds.
Within xdist workers or with `KESTRELUI_PERF_TESTS=0`, the fixture multiplies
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

## Historical full benchmark run at b255957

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

## Offscreen paint regression follow-up

The offscreen backend keeps a separate front buffer for the first
presentation and subsequent steady-state paints. Skia can then draw into
the backing store without first detaching it from a snapshot of the
presented frame. A replaced backing store can still present its first full
frame as a snapshot, avoiding a second raster allocation at every resize.
Its next partial flush copies the snapshot into the front buffer before
updating the dirty pixels. Widget painting also clips rectangular damage
using Skia's existing rectangle bounds.

The baseline combines two rounds of nine measured samples per scenario
and DPR, with one warm-up per side in each round. Main at `f2e187e` and
KestrelUI at `72fa759` used the same benchmark harness, CPython 3.12.16,
Skia 144.1, offscreen presentation and fonts on a Ryzen 7 9700X. The two
revisions alternated within each pair with CPU affinity 2–5 and
`OPENBLAS_NUM_THREADS=1`.

| Scenario | DPR | Round 1 main → branch (ms) | Round 2 main → branch (ms) |
| --- | ---: | ---: | ---: |
| `paint.tree_expand` | 1 | 9.077 → 6.734 (-25.81%) | 5.216 → 4.948 (-5.15%) |
| `paint.tree_expand` | 2 | 8.064 → 7.422 (-7.97%) | 5.739 → 5.303 (-7.60%) |
| `paint.rich_load` | 1 | 21.763 → 20.714 (-4.82%) | 19.297 → 19.268 (-0.15%) |
| `paint.rich_load` | 2 | 22.720 → 23.169 (+1.97%) | 20.606 → 20.259 (-1.68%) |
| `paint.graphics_pan_zoom` | 1 | 20.241 → 18.495 (-8.62%) | 17.851 → 15.916 (-10.84%) |
| `paint.graphics_pan_zoom` | 2 | 23.741 → 22.355 (-5.84%) | 20.916 → 19.665 (-5.98%) |

Across all 23 scenarios at both DPRs, the largest median increase was
6.85% in `startup.import` at DPR 1.

The five-sample KestrelUI head-to-head confirmation on CPU 6 measured
3.67 ms per resize step and 14.80 ms per painted step. Two other
batches measured 16.67 and 16.83 ms per painted step.

## Compared with PyQt5

From the repository root, use an existing KestrelUI environment and create a
separate reference environment from binary wheels. Use the same Python version
in both environments.

```sh
uv venv -p "$(command -v python3)" tmp/pyqt5-venv
UV_CACHE_DIR="$PWD/tmp/uv-cache" uv pip install -p tmp/pyqt5-venv/bin/python --only-binary :all: \
  PyQt5==5.15.11 PyQt5-Qt5==5.15.18 PyQt5-sip==12.20.1
PYTHONPATH=src python3 -m tools.bench.vs_pyqt5 --runs 5 \
  --json tmp/bench/vs-pyqt5.json
```

The shared workloads run in fresh toolkit-specific subprocesses. KestrelUI
installs its runtime alias and uses its in-process offscreen backend. The
reference runs only in `tmp/pyqt5-venv` with `QT_QPA_PLATFORM=offscreen`. PyQt5
serves as an external black-box timing reference. The KestrelUI runtime and test environments use the project’s normal
dependencies. Timings cover calls through the public API and offscreen painting.

Both toolkits run at DPR 1 with their default style, fonts and widget metrics.
The runner discards one warm-up and takes three samples by default, the same
policy as `tools.bench`. The table uses five measured samples. The p95 uses
the nearest rank and equals the slowest sample with this count. Startup
samples use a fresh interpreter each time. They start at process launch and
end after the first paint of a 20-widget form. `startup.form` goes through
the runtime alias and `startup.native` uses `kestrelui.QtWidgets` directly.
The native workload runs only on KestrelUI. Other workloads prepare fresh
objects in the toolkit's worker and time the operation and its event pumps.
Verification and cleanup happen after timing. `--scenario` can be repeated
to isolate workloads. `--profile DIR` adds a separate cProfile sample on KestrelUI.

The list and table attach a virtual 100,000-row model, scroll 50 evenly spaced
positions and select the last row. Tree timing covers expand-all on a prepared
10,000-node model. Each editor loads its document and scrolls 20 positions.
Plain text also types 200 characters via QTest. Graphics timing includes
building, panning and zooming a scene of 10,000 rectangles. Painter timing
includes 10,000 each of lines, rectangles and short text runs. The nested form is resized
50 times with updates disabled in `layout.resize` to isolate geometry.
`layout.resize_paint` enables updates on the same form and verifies paint
delivery for the size-changing steps. The standard runner's
`view.table_paint` scrolls to a new page and verifies a full viewport
paint of 40 rows by 12 columns at DPR 1 and 2.

The measurements used Ubuntu 26.04.1 LTS, Linux 7.0.0-44-generic x86-64,
an AMD Ryzen 7 9700X (8 cores, 16 threads), CPython 3.12.16, Skia 144.1,
uharfbuzz 0.57.0 and the host fontconfig fonts. The reference wheel ran
PyQt5 5.15.11 with Qt 5.15.18. All times are in milliseconds.

| Scenario | KestrelUI median | KestrelUI p95 | PyQt5 median | PyQt5 p95 | KestrelUI / PyQt5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `startup.form` | 249.793 | 255.722 | 36.797 | 38.357 | 6.79× |
| `widgets.create` | 38.545 | 38.688 | 3.414 | 3.443 | 11.29× |
| `view.list` | 117.504 | 118.211 | 528.394 | 539.544 | 0.22× |
| `view.table` | 653.006 | 671.194 | 69.018 | 69.405 | 9.46× |
| `view.tree_expand` | 8.683 | 8.780 | 1.753 | 2.045 | 4.95× |
| `text.plain` | 359.979 | 360.434 | 130.143 | 133.165 | 2.77× |
| `text.rich` | 177.827 | 179.183 | 28.005 | 28.719 | 6.35× |
| `graphics.scene` | 144.792 | 186.264 | 13.654 | 13.994 | 10.60× |
| `painter.image` | 118.347 | 119.031 | 34.172 | 34.510 | 3.46× |
| `style.tree` | 83.623 | 86.986 | 11.557 | 11.872 | 7.24× |
| `signals.direct` | 210.231 | 210.600 | 220.060 | 220.773 | 0.96× |
| `signals.queued` | 410.919 | 450.275 | 340.330 | 363.184 | 1.21× |
| `layout.resize` | 2,607.724 | 2,653.931 | 2.860 | 2.865 | 911.85× |

- **Within 2×** — `view.list`, `signals.direct`, `signals.queued`.
- **2–5×** — `view.tree_expand`, `text.plain`, `painter.image`.
- **Over 5×** — `startup.form`, `widgets.create`, `view.table`, `text.rich`, `graphics.scene`, `style.tree`, `layout.resize`.

The ratios compare elapsed time for identical API calls. Qt implements
core widget, layout and paint routines in C++. KestrelUI performs that work in
Python and delegates text shaping and rasterization to native libraries.
Default sizing, clipping and painting differ between toolkits. The list
result includes each toolkit's default sizing work for the virtual model.
Queued signal times include the Python receiver and thread shutdown.
Frame times and p95 can vary with host scheduling and font caches.

### Cold first frame after P18 Finish

The native and aliased form benchmarks measure from process launch through
the first paint of the same 20-control form at DPR 1. The workers ran on
logical CPU 6 of a Ryzen 7 9700X with CPython 3.12.16,
`OPENBLAS_NUM_THREADS=1`, and the in-process offscreen backend. Each row
uses five measured processes per revision and a discarded warm-up.
Times are in milliseconds.

| Scenario | Starting revision `e8d5ec0` median | P18 Finish median | P18 Finish p95 |
| --- | ---: | ---: | ---: |
| `startup.native` | 139.340 | 118.235 | 119.409 |
| `startup.form` | 145.319 | 118.997 | 120.315 |

In a separate rotating-order comparison on the same CPU, `startup.form`
measured 224.041 ms on pre-PERF4 main (`f9c63e1`), 145.005 ms at
`e8d5ec0`, and 123.321 ms with P18 Finish, a 45.0% reduction from
pre-PERF4 main. Native startup measured 147.769 to 124.158 ms across
the two P18 revisions in that comparison.

The last five-sample rotating-order repeat measured 151.205 to 130.654 ms
for native startup. Aliased startup measured 210.034 ms before PERF4
and 128.862 ms after P18 Finish, a 38.6% reduction. Both medians are
within the verifier tolerance. Additional passes during host contention
recorded higher absolute startup times on all revisions.

The initial native `-X importtime` trace showed 17.5 ms for NumPy,
12.1 ms for Skia, 6.1 ms for the core Qt enums, and 4.6 ms for
HarfBuzz, inclusive of their imported dependencies. The separate
initial cProfile sample took 272 ms including profiler overhead.
Import resolution accounted for 164 ms cumulative. The largest
exclusive entries were Skia font construction (26 ms), font metrics
(19 ms), system family lookup (18 ms), and bytecode unmarshalling and
enum member installation (13 ms each). The entries measure different
parts of the same startup path and profiled times differ from the
unprofiled medians.

Raster array operations now load NumPy when needed. Window backing-store
paint uses Skia without NumPy. Widget reparenting compares unmaterialized
system locale names until the locale API is used, and resolves a full
locale when notifications can depend on its value. The final native
import trace loads neither NumPy nor the Kestrel locale and calendar
modules through the first paint. The final cProfile sample took 207 ms,
with 120 ms cumulative in import resolution. The native and aliased
form captures matched the starting revision byte for byte.

The regression pass covered all 50 standard scenario and DPR pairs and
all 15 shared-API runner workloads on the KestrelUI side. It compared
`e8d5ec0` with P18 Finish and repeated candidates near or above the 10%
threshold in alternating order. The maximum median increases after
those repeats were 8.1% for standard `paint.tour_repaint` at DPR 1
and 7.6% for shared-API `widgets.create`. The DPR 1 hover sweep still
varied in the five-sample repeat. Its 18-sample alternating follow-up on
logical CPU 7 measured 115.885 to 113.945 ms in wall time and 115.886 to
113.847 ms in process CPU time.

### Cold startup and item-view painting at a6708a3

The paired workloads compared main at `f9c63e1` with this branch on the
same Ryzen 7 9700X and CPython 3.12.16. The runner used logical CPU 6,
`OPENBLAS_NUM_THREADS=1`, one discarded warm-up, and five samples per
workload and scale. PyQt5 ran only in the scratch reference environment.
Times are medians in milliseconds.

| Scenario | DPR | Main | KestrelUI | Change | PyQt5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `startup.form` | 1 | 211.107 | 143.553 | −32.0% | 40.308 |
| `startup.native` | 1 | 230.296 | 154.619 | −32.9% | — |
| `startup.application` | 1 | 164.780 | 95.684 | −41.9% | — |
| `startup.application` | 2 | 175.155 | 89.791 | −48.7% | — |
| `view.table` | 1 | 506.108 | 326.083 | −35.6% | 68.573 |
| `view.list` | 1 | 88.704 | 72.718 | −18.0% | 538.108 |
| `view.tree_expand` | 1 | 8.718 | 8.370 | −4.0% | 1.915 |
| `view.table_paint` | 1 | 27.110 | 8.983 | −66.9% | — |
| `view.table_paint` | 2 | 36.051 | 15.115 | −58.1% | — |

Table scrolling met its 35% reduction on logical CPU 6. A repeat on
logical CPU 4 measured 517.540 to 351.074 ms, a 32.2% reduction within
the verifier tolerance. Both full-grid frame budgets were met. The first-frame startup results
missed the 40% alias reduction and the 120 ms native budget. In the
pre-change cProfile sample on `72a655d`, import work took 258 ms cumulative out of
333 ms. Alias installation itself took 58 ms, and resolving QtWidgets
exports took 159 ms. These entries overlap. During the baseline table
sample, text draw preparation took 656 ms cumulative, shaped paragraph
preparation took 264 ms, and delegate option initialization took 64 ms.

The follow-up after restoring cold `dir()` behavior used pinned logical
CPU 6, precompiled bytecode and five fresh processes per scenario. At DPR 1
the aliased form fell from 204.472 to 141.742 ms (−30.7%), native startup
from 203.173 to 142.637 ms (−29.8%), and application-only startup from
160.555 to 93.221 ms (−41.9%). At DPR 2 application-only startup fell
from 159.998 to 93.513 ms (−41.6%). The first-frame targets remained open.

Across the primary paired runs, the largest median increase was
4.3% in the standard workloads and 3.4% in the shared-API
workloads. A 30-sample interleaved repeat of `layout.nested_boxes` at
DPR 1 measured 0.094 to 0.107 ms. Both versions clamped the resize to
the existing window size. Forty fresh-window profiles recorded
12,840 calls in each version, with identical counts per function.
A second tree-expansion comparison recorded p95 at 8.767 ms on main
and 8.668 ms on the branch.

The standard baseline retains five raw samples for each of 50 workload
and scale pairs. The pixel comparison uses the [dispatch board example](../examples/dispatch_board.py)
and an independent style path to verify changes to model data, fonts,
locale, style, palette, alignment and cell geometry at multiple DPRs.

### Interactive resize and construction at 270d914

Main at `4b79b60` and the optimized code at `270d914` ran in adjacent
workload batches on the same Ryzen 7 9700X host with Python 3.12.16.
Main and branch alternated measurement order across scenarios. Each
batch ran on logical CPU 4 with `OPENBLAS_NUM_THREADS=1`, DPR 1, one
untimed warm-up, and five timed runs through the shared harness. Each
startup sample launched a fresh interpreter. PyQt5 used the separate
benchmark-only environment and was measured through the same public
workload API. Times below are in milliseconds.

| Scenario | Main median | KestrelUI median | KestrelUI p95 | Change from main | PyQt5 median | PyQt5 p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup.form` | 213.173 | 189.791 | 192.294 | -11.0% | 39.888 | 40.258 |
| `widgets.create` | 42.913 | 23.793 | 25.172 | -44.6% | 3.556 | 3.992 |
| `view.list` | 116.513 | 86.259 | 93.029 | -26.0% | 529.114 | 532.474 |
| `view.table` | 636.636 | 494.387 | 499.273 | -22.3% | 69.369 | 70.983 |
| `view.tree_expand` | 8.989 | 9.056 | 9.357 | +0.8% | 1.774 | 2.075 |
| `text.plain` | 361.131 | 342.726 | 382.118 | -5.1% | 130.673 | 133.924 |
| `text.rich` | 170.512 | 176.727 | 195.258 | +3.6% | 27.717 | 28.512 |
| `graphics.scene` | 146.459 | 90.446 | 96.366 | -38.2% | 13.278 | 13.914 |
| `painter.image` | 122.425 | 91.648 | 92.639 | -25.1% | 34.655 | 35.664 |
| `style.tree` | 85.200 | 54.568 | 55.606 | -36.0% | 11.374 | 11.856 |
| `signals.direct` | 209.532 | 211.657 | 212.314 | +1.0% | 227.262 | 231.778 |
| `signals.queued` | 328.882 | 290.503 | 293.154 | -11.7% | 212.593 | 214.742 |
| `layout.resize` | 2,641.668 | 178.799 | 188.029 | -93.2% | 2.820 | 2.857 |
| `layout.resize_paint` | 4,556.923 | 761.784 | 772.740 | -83.3% | 162.614 | 165.438 |

The two resize medians are 3.58 ms per step with updates disabled and
15.24 ms per step with painting enabled. Window size constraints and
placement share width-independent measurements across resize steps.
Width-dependent measurements stay within their synchronous pass, and
layout invalidation clears measurements following child sizing changes.
Kestrel's standard input and label rendering reuse native paths and paint
parameters. Event dispatch remains in the widget kernel.

The graphics scene reuses local rectangle bounds during indexing, and
stylesheets apply each set of palette overrides in one batch. Table
painting uses the shared shaped text path with fewer intermediate flags,
fonts, and bounds. Startup defers individual QtCore exports and several
optional core subsystems. The measured startup and table reductions are
below their respective 25% and 30% targets.

The standard benchmark run recorded five samples at each DPR for all 23
scenarios. The largest median increase was 2.0% at DPR 2 for
`startup.import` (0.139 to 0.142 ms). The other head-to-head scenarios
showed a maximum median increase of 3.6% for `text.rich`. Both revisions
clamped the `layout.nested_boxes` workload to the same size, so its
measurement represents a bounds calculation for a resize request that
keeps the current geometry.

Two five-sample p95 increases exceeded 10%, at sub-millisecond
`startup.import` at DPR 2 and head-to-head `text.rich`. In adjacent
30-sample reruns the p95 moved from 0.177 to 0.158 ms for the import and
from 181.277 to 173.893 ms for rich text.

The geometry corpus checks every widget, including hidden pages, after
show and three resizes of 36 forms and dialogs. To reproduce it with the
same Python environment and offscreen settings:

```sh
mkdir -p tmp/bench/perf3-main
git archive 4b79b60 src | tar -x -C tmp/bench/perf3-main
PYTHONPATH=tmp/bench/perf3-main/src python3 -m tools.bench.form_geometry tmp/bench/main-geometry.json
PYTHONPATH=src python3 -m tools.bench.form_geometry tmp/bench/current-geometry.json
cmp tmp/bench/main-geometry.json tmp/bench/current-geometry.json
```

### Changes in the three largest initial gaps

Before is main at `b289a81`. After includes the P15 Depth merge and the
performance changes at `b255957`. The earlier 13-scenario pass ranked nested resize,
scene build and navigation, and table scrolling highest. Reproduce the
KestrelUI-only before measurements with the same harness and an archived source tree.

```sh
mkdir -p tmp/bench/merged-main
git archive b289a81 src | tar -x -C tmp/bench/merged-main
PYTHONPATH=tmp/bench/merged-main/src python3 -m tools.bench.vs_pyqt5 \
  --backend kestrelui --runs 5 --scenario view.table --scenario graphics.scene \
  --scenario layout.resize --json tmp/bench/kestrelui-before.json
```

| Scenario | Before median / p95 (ms) | After median / p95 (ms) | Median reduction |
| --- | ---: | ---: | ---: |
| `view.table` | 1,008.196 / 1,066.649 | 653.006 / 671.194 | 35.2% |
| `graphics.scene` | 325.432 / 338.823 | 144.792 / 186.264 | 55.5% |
| `layout.resize` | 11,738.961 / 13,253.605 | 2,607.724 / 2,653.931 | 77.8% |

- **Nested layouts.** cProfile showed repeated form size hints, size policy
  copies and enum operations. Layout bounds checks and placement now share
  axis measurements within each synchronous pass. Invalidation clears the
  pass cache. Width-dependent items retain width in their cache keys.
- **Graphics View.** Index insertion spent time constructing rectangles,
  classifying identity transforms and aligning the style rectangle for each
  item. Scene bounds are indexed immediately. The path and style-option
  geometry are prepared when requested for paint. Shape setters and getters
  keep pen and brush value semantics while sharing read-only defaults.
- **Table and list text.** Profiles showed HarfBuzz cluster grouping, line
  breaking and caret placement for visible cells. Painter text boxes skip
  edit geometry when drawing requires only ink and bounds. Repeated cells reuse
  immutable layout options with the same flags, width and line height. Short printable
  paragraphs share full shaped runs between width probes and paint. Simple
  one-to-one ASCII runs reuse HarfBuzz's cluster order, and glyph blobs reuse
  configured raster fonts. Bearing queries initialize their raster font on
  demand.

The [workshop map example](../examples/workshop_map.py) pairs a virtual
table with a large scene and nested form. Selecting a row highlights and
centers its workstation.

### Existing benchmarks and repeatability

A second head-to-head run kept all medians, p95 values and median ratios
within 18% of the first run. The largest difference was the KestrelUI scene
p95. The table reports the second run on `b255957`.

The standard benchmark suite at DPR 1 and 2 showed a maximum median
increase of 2.9% and a maximum p95 increase of 8.7% against `b289a81`.
The startup comparison used adjacent seven-sample runs with bytecode
prepared in both source trees. The largest startup median increase was
1.5%. The committed JSON records the separate full standard run with the
default sample count.
