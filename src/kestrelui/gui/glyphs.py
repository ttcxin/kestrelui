"""Kestrel built-in glyphs as pure geometry on a 16-px grid (see docs/STYLE.md §7).

Each glyph is a tuple of ``(kind, geometry, role)`` parts, drawn in order:

- ``kind``: ``"stroke"`` (1.5-px stroke, round caps and joins), ``"fill"``, or
  ``"fillround"`` (fill plus a 1.5-px round-joined stroke in the same colour, which
  softens corners).
- ``geometry``: an absolute path in the SVG subset ``M x y``, ``L x y``,
  ``C x1 y1 x2 y2 x y`` and ``Z``, or ``"circle cx cy r"``.
- ``role``: the colour. ``FG`` is the glyph colour of the context (``text``,
  ``text-disabled`` or ``on-accent``), ``SECONDARY`` is ``text-secondary``, ``BG`` is the
  surface behind the glyph, ``ON`` is ``on-accent``, and ``ACCENT``/``WARNING``/``DANGER``
  are the tokens of those names. ``FG@45`` means FG at 45 % opacity.

Scaling: geometry scales by ``size / 16``. The stroke width is ``1.5 * size / 16`` at
16 px and below, and ``1.5 * size / 16 * 0.85`` above, which keeps the optical weight.
"""

STROKE_WIDTH = 1.5
LARGE_STROKE_FACTOR = 0.85
GRID = 16

