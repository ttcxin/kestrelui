"""Reproduce the release's Linux ELF dependency and license inventory.

Run with the audited Python wheels installed and readelf, ldconfig and
dpkg-query available. Wheel-specific static components are recorded from
upstream build metadata, wheel notices and ELF evidence. Review that
catalogue before using the script as evidence for different wheel builds.
"""

import argparse
import ctypes as C
import importlib.metadata as metadata
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


NOTICE = Path(__file__).resolve().parents[1] / "THIRD_PARTY_NOTICES.md"
ACCEPTED = "Accepted (owner decision 2026-12-09, Option A)"
PACKAGES = {
    "skia-python": ("144.1", "BSD-3-Clause"),
    "uharfbuzz": ("0.57.0", "Apache-2.0"),
    "numpy": ("2.5.5", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"),
    "pybind11": ("3.1.0", "BSD-3-Clause"),
}
# Wheel metadata fields can differ from the licence identifiers in the inventory.
PACKAGE_LICENSE_FIELDS = {
    "skia-python": (None, None),
    "uharfbuzz": (None, "Apache License 2.0"),
    "numpy": (PACKAGES["numpy"][1], None),
    "pybind11": (PACKAGES["pybind11"][1], None),
}
GCC = "GPL-3.0-or-later WITH GCC-exception-3.1"
GFORTRAN_NOTICE = "GCC runtime library libgfortran"
GFORTRAN_COMPONENT = "NumPy / libgfortran"
FREETYPE = "FTL OR GPL-2.0-or-later"
# Match license names without depending on how the notice writes the version.
GPL_NAME = (r"\b(?:(?:GNU[\s-]+)?(?:(?:Lesser|Library|Affero)[\s-]+)?"
            r"General[\s-]+Public[\s-]+Licen[cs]e\b"
            r"|(?:GPL|LGPL|AGPL)(?=\b|v(?:ersion)?\.?\s*\d|\d))")
GPL_REFERENCE = re.compile(
    rf"(?<=[\s(;,])(?:"
    rf"(?:compatib(?:le|ility)\s+with|see|mentions?|with\s+(?:a\s+)?reference to)\s+(?:the\s+)?{GPL_NAME}"
    rf"|{GPL_NAME}(?:[-\s]*(?:v(?:ersion)?\.?\s*)?\d+(?:\.\d+)*(?:-only|-or-later|\+)?)?"
    r"[-\s]+compatib(?:le|ility)\b)",
    re.IGNORECASE,
)
DISALLOWED_LICENSE = re.compile(rf"{GPL_NAME}|\bWITH\b", re.IGNORECASE)
GLIBC = ("libc6", "LGPL-2.1-or-later")
SYSTEM = {
    "libc.so.6": GLIBC,
    "libm.so.6": GLIBC,
    "libdl.so.2": GLIBC,
    "libpthread.so.0": GLIBC,
    "librt.so.1": GLIBC,
    "ld-linux-x86-64.so.2": GLIBC,
    "libstdc++.so.6": ("libstdc++6", GCC),
    "libgcc_s.so.1": ("libgcc-s1", GCC),
    "libexpat.so.1": ("libexpat1", "MIT"),
    "libz.so.1": ("zlib1g", "Zlib"),
    "libEGL.so.1": ("libegl1", "MIT"),
    "libGL.so.1": ("libgl1", "MIT"),
    "libasound.so.2": ("libasound2t64", "LGPL-2.1-or-later"),
    "libpulse.so.0": ("libpulse0", "LGPL-2.1-or-later"),
    "libsamplerate.so.0": ("libsamplerate0", "BSD-2-Clause"),
    "libX11.so.6": ("libx11-6", "MIT/X11 and other permissive notices"),
    "libXext.so.6": ("libxext6", "MIT/X11"),
    "libXcursor.so.1": ("libxcursor1", "MIT/X11"),
    "libXi.so.6": ("libxi6", "MIT/X11"),
    "libXfixes.so.3": ("libxfixes3", "MIT/X11"),
    "libXrandr.so.2": ("libxrandr2", "MIT/X11"),
    "libXss.so.1": ("libxss1", "MIT/X11"),
    "libdrm.so.2": ("libdrm2", "MIT"),
    "libgbm.so.1": ("libgbm1", "MIT (Mesa GBM)"),
    "libwayland-client.so.0": ("libwayland-client0", "MIT"),
    "libwayland-cursor.so.0": ("libwayland-cursor0", "MIT"),
    "libwayland-egl.so.1": ("libwayland-egl1", "MIT"),
    "libxkbcommon.so.0": ("libxkbcommon0", "MIT/X11"),
    "libdecor-0.so.0": ("libdecor-0-0", "MIT"),
}
NUMPY_CODE = {
    "PocketFFT": "BSD-3-Clause",
    "x86-simd-sort": "BSD-3-Clause",
    "SVML": "BSD-3-Clause",
    "Highway": "Apache-2.0 OR BSD-3-Clause; individual CC0-1.0 notice",
    "libdivide": "Zlib",
    "Dragon4": "MIT",
    "pythoncapi-compat": "0BSD",
    "LAPACK lite": "BSD-3-Clause-Open-MPI",
    "NumPy masked-array code": "BSD-3-Clause",
    "NumPy random interface": "NCSA OR BSD-3-Clause",
    "NumPy random distributions": "BSD-3-Clause and individual permissive notices",
    "MT19937": "BSD-3-Clause and individual permissive notices",
    "Philox": "BSD-3-Clause",
    "PCG64": "MIT",
    "SFC64": "MIT",
    "SplitMix64": "CC0-1.0",
}


def _command(*args):
    return subprocess.check_output(args, text=True)


def _wheel_binaries(dist):
    return {
        str(file): Path(dist.locate_file(file)).resolve()
        for file in dist.files or ()
        if re.search(r"\.so(?:\.|$)", file.name)
    }


def _needed(path):
    return re.findall(r"\(NEEDED\).*?\[(.*?)\]", _command("readelf", "-d", str(path)))


def _first_match(pattern, output):
    match = re.search(pattern, output, re.MULTILINE)
    return match[1] if match else "version undisclosed"


def _native_version(api, function):
    getter = getattr(api, function)
    getter.argtypes = []
    getter.restype = C.c_int
    return getter()


def _freetype(path):
    api = C.CDLL(str(path))
    handle = C.c_void_p()
    api.FT_Init_FreeType.argtypes = [C.POINTER(C.c_void_p)]
    api.FT_Library_Version.argtypes = [C.c_void_p] + [C.POINTER(C.c_int)] * 3
    api.FT_Library_Version.restype = None
    api.FT_Done_FreeType.argtypes = [C.c_void_p]
    if api.FT_Init_FreeType(C.byref(handle)):
        raise RuntimeError(f"FreeType version probe failed: {path}")
    try:
        numbers = [C.c_int() for _ in range(3)]
        api.FT_Library_Version(handle, *(C.byref(number) for number in numbers))
        return ".".join(str(number.value) for number in numbers)
    finally:
        api.FT_Done_FreeType(handle)


def _version_code(number, base):
    return ".".join(map(str, ((number // base**2), (number // base) % base, number % base)))


def _shipped_license(component, license_id):
    if license_id == FREETYPE and (component == "FreeType" or component.startswith("libfreetype-")):
        return "Dual (FTL used)"
    # Only skip explicit references after a declared license. The rest of the
    # field can still contain a GPL-family declaration or an SPDX exception.
    license_id = license_id.strip()
    if DISALLOWED_LICENSE.match(license_id) or DISALLOWED_LICENSE.search(GPL_REFERENCE.sub("", license_id)):
        raise RuntimeError(f"Disallowed license for shipped component {component}: {license_id}")
    return "No"


def _numpy_bundled_rows(notice, binaries):
    entries = {}
    for entry in re.split(r"^Name: ", notice, flags=re.MULTILINE)[1:]:
        name, _, details = entry.partition("\n")
        files_field = re.match(r"Files: (.+)", details)
        license_field = re.search(r"^License: (.+)$", details, re.MULTILINE)
        if name in entries or license_field is None or files_field is None:
            raise RuntimeError(f"Review the NumPy wheel's notice for {name}")
        entries[name] = (files_field[1], license_field[1])
    files, runtime_license = entries.pop(GFORTRAN_NOTICE, ("", ""))
    if runtime_license != GCC:
        raise RuntimeError("The NumPy wheel's libgfortran license differs from the audited wheel")
    for name, (_, license_id) in entries.items():
        _shipped_license(name, license_id)
    for name, expected in (("OpenBLAS", "BSD-3-Clause"), ("LAPACK", "BSD-3-Clause-Open-MPI")):
        if entries.get(name, ("", ""))[1] != expected:
            raise RuntimeError(f"The NumPy wheel's {name} license differs from the audited wheel")

    matches = [path for file, path in binaries.items() if PurePosixPath(f"/{file}").match(f"/{files}")]
    if len(matches) != 1 or not matches[0].is_file():
        raise RuntimeError(f"Review the NumPy wheel's libgfortran file attribution: {files}")
    blas, = matches
    openblas, gcc_build = _openblas_evidence(blas)
    return [
        ("OpenBLAS", openblas, entries["OpenBLAS"][1], "No", blas.name),
        ("LAPACK", f"OpenBLAS {openblas} build; upstream LAPACK release undisclosed",
         entries["LAPACK"][1], "No", f"Static in {blas.name}"),
        (GFORTRAN_COMPONENT, f"GCC {gcc_build} build evidence; runtime release undisclosed",
         runtime_license, ACCEPTED, f"Static in {blas.name}"),
    ]


def _openblas_evidence(blas):
    openblas = _first_match(r"OpenBLAS ([0-9.]+)\s+USE64BITINT", _command("strings", "-a", str(blas)))
    if not re.search(r"LOCAL\s+DEFAULT\s+\d+\s+_gfortran_", _command("readelf", "-Ws", str(blas))):
        raise RuntimeError("The audited OpenBLAS library's local libgfortran symbols were not found")
    gcc_build = _first_match(r"GCC: \(GNU\) ([0-9.]+)", _command("readelf", "-p", ".comment", str(blas)))
    if (blas.name, openblas, gcc_build) != ("libscipy_openblas64_-4b78795a.so", "0.3.34.237.2", "14.2.1"):
        raise RuntimeError(f"Review the NumPy wheel's OpenBLAS/libgfortran build evidence: "
                           f"{blas.name}, OpenBLAS {openblas}, GCC {gcc_build}")
    return openblas, gcc_build


def _bundled_rows(binaries, package_versions, numpy_dist, numpy_binaries):
    by_name = {path.name: path for path in binaries.values()}
    bzip, fontconf, freetype, png, uuid, skia = (
        next(path for name, path in by_name.items() if name.startswith(prefix))
        for prefix in ("libbz2-", "libfontconfig-", "libfreetype-", "libpng16-", "libuuid-", "skia.cpython-")
    )
    # Load the shared FreeType before the Skia extension, which exports its own copy.
    shared_ft = _freetype(freetype)
    fontconfig_version = _version_code(_native_version(C.CDLL(str(fontconf)), "FcGetVersion"), 100)
    import skia as skia_module  # Setup and load the wheel extension before probing it.
    import uharfbuzz

    if Path(skia_module.__file__).resolve() != skia:
        raise RuntimeError("Loaded Skia does not match the audited Skia wheel")
    webp = _version_code(_native_version(C.CDLL(str(skia)), "WebPGetDecoderVersion"), 256)
    skia_strings = _command("strings", "-a", str(skia))
    numpy_notice_path = next(
        file for file in numpy_dist.files
        if str(file).endswith(".dist-info/licenses/LICENSE.txt")
    )
    numpy_notice = Path(numpy_dist.locate_file(numpy_notice_path)).read_text(encoding="utf-8")
    skia_version = package_versions["skia-python"]
    components = [
        (bzip.name, bzip.name.split(".so.", 1)[1], "bzip2-1.0.6", "skia-python shared library"),
        (fontconf.name, fontconfig_version, "MIT-style (Fontconfig)", "skia-python shared library"),
        (freetype.name, shared_ft, FREETYPE, "skia-python shared library"),
        (png.name, _first_match(r"libpng version ([0-9.]+)", _command("strings", "-a", str(png))),
         "Libpng", "skia-python shared library"),
        (uuid.name, "ABI 1.3.0; util-linux release undisclosed", "BSD-3-Clause", "skia-python shared library"),
        ("Skia and skcms", "m144 / 2708a1b", "BSD-3-Clause", skia.name),
        ("FreeType", _freetype(skia), FREETYPE, f"Static in {skia.name}"),
        ("HarfBuzz (Skia)", "08b52ae", "MIT-style (Old MIT)", f"Static in Skia {skia_version}"),
        ("ICU4C + ICU data (Skia)", _first_match(r"icudt(\d+)l", skia_strings) + " / 364118a",
         "Unicode-3.0 and upstream ICU component notices", f"Static in Skia {skia_version}"),
        ("libjpeg-turbo (Skia)", _first_match(r"libjpeg-turbo version ([0-9.]+)", skia_strings),
         "IJG AND BSD-3-Clause AND Zlib", f"Static in Skia {skia_version}"),
        ("libpng (Skia)", _first_match(r"^(1\.6\.51)$", skia_strings),
         "libpng-2.0", f"Static in Skia {skia_version}"),
        ("libwebp and libsharpyuv (Skia)", webp, "BSD-3-Clause", f"Static in Skia {skia_version}"),
        ("Wuffs (Skia)", "e3f919c", "Apache-2.0 OR MIT", f"Static in Skia {skia_version}"),
        ("Vulkan headers and Vulkan Memory Allocator (Skia)", "2fa2034 / a6bfc23",
         "Apache-2.0 / MIT", "Skia's Vulkan build inputs"),
        ("HarfBuzz (uharfbuzz)", uharfbuzz.version_string(), "MIT-style (Old MIT)", "Compiled into _harfbuzz.abi3.so"),
    ]
    rows = [(name, version, license_id, _shipped_license(name, license_id), location)
            for name, version, license_id, location in components]
    return rows + _numpy_bundled_rows(numpy_notice, numpy_binaries)


def _table(headers, rows):
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ])


def _link_list(names):
    return ", ".join(f"`{name}`" for name in names) or "—"


def _report():
    distributions = {name: metadata.distribution(name) for name in PACKAGES}
    for name, dist in distributions.items():
        if dist.version != PACKAGES[name][0]:
            raise RuntimeError(f"Review the static inventory for {name} {dist.version}")
        _shipped_license(name, PACKAGES[name][1])
        observed_licenses = (dist.metadata.get("License-Expression"), dist.metadata.get("License"))
        for license_id in observed_licenses:
            if license_id:
                _shipped_license(name, license_id)
        if observed_licenses != PACKAGE_LICENSE_FIELDS[name]:
            raise RuntimeError(f"Review the package license metadata for {name} {dist.version}")
    versions = {name: dist.version for name, dist in distributions.items()}
    wheel_bins = {name: _wheel_binaries(dist) for name, dist in distributions.items()}
    all_bins = {file: path for bins in wheel_bins.values() for file, path in bins.items()}
    bundled = _bundled_rows(all_bins, versions, distributions["numpy"], wheel_bins["numpy"])

    # Bind SDL's symbols without initializing video.
    from kestrelui.platform.sdl2._lib import load_sdl

    system_paths = {}
    for line in _command("ldconfig", "-p").splitlines():
        if " => " in line:
            soname, _, path = line.strip().partition(" => ")
            if "x86-64" in soname:
                system_paths.setdefault(soname.split()[0], path)
    sdl, detected_version = load_sdl()
    sdl_path = Path(system_paths.get(sdl._name, sdl._name)).resolve()
    # Resolve a library that the loader found outside the linker cache.
    maps = Path("/proc/self/maps").read_text()
    sdl_matches = [line.split(maxsplit=5)[-1] for line in maps.splitlines()
                   if line.endswith(str(sdl_path)) or "/libSDL2-2.0.so." in line]
    if not sdl_path.is_file() and sdl_matches:
        sdl_path = Path(sdl_matches[0]).resolve()
    sdl_version = ".".join(map(str, detected_version))

    package_rows = [(name, versions[name], license_id, "No at package level")
                    for name, (_, license_id) in PACKAGES.items()]
    try:
        jeepney = metadata.distribution("jeepney")
    except metadata.PackageNotFoundError:
        jeepney = None
    if jeepney is not None:
        if (jeepney.metadata.get("License-Expression") != "MIT"
                or _wheel_binaries(jeepney)
                or any("extra ==" not in requirement.partition(";")[2] for requirement in jeepney.requires or ())):
            raise RuntimeError(f"Review the optional jeepney {jeepney.version} wheel")
    package_rows.append(("jeepney (optional a11y extra)", "0.9.0 audited", "MIT", "No, pure Python"))
    package_rows.append(("SDL2 (external)", sdl_version, "Zlib", "No for SDL2 itself"))
    shipped = {b.name for b in all_bins.values()}
    system = set()
    binary_rows = []
    for origin, binaries in [*wheel_bins.items(), ("SDL2 (external)", {sdl_path.name: sdl_path})]:
        for file, path in sorted(binaries.items()):
            deps = sorted(_needed(path))
            external = set(deps) - shipped
            system.update(external)
            binary_rows.append((origin, f"`{file}`", _link_list(n for n in deps if n in shipped),
                                _link_list(n for n in deps if n in external)))

    system_rows = []
    for soname in sorted(system):
        package, license_id = SYSTEM.get(soname, ("", "Unverified"))
        if package:
            info = _command("dpkg-query", "-W", "-f=${Version}", package)
            flag = "Yes (system)" if "GPL" in license_id else "No"
        else:
            info = "Unverified"
            flag = "Unverified"
        system_rows.append((f"`{soname}`", package or "Unverified", info, license_id, flag))

    return "\n\n".join([
        "# Third-party notices",
        "The generated tables in `src/kestrelui/gui/text/_data/` and\n"
        "`src/kestrelui/core/_regex_unicode.py` derive from the Unicode Character Database,\n"
        "version 16.0.0, © 2024 Unicode, Inc.",
        "The data is distributed under the Unicode Data Files and Software License\n"
        "(Unicode-3.0). The [copyright and permission notice](src/kestrelui/gui/text/_data/LICENSE)\n"
        "is included with the project.",
        "## Runtime dependency audit",
        f"**{ACCEPTED}.** The audited NumPy wheel includes parts of libgfortran in OpenBLAS. "
        "Option A covers GCC runtimes supplied by upstream wheels under "
        "`GPL-3.0-or-later WITH GCC-exception-3.1`. "
        "[Owner decision](docs/LICENSE_OPTIONS.md#decision) · "
        "[GCC Runtime Library Exception 3.1](https://www.gnu.org/licenses/gcc-exception-3.1.html)",
        "This inventory covers the installed CPython 3.12 Linux x86-64 wheels and Ubuntu "
        "system libraries. Other wheel builds and platforms can have different contents. "
        "`skia-python` requires NumPy and pybind11. SDL2 is supplied by the system or user. "
        "Run `env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEODRIVER=offscreen "
        ".venv/bin/python tools/license_audit.py` to reproduce the tables. The program "
        "uses wheel RECORD files, package notices, ELF `DT_NEEDED` entries, binary version "
        "probes, and the tagged Skia build inputs.",
        _table(("Runtime distribution", "Version", "Package license", "GPL/LGPL"), package_rows),
        "## Shared and embedded wheel components",
        _table(("Component", "Version or revision", "License", "GPL/LGPL", "Location"), bundled),
        "NumPy also supplies notices for in-tree code and headers. The notices identify the "
        "NumPy package release for this inventory. They do not generally identify upstream "
        "component releases. The pybind11 Python distribution has no shared library.",
        _table(("NumPy in-tree component or headers", "Package release", "License", "GPL/LGPL"), [
            (name, versions["numpy"], license_id, _shipped_license(name, license_id))
            for name, license_id in NUMPY_CODE.items()
        ]),
        "Static component evidence includes NumPy's installed license notice and local "
        "`_gfortran_*` symbols in OpenBLAS, and the [Skia Linux build recipe]"
        "(https://github.com/skia-python/skia-python/blob/v144.1/scripts/build_Linux.sh) "
        "and [Skia dependency revisions]"
        "(https://github.com/google/skia/blob/2708a1b1540e59b8e3407405b0c991a5c7b69523/DEPS).",
        "## Direct ELF links",
        "Each extension and library below was inspected individually. System libraries "
        "come from the operating system. This section lists direct ELF links for wheel "
        "binaries and the selected SDL2 library. Additional OS transitive dependencies "
        "and driver or plugin loads are system-specific.",
        _table(("Origin", "Binary", "Other wheel libraries", "System libraries"), binary_rows),
        _table(("System SONAME", "Ubuntu package", "Installed version", "License", "GPL/LGPL"), system_rows),
    ]) + "\n"


def main(argv=None):
    """Print the audit, update the notice, or check it against this environment."""
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--write", action="store_true", help="write THIRD_PARTY_NOTICES.md")
    output.add_argument("--check", action="store_true", help="compare with THIRD_PARTY_NOTICES.md")
    options = parser.parse_args(argv)
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        parser.error("the release audit catalogue is for Linux x86-64")
    report = _report()
    if options.write:
        NOTICE.write_text(report, encoding="utf-8")
    elif options.check:
        if NOTICE.read_text(encoding="utf-8") != report:
            print(f"Audit differs from {NOTICE.name}", file=sys.stderr)
            return 1
    else:
        print(report, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
