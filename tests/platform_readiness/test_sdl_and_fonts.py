"""Simulate SDL's decoded events and the platform's Skia font manager."""

import ctypes as C
from types import SimpleNamespace

import pytest

from kestrelui.QtCore import QCoreApplication, Qt
from kestrelui.QtGui import QKeySequence
from kestrelui.gui import keysequence
from kestrelui.gui.text import fonts
from kestrelui.platform.base import WindowEventKind, WindowFlags, WindowKind
from kestrelui.platform.sdl2 import _bindings as sdl, _lib, backend, keymap


def _platform(monkeypatch, name="darwin", swap=True, lib=None, version=(2, 32, 10)):
    monkeypatch.setattr(keymap, "sys", SimpleNamespace(platform=name))
    monkeypatch.setattr(backend, "sys", SimpleNamespace(platform=name))
    monkeypatch.setattr(keysequence, "_platform_override", name)
    monkeypatch.setattr(QCoreApplication, "_attributes", set(QCoreApplication._attributes))
    QCoreApplication.setAttribute(Qt.AA_MacDontSwapCtrlAndMeta, not swap)
    instance = object.__new__(backend.SdlPlatform)
    instance._sdl = lib or SimpleNamespace(SDL_GetModState=lambda: 0)
    instance._version = version
    instance._closed = False
    instance._wake_event = 0x8000
    instance._windows = {}
    instance._text_input_rects = {}
    return instance


BINDINGS = [
    ("Copy", ("Ctrl+C", "Ctrl+Ins"), ("Ctrl+C",)),
    ("Paste", ("Ctrl+V", "Shift+Ins"), ("Ctrl+V", "Meta+Y")),
    ("Undo", ("Ctrl+Z", "Alt+Backspace"), ("Ctrl+Z",)),
    ("Redo", ("Ctrl+Y", "Ctrl+Shift+Z", "Alt+Shift+Backspace"), ("Ctrl+Shift+Z",)),
    ("Find", ("Ctrl+F",), ("Ctrl+F",)),
    ("Save", ("Ctrl+S",), ("Ctrl+S",)),
    ("Quit", (), ("Ctrl+Q",)),
    ("Close", ("Ctrl+F4", "Ctrl+W"), ("Ctrl+W", "Ctrl+F4")),
    ("Preferences", (), ("Ctrl+,",)),
    ("MoveToNextWord", ("Ctrl+Right",), ("Alt+Right",)),
    ("SelectAll", ("Ctrl+A",), ("Ctrl+A",)),
    ("Delete", ("Del",), ("Del", "Meta+D")),
    ("Back", ("Alt+Left", "Backspace"), ("Ctrl+[",)),
    ("Forward", ("Alt+Right", "Shift+Backspace"), ("Ctrl+]",)),
    ("NextChild", ("Ctrl+Tab", "Forward", "Ctrl+F6"), ("Ctrl+}", "Forward", "Ctrl+Tab")),
    ("FindNext", ("F3", "Ctrl+G"), ("Ctrl+G",)),
    ("FindPrevious", ("Shift+F3", "Ctrl+Shift+G"), ("Ctrl+Shift+G",)),
]


@pytest.mark.parametrize("name,windows,macos", BINDINGS)
@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_standard_bindings(monkeypatch, name, windows, macos, platform):
    _platform(monkeypatch, platform)
    key = QKeySequence.StandardKey[name]
    expected = windows if platform == "win32" else macos
    actual = QKeySequence.keyBindings(key)
    assert tuple(seq.toString() for seq in actual) == expected
    assert QKeySequence(key) == (actual[0] if actual else QKeySequence())


@pytest.mark.parametrize("swap", [True, False])
@pytest.mark.parametrize("mods,mac,normal", [
    (keymap.KMOD_GUI, Qt.ControlModifier, Qt.MetaModifier),
    (keymap.KMOD_CTRL, Qt.MetaModifier, Qt.ControlModifier),
    (keymap.KMOD_ALT, Qt.AltModifier, Qt.AltModifier),
    (keymap.KMOD_SHIFT | keymap.KMOD_GUI, Qt.ShiftModifier | Qt.ControlModifier,
     Qt.ShiftModifier | Qt.MetaModifier),
    (keymap.KMOD_CTRL | keymap.KMOD_ALT, Qt.MetaModifier | Qt.AltModifier,
     Qt.ControlModifier | Qt.AltModifier),
])
@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_decoded_sdl_modifiers(monkeypatch, swap, mods, mac, normal, platform):
    instance = _platform(monkeypatch, platform, swap)
    event = sdl.SDL_Event(type=sdl.SDL_KEYDOWN)
    event.key.keysym.sym = ord("c")
    event.key.keysym.mod = mods
    decoded = instance._translate(event, {})
    assert decoded.key == Qt.Key_C
    assert decoded.modifiers == (mac if platform == "darwin" and swap else normal)


