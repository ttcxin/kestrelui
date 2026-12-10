"""Report native library licences and reject Qt artifacts in a frozen bundle."""

import argparse
import csv
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from io import StringIO
import os
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import zlib

from ._bundle_archive import archive_entries
from ._license_policy import FREETYPE, GCC, SYSTEM, shipped_license
from ._pyinstaller import QT_BINDINGS


_NATIVE = re.compile(r"\.(?:so(?:\..+)?|dylib|dll|pyd|bundle)$", re.I)
_QT_NATIVE = re.compile(r"^(?:lib)?Qt[56]", re.I)
_QT = re.compile(
    r"^(?:(?:lib)?shiboken[26](?:[._-].*)?|"
    + "|".join(re.escape(name) + r"(?:[._-].*)?" for name in QT_BINDINGS)
    + r"|pyi_rth_(?:pyqt[56]|pyside[26])(?:\..*)?|Qt[A-Z][a-zA-Z0-9]*\.framework)$", re.I
)
_GCC_RUNTIME = re.compile(r"^lib(?:stdc\+\+|gcc_s|gfortran)(?:[.\-].*)$", re.I)
# The release audit records these wheel components. Flat output paths occur
# in Nuitka's standalone layout, and PyInstaller may add top-level symlinks.
_KNOWN = (
    (r"skia(?:[.\-]|$)", "Skia (includes HarfBuzz under MIT)", "BSD-3-Clause"),
    (r"_(?:harfbuzz|harfbuzz_test)(?:[.\-]|$)", "uharfbuzz (HarfBuzz under MIT)", "Apache-2.0"),
    (r"(?:lib)?SDL2(?:[.\-]|$)", "SDL2", "Zlib"),
    (r"libscipy_openblas64_-4b78795a\.so$", "NumPy / OpenBLAS / LAPACK / libgfortran",
     f"BSD-3-Clause AND BSD-3-Clause-Open-MPI AND ({GCC})"),
    (r"libbz2(?:[.\-]|$)", "bzip2", "bzip2-1.0.6"),
    (r"libfontconfig(?:[.\-]|$)", "Fontconfig", "MIT-style (Fontconfig)"),
    (r"libfreetype(?:[.\-]|$)", "FreeType", FREETYPE),
    (r"libpng(?:16)?(?:[.\-]|$)", "libpng", "Libpng"),
    (r"libuuid(?:[.\-]|$)", "libuuid", "BSD-3-Clause"),
    (r"(?:lib)?python\d", "CPython", "PSF-2.0"),
    (r"lib(?:ssl|crypto)\.so\.3$", "OpenSSL", "Apache-2.0"),
    (r"libffi(?:[.\-]|$)", "libffi", "MIT"),
    (r"libpulsecommon[.-]", "PulseAudio", "LGPL-2.1-or-later"),
    (r"libquadmath[.-]", "libquadmath", "LGPL-2.1-or-later"),
    (r"libreadline[.-]", "GNU Readline", "GPL-3.0-or-later"),
)
_UNKNOWN = "unknown — check"
_METADATA_LIMIT = 1024 * 1024


@dataclass(frozen=True)
class NativeLibrary:
    """A shared library path and its licence attribution."""

    path: str
    component: str
    license: str


@dataclass(frozen=True)
class BundleReport:
    """Results of inspecting one frozen application."""

    libraries: tuple[NativeLibrary, ...]
    violations: tuple[str, ...]
    unknown: tuple[str, ...]

    @property
    def ok(self):
        """Return whether inspection found any policy violations."""
        return not self.violations


def _inventory(path):
    """List paths and metadata without running or extracting a bundle."""
    names = set()
    metadata = {}
    file_count = 0

    def add(name, read=None):
        name = name.replace("\\", "/")
        names.add(name)
        if read and any(part.endswith(".dist-info") for part in PurePosixPath(name).parts) and (
            name.endswith(("/METADATA", "/RECORD"))
        ):
            metadata[name] = read()

    if path.is_dir():
        for root, dirs, files in os.walk(path, followlinks=False, onerror=_raise):
            root = Path(root)
            for name in dirs + files:
                file = root / name
                relative = file.relative_to(path).as_posix()
                add(relative, lambda: _read_metadata(file))
                if name in dirs or not file.is_file() or file.is_symlink():
                    continue
                file_count += 1
                if _archive_candidate(file):
                    with archive_entries(file) as entries:
                        if entries is not None:
                            for member, read in entries:
                                add(member, read)
        if not file_count:
            raise ValueError("bundle directory contains no files")
    else:
        with archive_entries(path) as entries:
            if entries is None:
                raise ValueError("file is not a supported PyInstaller archive")
            for member, read in entries:
                add(member, read)
        if not any(_NATIVE.search(name) for name in names):
            raise ValueError("archive has no embedded libraries; check the entire onedir output directory")
    return names, metadata


def _raise(error):
    raise error


def _archive_candidate(path):
    return path.suffix.lower() in (".exe", ".pkg") or (
        not _NATIVE.search(path.name) and os.access(path, os.X_OK)
    )


def _read_metadata(path):
    with path.open("rb") as file:
        data = file.read(_METADATA_LIMIT + 1)
    if len(data) > _METADATA_LIMIT:
        raise ValueError(f"oversized metadata record {path}")
    return data


