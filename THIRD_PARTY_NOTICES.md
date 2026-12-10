# Third-party notices

The generated tables in `src/kestrelui/gui/text/_data/` and
`src/kestrelui/core/_regex_unicode.py` derive from the Unicode Character Database,
version 16.0.0, © 2024 Unicode, Inc.

The data is distributed under the Unicode Data Files and Software License
(Unicode-3.0). The [copyright and permission notice](src/kestrelui/gui/text/_data/LICENSE)
is included with the project.

## Runtime dependency audit

**Accepted (owner decision 2026-12-09, Option A).** The audited NumPy wheel includes parts of libgfortran in OpenBLAS. Option A covers GCC runtimes supplied by upstream wheels under `GPL-3.0-or-later WITH GCC-exception-3.1`. [Owner decision](docs/LICENSE_OPTIONS.md#decision) · [GCC Runtime Library Exception 3.1](https://www.gnu.org/licenses/gcc-exception-3.1.html)

This inventory covers the installed CPython 3.12 Linux x86-64 wheels and Ubuntu system libraries. Other wheel builds and platforms can have different contents. `skia-python` requires NumPy and pybind11. SDL2 is supplied by the system or user. Run `env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen .venv/bin/python tools/license_audit.py` to reproduce the tables. The program uses wheel RECORD files, package notices, ELF `DT_NEEDED` entries, binary version probes, and the tagged Skia build inputs.

| Runtime distribution | Version | Package license | GPL/LGPL |
| --- | --- | --- | --- |
| skia-python | 144.1 | BSD-3-Clause | No at package level |
| uharfbuzz | 0.57.0 | Apache-2.0 | No at package level |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | No at package level |
| pybind11 | 3.1.0 | BSD-3-Clause | No at package level |
| jeepney (optional a11y extra) | 0.9.0 audited | MIT | No, pure Python |
| SDL2 (external) | 2.32.10 | Zlib | No for SDL2 itself |

## Shared and embedded wheel components

| Component | Version or revision | License | GPL/LGPL | Location |
| --- | --- | --- | --- | --- |
| libbz2-a1e77c99.so.1.0.6 | 1.0.6 | bzip2-1.0.6 | No | skia-python shared library |
| libfontconfig-dcb2ce6c.so.1.12.0 | 2.13.1 | MIT-style (Fontconfig) | No | skia-python shared library |
| libfreetype-2f3b32b6.so.6.16.1 | 2.9.1 | FTL OR GPL-2.0-or-later | Dual (FTL used) | skia-python shared library |
| libpng16-ebd1fa42.so.16.34.0 | 1.6.34 | Libpng | No | skia-python shared library |
| libuuid-52ee839c.so.1.3.0 | ABI 1.3.0; util-linux release undisclosed | BSD-3-Clause | No | skia-python shared library |
| Skia and skcms | m144 / 2708a1b | BSD-3-Clause | No | skia.cpython-312-x86_64-linux-gnu.so |
| FreeType | 2.13.3 | FTL OR GPL-2.0-or-later | Dual (FTL used) | Static in skia.cpython-312-x86_64-linux-gnu.so |
| HarfBuzz (Skia) | 08b52ae | MIT-style (Old MIT) | No | Static in Skia 144.1 |
| ICU4C + ICU data (Skia) | 74 / 364118a | Unicode-3.0 and upstream ICU component notices | No | Static in Skia 144.1 |
| libjpeg-turbo (Skia) | 3.1.0 | IJG AND BSD-3-Clause AND Zlib | No | Static in Skia 144.1 |
| libpng (Skia) | 1.6.51 | libpng-2.0 | No | Static in Skia 144.1 |
| libwebp and libsharpyuv (Skia) | 1.4.0 | BSD-3-Clause | No | Static in Skia 144.1 |
| Wuffs (Skia) | e3f919c | Apache-2.0 OR MIT | No | Static in Skia 144.1 |
| Vulkan headers and Vulkan Memory Allocator (Skia) | 2fa2034 / a6bfc23 | Apache-2.0 / MIT | No | Skia's Vulkan build inputs |
| HarfBuzz (uharfbuzz) | 15.0.0 | MIT-style (Old MIT) | No | Compiled into _harfbuzz.abi3.so |
| OpenBLAS | 0.3.34.237.2 | BSD-3-Clause | No | libscipy_openblas64_-4b78795a.so |
| LAPACK | OpenBLAS 0.3.34.237.2 build; upstream LAPACK release undisclosed | BSD-3-Clause-Open-MPI | No | Static in libscipy_openblas64_-4b78795a.so |
| NumPy / libgfortran | GCC 14.2.1 build evidence; runtime release undisclosed | GPL-3.0-or-later WITH GCC-exception-3.1 | Accepted (owner decision 2026-12-09, Option A) | Static in libscipy_openblas64_-4b78795a.so |

NumPy also supplies notices for in-tree code and headers. The notices identify the NumPy package release for this inventory. They do not generally identify upstream component releases. The pybind11 Python distribution has no shared library.

| NumPy in-tree component or headers | Package release | License | GPL/LGPL |
| --- | --- | --- | --- |
| PocketFFT | 2.5.5 | BSD-3-Clause | No |
| x86-simd-sort | 2.5.5 | BSD-3-Clause | No |
| SVML | 2.5.5 | BSD-3-Clause | No |
| Highway | 2.5.5 | Apache-2.0 OR BSD-3-Clause; individual CC0-1.0 notice | No |
| libdivide | 2.5.5 | Zlib | No |
| Dragon4 | 2.5.5 | MIT | No |
| pythoncapi-compat | 2.5.5 | 0BSD | No |
| LAPACK lite | 2.5.5 | BSD-3-Clause-Open-MPI | No |
| NumPy masked-array code | 2.5.5 | BSD-3-Clause | No |
| NumPy random interface | 2.5.5 | NCSA OR BSD-3-Clause | No |
| NumPy random distributions | 2.5.5 | BSD-3-Clause and individual permissive notices | No |
| MT19937 | 2.5.5 | BSD-3-Clause and individual permissive notices | No |
| Philox | 2.5.5 | BSD-3-Clause | No |
| PCG64 | 2.5.5 | MIT | No |
| SFC64 | 2.5.5 | MIT | No |
| SplitMix64 | 2.5.5 | CC0-1.0 | No |

Static component evidence includes NumPy's installed license notice and local `_gfortran_*` symbols in OpenBLAS, and the [Skia Linux build recipe](https://github.com/skia-python/skia-python/blob/v144.1/scripts/build_Linux.sh) and [Skia dependency revisions](https://github.com/google/skia/blob/2708a1b1540e59b8e3407405b0c991a5c7b69523/DEPS).

## Direct ELF links

Each extension and library below was inspected individually. System libraries come from the operating system. This section lists direct ELF links for wheel binaries and the selected SDL2 library. Additional OS transitive dependencies and driver or plugin loads are system-specific.

| Origin | Binary | Other wheel libraries | System libraries |
| --- | --- | --- | --- |
| skia-python | `skia.cpython-312-x86_64-linux-gnu.so` | `libfontconfig-dcb2ce6c.so.1.12.0` | `ld-linux-x86-64.so.2`, `libEGL.so.1`, `libGL.so.1`, `libc.so.6`, `libdl.so.2`, `libexpat.so.1`, `libgcc_s.so.1`, `libm.so.6`, `libpthread.so.0`, `libstdc++.so.6` |
| skia-python | `skia_python.libs/libbz2-a1e77c99.so.1.0.6` | — | `libc.so.6` |
| skia-python | `skia_python.libs/libfontconfig-dcb2ce6c.so.1.12.0` | `libfreetype-2f3b32b6.so.6.16.1`, `libuuid-52ee839c.so.1.3.0` | `libc.so.6`, `libexpat.so.1`, `libpthread.so.0` |
| skia-python | `skia_python.libs/libfreetype-2f3b32b6.so.6.16.1` | `libbz2-a1e77c99.so.1.0.6`, `libpng16-ebd1fa42.so.16.34.0` | `libc.so.6`, `libz.so.1` |
| skia-python | `skia_python.libs/libpng16-ebd1fa42.so.16.34.0` | — | `libc.so.6`, `libm.so.6`, `libz.so.1` |
| skia-python | `skia_python.libs/libuuid-52ee839c.so.1.3.0` | — | `ld-linux-x86-64.so.2`, `libc.so.6` |
| uharfbuzz | `uharfbuzz/_harfbuzz.abi3.so` | — | `libc.so.6`, `libgcc_s.so.1`, `libm.so.6`, `libpthread.so.0`, `libstdc++.so.6` |
| uharfbuzz | `uharfbuzz/_harfbuzz_test.abi3.so` | — | `libc.so.6`, `libgcc_s.so.1`, `libm.so.6`, `libpthread.so.0`, `libstdc++.so.6` |
| numpy | `numpy.libs/libscipy_openblas64_-4b78795a.so` | — | `ld-linux-x86-64.so.2`, `libc.so.6`, `libm.so.6`, `libpthread.so.0` |
| numpy | `numpy/_core/_multiarray_tests.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/_core/_multiarray_umath.cpython-312-x86_64-linux-gnu.so` | `libscipy_openblas64_-4b78795a.so` | `ld-linux-x86-64.so.2`, `libc.so.6`, `libgcc_s.so.1`, `libm.so.6`, `libstdc++.so.6` |
| numpy | `numpy/_core/_operand_flag_tests.cpython-312-x86_64-linux-gnu.so` | — | — |
| numpy | `numpy/_core/_rational_tests.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/_core/_simd.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/_core/_struct_ufunc_tests.cpython-312-x86_64-linux-gnu.so` | — | — |
| numpy | `numpy/_core/_umath_tests.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/fft/_pocketfft_umath.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libgcc_s.so.1`, `libm.so.6`, `libstdc++.so.6` |
| numpy | `numpy/linalg/_umath_linalg.cpython-312-x86_64-linux-gnu.so` | `libscipy_openblas64_-4b78795a.so` | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/linalg/lapack_lite.cpython-312-x86_64-linux-gnu.so` | `libscipy_openblas64_-4b78795a.so` | — |
| numpy | `numpy/random/_bounded_integers.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/random/_common.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/_generator.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| numpy | `numpy/random/_mt19937.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/_pcg64.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/_philox.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/_sfc64.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/bit_generator.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6` |
| numpy | `numpy/random/mtrand.cpython-312-x86_64-linux-gnu.so` | — | `libc.so.6`, `libm.so.6` |
| SDL2 (external) | `libSDL2-2.0.so.0.3200.10` | — | `libX11.so.6`, `libXcursor.so.1`, `libXext.so.6`, `libXfixes.so.3`, `libXi.so.6`, `libXrandr.so.2`, `libXss.so.1`, `libasound.so.2`, `libc.so.6`, `libdecor-0.so.0`, `libdrm.so.2`, `libgbm.so.1`, `libm.so.6`, `libpulse.so.0`, `libsamplerate.so.0`, `libwayland-client.so.0`, `libwayland-cursor.so.0`, `libwayland-egl.so.1`, `libxkbcommon.so.0` |

| System SONAME | Ubuntu package | Installed version | License | GPL/LGPL |
| --- | --- | --- | --- | --- |
| `ld-linux-x86-64.so.2` | libc6 | 2.43-2ubuntu2.7 | LGPL-2.1-or-later | Yes (system) |
| `libEGL.so.1` | libegl1 | 1.7.0-3 | MIT | No |
| `libGL.so.1` | libgl1 | 1.7.0-3 | MIT | No |
| `libX11.so.6` | libx11-6 | 2:1.8.13-1ubuntu0.1 | MIT/X11 and other permissive notices | No |
| `libXcursor.so.1` | libxcursor1 | 1:1.2.3-1build1 | MIT/X11 | No |
| `libXext.so.6` | libxext6 | 2:1.3.4-1build3 | MIT/X11 | No |
| `libXfixes.so.3` | libxfixes3 | 1:6.0.0-2build2 | MIT/X11 | No |
| `libXi.so.6` | libxi6 | 2:1.8.2-2ubuntu0.26.04.1 | MIT/X11 | No |
| `libXrandr.so.2` | libxrandr2 | 2:1.5.4-1build1 | MIT/X11 | No |
| `libXss.so.1` | libxss1 | 1:1.2.3-1build4 | MIT/X11 | No |
| `libasound.so.2` | libasound2t64 | 1.2.15.3-1ubuntu1.3 | LGPL-2.1-or-later | Yes (system) |
| `libc.so.6` | libc6 | 2.43-2ubuntu2.7 | LGPL-2.1-or-later | Yes (system) |
| `libdecor-0.so.0` | libdecor-0-0 | 0.2.5-1 | MIT | No |
| `libdl.so.2` | libc6 | 2.43-2ubuntu2.7 | LGPL-2.1-or-later | Yes (system) |
| `libdrm.so.2` | libdrm2 | 2.4.131-1 | MIT | No |
| `libexpat.so.1` | libexpat1 | 2.7.4-1ubuntu0.5 | MIT | No |
| `libgbm.so.1` | libgbm1 | 26.0.8-1ubuntu0.3 | MIT (Mesa GBM) | No |
| `libgcc_s.so.1` | libgcc-s1 | 16-20260322-1ubuntu1 | GPL-3.0-or-later WITH GCC-exception-3.1 | Yes (system) |
| `libm.so.6` | libc6 | 2.43-2ubuntu2.7 | LGPL-2.1-or-later | Yes (system) |
| `libpthread.so.0` | libc6 | 2.43-2ubuntu2.7 | LGPL-2.1-or-later | Yes (system) |
| `libpulse.so.0` | libpulse0 | 1:17.0+dfsg1-2ubuntu4 | LGPL-2.1-or-later | Yes (system) |
| `libsamplerate.so.0` | libsamplerate0 | 0.2.2-4build2 | BSD-2-Clause | No |
| `libstdc++.so.6` | libstdc++6 | 16-20260322-1ubuntu1 | GPL-3.0-or-later WITH GCC-exception-3.1 | Yes (system) |
| `libwayland-client.so.0` | libwayland-client0 | 1.24.0-2 | MIT | No |
| `libwayland-cursor.so.0` | libwayland-cursor0 | 1.24.0-2 | MIT | No |
| `libwayland-egl.so.1` | libwayland-egl1 | 1.24.0-2 | MIT | No |
| `libxkbcommon.so.0` | libxkbcommon0 | 1.13.1-1 | MIT/X11 | No |
| `libz.so.1` | zlib1g | 1:1.3.dfsg+really1.3.1-1ubuntu3.2 | Zlib | No |
