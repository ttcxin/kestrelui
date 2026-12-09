# PyQt5 ecosystem libraries

KiteUI can provide the PyQt5 imports used by these libraries. Install the
alias before loading any Qt consumer. Set `QT_API=pyqt5` and pass
`qtpy=False` to use the installed QtPy package with its own binding
selection and helpers.

```python
import os

from kiteui.compat import install

os.environ["QT_API"] = "pyqt5"
install(qtpy=False)
```

| Library | Verified version | License | Verified workflows |
| --- | --- | --- | --- |
| [Matplotlib](https://pypi.org/project/matplotlib/3.11.2/) | 3.11.2 | PSF-style, BSD-compatible | QtAgg and Qt5Agg with an embedded canvas, line and image, toolbar pan and zoom, figure options, PNG export, pointer and wheel events, DPR 1 and 2, and 30 timed blitted frames |
| [pyqtgraph](https://pypi.org/project/pyqtgraph/0.14.0/) | 0.14.0 | MIT | A 100,000-point curve, segmented paths, ImageView, GraphicsLayoutWidget, ViewBox pan and zoom, InfiniteLine drag, ParameterTree, PNG export, and raster fallback for a requested OpenGL viewport |
| [QDarkStyle](https://pypi.org/project/QDarkStyle/3.2.3/) | 3.2.3 | MIT | Compiled light and dark stylesheets, resource images, and the widgets showcase |
| [QtAwesome](https://pypi.org/project/QtAwesome/1.4.2/) | 1.4.2 | MIT | Font Awesome 5 flag through QIconEngine, file and memory font loading, IconWidget, and Spin |
| [QtPy](https://pypi.org/project/QtPy/2.4.3/) | 2.4.3 | MIT | QtCore, QtGui and QtWidgets, signal and slot aliases, and the non-native file dialog via `qtpy.compat.getopenfilename` |
| [NumPy](https://pypi.org/project/numpy/2.5.5/) | 2.5.5 | BSD-3-Clause and other permissive notices | Bundled libgfortran: **same as main runtime: open decision**. The wheel notice identifies GPL-3.0-or-later with GCC Runtime Library Exception 3.1. See the [existing runtime audit](../THIRD_PARTY_NOTICES.md). |

The Linux CPython 3.12 environment uses binary wheels in an isolated
test venv. The additional required distributions resolved to colorama
0.4.6, contourpy 1.4.0, cycler 0.12.1, kiwisolver 1.5.1 and
python-dateutil 4.0.0 (BSD variants), fonttools 4.69.1 and pyparsing
3.3.3 (MIT), packaging 26.4 (Apache-2.0 or BSD-2-Clause), Pillow 13.0.0
(MIT-CMU), and tzdata 2026.6 (Apache-2.0 metadata with IANA data in the
public domain). The Matplotlib and Pillow wheels include separate dependency
and asset notices. QtAwesome ships icon fonts under OFL, Apache-2.0, MIT
and CC BY 4.0. The tested `fa5s` font uses OFL. KiteUI's dependency
metadata is unchanged.

## Known gaps

- QtPy identifies the backend as PyQt5 and may warn that the binding is
  old because `PYQT_VERSION_STR` identifies the installed KiteUI release.
- pyqtgraph's raster paths are supported for the exercised cases. Keep its
  experimental native path-memory option off. Native SIP object pointers,
  OpenGL contexts, and pyqtgraph paths that wrap arrays of native Qt objects
  are outside this subset. The pinned runner uses Python 3.12, which
  provides the buffer protocol needed by `QByteArray` for segmented curves.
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

## Run and capture

Run from the repository root with `uv`.

```sh
tools/ecosystem/run.sh
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen \
  tmp/eco-venv/bin/python -m tools.gallery.p13_eco
```

The runner selects Python 3.12 by default and supports `ECO_PYTHON` to
select the interpreter when creating the venv. It installs KiteUI editable
and puts the ecosystem wheels only in `tmp/eco-venv`. The normal suite
skips absent ecosystem packages. The gallery produces 16 PNGs and four
contact sheets under `tmp/gallery/p13_eco/`. To run one of the
[showcases](../examples/ecosystem.py), use
`tmp/eco-venv/bin/python -m examples.ecosystem matplotlib`.
