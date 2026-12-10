"""Run an interactive demonstration of KestrelUI's raw platform interface."""

from __future__ import annotations

import argparse
from functools import lru_cache

import skia

from kestrelui.platform import createPlatform, qtvalues as qt
from kestrelui.platform.base import (
    KeyEvent,
    MouseButtonEvent,
    MouseMoveEvent,
    QuitRequestedEvent,
    TextEditingEvent,
    TextInputEvent,
    WindowEvent,
    WindowEventKind,
    WindowFlags,
    WindowKind,
)


@lru_cache(maxsize=256)
def _font(character: str, size: int) -> skia.Font:
    manager = skia.FontMgr.RefDefault()
    style = skia.FontStyle.Normal()
    typeface = manager.matchFamilyStyleCharacter("sans-serif", style, ["zh"], ord(character))
    return skia.Font(typeface if typeface is not None else manager.matchFamilyStyle("sans-serif", style), size)


def _draw_text(canvas: skia.Canvas, text: str, x: float, y: float, size: int) -> None:
    paint = skia.Paint(AntiAlias=True, Color=0xFFF0F5FB)
    for character in text:
        font = _font(character, size)
        canvas.drawString(character, x, y, font, paint)
        x += font.measureText(character)


def _paint(window, mouse, key, text, editing, active) -> None:
    surface = window.backingStore()
    canvas = surface.getCanvas()
    dpr = window.devicePixelRatio()
    w, h = surface.width() / dpr, surface.height() / dpr
    gradient = skia.GradientShader.MakeLinear(
        [skia.Point(0, 0), skia.Point(w, h)], [0xFF112D44, 0xFF584A82],
    )
    canvas.save()
    canvas.scale(dpr, dpr)
    canvas.drawRect(skia.Rect.MakeWH(w, h), skia.Paint(Shader=gradient))
    _draw_text(canvas, "KestrelUI 你好", 28, 62, 38)
    _draw_text(canvas, f"Key  {key}", 28, 117, 19)
    _draw_text(canvas, f"Text  {text[-38:]}", 28, 149, 19)
    _draw_text(canvas, f"Preedit  {editing}", 28, 181, 19)
    state = "on" if active else "off"
    _draw_text(canvas, f"Click to toggle text input ({state})", 28, 238, 16)
    _draw_text(canvas, "Ctrl+C copies text   Ctrl+V pastes   Esc quits", 28, 264, 16)
    canvas.drawCircle(*mouse, 6, skia.Paint(Color=0xFFFFC378, AntiAlias=True))
    canvas.restore()
    window.flush(None)


def main() -> int:
    """Run the demo interactively or for a fixed number of presented frames."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, help="exit after presenting this many frames")
    options = parser.parse_args()
    if options.frames is not None and options.frames < 0:
        parser.error("--frames must be nonnegative")

    platform = createPlatform()
    try:
        window = platform.createWindow(
            WindowKind.NORMAL, "KestrelUI platform demo", None, None, 640, 360, WindowFlags.RESIZABLE,
        )
        window.setVisible(True)
        platform.setTextInputRect(window.id, 28, 160, 300, 26)
        mouse = (320.0, 310.0)
        last_key = text = preedit = ""
        text_active = False
        frames = 0
        while options.frames is None or frames < options.frames:
            _paint(window, mouse, last_key, text, preedit, text_active)
            frames += 1
            if frames == options.frames:
                break
            for event in platform.waitEvents(None if options.frames is None else 0):
                if isinstance(event, QuitRequestedEvent) or (
                    isinstance(event, WindowEvent) and event.kind == WindowEventKind.CLOSE_REQUESTED
                ):
                    return 0
                if isinstance(event, MouseMoveEvent):
                    mouse = (event.x, event.y)
                elif isinstance(event, MouseButtonEvent) and event.pressed:
                    mouse = (event.x, event.y)
                    text_active = not text_active
                    if text_active:
                        platform.startTextInput()
                    else:
                        platform.stopTextInput()
                        preedit = ""
                elif isinstance(event, TextInputEvent):
                    text += event.text
                    preedit = ""
                elif isinstance(event, TextEditingEvent):
                    preedit = f"{event.preedit} [{event.cursor}, {event.selection_length}]"
                elif isinstance(event, KeyEvent):
                    action = "down" if event.pressed else "up"
                    last_key = f"{event.key:#x} {action}  modifiers {event.modifiers:#x}"
                    if event.pressed and event.key == qt.KEY_ESCAPE:
                        return 0
                    if event.pressed and event.modifiers & qt.CONTROL_MODIFIER:
                        if event.key == qt.KEY_C:
                            platform.setClipboardText(text or "KestrelUI 你好")
                        elif event.key == qt.KEY_V:
                            text += platform.clipboardText()
        return 0
    finally:
        platform.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
