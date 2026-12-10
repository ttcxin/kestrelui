# PyQt5 ecosystem libraries

KestrelUI can provide the PyQt5 imports used by these libraries. Install the
alias before loading any Qt consumer. Set `QT_API=pyqt5` and pass
`qtpy=False` to use the installed QtPy package with its own binding
selection and helpers.

```python
import os

from kestrelui.compat import install

os.environ["QT_API"] = "pyqt5"
install(qtpy=False)
```

| Library | Verified version | License | Verified workflows |
| --- | --- | --- | --- |
| [Matplotlib](https://pypi.org/project/matplotlib/3.11.2/) | 3.11.2 | PSF-style, BSD-compatible | QtAgg and Qt5Agg with an embedded canvas, toolbar interaction, and 30 timed blitted frames. The Qt embedding and color-vision deficiency toolbar examples both pass. |
| [Colorspacious](https://pypi.org/project/colorspacious/1.1.2/) | 1.1.2 | MIT | Color conversions for Matplotlib's `mplcvd.py` example |
| [pyqtgraph](https://pypi.org/project/pyqtgraph/0.14.0/) | 0.14.0 | MIT | A 100,000-point curve, segmented paths, ImageView, GraphicsLayoutWidget, ViewBox pan and zoom, InfiniteLine drag, ParameterTree, PNG export, and raster scene painting with an OpenGL viewport |
| [QDarkStyle](https://pypi.org/project/QDarkStyle/3.2.3/) | 3.2.3 | MIT | Compiled light and dark stylesheets, resource images, and the widgets showcase |
| [QtAwesome](https://pypi.org/project/QtAwesome/1.4.2/) | 1.4.2 | MIT | Font Awesome 5 flag through QIconEngine, file and memory font loading, IconWidget, and Spin |
| [superqt](https://pypi.org/project/superqt/0.9.2/) | 0.9.2 | BSD-3-Clause | Range and labeled range sliders, collapsible sections, searchable and enum combos, elided labels, large integer spin boxes, and offline font icons |
| [magicgui](https://pypi.org/project/magicgui/0.7.3/) | 0.7.3 | MIT | A Qt form with int, float, str, bool, enum, Path and date values, a container layout, change-driven callbacks and nonblocking show |
| [PyQtDarkTheme](https://pypi.org/project/pyqtdarktheme/2.1.0/) | 2.1.0 | MIT | Dark application palette and style sheet on the showcase, and raster output from its SVG standard icons |
| [QtPy](https://pypi.org/project/QtPy/2.4.3/) | 2.4.3 | MIT | QtCore, QtGui and QtWidgets, signal and slot aliases, and the non-native file dialog via `qtpy.compat.getopenfilename` |
| [qtconsole](https://pypi.org/project/qtconsole/5.7.2/) | 5.7.2 | BSD-3-Clause | `RichJupyterWidget` with displayed expression output, printed text and traceback, keyboard selection from a completion popup, and Up/Down history |
| [ipykernel](https://pypi.org/project/ipykernel/7.4.0/) | 7.4.0 | BSD-3-Clause | An in-process IPython 9.19.1 kernel (BSD-3-Clause) executes the qtconsole session |
| [NumPy](https://pypi.org/project/numpy/2.5.5/) | 2.5.5 | BSD-3-Clause and other permissive notices | The bundled libgfortran is accepted under `GPL-3.0-or-later WITH GCC-exception-3.1`. [Owner decision](LICENSE_OPTIONS.md#decision) · [Runtime audit](../THIRD_PARTY_NOTICES.md) |

The Linux CPython 3.12 environment uses binary wheels in an isolated
test venv. The additional required distributions resolved to colorama
0.4.6, contourpy 1.4.0, cycler 0.12.1, kiwisolver 1.5.1 and
python-dateutil 4.0.0 (BSD variants), fonttools 4.69.1 and pyparsing
3.3.3 (MIT), packaging 26.4 (Apache-2.0 or BSD-2-Clause), Pillow 13.0.0
(MIT-CMU), and tzdata 2026.6 (Apache-2.0 metadata with IANA data in the
public domain). The Matplotlib and Pillow wheels include separate dependency
and asset notices. QtAwesome ships icon fonts under OFL, Apache-2.0, MIT
and CC BY 4.0. The tested `fa5s` font uses OFL. KestrelUI's dependency
metadata is unchanged.

## Known gaps

- QtPy identifies the backend as PyQt5 and may warn that the binding is
  old because `PYQT_VERSION_STR` identifies the installed KestrelUI release.
- pyqtgraph's raster paths are supported for the exercised cases. Keep its
  experimental native path-memory option off. The alias supplies writable packed SIP arrays for floating-point points,
  lines, rectangles and pixmap fragments. Native Qt object pointers remain outside this subset. See the OpenGL examples below for context support. Python 3.12 provides the
  buffer protocol used by segmented curves and primitive arrays.
- Each QDarkStyle 3.2.3 palette produces 480 parsed rules and 10 reported
  drops. Both palettes use the same declaration shapes. Offscreen probes
  against the system Qt 5.15.18 runtime verified the results below.

  | Drops per palette | Input | Qt 5.15.18 behavior |
  | --- | --- | --- |
  | 2 | `background-color: transparent <color>` in spin-button rules | Two colors form no usable brush for this single-brush property. The probe painted no CSS background from that declaration. |
  | 2 | `background-image: transparent` on dock buttons | The color token supplies no image. Qt keeps an earlier image. Use `none` to clear one. |
  | 5 | `border: <length> transparent <color>` on menu items, the table corner, headers and frames | `transparent` is a color, and the shorthand supplies no valid border style. Qt paints no stylesheet border. If replacing an earlier border, set `border: none` explicitly for both engines. |
  | 1 | `QSlider::add-page:vertical :disabled` | The space starts a descendant selector. A subcontrol is a paint region, so no disabled descendant matches. A second colon-state on the same compound needs to be adjacent. |

  The engine accepts Qt 5's chained header states such as
  `::section::horizontal::first`, signed padding and the two dock title-bar
  icon declarations. The containing widgets paint the spin, date and
  editable combo panels. Their internal line edits keep text and selection
  styling while using the containing panel. This also avoids duplicate
  panels with PyQtDarkTheme's shared input rules. See the
  [style sheet reference](https://doc.qt.io/qt-5/stylesheet-reference.html),
  [style sheet syntax](https://doc.qt.io/qt-5/stylesheet-syntax.html) and
  [PyQtDarkTheme stylesheet guide](https://pyqtdarktheme.readthedocs.io/en/stable/how_to_use.html#use-stylesheet).

## P14 wheel audit and exclusions

Wheel metadata and required dependency markers were reviewed for Linux
x86-64, CPython 3.12. The additional installed dependencies are
[darkdetect 0.7.1](https://pypi.org/project/darkdetect/0.7.1/) (BSD),
[docstring-parser 0.18.0](https://pypi.org/project/docstring-parser/0.18.0/)
(MIT), [psygnal 0.17.0](https://pypi.org/project/psygnal/0.17.0/) (BSD-3-Clause),
[Pygments 2.21.0](https://pypi.org/project/Pygments/2.21.0/) (BSD-2-Clause),
and [typing-extensions 4.16.0](https://pypi.org/project/typing-extensions/4.16.0/)
(PSF-2.0). These wheels have no additional active required dependencies.
The runner uses the existing QtPy wheel and KestrelUI alias for all Qt imports.

For the added console check, the integrator approved a **no GPL or LGPL**
rule for wheels added to the isolated test venv. The test environment is
never distributed or vendored. This permits the MPL-2.0 ZeroMQ bundled in
pyzmq 27.3.0 (BSD-3-Clause package) and the ISC-licensed pexpect 4.9.0
and ptyprocess 0.7.0. KestrelUI's shipped dependency policy continues to follow
[DESIGN.md §1](DESIGN.md#1-goals-and-non-goals). The GCC runtimes supplied by
the NumPy wheel are covered by the [2026-12-09 owner decision](LICENSE_OPTIONS.md#decision).
  [qtconsole metadata](https://pypi.org/pypi/qtconsole/5.7.2/json),
  [ipykernel metadata](https://pypi.org/pypi/ipykernel/7.4.0/json),
  [pyzmq wheel files](https://pypi.org/project/pyzmq/27.3.0/#files).

The inherited P14 runner choices for the other libraries are as follows.

- **superqt Iconify is skipped.** Its `iconify` extra requires
  pyconify, which needs requests and its required certifi wheel
  (MPL-2.0). Iconify needs that import chain even when icon data is
  cached. The font-icon test loads the already audited QtAwesome font
  from the installed wheel. [superqt metadata](https://pypi.org/pypi/superqt/0.9.2/json),
  [pyconify metadata](https://pypi.org/pypi/pyconify/0.3.0/json),
  [requests metadata](https://pypi.org/pypi/requests/2.34.2/json),
  [certifi metadata](https://pypi.org/pypi/certifi/2026.11.20/json).
- **magicgui uses 0.7.3.** Its Qt backend requires superqt without
  the Iconify extra. The 0.10.2 metadata requires `superqt[iconify]`.
  [0.7.3 metadata](https://pypi.org/pypi/magicgui/0.7.3/json),
  [0.10.2 metadata](https://pypi.org/pypi/magicgui/0.10.2/json).

## Matplotlib Qt gallery

The harness fetches both scripts and the eye icon for `mplcvd.py` from
Matplotlib 3.11.2 into `tmp/matplotlib-gallery/`.

| Upstream example | Result |
| --- | --- |
| [`embedding_in_qt_sgskip.py`](https://matplotlib.org/3.11.2/gallery/user_interfaces/embedding_in_qt_sgskip.html) | Pass. Static and scrolling canvases rendered through four offscreen timer ticks. |
| [`mplcvd.py`](https://matplotlib.org/3.11.2/gallery/user_interfaces/mplcvd.html) | Pass. The figure hook recognized the PyQt5 toolbar class and created its Filter menu under QtAgg. The figure rendered through four offscreen timer ticks. Selecting Greyscale changed the canvas pixels at DPR 2. |

Separate QTest cases verify a pick event, the grid key binding, figure
options and live subplot adjustment at DPR 1 and 2.

## qtconsole

The binary-wheel test starts an in-process kernel behind `RichJupyterWidget`.
It types `1+1`, prints a line, and raises a `ValueError`. The test checks
the rendered document for the result, printed line and traceback.
Tab opens the completion list for `str.is`, and the test selects and
accepts a candidate with Down and Return. Up and Down recall earlier
commands and restore the empty prompt. The gallery saves light and dark
transcripts at DPR 1 and 2, with DPR 2 captures measuring 1400 × 870.

## pyqtgraph examples

The 0.14.0 wheel's launcher catalog, extra test categories and standalone
demos define the run list. The harness excludes the OpenGL-only collection and
package scaffolding such as generated UI classes, launcher tests and blank
templates. The hybrid video benchmark and the optional-dependency examples
count in the denominator. The matching upstream MIT release supplies the
two Designer examples' missing `.ui` files in `tmp/pyqtgraph-gallery/`.

Each script runs in a fresh offscreen process with the alias installed before
imports, including in spawned interpreters. The harness checks at least four
timer ticks and a renderable window, or completion for the multiprocessing
examples without a persistent window. It propagates callback exceptions and
limits each process group to 30 seconds. **90 of 93 examples passed (96.8%)**
with four concurrent children. The progress demo paints while it pumps
events and completes all seven stages before closing its dialog.

| Example | Result |
| --- | --- |
| `Arrow.py` | Pass |
| `AxisItem_label_overlap.py` | Pass |
| `BarGraphItem.py` | Pass |
| `BoxplotItem.py` | Pass |
| `CLIexample.py` | Pass |
| `ColorBarItem.py` | Pass |
| `ColorButton.py` | Pass |
| `ColorGradientPlots.py` | Pass |
| `ConsoleWidget.py` | Pass. Its blocked command-queue worker no longer holds the Python process open after the GUI returns. |
| `CustomGraphItem.py` | Pass |
| `DataSlicing.py` | Pass |
| `DataTreeWidget.py` | Pass |
| `DateAxisItem.py` | Pass |
| `DateAxisItem_QtDesigner.py` | Pass |
| `DiffTreeWidget.py` | Pass |
| `Draw.py` | Pass |
| `ErrorBarItem.py` | Pass |
| `ExampleApp.py` | Pass |
| `FillBetweenItem.py` | Pass |
| `Flowchart.py` | Pass |
| `FlowchartCustomNode.py` | Pass |
| `GradientEditor.py` | Pass |
| `GradientWidget.py` | Pass |
| `GraphItem.py` | Pass |
| `GraphicsLayout.py` | Pass. The nested plots have readable vertical axes. |
| `GraphicsScene.py` | Pass |
| `HistogramLUT.py` | Pass |
| `ImageItem.py` | Pass |
| `ImageView.py` | Pass |
| `InfiniteLine.py` | Pass |
| `InteractiveParameter.py` | Pass |
| `JoystickButton.py` | Pass |
| `Legend.py` | Pass |
| `LogPlotTest.py` | Pass |
| `MatrixDisplayExample.py` | Pass |
| `MouseSelection.py` | Pass |
| `MultiDataPlot.py` | Fail. The script calls NumPy's removed `row_stack` alias. |
| `MultiPlotSpeedTest.py` | Pass |
| `MultiplePlotAxes.py` | Pass |
| `NonUniformImage.py` | Pass |
| `PColorMeshItem.py` | Pass. The raster renderer records and paints the quadrilateral mesh cells. The previous timeout followed repeated callback errors from the missing individual-point overload of `QPainter.drawConvexPolygon`. |
| `PanningPlot.py` | Pass |
| `PlotAutoRange.py` | Pass |
| `PlotSpeedTest.py` | Pass |
| `PlotWidget.py` | Pass |
| `Plotting.py` | Pass |
| `ProgressDialog.py` | Pass. The outer dialog installs its own layout and adopts progress bars from the nested dialogs. |
| `ROIExamples.py` | Pass |
| `ROItypes.py` | Pass |
| `RemoteGraphicsView.py` | Pass |
| `RemoteSpeedTest.py` | Pass |
| `ScaleBar.py` | Pass |
| `ScatterPlot.py` | Pass |
| `ScatterPlotSpeedTest.py` | Pass |
| `ScatterPlotWidget.py` | Pass |
| `SimplePlot.py` | Pass |
| `SpinBox.py` | Pass |
| `Symbols.py` | Pass |
| `TableWidget.py` | Pass |
| `TreeWidget.py` | Pass |
| `VideoSpeedTest.py` | Fail. The benchmark unconditionally creates its optional OpenGL texture widget when the class can be imported. The binding had no QOpenGLTexture in the original run. The OpenGL rerun below passes. |
| `ViewBox.py` | Pass |
| `ViewBoxFeatures.py` | Pass |
| `ViewLimits.py` | Pass |
| `beeswarm.py` | Pass |
| `colorMaps.py` | Pass |
| `colorMapsLinearized.py` | Pass |
| `console_exception_inspection.py` | Pass |
| `contextMenu.py` | Pass |
| `crosshair.py` | Pass |
| `customGraphicsItem.py` | Pass |
| `customPlot.py` | Pass |
| `designerExample.py` | Pass |
| `dockarea.py` | Pass. The internal stack layout is attached without an early child-added event. |
| `fractal.py` | Pass |
| `glow.py` | Pass |
| `hdf5.py` | Fail. The optional h5py distribution and example data file are absent from the pinned environment. The script normally offers to create a large data file. |
| `histogram.py` | Pass |
| `imageAnalysis.py` | Pass |
| `infiniteline_performance.py` | Pass |
| `isocurve.py` | Pass |
| `jupyter_console_example.py` | Pass. The HTML completion widget can set up its cross-window focus proxy. The example opens its docked console and plot. |
| `linkedViews.py` | Pass |
| `logAxis.py` | Pass |
| `multiplePlotSpeedTest.py` | Pass |
| `multiprocess.py` | Pass |
| `optics_demos.py` | Pass |
| `parallelize.py` | Pass |
| `parametertree.py` | Pass |
| `relativity_demo.py` | Pass |
| `scrollingPlots.py` | Pass |
| `text.py` | Pass |
| `verlet_chain_demo.py` | Pass |

## pyqtgraph OpenGL examples

The isolated 0.14.0 runner installs the BSD-licensed, pure-Python PyOpenGL
3.1.10 wheel. On Linux it selects the EGL backend for both PyOpenGL and
KestrelUI. The examples run unmodified in fresh offscreen processes. Each
capture follows four timer ticks. The runner checks for a valid framebuffer
and measures the scene in the captured frame. It checks for pending GL
errors while the paint context is current, captures driver errors through
KHR_debug where available, and rejects printed Python tracebacks and GL
errors. The suite fails if any example fails. `VideoSpeedTest.py` selects `RawGLImageWidget` and
checks its framebuffer directly to verify texture upload and blitting.
All **15 of 15** examples passed at both DPR 1 and DPR 2.
[PyOpenGL wheel](https://pypi.org/project/PyOpenGL/3.1.10/).

Area thresholds are in logical pixels, computed from the physical pixel
counts and DPR. Color masks exclude the gray grid. The grayscale scenes
use intensities above the grid or check specific regions. Thresholds sit
below the measured counts at both scales to allow for driver rasterization,
animation and random input.

| Example | Minimum visible content |
| --- | --- |
| `GLBarGraphItem.py` | 1,500 bright pixels from the solid bars. The bare grids produced 156 at DPR 2. |
| `GLGradientLegendItem.py` | 2,000 colored pixels each in the legend strip and the center cylinder region. |
| `GLGraphItem.py` | 90 bright pixels from the sparse white edges and nodes. |
| `GLImageItem.py` | 3,000 near-white and 3,000 midtone pixels from the textured slices. |
| `GLIsosurface.py` | 12,000 colored pixels from the broad translucent orbital. |
| `GLLinePlotItem.py` | 2,500 colored pixels from the rainbow cross-sections. |
| `GLMeshItem.py` | 3,000 colored pixels from the mesh faces. The gray grid and white wireframe contribute zero. |
| `GLPainterItem.py` | 100 near-white pixels for the upper-left camera text, 12 for the lower-right label, and 1,000 for the projected dots. |
| `GLScatterPlotItem.py` | 1,000 colored pixels from the animated point cloud. |
| `GLSurfacePlot.py` | 1,500 colored pixels in each of the four surface regions, with a red-channel dominance check for the animated orange surface. |
| `GLTextItem.py` | 250 light-green text pixels. The mask excludes the pure green axis and yellow anchor lines. |
| `GLViewWidget.py` | 90 colored axis pixels and 25 gray box-edge pixels around the center. |
| `GLVolumeItem.py` | 6,000 red and 3,000 cyan pixels from the volume. The extent rules out the thin colored axes. |
| `GLshaders.py` | 1,000 colored or grayscale-shaded pixels in each of the six shader regions. |
| `VideoSpeedTest.py` | 5,000 midtones and 1,000 near-white pixels in the GL texture view. |

```sh
tmp/eco-venv/bin/python -m tools.ecosystem.examples pyqtgraph-gl \
    --dpr 2 --gallery-dir tmp/pyqtgraph-gl --results tmp/pyqtgraph-gl.json
```

## Graphics layout and high-DPI captures

The geometry comparison used the installed Qt 5.15.18 runtime as an
offscreen oracle through public APIs. In a 300 px container with one
40 px preferred sibling and a nested two-item layout, the nested layout
received 260 px by default, 200 px with explicit 1:2 stretch, or 80 px
with a fixed policy. Grid and linear parents and children gave those
results. A zero explicit maximum reduced the effective minimum and
preferred hints to zero even when the virtual hints were positive.
A small fixed child in a linear layout left room for a wider sibling on
the cross axis. Geometry tests cover these cases, along with a grid span
that leaves a fixed axis at its requested width.
[Qt 5 grid layout](https://doc.qt.io/qt-5/qgraphicsgridlayout.html) ·
[Qt 5 linear layout](https://doc.qt.io/qt-5/qgraphicslinearlayout.html) ·
[Qt 5 effective size hints](https://doc.qt.io/qt-5/qgraphicslayoutitem.html#effectiveSizeHint)

The `GraphicsLayout.py` capture is 800 × 600 logical pixels. Explicit
zero-height title rows release space to the plot viewport, and a label
spanning several columns distributes its minimum to flexible tracks.
The two nested left axes gained roughly 20 logical pixels of drawing
height each in the replay. Margins, spacing, typography and the exact
track sizes still reflect Kestrel's defaults.

The [README capture](screenshots/pyqtgraph_graphics_layout_2x.png) is a
1600 × 1200 offscreen KestrelUI render of the MIT-licensed pyqtgraph 0.14.0
`GraphicsLayout.py` example. The gallery ships the rendered PNG.

superqt's default triangle is text painted into a small 1× pixmap.
Kestrel preserves that bitmap's logical size and smooths the fallback
when painting at higher scales. The showcase supplies Kestrel's vector
standard arrow icons through QCollapsible's icon parameters. At DPR 2
the button icons match the direct 2× glyph raster byte for byte in both
toggle states. Captures include both arrow states in light and dark at
DPR 1 and 2.

## Additional PyQt5 application checks

Each selected distribution has a pure-Python wheel and opens a
complete window with KestrelUI supplying its Qt imports. The runner
checks four timed, drawable frames and drives controls through QTest.
The choices cover an established graph editor and GUI demo suite,
plus a small direct-PyQt5 formula editor with a styled toolbar.

| Application and licence | Selection and workflow |
| --- | --- |
| [qtpynodeeditor 0.3.3](https://pypi.org/project/qtpynodeeditor/0.3.3/), BSD-3-Clause per its wheel licence | The shipped Style example exercises Graphics View subclassing, scene persistence and an embedded-widget context menu. The test saves a diagram, opens it through the file chooser, filters the node menu, and clicks an entry to add a second node. |
| [Guietta 1.6.3](https://pypi.org/project/guietta/1.6.3/), MIT per its wheel licence | The shipped `sum_events` example exercises declarative grid construction, editing and signal-driven computation. The test enters 12.5 and 3.25 and verifies that Calculate displays 15.75. |
| [pyqt5-math-widget 1.2.0](https://pypi.org/project/pyqt5-math-widget/1.2.0/), MIT per PyPI and wheel metadata | The packaged formula dialog exercises custom painting, the full scrollable toolbar and modal acceptance. The test edits a formula at DPR 2, checks the live output, undoes and redoes the change, and clicks Insert. |

These wheels are installed only in the ecosystem venv. Guietta
documents a PyQt5 fallback for its declared PySide2 dependency, and
the formula editor imports PyQt5 directly. The runner supplies KestrelUI's
alias and the previously audited QtPy wheel. It skips the node editor's
optional auto-arrangement path and the formula editor's optional SymPy
integration. [Guietta installation](https://pypi.org/project/guietta/1.6.3/#installation)

Puddletag and labelme were excluded under their GPLv3 licences, and
qutebrowser was excluded under GPL-3.0-or-later. The GPL PyQt5 wheel and
the LGPL Qt runtime wheels were outside the installation set. The
system Qt libraries were used only for public-API geometry probes.
[Puddletag metadata](https://pypi.org/project/puddletag/) ·
[labelme metadata](https://pypi.org/project/labelme/) ·
[qutebrowser metadata](https://pypi.org/project/qutebrowser/) ·
[PyQt5 licence](https://pypi.org/project/PyQt5/) ·
[Qt licensing](https://www.qt.io/licensing/open-source-lgpl-obligations)

## Run and capture

Run from the repository root with `uv`.

```sh
tools/ecosystem/run.sh
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
  tmp/eco-venv/bin/python -m tools.gallery.p15_depth
tmp/eco-venv/bin/python -m tools.ecosystem.examples pyqtgraph \
  --frames 4 --results tmp/pyqtgraph-results.json
```

The runner selects Python 3.12 by default and supports `ECO_PYTHON` to
select the interpreter when creating the venv. It installs KestrelUI editable
and puts the ecosystem wheels only in `tmp/eco-venv`. The normal suite
skips absent ecosystem packages. The gallery writes individual captures, plot montages and four
contact sheets under `tmp/gallery/p14_eco2/`. It also writes P15 captures
and an index under `tmp/gallery/p15_depth/`. The
[P14 showcase](../examples/ecosystem_widgets.py) can run as
`tmp/eco-venv/bin/python -m examples.ecosystem_widgets superqt --frames 4`
with the offscreen environment shown above. Use
`tmp/eco-venv/bin/python -m examples.ecosystem_console --frames 4` to run
the console example.

The [standalone depth demo](../examples/depth_demo.py) runs without ecosystem
wheels. It accepts `--frames 4` under SDL offscreen or the in-process backend.

## VisPy and napari on the PyQt5 alias

The VisPy 0.16.1 and napari 0.7.0 checks use QtPy's PyQt5 path through the
KestrelUI alias. The host uses Linux EGL with Mesa software rendering. The
versions, wheel exclusions and native links are in the
[P19 scientific GUI wheel inventory](ecosystem-p19-wheels.md).

### VisPy gallery

Eleven upstream VisPy examples cover the requested scene and plot APIs
and an explicit PyQt5-embedded canvas. Each runs unmodified in a fresh
process for four presented GL frames. The runner crops the canvas from
the composed window grab and checks the example's expected content. It
rejects printed Python tracebacks, GL errors and absent frame output.
[VisPy 0.16.1 examples](https://github.com/vispy/vispy/tree/v0.16.1/examples)

| Upstream example | Expected feature | Minimum logical pixels | DPR 1 | DPR 2 |
| --- | --- | ---: | --- | --- |
| `scene/marker_spheres.py` | Colored spherical markers | 600 | Pass | Pass |
| `scene/point_cloud.py` | White points in the cloud | 400 | Pass | Pass |
| `scene/line.py` | Colored gradient traces | 150 | Pass | Pass |
| `scene/colored_line.py` | Red and yellow strokes | 150 | Pass | Pass |
| `scene/image.py` | Warm midtones in the portrait | 3,000 | Pass | Pass |
| `scene/volume.py` | Grayscale volume detail | 2,000 | Pass | Pass |
| `scene/sphere.py` | Colored faces across the wireframe meshes | 3,000 | Pass | Pass |
| `scene/mesh_shading.py` | Green shaded triceratops | 3,000 | Pass | Pass |
| `scene/isosurface.py` | Blue isosurface | 3,000 | Pass | Pass |
| `demo/plot/plot.py` | Plot strokes and markers | 400 | Pass | Pass |
| `scene/realtime_data/ex01_embedded_vispy.py` | Colored image content against the cyan view | 4,000 | Pass | Pass |

All **11 of 11** passed at DPR 1 and DPR 2. The output directory holds each capture,
log and measured pixel count. The image, volume and isosurface PNGs
are the three high-DPI captures for review.

### napari session

A fresh `Viewer(show=False)` opens on the offscreen platform and shows a
synthetic grayscale image. QTest drags a dimension scrollbar, toggles the
3D button, and returns to 2D after an angled MIP volume capture. The 2D
stage contains a red segmentation label, green point markers, a cyan
shape and a shaded triangular surface on the grayscale image. QTest
selects the points in the layer list, drags the opacity handle, changes
a combo selection, and accepts an edited hex color in the picker.
The console toggles open and closed. The File menu opens Preferences
and then the file chooser, where QTest types an absolute PNG filename.
Napari's built-in image reader loads the file and its pixel array matches
the input. The viewer closes cleanly.

Both stages use `viewer.screenshot()` and KestrelUI's `grab()`. The
captured canvas dimensions match the native canvas multiplied by DPR.
The same color checks run against the corresponding region of each
window screenshot. The window frames include the rendered layer list
and controls. The runner compares background pixels inside the fully
visible labels and along slider edges with the active panel's Window
color. It also checks foreground pixels in those controls. Napari clears
the global widget background on labels and sliders with
`background-color: none`, which lets the emphasized frame show through.
No Python traceback or GL error was printed during the scripted session.

The informational upstream widget check selected the color swatch, dims,
dims sorter, scrollbar, range-slider popup and tooltip files. **15
passed, 10 failed and one lacked a fixture**. The failures involve
events synthesized on unshown widgets and axis-label focus or commit
behavior. The interactive shown-widget session uses QTest through the
offscreen platform queue. The selected tests exclude napari's top-level
test configuration, which requires the full upstream testing extras.
The missing fixture was `mock_qt_method_ctx`.

### Reproduce the isolated run

Prepare the audited binary wheels before installing into the test venv.
The NumPy wheel was built from upstream 2.4.6 outside the venv with
`uv build --wheel` and Meson settings `-Dblas=none`, `-Dlapack=none`
and `-Dcpu-dispatch=none`. SciPy 1.15.3 was built in a separate build
environment with OpenBLAS available through pkg-config and with
`-Dblas=openblas` and `-Dlapack=openblas`. Leave its native libraries
external to the wheel and on the host loader's search path. The runner
requires both prepared wheel files explicitly and checks their metadata
and bundled library paths before installing. The test venv installs only
wheels.

Extract the [VisPy 0.16.1 source archive](https://pypi.org/project/vispy/0.16.1/#files)
into a scratch directory and point the runner at its `examples`
subdirectory. VisPy fetches its examples' [input data](https://github.com/vispy/demo-data)
into `tmp/vispy-data` if needed.

```sh
ECO_NUMPY_WHEEL=/path/to/numpy-2.4.6-cp312-cp312-linux_x86_64.whl \
ECO_SCIPY_WHEEL=/path/to/scipy-1.15.3-cp312-cp312-linux_x86_64.whl \
ECO_VISPY_EXAMPLES=/path/to/vispy-0.16.1/examples \
    tools/ecosystem/run_p19.sh
```

The runner writes `tmp/gallery/p19_eco3/index.html` inside the worktree.
Its contact sheets show the standalone [OpenGL viewpoints
example](../examples/gl_layers.py) in both themes at DPR 1 and DPR 2.
