#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
mkdir -p tmp
venv=tmp/eco-venv
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/tmp/eco-cache}"
if [[ ! -x "$venv/bin/python" ]]; then
    uv venv --python "${ECO_PYTHON:-3.12}" "$venv"
fi
uv pip install --python "$venv/bin/python" --only-binary :all: -e '.[dev]' \
    numpy==2.5.5 matplotlib==3.11.2 pyqtgraph==0.14.0 PyOpenGL==3.1.10 \
    QDarkStyle==3.2.3 QtAwesome==1.4.2 QtPy==2.4.3 \
    superqt==0.9.2 magicgui==0.7.3 pyqtdarktheme==2.1.0 \
    darkdetect==0.7.1 docstring-parser==0.18.0 psygnal==0.17.0 \
    pygments==2.21.0 typing-extensions==4.16.0 \
    colorspacious==1.1.2 qtconsole==5.7.2 ipykernel==7.4.0 pyzmq==27.3.0
# The demo wheels declare native binding requirements. The test installs
# KestrelUI's PyQt5 alias before importing any demo and uses the existing QtPy.
uv pip install --python "$venv/bin/python" --only-binary :all: --no-deps \
    guietta==1.6.3 pyqt5-math-widget==1.2.0 qtpynodeeditor==0.3.3
if ! audit=$(uv pip check --python "$venv/bin/python" 2>&1); then
    while IFS= read -r line; do
        case "$line" in
            "Using Python "*|"Checked "*|"Found 2 incompatibilities") ;;
            'The package `guietta` requires `pyside2`, but it'\''s not installed') ;;
            'The package `pyqt5-math-widget` requires `pyqt5>=5.15`, but it'\''s not installed') ;;
            *) printf '%s\n' "$audit" >&2; exit 1 ;;
        esac
    done <<< "$audit"
fi
env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen KESTRELUI_ANIMATIONS=0 \
    QT_API=pyqt5 MPLCONFIGDIR="$PWD/tmp/eco-matplotlib" \
    "$venv/bin/python" -m pytest tests/ecosystem "$@"
