"""Release metadata, package boundaries, and bundled examples."""

from email import policy
from email.message import EmailMessage
from pathlib import Path
from tarfile import TarFile
import tomllib
from zipfile import ZipFile

import pytest

from kestrelui import __version__
from tools.check_release import LICENSES, check_metadata, check_sdist, check_wheel


ROOT = Path(__file__).resolve().parents[2]
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = CONFIG["project"]
README = (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture
def core_metadata():
    message = EmailMessage(policy=policy.SMTPUTF8)
    message["Metadata-Version"] = "2.4"
    message["Name"] = PROJECT["name"]
    message["Version"] = PROJECT["version"]
    message["Summary"] = PROJECT["description"]
    message["Requires-Python"] = PROJECT["requires-python"]
    message["License-Expression"] = PROJECT["license"]
    for item in sorted(LICENSES):
        message["License-File"] = item
    for name, link in PROJECT["urls"].items():
        message["Project-URL"] = f"{name}, {link}"
    for item in PROJECT["classifiers"]:
        message["Classifier"] = item
    for item in PROJECT["optional-dependencies"]:
        message["Provides-Extra"] = item
    for item in [*PROJECT["dependencies"], "pytest>=8; extra == 'dev'",
                 "pytest-xdist>=3.8; extra == 'dev'",
                 "jeepney>=0.9,<1; (sys_platform == 'linux') and extra == 'a11y'"]:
        message["Requires-Dist"] = item
    message["Description-Content-Type"] = "text/markdown"
    # Long Markdown lines are sent verbatim in built core metadata.
    return message.as_bytes(policy=policy.default) + README.encode("utf-8")


def test_metadata_matches_release_config(core_metadata):
    assert PROJECT["version"] == __version__
    check_metadata(core_metadata, PROJECT, README)


@pytest.mark.parametrize("header,value,error", [
    (b"Version", b"0.1.0", "Invalid Version"),
    (b"Requires-Python", b">=3.9", "Invalid Requires-Python"),
    (b"Metadata-Version", b"2.1", "SPDX"),
    (b"Description-Content-Type", b"text/plain", "Invalid Description-Content-Type"),
    (b"License-Expression", b"BSD-3-Clause", "Invalid License-Expression"),
    (b"Project-URL", b"Homepage, https://invalid.example/", "Project-URL entries"),
    (b"Provides-Extra", b"preview", "Provides-Extra entries"),
])
def test_metadata_rejects_incorrect_header(core_metadata, header, value, error):
    headers, sep, readme = core_metadata.partition(b"\n\n")
    lines = [header + b": " + value if line.startswith(header + b":") else line
             for line in headers.splitlines()]
    with pytest.raises(ValueError, match=error):
        check_metadata(b"\n".join(lines) + sep + readme, PROJECT, README)


def test_metadata_rejects_truncated_readme(core_metadata):
    with pytest.raises(ValueError, match="differs from README"):
        check_metadata(core_metadata.rsplit(b"\n", 4)[0], PROJECT, README)


def test_wheel_rejects_missing_files(tmp_path):
    filename = tmp_path / f"kestrelui-{__version__}-py3-none-any.whl"
    with ZipFile(filename, "w"):
        pass
    with pytest.raises(ValueError, match="Missing wheel files"):
        check_wheel(filename, PROJECT, README)


def test_sdist_rejects_missing_files(tmp_path):
    filename = tmp_path / f"kestrelui-{__version__}.tar.gz"
    with TarFile.open(filename, "w:gz"):
        pass
    with pytest.raises(ValueError, match="Missing sdist files"):
        check_sdist(filename, PROJECT, README)


@pytest.mark.parametrize("artifact,checker", [
    ("kestrelui-0.1.0rc1-py3-none-any.whl", check_wheel),
    ("kestrelui-0.1.0rc2-cp312-cp312-linux_x86_64.whl", check_wheel),
    ("kestrelui-0.1.0rc1.tar.gz", check_sdist),
    ("kestrelui-0.1.0rc2.zip", check_sdist),
])
def test_checker_rejects_wrong_release_artifact_name(tmp_path, artifact, checker):
    with pytest.raises(ValueError, match="Unexpected .* filename"):
        checker(tmp_path / artifact, PROJECT, README)
