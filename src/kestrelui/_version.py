"""Numerical release constants needed before importing core values."""

import re

from . import __version__

_parts = tuple(int(part) for part in re.match(r"\d+\.\d+\.\d+", __version__)[0].split("."))
QT_VERSION = _parts[0] << 16 | _parts[1] << 8 | _parts[2]
