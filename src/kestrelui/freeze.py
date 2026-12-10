"""Freeze a script with KestrelUI aliases, then check the built application."""

import argparse
import os
from pathlib import Path
import sys

from ._pyinstaller import DEFAULT_ALIASES, analysis_options
from .bundlecheck import check_bundle, print_report


def main(argv=None):
    """Pass build options to PyInstaller and return the bundle check's status."""
    parser = argparse.ArgumentParser(description=__doc__, add_help=False, allow_abbrev=False)
    parser.add_argument("--aliases", default=",".join(DEFAULT_ALIASES),
                        help="comma-separated aliases (default: PyQt5,qtpy)")
    args = list(sys.argv[1:] if argv is None else argv)
    split = args.index("--") if "--" in args else len(args)
    options, forwarded = parser.parse_known_args(args[:split])
    if not forwarded or "--help" in forwarded or "-h" in forwarded:
        parser.print_help()
        if not forwarded:
            print("Usage: python -m kestrelui.freeze app.py [PyInstaller options]")
            return int(bool(args[:split]))
    try:
        from PyInstaller import DEFAULT_DISTPATH, DEFAULT_SPECPATH
        from PyInstaller.__main__ import generate_parser, run
    except ImportError as error:
        parser.exit(1, f"PyInstaller is required to freeze an application ({error}).\n")

    pyinstaller_args = generate_parser().parse_args(forwarded)
    script = Path(pyinstaller_args.filenames[0])
    if script.suffix == ".spec":
        parser.error("pass a script here, or use analysis_options() in a PyInstaller spec")
    name = pyinstaller_args.name or script.stem
    dist = Path(os.path.expanduser(pyinstaller_args.distpath or DEFAULT_DISTPATH))
    specpath = Path(os.path.expanduser(pyinstaller_args.specpath or DEFAULT_SPECPATH))
    aliases = [name.strip() for name in options.aliases.split(",")] if options.aliases else []
    try:
        config = analysis_options(
            {"kestrelui": {"aliases": aliases}},
            hook_dir=specpath / ".kestrelui-hooks" / Path(name).name,
        )
    except ValueError as error:
        parser.error(str(error))

    # Put the alias hook before all user-provided runtime hooks.
    required = [f"--runtime-hook={hook}" for hook in config["runtime_hooks"]]
    required += [f"--hidden-import={module}" for module in config["hiddenimports"]]
    required += [f"--exclude-module={module}" for module in config["excludes"]]
    run([*required, *forwarded, *args[split:]])

    if pyinstaller_args.onefile:
        suffix = ".exe" if sys.platform == "win32" and not name.endswith(".exe") else ""
        output = dist / (name + suffix)
    else:
        output = dist / name
    # A macOS windowed build also creates a separate .app delivery.
    outputs = [output]
    if sys.platform == "darwin" and (dist / (name + ".app")).is_dir():
        outputs.append(dist / (name + ".app"))
    reports = [check_bundle(path) for path in outputs]
    for report in reports:
        print_report(report)
    return int(any(not report.ok for report in reports))


if __name__ == "__main__":
    sys.exit(main())
