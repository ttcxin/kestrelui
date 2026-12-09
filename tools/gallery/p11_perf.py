"""Capture the polished print dialog and preview at both themes and DPRs."""

from pathlib import Path

from .p8_print import main


if __name__ == "__main__":
    main(Path("tmp/gallery/p11_perf"))
