"""Launch an unchanged Qt-style script with the KestrelUI aliases installed."""

import argparse
from pathlib import Path
import runpy
import sys

from . import compat


def main(argv=None):
    """Run a script as __main__, forwarding its arguments and exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aliases", default=",".join((*compat.BINDINGS, "qtpy")),
                        help="comma-separated binding aliases and optional qtpy (default: all)")
    parser.add_argument("script")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args(argv)
    script = Path(options.script)
    if not script.is_file():
        parser.error(f"script does not exist or is not a file: {options.script}")

    old_argv = sys.argv
    old_path = sys.path[:]
    aliases = {name.strip() for name in options.aliases.split(",") if name.strip()}
    try:
        compat.install(aliases - {"qtpy"}, qtpy="qtpy" in aliases)
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    try:
        # Ordinary Python script execution makes sibling modules importable.
        sys.path.insert(0, str(script.resolve().parent))
        sys.argv = [options.script, *options.args]
        runpy.run_path(options.script, run_name="__main__")
    finally:
        sys.argv = old_argv
        sys.path[:] = old_path


if __name__ == "__main__":
    main()
