"""Keep machine-specific home paths out of files prepared for publication."""

import os
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
HOME_PATH = re.compile(
    rb"[/]home[/]|(?:file://|(?<![\w./-]))/(?:Users|root)[/]"
    rb"|(?i:[a-z]:[/\\]+(?:Users|Documents and Settings)[/\\]+)",
)


def test_tracked_files_have_no_absolute_home_paths():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).split(b"\0")
    violations = []
    for entry in filter(None, tracked):
        path = ROOT / os.fsdecode(entry)
        if path.is_symlink():
            contents = os.fsencode(path.readlink())
        elif path.is_file():
            contents = path.read_bytes()
        else:
            continue
        for match in HOME_PATH.finditer(contents):
            line = contents.count(b"\n", 0, match.start()) + 1
            violations.append(f"{path.relative_to(ROOT)}:{line}")
    assert not violations, "Absolute home paths found in tracked files:\n" + "\n".join(violations)
