"""Verify the shipped-wheel policy and the NumPy evidence it depends on."""

from pathlib import Path
import re
from types import SimpleNamespace

import pytest

from tools import license_audit as audit


@pytest.fixture
def numpy_notice():
    return """\
Name: OpenBLAS
Files: numpy.libs/libscipy_openblas*.so
License: BSD-3-Clause

Name: LAPACK
Files: numpy.libs/libscipy_openblas*.so
License: BSD-3-Clause-Open-MPI

Name: GCC runtime library libgfortran
Files: numpy.libs/libscipy_openblas*.so
License: GPL-3.0-or-later WITH GCC-exception-3.1
"""


@pytest.fixture
def numpy_binaries(tmp_path):
    file = "numpy.libs/libscipy_openblas64_-4b78795a.so"
    blas = tmp_path / file
    blas.parent.mkdir()
    blas.touch()
    return {file: blas}


def test_audited_numpy_runtime_is_accepted(numpy_notice, numpy_binaries, openblas):
    *_, runtime = audit._numpy_bundled_rows(numpy_notice, numpy_binaries)
    assert runtime == (
        "NumPy / libgfortran",
        "GCC 14.2.1 build evidence; runtime release undisclosed",
        "GPL-3.0-or-later WITH GCC-exception-3.1",
        "Accepted (owner decision 2026-12-09, Option A)",
        "Static in libscipy_openblas64_-4b78795a.so",
    )


@pytest.mark.parametrize(("name", "license_id"), [
    ("Fixture", "GPL-3.0-or-later"),
    ("libquadmath", "LGPL-2.1-or-later"),
    ("Fixture", "AGPL-3.0-only"),
    ("Fixture", "GNU General Public License version 3"),
    ("Fixture", "GNU Lesser General Public License version 3"),
    ("Fixture", "GNU Affero General Public License version 3"),
    ("Fixture", "GNU Library General Public License, version 2 or later"),
    ("Fixture", "GPL v3"),
    ("Fixture", "LGPLv2.1"),
    ("Fixture", "GPLv.3"),
    ("Fixture", "agpl3+"),
    ("Fixture", "MIT AND (GNU Affero General Public Licence 3)"),
    ("Fixture", "MIT (GPL-compatible) OR GPLv3"),
    ("libgcc_s", "GPL-3.0-or-later WITH Classpath-exception-2.0"),
    ("Fixture", "Apache-2.0 WITH LLVM-exception"),
    ("Fixture", "GPL-3.0-or-later WITH GCC-exception-3.1"),
    ("libquadmath", "GPL-3.0-or-later WITH GCC-exception-3.1"),
    ("libstdc++", "GPL-3.0-only WITH GCC-exception-3.1"),
    ("libstdc++", "GPL-3.0-or-later WITH GCC-exception-3.1 AND GPL-2.0-only"),
])
def test_rejects_disallowed_shipped_components(numpy_notice, numpy_binaries, name, license_id):
    notice = numpy_notice + f"\nName: {name}\nFiles: wheel.libs/component.so\nLicense: {license_id}\n"
    with pytest.raises(RuntimeError, match=re.escape(f"Disallowed license for shipped component {name}:")):
        audit._numpy_bundled_rows(notice, numpy_binaries)


def test_freetype_uses_permissive_license():
    assert audit._shipped_license("FreeType", "FTL OR GPL-2.0-or-later") == "Dual (FTL used)"


@pytest.mark.parametrize("license_id", [
    "MIT (GPL-compatible)",
    "BSD-3-Clause (GPLv3-compatible)",
    "BSD-3-Clause with a reference to GPLv3",
    "Apache-2.0 (compatible with the GNU General Public License version 3)",
    "MIT; see the GPL for comparison",
])
def test_permissive_notice_can_reference_gpl(numpy_notice, numpy_binaries, openblas, license_id):
    notice = numpy_notice + (
        f"\nName: Fixture\nFiles: wheel.libs/component.so\nLicense: {license_id}\n"
        "  The GNU General Public License is mentioned in this explanatory text.\n"
    )
    audit._numpy_bundled_rows(notice, numpy_binaries)


