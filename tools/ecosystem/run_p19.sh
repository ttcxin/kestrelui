#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
: "${ECO_NUMPY_WHEEL:?Set ECO_NUMPY_WHEEL to the audited NumPy 2.4.6 wheel}"
: "${ECO_SCIPY_WHEEL:?Set ECO_SCIPY_WHEEL to the audited SciPy 1.15.3 wheel}"
: "${ECO_VISPY_EXAMPLES:?Set ECO_VISPY_EXAMPLES to the VisPy 0.16.1 examples directory}"

venv=tmp/eco3-venv
export UV_CACHE_DIR="$PWD/tmp/eco-cache"
if [[ ! -x "$venv/bin/python" ]]; then
    uv venv --python "${ECO_PYTHON:-3.12}" "$venv"
fi
python="$venv/bin/python"
"$python" - "$ECO_NUMPY_WHEEL" "$ECO_SCIPY_WHEEL" <<'PY'
import re
import sys
from pathlib import Path
from zipfile import ZipFile

for filename in sys.argv[1:]:
    path = Path(filename)
    with ZipFile(path) as wheel:
        for name in wheel.namelist():
            if ".libs/" in name and re.search(r"lib(gfortran|quadmath|scipy_openblas)", name, re.I):
                raise SystemExit(f"{path.name} bundles {name}")
            if ".dist-info/" in name and (name.endswith("METADATA") or "LICENSE" in name.upper()):
                if re.search(rb"\b(?:L?GPL[- ]\d|GNU (?:Lesser )?General Public License)\b", wheel.read(name)):
                    raise SystemExit(f"{path.name} has a GPL/LGPL notice in {name}")
PY
uv pip install --python "$python" --only-binary :all: --no-deps \
    -r tools/ecosystem/p19-requirements.txt "$ECO_NUMPY_WHEEL" "$ECO_SCIPY_WHEEL"
uv pip check --python "$python"

mkdir -p tmp/eco3-config tmp/eco3-cache tmp/eco3-data tmp/gallery/p19_eco3/napari-2x
runner=(
    env -u DISPLAY -u WAYLAND_DISPLAY -u DBUS_SESSION_BUS_ADDRESS
    "PYTHONPATH=$PWD/src:$PWD" SDL_VIDEODRIVER=offscreen KESTRELUI_PLATFORM=offscreen
    KESTRELUI_ANIMATIONS=0 KESTRELUI_OPENGL=egl QT_SCALE_FACTOR=2 PYOPENGL_PLATFORM=egl
    LIBGL_ALWAYS_SOFTWARE=1 OPENBLAS_NUM_THREADS=1 LP_NUM_THREADS=2
    "XDG_CONFIG_HOME=$PWD/tmp/eco3-config" "XDG_CACHE_HOME=$PWD/tmp/eco3-cache"
    "XDG_DATA_HOME=$PWD/tmp/eco3-data" "NAPARI_CONFIG=$PWD/tmp/eco3-config/settings.yaml"
    "$python"
)
gallery=tmp/gallery/p19_eco3
"${runner[@]}" -m tools.ecosystem.vispy_gallery "$ECO_VISPY_EXAMPLES" --gallery "$gallery/vispy-2x"
timeout 60s "${runner[@]}" -m tools.ecosystem.napari_session --gallery "$gallery/napari-2x" \
    > "$gallery/napari-2x/session.log" 2>&1 || { cat "$gallery/napari-2x/session.log"; exit 1; }
"${runner[@]}" -c 'from pathlib import Path; import sys
from tools.ecosystem._glchecks import GL_FAILURE
report = Path(sys.argv[1]).read_text()
print(report, end="")
raise SystemExit(int(bool(GL_FAILURE.search(report))))' "$gallery/napari-2x/session.log"
"${runner[@]}" -m tools.gallery.p19_eco3