@pytest.mark.parametrize("swap", [True, False])
@pytest.mark.parametrize("scan,mod,swapped,normal", [
    (224, keymap.KMOD_CTRL, Qt.Key_Meta, Qt.Key_Control),
    (228, keymap.KMOD_CTRL, Qt.Key_Meta, Qt.Key_Control),
    (227, keymap.KMOD_GUI, Qt.Key_Control, Qt.Key_Meta),
    (231, keymap.KMOD_GUI, Qt.Key_Control, Qt.Key_Meta),
])
def test_decoded_mac_modifier_keys(monkeypatch, swap, scan, mod, swapped, normal):
    instance = _platform(monkeypatch, swap=swap)
    event = sdl.SDL_Event(type=sdl.SDL_KEYDOWN)
    event.key.keysym.sym = keymap.SDLK_SCANCODE_MASK | scan
    event.key.keysym.scancode = scan
    event.key.keysym.mod = mod
    assert instance._translate(event, {}).key == (swapped if swap else normal)


@pytest.mark.parametrize("swap", [True, False])
@pytest.mark.parametrize("key,glyph", [("Copy", "⌘C"), ("Redo", "⇧⌘Z"), ("Preferences", "⌘,"),
                                      ("MoveToNextWord", "⌥→"), ("Delete", "⌦"), ("Cancel", "⎋")])
def test_mac_native_shortcut_glyphs(monkeypatch, swap, key, glyph):
    _platform(monkeypatch, swap=swap)
    shortcut = QKeySequence(QKeySequence.StandardKey[key])
    assert shortcut.toString(QKeySequence.NativeText) == glyph
    assert QKeySequence(glyph, QKeySequence.NativeText) == shortcut
    if "⌘" in glyph:
        assert (Qt.ControlModifier if swap else Qt.MetaModifier) & shortcut[0]


def _write_int(pointer, value):
    C.cast(pointer, C.POINTER(C.c_int)).contents.value = value


@pytest.mark.parametrize("platform", ["win32", "darwin"])
@pytest.mark.parametrize("dpr", [1, 1.25, 1.5, 2])
@pytest.mark.parametrize("geometry", [(5, 6, 160, 120), (-96, 24, 240, 156)])
def test_sdl_dpr_keeps_logical_geometry(monkeypatch, platform, dpr, geometry):
    x, y, width, height = geometry

    def output(_, w, h):
        _write_int(w, round(width * dpr))
        _write_int(h, round(height * dpr))
        return 0

    lib = SimpleNamespace(
        SDL_GetWindowPosition=lambda _, a, b: (_write_int(a, x), _write_int(b, y)),
        SDL_GetWindowSize=lambda _, a, b: (_write_int(a, width), _write_int(b, height)),
        SDL_GetRendererOutputSize=output,
    )
    instance = _platform(monkeypatch, platform, lib=lib)
    window = object.__new__(backend.SdlWindow)
    window._lib = lib
    window._window = window._renderer = 1
    window._surface = window._surface_geometry = window._texture = None
    window._reported_dpr = 0.75
    instance._windows[1] = window
    assert window.geometry() == geometry
    assert window.devicePixelRatio() == dpr
    assert (window.backingStore().width(), window.backingStore().height()) == (
        round(width * dpr), round(height * dpr))
    event = sdl.SDL_Event(type=sdl.SDL_WINDOWEVENT)
    event.window.windowID = 1
    event.window.event = sdl.SDL_WINDOWEVENT_DISPLAY_CHANGED
    decoded = instance._translate(event, {})
    assert decoded.kind == WindowEventKind.DPR_CHANGED and decoded.data == (dpr,)
    assert instance._translate(event, {}) is None


@pytest.mark.parametrize("platform", ["win32", "darwin"])
@pytest.mark.parametrize("flipped", [True, False])
@pytest.mark.parametrize("version", [(2, 24, 0), (2, 26, 0), (2, 32, 10)])
@pytest.mark.parametrize("xy,precise", [((0, 1), (0, 0)), ((0, 0), (-0.25, 0.5)), ((-2, 3), (-2, 3))])
def test_decoded_sdl_wheel(monkeypatch, platform, flipped, version, xy, precise):
    lib = SimpleNamespace(SDL_GetMouseState=lambda a, b: (_write_int(a, 6), _write_int(b, 9)),
                          SDL_GetModState=lambda: 0)
    instance = _platform(monkeypatch, platform, lib=lib, version=version)
    event = sdl.SDL_Event(type=sdl.SDL_MOUSEWHEEL)
    event.wheel.x, event.wheel.y = xy
    event.wheel.preciseX, event.wheel.preciseY = precise
    event.wheel.direction = sdl.SDL_MOUSEWHEEL_FLIPPED if flipped else 0
    event.wheel.mouseX, event.wheel.mouseY = 6, 9
    decoded = instance._translate(event, {})
    assert (decoded.x, decoded.y) == (6, 9)
    assert (decoded.dx, decoded.dy) == (precise if any(precise) else xy)
    assert decoded.inverted == flipped
    assert decoded.precise == (any(precise) and precise != xy)


