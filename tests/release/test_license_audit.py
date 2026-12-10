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


def test_audited_numpy_runtime_is_accepted(numpy_notice):
    licenses = audit._numpy_bundled_licenses(numpy_notice)
    status = audit._shipped_license("NumPy / libgfortran", licenses["GCC runtime library libgfortran"])
    assert status == "Accepted (owner decision 2026-12-09, Option A)"


@pytest.mark.parametrize(("name", "license_id"), [
    ("Fixture", "GPL-3.0-or-later"),
    ("libquadmath", "LGPL-2.1-or-later"),
    ("Fixture", "AGPL-3.0-only"),
    ("libgcc_s", "GPL-3.0-or-later WITH Classpath-exception-2.0"),
    ("Fixture", "Apache-2.0 WITH LLVM-exception"),
    ("Fixture", "GPL-3.0-or-later WITH GCC-exception-3.1"),
    ("libstdc++", "GPL-3.0-only WITH GCC-exception-3.1"),
    ("libstdc++", "GPL-3.0-or-later WITH GCC-exception-3.1 AND GPL-2.0-only"),
])
def test_rejects_disallowed_shipped_components(numpy_notice, name, license_id):
    notice = numpy_notice + f"\nName: {name}\nFiles: wheel.libs/component.so\nLicense: {license_id}\n"
    with pytest.raises(RuntimeError, match=re.escape(f"Disallowed license for shipped component {name}:")):
        audit._numpy_bundled_licenses(notice)


def test_freetype_uses_permissive_license():
    assert audit._shipped_license("FreeType", "FTL OR GPL-2.0-or-later") == "Dual (FTL used)"


def test_numpy_libgfortran_license_drift_fails(numpy_notice):
    with pytest.raises(RuntimeError, match="libgfortran license differs"):
        audit._numpy_bundled_licenses(numpy_notice.replace("GCC-exception-3.1", "GCC-exception-2.0"))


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
    monkeypatch.setattr(audit, "_command", lambda *args: outputs[args[:-1]])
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