def test_numpy_libgfortran_license_drift_fails(numpy_notice, numpy_binaries):
    with pytest.raises(RuntimeError, match="libgfortran license differs"):
        audit._numpy_bundled_rows(numpy_notice.replace("GCC-exception-3.1", "GCC-exception-2.0"), numpy_binaries)


@pytest.mark.parametrize(("files", "reason"), [
    ("numpy.libs/nonexistent.so", "libgfortran file attribution"),
    ("numpy.libs/other.so", "local libgfortran symbols"),
    ("numpy.libs/*.so", "libgfortran file attribution"),
])
def test_numpy_libgfortran_file_attribution_drift_fails(numpy_notice, numpy_binaries, openblas, files, reason):
    blas = next(iter(numpy_binaries.values()))
    other = blas.with_name("other.so")
    other.touch()
    numpy_binaries["numpy.libs/other.so"] = other
    original = "Name: GCC runtime library libgfortran\nFiles: numpy.libs/libscipy_openblas*.so"
    notice = numpy_notice.replace(original, f"Name: GCC runtime library libgfortran\nFiles: {files}")
    with pytest.raises(RuntimeError, match=reason):
        audit._numpy_bundled_rows(notice, numpy_binaries)


def test_numpy_libgfortran_recorded_file_must_exist(numpy_notice, numpy_binaries):
    next(iter(numpy_binaries.values())).unlink()
    with pytest.raises(RuntimeError, match="libgfortran file attribution"):
        audit._numpy_bundled_rows(numpy_notice, numpy_binaries)


@pytest.mark.parametrize(("version", "license_id", "reason"), [
    ("2.5.6", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0", "static inventory for numpy 2.5.6"),
    ("2.5.5", "BSD-3-Clause", "package license metadata for numpy 2.5.5"),
])
def test_numpy_metadata_drift_fails(monkeypatch, version, license_id, reason):
    dists = {
        name: SimpleNamespace(version=package_version, metadata={
            "License-Expression": audit.PACKAGE_LICENSE_FIELDS[name][0],
            "License": audit.PACKAGE_LICENSE_FIELDS[name][1],
        })
        for name, (package_version, _) in audit.PACKAGES.items()
    }
    dists["numpy"] = SimpleNamespace(version=version, metadata={"License-Expression": license_id})
    monkeypatch.setattr(audit.metadata, "distribution", dists.__getitem__)
    with pytest.raises(RuntimeError, match=reason):
        audit._report()


@pytest.fixture
def openblas(monkeypatch):
    outputs = {
        ("strings", "-a"): "OpenBLAS 0.3.34.237.2 USE64BITINT",
        ("readelf", "-Ws"): "1: 0000 10 FUNC LOCAL DEFAULT 7 _gfortran_pow_r4_i8",
        ("readelf", "-p", ".comment"): "GCC: (GNU) 14.2.1",
    }

    def command(*args):
        if Path(args[-1]).name == "other.so" and args[:-1] == ("readelf", "-Ws"):
            return ""
        return outputs[args[:-1]]

    monkeypatch.setattr(audit, "_command", command)
    return outputs


def test_openblas_evidence_matches(openblas):
    assert audit._openblas_evidence(Path("libscipy_openblas64_-4b78795a.so")) == ("0.3.34.237.2", "14.2.1")


@pytest.mark.parametrize(("command", "output", "reason"), [
    (("readelf", "-Ws"), "1: 0000 0 FUNC GLOBAL DEFAULT UND _gfortran_pow_r4_i8", "local libgfortran symbols"),
    (("strings", "-a"), "OpenBLAS 0.3.35 USE64BITINT", "OpenBLAS/libgfortran build evidence"),
    (("readelf", "-p", ".comment"), "GCC: (GNU) 14.2.2", "OpenBLAS/libgfortran build evidence"),
])
def test_openblas_evidence_drift_fails(openblas, command, output, reason):
    openblas[command] = output
    with pytest.raises(RuntimeError, match=reason):
        audit._openblas_evidence(Path("libscipy_openblas64_-4b78795a.so"))