@pytest.mark.parametrize("name", ["win32", "darwin"])
@pytest.mark.parametrize("rect", [(1, 2, 5, 7), (-5, 4, 80, 19), (4, 60, 0, 0)])
def test_ime_rect_uses_focused_window_in_logical_coordinates(monkeypatch, name, rect):
    calls = []
    def set_rect(pointer):
        r = C.cast(pointer, C.POINTER(sdl.SDL_Rect)).contents
        calls.append((r.x, r.y, r.w, r.h))

    lib = SimpleNamespace(SDL_GetKeyboardFocus=lambda: 2, SDL_GetWindowID=lambda handle: handle,
                          SDL_SetTextInputRect=set_rect)
    instance = _platform(monkeypatch, name, lib=lib)
    instance._windows[1] = object()
    instance.setTextInputRect(1, *rect)
    assert calls == []
    event = sdl.SDL_Event(type=sdl.SDL_WINDOWEVENT)
    event.window.windowID = 1
    event.window.event = sdl.SDL_WINDOWEVENT_FOCUS_GAINED
    instance._translate(event, {})
    assert calls == [rect]


@pytest.mark.parametrize("name,selection", [("win32", False), ("darwin", False), ("linux", True)])
@pytest.mark.parametrize("text", ["", "日本語", "😺\nsecond line"])
def test_sdl_clipboard_text_ownership(monkeypatch, name, selection, text):
    stored = C.create_string_buffer(text.encode())
    released, sent = [], []
    lib = SimpleNamespace(SDL_GetClipboardText=lambda: C.addressof(stored),
                          SDL_ClearError=lambda: None, SDL_GetError=lambda: b"",
                          SDL_free=released.append, SDL_SetClipboardText=lambda value: sent.append(value) or 0,
                          SDL_GetPrimarySelectionText=lambda: 0, SDL_SetPrimarySelectionText=lambda _: 0)
    instance = _platform(monkeypatch, name, lib=lib)
    assert instance.supportsPrimarySelection() is selection
    instance.setClipboardText(text)
    assert instance.clipboardText() == text
    assert sent == [text.encode()] and released == [C.addressof(stored)]


@pytest.mark.parametrize("name", ["win32", "darwin", "linux"])
def test_sdl_hints_precede_video_initialization(monkeypatch, name):
    records = []
    _platform(monkeypatch, name)
    lib = SimpleNamespace(
        SDL_SetHintWithPriority=lambda hint, value, priority: records.append((hint, value, priority)),
        SDL_Init=lambda flags: records.append(flags) or 0, SDL_StopTextInput=lambda: None,
        SDL_EventState=lambda *_: None, SDL_RegisterEvents=lambda _: 0x8000, SDL_Quit=lambda: None,
        SDL_PeepEvents=lambda *_: 0,
    )
    monkeypatch.setattr(backend, "load_sdl", lambda: (lib, (2, 32, 10)))
    monkeypatch.setattr(backend.SdlPlatform, "_running", False)
    instance = backend.SdlPlatform()
    try:
        assert records.index((b"SDL_WINDOWS_DPI_AWARENESS", b"permonitorv2", sdl.SDL_HINT_OVERRIDE)) < (
            records.index(sdl.SDL_INIT_VIDEO))
    finally:
        instance.shutdown()


@pytest.mark.parametrize("kind", list(WindowKind))
def test_sdl_window_requests_hidpi(monkeypatch, kind):
    instance = _platform(monkeypatch)
    calls = []
    monkeypatch.setattr(backend, "SdlWindow", lambda *args: calls.append(args) or SimpleNamespace(id=1))
    instance.createWindow(kind, "Test", None, None, 160, 120, WindowFlags(0))
    assert calls[0][-1] & sdl.SDL_WINDOW_ALLOW_HIGHDPI


