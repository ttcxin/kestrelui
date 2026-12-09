"""Generate a Python form from a Qt Designer .ui file."""

import argparse
from contextlib import nullcontext
import sys
from xml.etree.ElementTree import ParseError

from . import compileUi


def main(argv=None):
    """Run the Designer form compiler command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uifile")
    parser.add_argument("-o", "--output")
    parser.add_argument("-x", "--execute", action="store_true")
    parser.add_argument("-i", "--indent", type=int, default=4)
    parser.add_argument("--from-imports", action="store_true")
    parser.add_argument("--import-from", default=".")
    parser.add_argument("--resource-suffix", default="_rc")
    parser.add_argument("--pyqt5-imports", action="store_true")
    args = parser.parse_args(argv)
    try:
        target = (open(args.output, "w", encoding="utf-8") if args.output and args.output != "-"
                  else nullcontext(sys.stdout))
        with target as output:
            compileUi(args.uifile, output, args.execute, args.indent, args.from_imports,
                      args.resource_suffix, args.import_from, pyqt5_imports=args.pyqt5_imports)
    except (OSError, ParseError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
