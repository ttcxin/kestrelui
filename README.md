# KiteUI

A from-scratch, **MIT-licensed** GUI toolkit for Python with a **PyQt5-style API**.

- No Qt, no GPL/LGPL: rendering by Skia (BSD), windows/input by SDL2 (zlib) through our own ctypes binding.
- Familiar API: `QObject`, signals/slots, `QWidget`, layouts, `QPainter`, `Qt.*` enums.

Status: pre-alpha, under active development. See [docs/DESIGN.md](docs/DESIGN.md).

## Development

```bash
uv venv -p 3.12 .venv
uv pip install -p .venv/bin/python -e '.[dev]'
.venv/bin/python -m pytest
```

KiteUI is not affiliated with The Qt Company or Riverbank Computing. "Qt" is a trademark of The Qt Company.