GLYPHS = {
    "fit-width": (
        ("stroke", "M2 4 L2 12 M14 4 L14 12 M4 8 L12 8 M6 6 L4 8 L6 10 M10 6 L12 8 L10 10", "FG"),
    ),
    "fit-page": (
        ("stroke", "M2 5 L2 2 L5 2 M11 2 L14 2 L14 5 M14 11 L14 14 L11 14 M5 14 L2 14 L2 11 M6 5 L10 5 L10 11 L6 11 Z", "FG"),
    ),
    "zoom-in": (
        ("stroke", "circle 7 7 4.5", "FG"),
        ("stroke", "M10.4 10.4 L14 14 M5 7 L9 7 M7 5 L7 9", "FG"),
    ),
    "zoom-out": (
        ("stroke", "circle 7 7 4.5", "FG"),
        ("stroke", "M10.4 10.4 L14 14 M5 7 L9 7", "FG"),
    ),
    "page-portrait": (
        ("stroke", "M4.5 2 L11.5 2 L11.5 14 L4.5 14 Z M6.5 6 L9.5 6 M6.5 9 L9.5 9", "FG"),
    ),
    "page-landscape": (
        ("stroke", "M2 4.5 L14 4.5 L14 11.5 L2 11.5 Z M5 7 L11 7 M5 9 L9 9", "FG"),
    ),
    "first-page": (
        ("stroke", "M3 3.5 L3 12.5 M11.5 4.5 L8 8 L11.5 11.5", "FG"),
    ),
    "last-page": (
        ("stroke", "M13 3.5 L13 12.5 M4.5 4.5 L8 8 L4.5 11.5", "FG"),
    ),
    "single-page": (
        ("stroke", "M4 2 L10 2 L12 4 L12 14 L4 14 Z M10 2 L10 4 L12 4", "FG"),
    ),
    "facing-pages": (
        ("stroke", "M1.75 3.5 L6.5 3.5 L6.5 12.5 L1.75 12.5 Z M9.5 3.5 L14.25 3.5 L14.25 12.5 L9.5 12.5 Z", "FG"),
    ),
    "all-pages": (
        ("stroke", "M2 2 L6 2 L6 6 L2 6 Z M10 2 L14 2 L14 6 L10 6 Z M2 10 L6 10 L6 14 L2 14 Z M10 10 L14 10 L14 14 L10 14 Z", "FG"),
    ),
    "page-setup": (
        ("stroke", "M3 2 L13 2 L13 14 L3 14 Z M5.5 5.5 L10.5 5.5 L10.5 10.5 L5.5 10.5 Z", "FG"),
    ),
    "print": (
        ("stroke", "M4.5 5.5 L4.5 2 L11.5 2 L11.5 5.5 M4.5 11.5 L2 11.5 L2 5.5 L14 5.5 L14 11.5 L11.5 11.5 M4.5 9 L11.5 9 L11.5 14 L4.5 14 Z", "FG"),
        ("fill", "circle 11.5 7.25 0.65", "FG"),
    ),
    "check": (
        ("stroke", "M3.5 8.25 L6.5 11.25 L12.5 4.75", "FG"),
    ),
    "indeterminate": (
        ("stroke", "M4.5 8 L11.5 8", "FG"),
    ),
    "chevron-down": (
        ("stroke", "M4.5 6.25 L8 9.75 L11.5 6.25", "FG"),
    ),
    "chevron-up": (
        ("stroke", "M4.5 9.75 L8 6.25 L11.5 9.75", "FG"),
    ),
    "chevron-right": (
        ("stroke", "M6.25 4.5 L9.75 8 L6.25 11.5", "FG"),
    ),
    "chevron-left": (
        ("stroke", "M9.75 4.5 L6.25 8 L9.75 11.5", "FG"),
    ),
    "spin-up": (
        ("stroke", "M5.5 9.5 L8 7 L10.5 9.5", "FG"),
    ),
    "spin-down": (
        ("stroke", "M5.5 6.5 L8 9 L10.5 6.5", "FG"),
    ),
    "close": (
        ("stroke", "M4.75 4.75 L11.25 11.25 M11.25 4.75 L4.75 11.25", "FG"),
    ),
    "window-minimize": (
        ("stroke", "M4 11.5 L12 11.5", "FG"),
    ),
    "window-maximize": (
        ("stroke", "M4 4 L12 4 L12 12 L4 12 Z", "FG"),
    ),
    "window-restore": (
        ("stroke", "M6 4 L12 4 L12 10 M4 6 L10 6 L10 12 L4 12 Z", "FG"),
    ),
    "window-menu": (
        ("stroke", "M3.5 4 L12.5 4 L12.5 12 L3.5 12 Z M3.5 7 L12.5 7", "FG"),
    ),
    "clear": (
        ("fill", "circle 8 8 6", "FG@45"),
        ("stroke", "M6 6 L10 10 M10 6 L6 10", "BG"),
    ),
    "arrow-up": (
        ("stroke", "M8 12.5 L8 3.75 M4.25 7.5 L8 3.75 L11.75 7.5", "FG"),
    ),
    "arrow-down": (
        ("stroke", "M8 3.5 L8 12.25 M4.25 8.5 L8 12.25 L11.75 8.5", "FG"),
    ),
    "arrow-left": (
        ("stroke", "M12.5 8 L3.75 8 M7.5 4.25 L3.75 8 L7.5 11.75", "FG"),
    ),
    "arrow-right": (
        ("stroke", "M3.5 8 L12.25 8 M8.5 4.25 L12.25 8 L8.5 11.75", "FG"),
    ),
    "info": (
        ("fill", "circle 8 8 7", "ACCENT"),
        ("fill", "circle 8 4.9 1", "ON"),
        ("stroke", "M8 7.5 L8 11.5", "ON"),
    ),
    "warning": (
        ("fillround", "M8 1.75 L14.75 13.75 L1.25 13.75 Z", "WARNING"),
        ("stroke", "M8 6 L8 9.25", "ON"),
        ("fill", "circle 8 11.6 0.95", "ON"),
    ),
    "critical": (
        ("fill", "circle 8 8 7", "DANGER"),
        ("stroke", "M5.75 5.75 L10.25 10.25 M10.25 5.75 L5.75 10.25", "ON"),
    ),
    "question": (
        ("fill", "circle 8 8 7", "ACCENT"),
        ("stroke", "M6 6.25 C6 4.9 7 4.25 8 4.25 C9.1 4.25 10 4.95 10 6.05 C10 7.45 8 7.65 8 9.25", "ON"),
        ("fill", "circle 8 11.6 0.95", "ON"),
    ),
    "grip": (
        ("fill", "circle 12.5 12.5 0.9", "SECONDARY"),
        ("fill", "circle 9 12.5 0.9", "SECONDARY"),
        ("fill", "circle 5.5 12.5 0.9", "SECONDARY"),
        ("fill", "circle 12.5 9 0.9", "SECONDARY"),
        ("fill", "circle 9 9 0.9", "SECONDARY"),
        ("fill", "circle 12.5 5.5 0.9", "SECONDARY"),
    ),
    "file": (
        ("stroke", "M4.5 2 L9 2 L12.5 5.5 L12.5 12.75 C12.5 13.5 12 14 11.25 14 L4.75 14 C4 14 3.5 13.5 3.5 12.75 L3.5 3.25 C3.5 2.5 4 2 4.5 2 Z M9 2 L9 5.5 L12.5 5.5", "FG"),
    ),
    "folder": (
        ("stroke", "M2 5 C2 4 2.5 3.5 3.5 3.5 L6 3.5 L8 5.5 L12.5 5.5 C13.5 5.5 14 6 14 7 L14 11.5 C14 12.5 13.5 13 12.5 13 L3.5 13 C2.5 13 2 12.5 2 11.5 Z", "FG"),
    ),
    "home": (
        ("stroke", "M2 7.5 L8 2.5 L14 7.5 M3.5 6.25 L3.5 13.5 L6.5 13.5 L6.5 9.5 L9.5 9.5 L9.5 13.5 L12.5 13.5 L12.5 6.25", "FG"),
    ),
    "computer": (
        ("stroke", "M3 4 L13 4 C13.75 4 14 4.5 14 5 L14 11 C14 12 13.5 12.5 12.5 12.5 L3.5 12.5 C2.5 12.5 2 12 2 11 L2 5 C2 4.5 2.25 4 3 4 Z M2 9.5 L14 9.5 M11 11 L11.5 11", "FG"),
    ),
    "more": (
        ("fill", "circle 3.5 8 1.25", "FG"),
        ("fill", "circle 8 8 1.25", "FG"),
        ("fill", "circle 12.5 8 1.25", "FG"),
    ),
}
