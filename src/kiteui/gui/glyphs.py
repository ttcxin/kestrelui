"""Kite built-in glyphs as pure geometry on a 16-px grid (see docs/STYLE.md §7).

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
    "more": (
        ("fill", "circle 3.5 8 1.25", "FG"),
        ("fill", "circle 8 8 1.25", "FG"),
        ("fill", "circle 12.5 8 1.25", "FG"),
    ),
}