@pytest.mark.parametrize("platform,target", [
    ("win32", "SDL2.dll"),
    ("linux", "libSDL2-2.0.so.0"),
    ("darwin", "libSDL2-2.0.0.dylib"),
    ("darwin", "libSDL2.dylib"),
    ("darwin", "/opt/homebrew/opt/sdl2-compat/lib/libSDL2.dylib"),
    ("darwin", "/usr/local/opt/sdl2/lib/libSDL2.dylib"),
    ("darwin", "/Applications/Kestrel.app/Contents/Frameworks/SDL2.framework/SDL2"),
    ("darwin", "/Library/Frameworks/SDL2.framework/SDL2"),
])
def test_sdl_loader_search(monkeypatch, platform, target):
    monkeypatch.delenv("KESTRELUI_SDL2_LIBRARY", raising=False)
    monkeypatch.setattr(_lib, "sys", SimpleNamespace(platform=platform,
                                                    executable="/Applications/Kestrel.app/Contents/MacOS/kestrel"))
    monkeypatch.setattr(_lib, "find_library", lambda _: None)

    def version(pointer):
        info = C.cast(pointer, C.POINTER(sdl.SDL_version)).contents
        info.major, info.minor, info.patch = 2, 32, 10

    tried = []

    def load(path):
        path = path.replace("\\", "/")
        tried.append(path)
        if path != target and not path.endswith(target):
            raise OSError("not found")
        return SimpleNamespace(SDL_GetVersion=version, _name=path)

    monkeypatch.setattr(_lib.C, "CDLL", load)
    monkeypatch.setattr(_lib, "bind", lambda lib: lib)
    lib, actual = _lib.load_sdl()
    assert lib._name.endswith(target) and actual == (2, 32, 10)
    assert len(tried) == len(set(tried))


class TypefaceDouble:
    def __init__(self, name, strokes, id_):
        self.name, self.strokes, self.id = name, strokes, id_

    def getFamilyName(self):
        return self.name

    def uniqueID(self):
        return self.id

    def unicharToGlyph(self, point):
        return int(chr(point) in self.strokes)


@pytest.mark.parametrize("platform,ui,emoji,cjk", [
    ("win32", "Segoe UI", "Segoe UI Emoji",
     ("Microsoft YaHei UI", "Microsoft JhengHei UI", "Yu Gothic UI", "Malgun Gothic")),
    ("darwin", "SF Pro Text", "Apple Color Emoji",
     ("PingFang SC", "PingFang TC", "Hiragino Sans", "Apple SD Gothic Neo")),
    ("linux", "Inter", "Noto Color Emoji",
     ("Noto Sans CJK SC", "Noto Sans CJK TC", "Noto Sans CJK JP", "Noto Sans CJK KR")),
])
@pytest.mark.parametrize("region,locale,text", [(0, "zh-CN", "中"), (1, "zh-Hant", "國"),
                                               (2, "ja-JP", "本"), (3, "ko-KR", "한")])
def test_system_font_manager_preferences(monkeypatch, platform, ui, emoji, cjk, region, locale, text):
    monkeypatch.setattr(fonts, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(fonts.FontResolver, "_instance", None)
    faces = {name: TypefaceDouble(name, stroke, number) for number, (name, stroke) in enumerate(
        [(ui, "A"), (cjk[region], text), ("Noto Color Emoji", "😺"),
         ("Segoe UI Emoji", "😺"), ("Apple Color Emoji", "😺")], start=1000000)}
    manager = SimpleNamespace(matchFamilyStyle=lambda family, _: faces.get(family))
    monkeypatch.setattr(fonts.skia, "FontMgr", SimpleNamespace(RefDefault=lambda: manager))
    fonts._has_glyph.cache_clear()
    db, spec = fonts.FontResolver(), fonts.FontSpec()
    try:
        assert db.primary(spec, locale).getFamilyName() == ui
        assert db.forCluster(spec, text, locale).getFamilyName() == cjk[region]
        assert db.forCluster(spec, "😺", locale).getFamilyName() == emoji
    finally:
        fonts._has_glyph.cache_clear()
        db._system_named.cache_clear()
        db._primary.cache_clear()
        db._cluster.cache_clear()


@pytest.mark.parametrize("kind", [WindowKind.POPUP, WindowKind.TOOLTIP])
def test_mac_popup_is_positioned_as_a_regular_window(monkeypatch, kind):
    instance = _platform(monkeypatch, "darwin")
    calls = []
    monkeypatch.setattr(backend, "SdlWindow", lambda *args: calls.append(args) or SimpleNamespace(id=1))
    instance.createWindow(kind, "Test", -80, 100, 160, 120, WindowFlags(0))
    assert calls[0][2:6] == (-80, 100, 160, 120)
    flags = calls[0][-1]
    assert flags & sdl.SDL_WINDOW_BORDERLESS
    assert flags & sdl.SDL_WINDOW_ALWAYS_ON_TOP
    assert not flags & (sdl.SDL_WINDOW_POPUP_MENU | sdl.SDL_WINDOW_TOOLTIP)