def _attributions(metadata):
    roots, records = {}, {}
    for path, contents in sorted(metadata.items()):
        if not path.endswith("/METADATA"):
            continue
        info = BytesParser(policy=policy.default).parsebytes(contents, headersonly=True)
        dist = info.get("Name")
        license_id = info.get("License-Expression") or info.get("License")
        if not license_id or str(license_id).strip().upper() in ("UNKNOWN", "NONE"):
            license_id = " OR ".join(
                classifier.rsplit(" :: ", 1)[-1] for classifier in info.get_all("Classifier", [])
                if classifier.startswith("License :: ")
            )
        if not dist or not license_id:
            continue
        license_id = " ".join(str(license_id).split())
        # Select a clearly permissive SPDX alternative when the package exposes
        # one. A conjunctive declaration still has to meet policy in full.
        alternatives = license_id.split(" OR ")
        permissive = ("MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "Zlib", "FTL", "0BSD")
        selected = next((choice for choice in alternatives if choice in permissive), license_id)
        attribution = (str(dist), selected)
        directory = PurePosixPath(path).parent
        roots[directory.name.removesuffix(".dist-info").split("-")[0].lower()] = attribution
        record = metadata.get(str(directory / "RECORD"), b"")
        for row in csv.reader(StringIO(record.decode("utf-8"))):
            if row:
                records[str(directory.parent / row[0])] = attribution
    return roots, records


def _license(path, declared):
    parts = PurePosixPath(path).parts
    name = parts[-1]
    for pattern, component, license_id in _KNOWN:
        if re.match(pattern, name, re.I):
            return component, license_id
    if _GCC_RUNTIME.fullmatch(name):
        return "GCC runtime", GCC
    if name in SYSTEM:
        return SYSTEM[name]
    if name.split(".", 1)[0] in sys.stdlib_module_names:
        return "CPython", "PSF-2.0"
    if "numpy" in parts:
        return "NumPy", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"
    return declared or (name, _UNKNOWN)


def _package_license(path, roots, records):
    """Look for a bundle-supplied declaration even for recognised filenames."""
    parts = PurePosixPath(path).parts
    return records.get(path) or next(
        (roots[part.split(".")[0].lower()] for part in parts if part.split(".")[0].lower() in roots),
        None,
    )


def _inspect_native_library(path, declared=None):
    """Classify a library and return its attribution and any policy violation."""
    component, license_id = _license(path, declared)
    library = NativeLibrary(path, component, license_id)
    gcc_runtime = component == "GCC runtime"
    try:
        # The wheel audit verified the exception for this particular OpenBLAS build.
        if PurePosixPath(path).name != "libscipy_openblas64_-4b78795a.so":
            shipped_license(component, license_id, gcc_runtime=gcc_runtime)
        if declared and declared != (component, license_id):
            shipped_license(*declared, gcc_runtime=gcc_runtime)
    except RuntimeError as error:
        return library, f"{path}: {error}"
    return library, None


def check_bundle(path, *, fail_unknown=False):
    """Inspect a local frozen output and return a BundleReport.

    Pass fail_unknown=True to require a licence attribution for every shared
    library. Inspect build artifacts you trust to parse.
    """
    path = Path(path)
    libraries, violations, unknown = [], [], []
    try:
        names, metadata = _inventory(path)
        roots, records = _attributions(metadata)
        qt_paths = set()
        for name in sorted(names):
            parts = PurePosixPath(name).parts
            native = bool(_NATIVE.search(name))
            for i, part in enumerate(parts):
                if _QT.fullmatch(part) or (_QT_NATIVE.match(part) and _NATIVE.search(part)):
                    qt_paths.add("/".join(parts[:i + 1]))
                    if native:
                        qt_paths.add(name)
            if not native:
                continue
            declared = _package_license(name, roots, records)
            library, violation = _inspect_native_library(name, declared)
            libraries.append(library)
            if library.license == _UNKNOWN:
                unknown.append(name)
            if violation:
                violations.append(violation)
        violations[:0] = [f"Qt binding or library: {name}" for name in sorted(qt_paths)]
    except (OSError, ValueError, EOFError, TypeError, struct.error, zlib.error, csv.Error) as error:
        violations.append(f"Could not inspect {path}: {error}")
    if fail_unknown:
        violations.extend(f"{name}: {_UNKNOWN}" for name in unknown)
    return BundleReport(tuple(libraries), tuple(violations), tuple(unknown))


def print_report(report, *, file=None):
    """Print the inventory grouped by component and any policy violations."""
    counts = {}
    for library in report.libraries:
        key = (library.component, library.license)
        counts[key] = counts.get(key, 0) + 1
    print(f"Native libraries ({len(report.libraries)} paths)", file=file)
    for (component, license_id), count in sorted(counts.items()):
        print(f"  {component}: {license_id} ({count})", file=file)
    for path in report.unknown:
        print(f"  {path}: {_UNKNOWN}", file=file)
    if report.ok:
        print("Bundle check passed.", file=file)
    else:
        for violation in report.violations:
            print(f"ERROR: {violation}", file=file)


def main(argv=None):
    """Check one frozen output and return its exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="distribution directory or PyInstaller executable")
    parser.add_argument("--fail-unknown", action="store_true", help="fail on unclassified native libraries")
    options = parser.parse_args(argv)
    report = check_bundle(options.path, fail_unknown=options.fail_unknown)
    print_report(report)
    return int(not report.ok)


if __name__ == "__main__":
    sys.exit(main())
