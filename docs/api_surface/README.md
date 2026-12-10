# PyQt5 member audit

Each module file covers the exports shared by KestrelUI and PyQt5 on Linux.
`symbols` lists names by owning class, including inherited occurrences on
each subclass. `missing` identifies PyQt5 members absent from the KestrelUI
class. `extensions` identifies public KestrelUI names outside the shared
surface. Arity pairs give the required and maximum positional argument
counts for individual overloads. A null maximum means variadic. Missing
arity data means the binding supplied no parseable signature. `enums`
and `enum_aliases` give the reference values for scoped enums and their
flat aliases.

The audit compares public class-visible names and recognizes direct KestrelUI
constructor fields and declared style-option defaults. It cannot detect
all dynamically assigned attributes or validate overload behavior from
a name match. OpenGL widget and context helpers are in `QtWidgets`
and `QtGui`. The reference's separate legacy `QtOpenGL` module has no
overlapping exports.

Signal descriptors are recorded separately from methods even when Python's
inspection API classifies both as method descriptors. The audit still counts
a missing inherited member on every affected subclass in the module table.
Use `remaining_ranking.json` for the deduplicated member count.

`ranking.json` uses the task's starting KestrelUI tree. `remaining_ranking.json`
uses the current tree. Each row contains the fully qualified missing name,
the count attributed to an identifiable Qt receiver, and the count of the
bare attribute name anywhere in the corpus. The first count drives ranking.
The last count exposes ambiguity from names such as `items` and `size`, which
also occur on Python containers and application-specific objects.

The scanner resolves class references, constructor assignments, annotated
variables, Qt subclass receivers, and single-class return types in exposed
signatures. Each site counts once and inherited occurrences are assigned to
one declaration. Calls through dynamic or untyped receivers can be missed.
The scan includes the pyqtgraph wheel's examples and the Qt-specific
matplotlib backends and editors. It reads Python ASTs without importing
application code.

## Reproducing the audit

Use the repository's development interpreter with a full Git checkout.
Install the reference and corpus wheels in the ignored scratch venv. Corpus
wheels need only their own files because the scanner never imports them.

```sh
export UV_CACHE_DIR="$PWD/tmp/uv-cache"
uv venv --python 3.12 tmp/pyqt5-venv
uv pip install --python tmp/pyqt5-venv/bin/python --only-binary :all: \
    PyQt5==5.15.11 PyQt5-Qt5==5.15.18 PyQt5-sip==12.18.0
uv pip install --python tmp/pyqt5-venv/bin/python --only-binary :all: --no-deps \
    pyqtgraph==0.14.0 matplotlib==3.11.2 superqt==0.9.2 magicgui==0.7.3 \
    qtconsole==5.7.2 qdarkstyle==3.2.3 qtawesome==1.4.2 guietta==1.6.3 \
    pyqt5-math-widget==1.2.0 qtpynodeeditor==0.3.3
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen PYTHONPATH=src \
    .venv/bin/python tools/api_surface.py --check
```

Omit `--check` to regenerate the JSON and the summary table in
[API coverage](../API_COVERAGE.md). The test suite reads the committed
enum values and runs without a PyQt5 installation.
