"""Fast policy and archive checks without a freezer installation."""

import marshal
import struct

import pytest

from kestrelui.bundlecheck import check_bundle, main


@pytest.mark.parametrize("name", [
    "PyQt5/__init__.py",
    "PySide6/QtCore.abi3.so",
    "libQt5Core.so.5",
    "Qt6Core.dll",
    "sip.pyd",
    "QtGui.framework/Versions/A/QtGui",
])
def test_qt_artifacts_are_rejected(tmp_path, name, capsys):
    artifact = tmp_path / name
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.touch()

    assert main([str(tmp_path)]) == 1
    assert name.split("/")[0] in capsys.readouterr().out


@pytest.mark.parametrize(("metadata_field", "expected"), [
    ("License-Expression: GPL-3.0-only", "GPL-3.0-only"),
    ("License-Expression: LicenseRef-Proprietary", "LicenseRef-Proprietary"),
    ("Classifier: License :: OSI Approved :: GNU General Public License v3", "GNU General Public License v3"),
])
def test_disallowed_native_library_with_distribution_metadata(tmp_path, metadata_field, expected):
    (tmp_path / "libvendor.so.1").touch()
    metadata = tmp_path / "vendor-1.0.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text(f"Name: vendor\n{metadata_field}\n")
    (metadata / "RECORD").write_text("libvendor.so.1,,\n")

    report = check_bundle(tmp_path)
    assert not report.ok
    assert "libvendor.so.1" in report.violations[0]
    assert report.libraries[0].license == expected


def test_clean_bundle_and_strict_unknown_option(tmp_path, capsys):
    (tmp_path / "libSDL2-2.0.so.0").touch()
    (tmp_path / "SDL2.dll").touch()
    (tmp_path / "libstdc++.so.6").touch()
    assert check_bundle(tmp_path, fail_unknown=True).ok

    (tmp_path / "libunlisted.so").touch()
    assert main([str(tmp_path)]) == 0
    assert "unknown — check" in capsys.readouterr().out
    assert main(["--fail-unknown", str(tmp_path)]) == 1


def test_qt6_application_name_is_not_a_qt_library(tmp_path):
    (tmp_path / "qt6-app").write_bytes(b"app")
    (tmp_path / "qt6_alias_app.py").write_text("pass\n")
    assert check_bundle(tmp_path).ok


def test_system_license_is_checked_if_shared_library_is_shipped(tmp_path):
    (tmp_path / "libasound.so.2").touch()
    assert not check_bundle(tmp_path).ok


def _archive(path, entries):
    payload, table = bytearray(), bytearray()
    for kind, name, data in entries:
        encoded = name.encode() + b"\0"
        table += struct.pack("!IIIIBc", 18 + len(encoded), len(payload), len(data), len(data), 0, kind)
        table += encoded
        payload += data
    cookie = struct.pack(
        "!8sIIII64s", b"MEI\x0c\x0b\x0a\x0b\x0e",
        len(payload) + len(table) + 88, len(payload), len(table), 312, b"libpython3.12.so.1.0",
    )
    path.write_bytes(b"test stub" + payload + table + cookie)


def test_onefile_checks_embedded_modules_and_shared_libraries(tmp_path):
    path = tmp_path / "frozen"
    pyz = b"PYZ\0" + b"\0" * 4 + (12).to_bytes(4, "big")
    pyz += marshal.dumps([("PyQt6", (0, 12, 0))])
    _archive(path, [(b"z", "PYZ.pyz", pyz), (b"b", "Qt6Core.dll", b"")])

    report = check_bundle(path)
    assert not report.ok
    assert any("PyQt6" in error for error in report.violations)
    assert any("Qt6Core.dll" in error for error in report.violations)


def test_ordinary_executable_can_contain_pyinstaller_cookie_bytes(tmp_path):
    path = tmp_path / "app.bin"
    path.write_bytes(b"some data" + b"MEI\x0c\x0b\x0a\x0b\x0e" + b"more data" * 20)
    path.chmod(0o755)

    assert check_bundle(tmp_path, fail_unknown=True).ok
    assert not check_bundle(path).ok


def test_data_after_onefile_cookie_can_contain_marker_bytes(tmp_path):
    path = tmp_path / "app"
    _archive(path, [(b"b", "libSDL2-2.0.so.0", b"")])
    with path.open("ab") as file:
        file.write(b"MEI\x0c\x0b\x0a\x0b\x0e" + bytes(100))

    assert check_bundle(path, fail_unknown=True).ok


def test_unknown_executable_and_empty_directory_fail(tmp_path):
    assert not check_bundle(tmp_path).ok
    path = tmp_path / "app"
    path.touch()
    assert not check_bundle(path).ok


def test_checking_onedir_executable_alone_fails(tmp_path):
    path = tmp_path / "app"
    _archive(path, [(b"s", "main", b"")])
    assert "onedir output directory" in check_bundle(path).violations[0]
