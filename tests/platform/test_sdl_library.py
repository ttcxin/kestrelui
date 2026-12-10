"""SDL lookup and explicitly stated minimum version."""

import ctypes as C
from types import SimpleNamespace

import pytest

from kestrelui.platform.sdl2 import _lib


def test_library_missing_actionable_message(monkeypatch):
    def unavailable(path):
        raise OSError(f"unavailable: {path}")

    monkeypatch.setenv("KESTRELUI_SDL2_LIBRARY", "custom-sdl")
    monkeypatch.setattr(_lib, "find_library", lambda name: None)
    monkeypatch.setattr(_lib.C, "CDLL", unavailable)
    with pytest.raises(RuntimeError, match=r"Could not load SDL2.*KESTRELUI_SDL2_LIBRARY.*custom-sdl"):
        _lib.load_sdl()


@pytest.mark.parametrize("actual", [(2, 0, 22), (3, 2, 0)])
def test_incompatible_library_version(monkeypatch, actual):
    def get_version(pointer):
        version = C.cast(pointer, C.POINTER(_lib.SDL_version)).contents
        version.major, version.minor, version.patch = actual

    monkeypatch.setenv("KESTRELUI_SDL2_LIBRARY", "custom-sdl")

    def load(path):
        assert path == "custom-sdl"
        return SimpleNamespace(SDL_GetVersion=get_version)

    monkeypatch.setattr(_lib.C, "CDLL", load)
    found = r"\.".join(map(str, actual))
    with pytest.raises(RuntimeError, match=rf"requires SDL 2\.24.*found {found}"):
        _lib.load_sdl()


@pytest.mark.parametrize("frozen", [False, True])
def test_frozen_sdl_prefers_packaged_library(tmp_path, monkeypatch, frozen):
    bundled = tmp_path / "libSDL2.so"
    bundled.touch()
    override = tmp_path / "sdl-override.so"
    seen = []

    def version_at(pointer):
        version = C.cast(pointer, C.POINTER(_lib.SDL_version)).contents
        version.major, version.minor, version.patch = (2, 32, 10)

    def load(path):
        seen.append(path)
        return type("Library", (), {"SDL_GetVersion": staticmethod(version_at)})()

    monkeypatch.setattr(_lib, "_bundled_path", lambda: bundled)
    monkeypatch.setattr(_lib.C, "CDLL", load)
    monkeypatch.setattr(_lib, "bind", lambda library: library)
    monkeypatch.setattr(_lib.sys, "frozen", frozen, raising=False)
    monkeypatch.setenv("KESTRELUI_SDL2_LIBRARY", str(override))

    assert _lib.load_sdl()[1] == (2, 32, 10)
    assert seen == [str(bundled if frozen else override)]
