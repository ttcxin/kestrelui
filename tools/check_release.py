"""Validate KestrelUI's wheel and sdist with the Python standard library."""

import argparse
from base64 import urlsafe_b64encode
import csv
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from io import StringIO
from pathlib import Path, PurePosixPath
import re
from tarfile import open as open_tar
import tomllib
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
LICENSES = {"LICENSE", "THIRD_PARTY_NOTICES.md", "src/kestrelui/gui/text/_data/LICENSE"}
WHEEL_TAG = "py3-none-any"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_metadata(contents, project, readme):
    """Validate project identity, Markdown description, and distribution headers."""
    message = BytesParser(policy=policy.default).parsebytes(contents)
    require(not message.defects and all(not header.defects for header in message.values()),
            "Malformed distribution metadata")
    require(re.fullmatch(r"2\.[4-9]\d*", message.get("Metadata-Version", "")),
            "Metadata version must support SPDX license metadata")
    for field, expected in {
        "Name": project["name"], "Version": project["version"], "Summary": project["description"],
        "Requires-Python": project["requires-python"], "License-Expression": project["license"],
        "Description-Content-Type": "text/markdown",
    }.items():
        require(message.get_all(field) == [expected], f"Invalid {field}")
    require(message.get_payload(decode=True).decode("utf-8").strip() == readme.strip(), "Markdown description differs from README")
    for field, expected in {
        "Project-URL": [f"{name}, {link}" for name, link in project["urls"].items()],
        "Classifier": project["classifiers"],
        "License-File": LICENSES,
        "Provides-Extra": {"a11y", "dev"},
    }.items():
        values = message.get_all(field, [])
        require(sorted(values) == sorted(expected), f"Invalid {field} entries")
    requirements = message.get_all("Requires-Dist", [])
    runtime = {item for item in requirements if ";" not in item}
    require(runtime == set(project["dependencies"]), "Unexpected runtime dependencies")
    extras = {"a11y": {"jeepney"}, "dev": {"pytest", "pytest-xdist"}}
    for extra, expected in extras.items():
        matches = [item for item in requirements if f"extra == '{extra}'" in item]
        names = {re.match(r"[-\w]+", item).group() for item in matches}
        require(names == expected, f"Invalid requirements for {extra}")
        if extra == "a11y":
            require("sys_platform == 'linux'" in matches[0], "AT-SPI2 extra must be Linux-only")


def _archive_paths(paths):
    require(len(paths) == len(set(paths)), "Duplicate archive member")
    for name in paths:
        path = PurePosixPath(name)
        require(not path.is_absolute() and ".." not in path.parts and "\\" not in name,
                f"Invalid archive path {name}")


def check_wheel(path, project, readme):
    """Validate wheel metadata, package contents and RECORD integrity."""
    stem = f"{project['name']}-{project['version']}"
    require(path.name == f"{stem}-{WHEEL_TAG}.whl", "Unexpected wheel filename")
    info = f"{stem}.dist-info"
    record = f"{info}/RECORD"
    with ZipFile(path) as wheel:
        names = [entry.filename for entry in wheel.infolist() if not entry.is_dir()]
        _archive_paths(names)
        needed = {f"{info}/licenses/{name}" for name in LICENSES}
        needed |= {"kestrelui/__init__.py", "kestrelui/__main__.py", "kestrelui/_diagnostics.py"}
        require(needed <= set(names), f"Missing wheel files: {needed - set(names)}")
        require(all(name.startswith(("kestrelui/", f"{info}/")) for name in names),
                "Wheel contains files outside kestrelui or dist-info")
        require(not any(name.endswith((".dll", ".so", ".pyd", ".dylib")) for name in names),
                "Wheel contains a native library")
        check_metadata(wheel.read(f"{info}/METADATA"), project, readme)
        tags = BytesParser(policy=policy.default).parsebytes(wheel.read(f"{info}/WHEEL"))
        require(tags.get("Root-Is-Purelib") == "true" and tags.get_all("Tag") == [WHEEL_TAG],
                "Invalid wheel platform tags")
        entries = list(csv.reader(StringIO(wheel.read(record).decode("utf-8"))))
        require(sorted(row[0] for row in entries) == sorted(names), "RECORD must list every wheel file")
        for name, checksum, size in entries:
            if name == record:
                require(not checksum and not size, "RECORD must omit its own hash and size")
                continue
            data = wheel.read(name)
            hashed = urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode("ascii")
            require(checksum == f"sha256={hashed}" and size == str(len(data)),
                    f"RECORD integrity check failed for {name}")


def check_sdist(path, project, readme):
    """Validate source metadata and the contents needed for a source build."""
    stem = f"{project['name']}-{project['version']}"
    require(path.name == f"{stem}.tar.gz", "Unexpected sdist filename")
    with open_tar(path, "r:gz") as source:
        members = source.getmembers()
        _archive_paths([item.name for item in members])
        require(all(item.name.startswith(f"{stem}/") or item.name == stem for item in members),
                "Unexpected sdist root")
        require(all(item.isdir() or item.isfile() for item in members), "Non-regular sdist member")
        relative = {item.name.removeprefix(f"{stem}/") for item in members if item.isfile()}
        needed = LICENSES | {"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "pyproject.toml",
                             "PKG-INFO", "src/kestrelui/__main__.py", "examples/README.md"}
        require(needed <= relative, f"Missing sdist files: {needed - relative}")
        require(not any(name.startswith(("tests/", "tmp/")) or "__pycache__" in name.split("/")
                        for name in relative), "Source distribution contains test or generated files")
        with source.extractfile(f"{stem}/PKG-INFO") as metadata:
            check_metadata(metadata.read(), project, readme)


def main():
    """Check a wheel and source distribution built from this checkout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("sdist", type=Path)
    args = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    check_wheel(args.wheel, project, readme)
    check_sdist(args.sdist, project, readme)
    print(f"Validated {args.wheel.name} and {args.sdist.name}")


if __name__ == "__main__":
    main()
