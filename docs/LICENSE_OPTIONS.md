# NumPy runtime licence options

## Decision

On 2026-12-09 the project owner chose **Option A**. KestrelUI accepts GCC runtime libraries supplied by upstream binary wheels under `GPL-3.0-or-later WITH GCC-exception-3.1`. This covers the parts of libgfortran in NumPy's OpenBLAS and libgcc_s, libstdc++ and libquadmath where wheels bundle them under those terms. [GCC Runtime Library Exception 3.1](https://www.gnu.org/licenses/gcc-exception-3.1.html)

Plain GPL, LGPL and AGPL remain forbidden in the shipped dependency tree, including the LGPL-licensed libquadmath in some older NumPy wheels. Any other licence exception requires a new owner decision. KestrelUI's own code is MIT-licensed. The wheel providers distribute the GCC runtimes directly. FreeType uses FTL, and OS-provided libraries are outside the shipped dependency tree. [Shipped-dependency rule](DESIGN.md#1-goals-and-non-goals)

## Background

This memo centres on the NumPy 2.5.5 pin from the [release audit](../THIRD_PARTY_NOTICES.md) and Skia 144.1 from the runtime experiment. NumPy's binary payload depends on the wheel tag. Linux wheels embed selected GCC Fortran runtime routines. The Mac wheels tagged for macOS 14+ use the OS Accelerate framework on both architectures. KestrelUI's GUI requires working NumPy in the tested configuration, even though Skia itself imports without it.

## What the NumPy wheels contain

The table identifies the complete CPython 3.12 wheel set for the audited release. Each filename is `numpy-2.5.5-cp312-cp312-<tag>.whl`. Linux, macOS and Windows artifacts were inspected from Linux without executing foreign-platform wheels. [NumPy 2.5.5 PyPI files and hashes](https://pypi.org/project/numpy/2.5.5/#files).

| Platform tag | Library payload associated with BLAS or GCC | GCC runtime finding |
| --- | --- | --- |
| `manylinux_2_27_x86_64.manylinux_2_28_x86_64` | `numpy.libs/libscipy_openblas64_-4b78795a.so` | Parts of `libgfortran.a` inside OpenBLAS. NumPy extensions also need host `libgcc_s.so.1` and `libstdc++.so.6`. |
| `manylinux_2_27_aarch64.manylinux_2_28_aarch64` | `numpy.libs/libscipy_openblas64_-1b7162d6.so` | Same arrangement as manylinux x86-64. |
| `musllinux_1_2_x86_64` | `numpy.libs/libscipy_openblas64_-58ffbbde.so`, `numpy.libs/libgcc_s-0cd532bd.so.1`, `numpy.libs/libstdc++-5d72f927.so.6.0.33` | Parts of `libgfortran.a` inside OpenBLAS. GCC support and GNU C++ runtimes are additionally bundled as separate shared libraries. |
| `musllinux_1_2_aarch64` | `numpy.libs/libscipy_openblas64_-6076f114.so`, `numpy.libs/libgcc_s-2d945d6c.so.1`, `numpy.libs/libstdc++-85f2cd6d.so.6.0.33` | Same arrangement as musllinux x86-64. |
| `macosx_11_0_arm64` | `numpy/.dylibs/libscipy_openblas64_.dylib` | Parts of `libgfortran.a` and static GCC support code, including `libgcc.a` and `libemutls_w.a` evidence. |
| `macosx_10_13_x86_64` | `numpy/.dylibs/libscipy_openblas64_.dylib` | Parts of `libgfortran.a` and static `libgcc.a` code. |
| `macosx_14_0_arm64`, `macosx_14_0_x86_64` | Links `/System/Library/Frameworks/Accelerate.framework/Versions/A/Accelerate` | No GCC runtime identified in either wheel. |
| `win_amd64` | `numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll` | GNU Fortran runtime inside the DLL. The upstream Windows x64 build also uses `-static-libgcc`. |
| `win_arm64` | `numpy.libs/scipy_openblas-ff6d319c52b3e1955d73aac19764c8c0.dll` | LLVM Flang runtime evidence and no GCC runtime identified. |
| `win32` | Internal BLAS/LAPACK fallback. No OpenBLAS DLL. | No GCC runtime identified. |

### Bundled notices and provenance

The wheel notice path for each row is `numpy-2.5.5.dist-info/licenses/LICENSE.txt`. It contains the NumPy BSD-3-Clause terms, platform-specific bundled-library notices and the GCC Runtime Library Exception 3.1 text. The bundled OpenBLAS and LAPACK lines read `BSD-3-Clause` and `BSD-3-Clause-Open-MPI`, respectively. Wheel metadata's `License-Expression: BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0` describes the NumPy code in this release. The bundled-library notice gives additional terms. [NumPy's licensing notes in the pinned build configuration](https://github.com/numpy/numpy/blob/v2.5.5/pyproject.toml).

The GNU Fortran entries in that notice read as follows, with other lines elided.

```text
[Linux]
Name: GCC runtime library libgfortran
Files: numpy.libs/libscipy_openblas*.so
License: GPL-3.0-or-later WITH GCC-exception-3.1

[macOS]
Name: GCC runtime library libgfortran
Files: numpy/.dylibs/libscipy_openblas*.so
License: GPL-3.0-or-later WITH GCC-exception-3.1

[Windows]
Name: GCC runtime library
Files: numpy.libs\\libscipy_openblas*.dll
License: GPL-3.0-or-later WITH GCC-exception-3.1
```

- **Linux and macOS OpenBLAS.** The local symbols `_gfortran_pow_r4_i8` and `_gfortran_pow_r8_i8` come from objects extracted from `libgfortran.a` in the pinned build. The third local symbol, `_gfortran_concat_string`, is the OpenBLAS packaging project's implementation in `gfortran_compat.c`. The defined symbols and the absence of a dynamic GNU Fortran dependency agree with that recipe. The update removed the earlier `libquadmath` dependency. [OpenBLAS wheel provenance](https://pypi.org/project/scipy-openblas64/0.3.34.237.2/#files), [pinned recipe](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/tools/gfortran_compat.sh), [NumPy integration PR](https://github.com/numpy/numpy/pull/33074).
- **Other GCC runtimes.** `libgcc` and `libstdc++` are GCC runtime components under GPLv3 with the runtime exception where their file notices grant it. The NumPy notice's bundled GCC entry specifically identifies GNU Fortran. It has no separate musllinux `libgcc_s` or `libstdc++` entry. The GCC texts and package inventory identify these additional components. Their provenance and notice coverage are separate from the GNU Fortran item. [GCC on libgcc](https://gcc.gnu.org/onlinedocs/gccint/Libgcc.html), [GCC on libstdc++ licensing](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html), [FSF FAQ](https://www.gnu.org/licenses/gcc-exception-3.1-faq.html).
- **macOS labels vs payload.** The OpenBLAS wheel notice prints `*.so`, while the archive member ends in `.dylib`. The macOS 14+ Accelerate wheels carry the same platform notice even though they have no `numpy/.dylibs/libscipy_openblas64_.dylib`. The linked system framework is supplied and licensed as part of macOS. [Apple Accelerate documentation](https://developer.apple.com/documentation/accelerate), [Apple software licence agreements](https://www.apple.com/legal/sla/).
- **Windows labels vs payload.** The x64 DLL has embedded `gcc-10.3.0/libgfortran/` file names, and its producer workflow specifies static GCC linkage. The Arm64 OpenBLAS DLL has the diagnostic from LLVM Flang's runtime and no GNU Fortran import, symbol or runtime path was found. NumPy selects `scipy-openblas32` for Arm64. The vendored DLL and the upstream `scipy_openblas32/lib/scipy_openblas.dll` have the same PE `.text` SHA-256, `75c906475bcc86a15dc2d45bd429cdd14ed963deb776c03a38d503a8eb1180f6`, measured with `sha256(bytes(lief.parse(blob).get_section(".text").content)).hexdigest()`. The upstream recipe selects Clang and Flang. Flang's runtime licence is `Apache-2.0 WITH LLVM-exception`. The generic NumPy Windows notice still carries the GNU Fortran section and has no separate Flang section. The 32-bit NumPy wheel also carries the generic GNU Fortran section although the release build skips OpenBLAS. [Windows x64 OpenBLAS build](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/.github/workflows/windows.yml), [NumPy 2.5.5 selection script](https://github.com/numpy/numpy/blob/v2.5.5/tools/wheels/cibw_before_build.sh), [upstream Arm64 wheel provenance](https://pypi.org/project/scipy-openblas32/0.3.34.237.2/#files), [pinned Arm64 OpenBLAS build](https://github.com/MacPython/openblas-libs/blob/596ed7c42625e6a85b03cd1112b019d2e4c4b350/tools/build_steps_win_arm64.bat), [Flang diagnostic](https://github.com/llvm/llvm-project/blob/main/flang-rt/lib/runtime/terminator.cpp), [Flang runtime licence](https://github.com/llvm/llvm-project/blob/main/flang-rt/LICENSE.TXT).

### Binary inspection

Release metadata from the PyPI JSON API supplied the wheel filenames and SHA-256 digests. The commands below reproduce the download and archive/native inspection without a source build. Save the Python block as `tmp/licopt/inspect_wheels.py` and run from the repository root. The numeric claims use the official `numpy` distribution.

```sh
export UV_CACHE_DIR="$PWD/tmp/licopt/cache" TMPDIR="$PWD/tmp/licopt/scratch"
mkdir -p "$TMPDIR" tmp/licopt/wheels
uv venv -p 3.12 tmp/licopt/inspect
uv pip install --python tmp/licopt/inspect/bin/python --only-binary :all: lief==1.0.0
tmp/licopt/inspect/bin/python tmp/licopt/inspect_wheels.py
```

```python
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.request import urlopen
from zipfile import ZipFile

import lief

def download(file):
    path = Path("tmp/licopt/wheels") / file["filename"]
    data = path.read_bytes() if path.exists() else urlopen(file["url"], timeout=90).read()
    assert sha256(data).hexdigest() == file["digests"]["sha256"], path
    if not path.exists():
        path.write_bytes(data)
    return path

with urlopen("https://pypi.org/pypi/numpy/2.5.5/json", timeout=60) as response:
    release = json.load(response)
files = [file for file in release["urls"] if "-cp312-cp312-" in file["filename"]]
native = re.compile(r"\.(so(?:\.\d+)*|dylib|pyd|dll|a|lib)$", re.I)
interesting = re.compile(r"accelerate|openblas|lib(gcc|gfortran|stdc\+\+|quadmath|gomp)|flang", re.I)
markers = (
    b"gfortran_compat.c", b"_gfortran_pow_r8_i8", b"libgfortran/",
    b"libgcc.a(", b"libemutls_w.a(", b"fatal Fortran runtime error",
)
with ThreadPoolExecutor(max_workers=8) as pool:
    for path in pool.map(download, files):
        with ZipFile(path) as wheel:
            print(path.name)
            notice = "numpy-2.5.5.dist-info/licenses/LICENSE.txt"
            print(notice, *re.findall(
                r"^Name: .*\nFiles: .*\n(?:[^\n]+\n)*?License: .*$",
                wheel.read(notice).decode(), re.M
            ), sep="\n")
            for name in wheel.namelist():
                if not native.search(name):
                    continue
                blob = wheel.read(name)
                found = [marker.decode() for marker in markers if marker in blob]
                links = []
                if not name.endswith((".a", ".lib")):
                    binary = lief.parse(blob)
                    assert binary is not None, name
                    libraries = binary.libraries
                    if isinstance(binary, lief.MachO.Binary):
                        libraries = [lib.name for lib in libraries]
                    links = [lib for lib in libraries if interesting.search(lib)]
                if found or links or "/.dylibs/" in name or name.startswith("numpy.libs/"):
                    print(name, "links:", links, "markers:", found)
```

Selected output, with repeated extension paths and library entries omitted.

```text
numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
numpy/_core/_multiarray_umath.cpython-312-x86_64-linux-gnu.so links: ['libscipy_openblas64_-4b78795a.so', 'libstdc++.so.6', 'libgcc_s.so.1'] markers: []
numpy.libs/libscipy_openblas64_-4b78795a.so links: [] markers: ['gfortran_compat.c', '_gfortran_pow_r8_i8']

numpy-2.5.5-cp312-cp312-macosx_14_0_arm64.whl
numpy/linalg/_umath_linalg.cpython-312-darwin.so links: ['/System/Library/Frameworks/Accelerate.framework/Versions/A/Accelerate'] markers: []

numpy-2.5.5-cp312-cp312-win_amd64.whl
numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll links: [] markers: ['libgfortran/']

numpy-2.5.5-cp312-cp312-win_arm64.whl
numpy.libs/scipy_openblas-ff6d319c52b3e1955d73aac19764c8c0.dll links: [] markers: ['fatal Fortran runtime error']
```

Extracting the manylinux x86-64 OpenBLAS member also gives locally defined text symbols. `readelf -d` reports only `libm.so.6`, `libpthread.so.0`, `libc.so.6` and `ld-linux-x86-64.so.2` as needed by that member.

```sh
wheel=tmp/licopt/wheels/numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
unzip -p "$wheel" numpy.libs/libscipy_openblas64_-4b78795a.so > tmp/licopt/openblas-x86_64.so
nm --defined-only tmp/licopt/openblas-x86_64.so | rg '_gfortran_'
readelf -d tmp/licopt/openblas-x86_64.so | rg NEEDED
```

```text
00000000013bc280 t _gfortran_concat_string
00000000013bc300 t _gfortran_pow_r4_i8
00000000013bc370 t _gfortran_pow_r8_i8
```


### Other Python builds

NumPy 2.5.5 requires Python ≥3.12. I compared the wheel archive members across all 65 published 2.5.5 wheels, including free-threaded builds. This used 39 complete SHA-256-verified wheels and the ZIP central directories of the other 26. Within each platform tag, the bundled library member names, sizes and CRC-32s agree, as do those of the top-level licence notice. The three Intel OpenBLAS wheels tagged `macosx_10_15_x86_64` also match the `macosx_10_13_x86_64` Intel OpenBLAS member and notice. The full native inspection in the main table uses CPython 3.12. The release-wide comparison checks the bundled library payloads and notices across ABI tags. [NumPy 2.5.5 files and Python requirement](https://pypi.org/project/numpy/2.5.5/#files).

| Platform tag | Wheel count | GCC runtime result for the bundled BLAS/runtime payload |
| --- | ---: | --- |
| Both manylinux tags above | 12 | Static GNU Fortran in OpenBLAS |
| Both musllinux tags above | 12 | Static GNU Fortran in OpenBLAS, plus shared GCC support and GNU C++ runtimes |
| `macosx_11_0_arm64` | 6 | Static GNU Fortran and GCC support in OpenBLAS |
| `macosx_10_13_x86_64` and `macosx_10_15_x86_64` | 5 | Static GNU Fortran and GCC support in OpenBLAS |
| Both `macosx_14_0` tags above | 12 | System Accelerate |
| `win_amd64` | 6 | Static GNU Fortran in OpenBLAS, built with static GCC linkage |
| `win_arm64` | 6 | OpenBLAS with LLVM Flang |
| `win32` | 6 | Internal fallback |

The archive comparison used the full file when already downloaded and an HTTP suffix range otherwise. Given `file` from the PyPI JSON `urls` and `version` from the release, the central-directory step was equivalent to the following. `ZipInfo.CRC` and `file_size` are member metadata, so these are cross-ABI fingerprints of bundled members. The complete-wheel inspections above supply the linkage and symbol evidence.

```python
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

path = Path("tmp/licopt/wheels") / file["filename"]
if path.exists():
    data = path.read_bytes()
else:
    request = Request(file["url"], headers={"Range": "bytes=-262144"})
    with urlopen(request, timeout=35) as response:
        assert response.status == 206
        data = response.read()
with ZipFile(BytesIO(data)) as wheel:
    members = {
        entry.filename: (entry.CRC, entry.file_size)
        for entry in wheel.infolist()
        if (entry.filename.startswith(("numpy.libs/", "numpy/.dylibs/"))
            or entry.filename == f"numpy-{version}.dist-info/licenses/LICENSE.txt")
        and not entry.is_dir()
    }
print(file["filename"], members)
```

Selected central-directory output with OpenBLAS and notice pairs shown.

```text
numpy-2.5.5-cp312-cp312-macosx_10_13_x86_64.whl
numpy-2.5.5-cp315-cp315t-macosx_10_15_x86_64.whl
  numpy/.dylibs/libscipy_openblas64_.dylib (365460782, 25336960)
  numpy-2.5.5.dist-info/licenses/LICENSE.txt (1867573032, 45818)
```

For Python 3.11, I also downloaded, verified and inspected all 11 CPython 3.11 wheels of NumPy 2.4.6. The wheel notice path is `numpy-2.4.6.dist-info/licenses/LICENSE.txt`. The Linux and macOS notices list GNU Fortran under `GPL-3.0-or-later WITH GCC-exception-3.1` and libquadmath under `LGPL-2.1-or-later`. Which libraries are actually bundled depends on the artifact. [NumPy 2.4.6 wheel files](https://pypi.org/project/numpy/2.4.6/#files).

| NumPy 2.4.6 CPython 3.11 tag | GCC or LGPL payload seen in archive |
| --- | --- |
| `manylinux_2_27_x86_64.manylinux_2_28_x86_64` | `numpy.libs/libgfortran-040039e1-0352e75f.so.5.0.0` and `numpy.libs/libquadmath-96973f99-934c22de.so.0.0.0` |
| `manylinux_2_27_aarch64.manylinux_2_28_aarch64` | `numpy.libs/libgfortran-daac5196-038a5e3c.so.5.0.0` |
| `musllinux_1_2_x86_64` | `numpy.libs/libgfortran-2c33b284-17a27ac2.so.5.0.0`, `numpy.libs/libquadmath-bb76a5fc-feb0f212.so.0.0.0`, two `libgcc_s` files and `libstdc++` |
| `musllinux_1_2_aarch64` | `numpy.libs/libgfortran-67378ab2-e7e7cfab.so.5.0.0`, two `libgcc_s` files and `libstdc++` |
| `macosx_10_9_x86_64` and `macosx_11_0_arm64` | `numpy/.dylibs/libgfortran.5.dylib`, `numpy/.dylibs/libquadmath.0.dylib` and `numpy/.dylibs/libgcc_s.1.1.dylib` |
| `macosx_14_0_arm64` and `macosx_14_0_x86_64` | System Accelerate, with none of the above libraries bundled |
| `win_amd64` | Single bundled OpenBLAS DLL, `numpy.libs/libscipy_openblas64_-63c857e738469261263c764a36be9436.dll`, with the GNU Fortran notice |
| `win_arm64` | Single bundled OpenBLAS DLL, `numpy.libs/scipy_openblas-a851836c7ffdcdb28ee416c33a4483c4.dll`. Same generic Windows notice |
| `win32` | Internal fallback. No OpenBLAS DLL |

The 2.4.6 inspection used the same commands with version `2.4.6` and filename filter `-cp311-cp311-`. Selected native and notice output follows.

```text
numpy-2.4.6.dist-info/licenses/LICENSE.txt (manylinux x86-64)
Name: GCC runtime library
Files: numpy.libs/libgfortran*.so
License: GPL-3.0-or-later WITH GCC-exception-3.1
Name: libquadmath
Files: numpy.libs/libquadmath*.so
License: LGPL-2.1-or-later
libscipy_openblas64_-32a4b2a6.so needs libgfortran-040039e1-0352e75f.so.5.0.0
libscipy_openblas64_-63c857e738469261263c764a36be9436.dll marker: ../../../gcc-10.3.0/libgfortran/runtime/error.c
scipy_openblas-a851836c7ffdcdb28ee416c33a4483c4.dll marker: fatal Fortran runtime error
```

The combination of separate libquadmath files on Linux x86-64 and older Mac tags and an LGPL notice matters if a Python 3.11 installation is in scope. The GCC runtime exception discussed below is for the GPL-covered runtime, while the libquadmath notice lists a separate LGPL licence. [NumPy's later removal of libquadmath](https://github.com/numpy/numpy/pull/33074).

## What the GCC exception allows

This is a plain-language summary of the licence text, not legal advice. Section 0 of version 3.1 gives these definitions. [FSF exception text](https://www.gnu.org/licenses/gcc-exception-3.1.html), [GCC's copy of the FSF text](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html).

> A file is an "Independent Module" if it either requires the Runtime
> Library for execution after a Compilation Process, or makes use of an
> interface provided by the Runtime Library, but is not otherwise based
> on the Runtime Library.

> A Compilation Process is "Eligible" if it is done using GCC, alone or
> with other GPL-compatible software, or if it is done without using any
> work based on GCC. For example, using non-GPL-compatible Software to
> optimize any GCC intermediate representations would not qualify as an
> Eligible Compilation Process.

An independent module can rely on the runtime to execute after compilation or use an interface the runtime provides. In either case, the module must be otherwise independent of the Runtime Library.

An eligible process uses GCC alone, uses GCC with GPL-compatible software, or proceeds without using any GCC-based work. Using a GPL-incompatible tool to optimise GCC intermediate representations makes the process ineligible. The definition of Target Code also excludes data in formats used as compiler intermediate representations or used to produce them.

Section 1 gives additional permission under GPLv3 §7 to distribute a compiled combination of the covered Runtime Library and Independent Modules if all Target Code was generated by Eligible Compilation Processes. You can choose the terms for the combination, subject to the licences of the Independent Modules. This permission covers both static and dynamic linking to runtime files that carry the exception notice. The runtime retains its GPL licence and any applicable redistribution obligations. [FSF exception text](https://www.gnu.org/licenses/gcc-exception-3.1.html), [FSF FAQ](https://www.gnu.org/licenses/gcc-exception-3.1-faq.html).

## Skia and KestrelUI at runtime

On Linux x86-64 with CPython 3.12.16, **Skia 144.1 imports without NumPy, and selected native raster operations work. KestrelUI's normal GUI import and image/array paths require NumPy.** An empty stub let a narrowly scoped red-pixel paint complete, but failed the wider painting and image test subset. [Skia 144.1 wheel files](https://pypi.org/project/skia-python/144.1/#files), [KestrelUI dependency declarations](../pyproject.toml).

Run from the worktree root in a fresh environment. The `--no-deps` applies to Skia and pybind11 in the first install. Both stubs implement no array behaviour.

```sh
p="$PWD/tmp/licopt"
mkdir -p "$p"/{scratch,stub,shape}
export UV_CACHE_DIR="$p/cache" TMPDIR="$p/scratch" PYTHONDONTWRITEBYTECODE=1
uv venv -p 3.12 "$p/venv"
uv pip install --python "$p/venv/bin/python" --only-binary :all: --no-deps \
    skia-python==144.1 pybind11==3.1.0
uv pip install --python "$p/venv/bin/python" --only-binary :all: \
    uharfbuzz==0.57.0 pytest==9.2.0
: > "$p/stub/numpy.py"
printf 'class ndarray:\n    pass\n' > "$p/shape/numpy.py"
```

Save this probe as `tmp/licopt/probe.py`.

```python
import importlib.util
from importlib.metadata import requires, version

print("skia-python:", version("skia-python"), requires("skia-python"))
spec = importlib.util.find_spec("numpy")
print("numpy:", spec.origin if spec else None)
import skia
print("import skia:", skia.__version__)

def check(name, action):
    try:
        print(name, action())
    except Exception as error:
        print(name, type(error).__name__ + ":", error)

check("Surface(2, 2):", lambda: skia.Surface(2, 2).width())
info = skia.ImageInfo.Make(2, 2, skia.kBGRA_8888_ColorType, skia.kPremul_AlphaType)
surface = skia.Surface.MakeRaster(info)
surface.getCanvas().clear(skia.ColorRED)
snapshot = surface.makeImageSnapshot()
print("Skia MakeRaster + PNG encode:", len(bytes(snapshot.encodeToData())), "bytes")
check("Skia toarray:", lambda: snapshot.toarray().shape)

def kestrelui_paint():
    from kestrelui.gui import QColor, QImage, QPainter

    image = QImage(2, 2, QImage.Format_ARGB32)
    painter = QPainter(image)
    painter.fillRect(0, 0, 2, 2, QColor("red"))
    painter.end()
    return image.pixelColor(0, 0).name()

check("KestrelUI paint and read pixel:", kestrelui_paint)

```

```sh
run_probe() (
    unset DISPLAY WAYLAND_DISPLAY KESTRELUI_PLATFORM
    export SDL_VIDEODRIVER=offscreen KESTRELUI_ANIMATIONS=0 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
    export PYTHONPATH="$1"
    "$p/venv/bin/python" "$p/probe.py"
    "$p/venv/bin/python" -m pytest -o "cache_dir=$p/pytest-cache-$2" \
        tests/gui/test_geometry_paint.py tests/gui/test_image_painter.py \
        tests/gui/media/test_image_media.py
    printf 'pytest exit=%s\n' "$?"
)
run_probe src absent
run_probe "$p/stub:src" stub
run_probe "$p/shape:src" shape
uv pip install --python "$p/venv/bin/python" --only-binary :all: numpy==2.5.5
run_probe src real
```

Selected output with local paths elided. The Skia metadata and import lines were identical in all four runs.

```text
skia-python: 144.1 ['numpy', 'pybind11>=2.6']
import skia: 144.1

[absent]
numpy: None
Surface(2, 2): ModuleNotFoundError: No module named 'numpy'
Skia MakeRaster + PNG encode: 93 bytes
Skia toarray: ModuleNotFoundError: No module named 'numpy'
KestrelUI paint and read pixel: ModuleNotFoundError: No module named 'numpy'
src/kestrelui/gui/brush.py:8: in <module>
    import numpy as np
E   ModuleNotFoundError: No module named 'numpy'
3 errors in 0.41s
pytest exit=2

[empty stub]
Surface(2, 2): AttributeError: module 'numpy' has no attribute '__version__'
Skia MakeRaster + PNG encode: 93 bytes
Skia toarray: AttributeError: module 'numpy' has no attribute '__version__'
KestrelUI paint and read pixel: #ff0000
362 failed, 25 passed in 7.67s
pytest exit=1

[ndarray class stub]
362 failed, 25 passed in 7.12s
pytest exit=1

[NumPy 2.5.5]
Surface(2, 2): 2
Skia MakeRaster + PNG encode: 93 bytes
Skia toarray: (2, 2, 4)
KestrelUI paint and read pixel: #ff0000
387 passed in 1.20s
pytest exit=0
```

Some stub test failures are in pytest's own NumPy-aware assertions, including `pytest.approx` calling `np.isscalar`. Others are directly in KestrelUI, including `numpy.uint8` and `numpy.frombuffer` in image and pointer paths. The standalone Skia probe and missing-NumPy GUI traceback establish the dependency independently of pytest's assertions. A Fontconfig warning appeared on runs that reached KestrelUI paint, and those probes returned the expected pixel.

### Direct NumPy imports in KestrelUI

```text
$ rg -n '^\s*(import numpy|from numpy)' src/kestrelui
src/kestrelui/gui/svg.py:9:import numpy as np
src/kestrelui/gui/vectors.py:6:import numpy as np
src/kestrelui/gui/imageio.py:9:import numpy as np
src/kestrelui/gui/colorspace.py:9:import numpy as np
src/kestrelui/gui/icon.py:7:import numpy as np
src/kestrelui/_pointer.py:6:import numpy as np
src/kestrelui/gui/brush.py:8:import numpy as np
src/kestrelui/gui/image.py:9:import numpy as np
src/kestrelui/gui/matrices.py:6:import numpy as np
src/kestrelui/gui/_apng.py:7:import numpy as np

```

| Module | Use | Optional today? |
| --- | --- | --- |
| [`gui/brush.py`](../src/kestrelui/gui/brush.py) | Hatch images, texture opacity and equality | No. Eager on `kestrelui.gui` import. |
| [`gui/image.py`](../src/kestrelui/gui/image.py) | Pixel buffers, conversion, masks, image/Skia array exchange | No. Eager on GUI import. |
| [`gui/icon.py`](../src/kestrelui/gui/icon.py) | Icon grayscale and alpha conversion | No. Eager on GUI import. |
| [`gui/colorspace.py`](../src/kestrelui/gui/colorspace.py) | Colour transforms and `np.linalg.solve` | No. Eager via image and GUI imports. |
| [`gui/matrices.py`](../src/kestrelui/gui/matrices.py) | Matrix storage, inversion and determinants | No. Eager on GUI import. |
| [`gui/vectors.py`](../src/kestrelui/gui/vectors.py) | Vector projection | No. Eager on GUI import. |
| [`gui/imageio.py`](../src/kestrelui/gui/imageio.py) | Animated decoder pixel buffers | No. Eager on GUI import. |
| [`gui/_apng.py`](../src/kestrelui/gui/_apng.py) | APNG decode and compositing | No. Eager via `imageio`, even when APNG is unused. |
| [`gui/svg.py`](../src/kestrelui/gui/svg.py) | Alpha-array bounds sampling | Required by the SVG module. Some GUI exports defer the SVG import until requested. |
| [`_pointer.py`](../src/kestrelui/_pointer.py) | `voidptr` subclasses `np.ndarray` and wraps buffers | Required by the pointer module, imported via `kestrelui.sip` and on demand by image pointer paths. |

The imports inside each module are unconditional. The distinction for SVG and pointers is about when the module is loaded. KestrelUI's remaining `"numpy"` lookup records the installed distribution version without importing NumPy. The raster backing store uses `Surface.MakeRaster`, and window capture calls `Image.toarray`. [GUI imports and deferred SVG exports](../src/kestrelui/gui/__init__.py), [pointer exports](../src/kestrelui/sip.py), [diagnostics](../src/kestrelui/_diagnostics.py), [raster backing store](../src/kestrelui/platform/_raster.py), [widget painting](../src/kestrelui/widgets/_paint.py).

## Available alternatives

### PyPI wheels

- **Official NumPy with Accelerate.** The two macOS 14+ rows above retain full NumPy and use macOS's optimised BLAS/LAPACK. A matching local wheel can be installed first, for example with `pip install --only-binary=:all: ./numpy-2.5.5-cp312-cp312-macosx_14_0_arm64.whl` on CPython 3.12 Arm64, followed by `pip install kestrelui`. Use the exact tag for the installed Python and host. Accelerate is supplied by macOS. [NumPy wheel files](https://pypi.org/project/numpy/2.5.5/#files), [NumPy BLAS selection documentation](https://numpy.org/doc/stable/building/blas_lapack.html).
- **Official NumPy with LLVM Flang or the internal fallback.** Windows Arm64 uses the OpenBLAS/Flang wheel identified above. The corresponding CPython 3.12 Skia wheel also exists. The Windows x86 `win32` build uses NumPy's slower internal fallback, but the Skia 144.1 release has no `win32` wheel. That limits the latter to a NumPy artifact, rather than a current binary-only KestrelUI install route. [NumPy wheel files](https://pypi.org/project/numpy/2.5.5/#files), [Skia wheel files](https://pypi.org/project/skia-python/144.1/#files), [NumPy fallback documentation](https://numpy.org/doc/stable/building/blas_lapack.html).
- **`numpy-lite` 1.26.4.** This third-party fork is published as `numpy_lite-1.26.4-py3-none-any.whl`, but the archive contains two CPython 3.12 x86-64 Linux extension binaries. Neither links a GCC runtime, and neither yielded GNU Fortran markers. The archive has no licence file or metadata licence declaration. Upstream NumPy's BSD licence does not establish the licence of this fork's complete wheel. Its distribution name fails Skia's `Requires-Dist: numpy`, and it omits `numpy.linalg`, which KestrelUI's colour and matrix paths use. [Fork release](https://pypi.org/project/numpy-lite/1.26.4/), [distribution name normalization](https://packaging.python.org/en/latest/specifications/name-normalization/), [KestrelUI colour space code](../src/kestrelui/gui/colorspace.py), [KestrelUI matrix code](../src/kestrelui/gui/matrices.py).
- **Intel NumPy and no-BLAS packages.** PyPI currently lists `intel-numpy` 1.21.5 as BSD with a CPython 3.9 wheel and `Requires-Python: >=3.7,<3.11`. Its PyPI release points to an Intel channel for the optimised builds. The public PyPI releases under `numpy-mkl` and `numpy-noblas` provide no compatible wheels in the queried project records. Mainline NumPy documents `allow-noblas` as a build-time option. Outside the Windows x86 case above, this search found no maintained, full, drop-in no-BLAS PyPI wheel for the affected Linux or Windows x64 targets. [Intel's PyPI release](https://pypi.org/project/intel-numpy/1.21.5/#files), [numpy-mkl PyPI release](https://pypi.org/project/numpy-mkl/#files), [NumPy's documented build options](https://numpy.org/doc/stable/building/blas_lapack.html).

Selected zip and metadata output from the same archive inspection. The `DT_NEEDED` lists come from `lief.parse(wheel.read(member)).libraries`.

```text
numpy_lite-1.26.4-py3-none-any.whl
Name: numpy-lite
Requires-Python: >=3.12
linalg files: []
license-like members: []
numpy/core/_multiarray_tests.cpython-312-x86_64-linux-gnu.so ['libm.so.6', 'libc.so.6']
numpy/core/_multiarray_umath.cpython-312-x86_64-linux-gnu.so ['libm.so.6', 'libc.so.6']

$ curl -fsS https://pypi.org/pypi/numpy-noblas/json
curl: (22) The requested URL returned error: 404
```

### Conda-forge binaries

Conda packages use a separate format and solver. Conda-forge's `numpy` packages declare BSD-3-Clause and link generic BLAS/LAPACK interfaces, with the provider selectable by `libblas` build variant. Installing the conda package changes the NumPy delivery route. Licensing depends on the solved provider, Python and runtimes. [Conda package format](https://docs.conda.io/projects/conda/en/stable/user-guide/concepts/packages.html), [conda-forge BLAS selector documentation](https://conda-forge.org/docs/maintainer/knowledge_base/#switching-blas-implementation).

- **Windows x64 Netlib** is a prebuilt reference BLAS candidate. The sampled BSD-3-Clause `libblas`, `libcblas` and `liblapack` Netlib packages declare the Windows VC/UCRT runtimes. Their package dependency lists have no GCC runtime. Reference math can be slower than optimised BLAS. A complete KestrelUI environment and a native Windows test would still be needed. [Conda-forge provider metadata](https://api.anaconda.org/release/conda-forge/libblas/3.11.0), [NumPy BLAS documentation](https://numpy.org/doc/stable/building/blas_lapack.html).
- **MKL** is available as prebuilt packages on Windows x64 and Linux x86-64. Intel licenses the binary under the Intel Simplified Software License, with redistribution subject to its terms. The sampled Windows MKL provider uses LLVM OpenMP, TBB and Windows runtimes. The sampled Linux MKL package and NumPy itself depend on `libgcc` and `libstdcxx`, which conda-forge labels `GPL-3.0-only WITH GCC-exception-3.1`. Switching the BLAS provider on that Linux stack therefore leaves GCC runtimes in the dependency solution. [Intel oneMKL licence FAQ](https://www.intel.com/content/www/us/en/developer/articles/tool/onemkl-license-faq.html), [conda-forge MKL metadata](https://api.anaconda.org/release/conda-forge/mkl/2026.1.0), [libgcc package](https://anaconda.org/conda-forge/libgcc), [libstdcxx package](https://anaconda.org/conda-forge/libstdcxx).
- **Conda Accelerate and Linux Netlib** also need attention. Both sampled conda-forge macOS `_newaccelerate` packages declare `libgfortran` and `libgfortran5` despite selecting the system framework. The sampled Linux reference BLAS package also declares them. This differs from the official PyPI macOS 14+ wheel's direct Accelerate linkage. [Conda-forge provider metadata](https://api.anaconda.org/release/conda-forge/libblas/3.11.0), [conda-forge libgfortran package](https://anaconda.org/conda-forge/libgfortran).

Package metadata was read using `curl -fsSL "https://api.anaconda.org/release/conda-forge/<package>/<version>"` and selecting `distributions[].basename`, `attrs.license` and `attrs.depends` entries in the `main` label. Selected output, omitting unrelated dependencies.

```text
linux-64/numpy-2.5.5-py312he827f4e_1.conda  BSD-3-Clause  libgcc >=15, libstdcxx >=15
linux-aarch64/numpy-2.5.5-py312hfb93532_1.conda  BSD-3-Clause  libgcc >=15, libstdcxx >=15
linux-64/mkl-2026.1.0-hecca717_244.conda  LicenseRef-IntelSimplifiedSoftwareOct2022  libgcc >=14, libstdcxx >=14
linux-64/libblas-3.11.0-9_h978bd12_netlib.conda  BSD-3-Clause  libgcc >=15, libgfortran, libgfortran5 >=15.3.0
osx-64/libblas-3.11.0-9_hf2007db_newaccelerate.conda  BSD-3-Clause  libgfortran, libgfortran5 >=14.4.0
osx-arm64/libblas-3.11.0-9_h34ebb1e_newaccelerate.conda  BSD-3-Clause  libgfortran, libgfortran5 >=14.4.0
win-64/libblas-3.11.0-9_h6c93730_netlib.conda  BSD-3-Clause  ucrt, vc, vc14_runtime
win-64/libcblas-3.11.0-9_hc41557d_netlib.conda  BSD-3-Clause  libblas, ucrt, vc, vc14_runtime
win-64/liblapack-3.11.0-9_h018ca30_netlib.conda  BSD-3-Clause  libblas, ucrt, vc, vc14_runtime
win-64/mkl-2026.1.0-hac47afa_235.conda  LicenseRef-IntelSimplifiedSoftwareOct2022  llvm-openmp, tbb, ucrt, vc, vc14_runtime
```

## Options for the owner

The table records the options considered before the [decision](#decision). Install commands illustrate possible release paths. Performance implications are qualitative and were not benchmarked in this task.

| Option | What changes | User-visible impact | Maintenance cost | Licence result |
| --- | --- | --- | --- | --- |
| **A. Accept runtimes covered by the GCC exception** | Owner explicitly decides the exception is compatible with the project's intent and defines which shipped components qualify. Continue using upstream wheels. | Regular `pip install kestrelui`. Same supported wheel platforms and numerical backend performance as current installs. | Low packaging cost. Track bundled components and applicable notices for each released wheel. | Affected 2.5.5 wheels still contain GPL-covered runtime code with the exception. The separate libquadmath licence in some 2.4.6 wheels needs its own decision. Eligible combinations can use independent licensing terms. Compatibility with KestrelUI's own rule requires the owner decision. |
| **B. Make NumPy optional in KestrelUI** | Refactor eager imports and replace or feature-gate the array-backed GUI paths. Coordinate optional NumPy metadata with upstream Skia if normal installs should omit NumPy. | Skia's published metadata still pulls NumPy through ordinary `pip install kestrelui`. A NumPy-free path with the stock Skia wheel would require manually installing `skia-python --no-deps` plus pybind11 and the other required dependencies, then bypassing re-resolution. Available features and performance depend on the replacement paths. The current GUI fails without these changes. | High. Image, colour, matrices, SVG and pointer compatibility need redesign and test coverage. A `--no-deps` environment with stock Skia will still have an unsatisfied metadata requirement. | The NumPy payload disappears only in a truly NumPy-free install. The standard dependency-resolved route still brings in affected wheels unless Skia packaging changes. |
| **C. Ship or point to an alternative NumPy wheel** | Use audited upstream Accelerate or Flang wheels where available. For uncovered platforms, arrange wheels published under distribution name `numpy` with a different BLAS or with NumPy's internal fallback and a toolchain selected for the desired runtime policy. | Install the approved local wheel or wheelhouse pin before `pip install kestrelui`. Official alternatives cover macOS 14+ and Windows Arm64 in the matrix. Custom wheels need platform/ABI coverage. Fallback BLAS can slow linear algebra. Graphics impact requires measurement. | Low for upstream pins. High for maintaining a reproducible custom wheel matrix, ABI testing and redistribution notices. | Avoids the identified GCC runtime in selected upstream NumPy wheels. A custom wheel's result depends on its actual native components and host dependencies. A different BLAS alone does not establish compliance. |
| **D. Offer a conda-forge install route** | Document a provider-pinned conda environment. For example, on Windows x64 create with `conda create -n kestrelui -c conda-forge --strict-channel-priority python=3.12 numpy=2.5.5 "libblas=*=*_netlib" pip`, then install KestrelUI inside that environment while retaining the conda-supplied NumPy. | Uses a conda environment plus pip for KestrelUI. Windows Netlib trades optimised BLAS performance for the reference implementation. Other platform/provider combinations differ. | Medium. Lock and test the solved environments, including the remaining KestrelUI dependency tree. | Sampled Windows x64 Netlib metadata avoids GCC dependencies in the BLAS packages. Sampled Linux solutions and macOS conda Accelerate still declare GCC runtimes. Intel MKL adds separate redistribution terms. |
