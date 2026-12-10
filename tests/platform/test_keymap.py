"""SDL keycodes and their Qt integer equivalents."""

import pytest

from kestrelui.platform.sdl2.keymap import map_key, map_modifiers


_MASK = 0x40000000
_SPECIAL = [
    (70, 0x01000009), (71, 0x01000026), (72, 0x01000008), (73, 0x01000006),
    (74, 0x01000010), (75, 0x01000016), (76, 0x01000007), (77, 0x01000011),
    (78, 0x01000017), (79, 0x01000014), (80, 0x01000012), (81, 0x01000015),
    (82, 0x01000013), (83, 0x01000025), (57, 0x01000024), (101, 0x01000055),
    (118, 0x01000055), (224, 0x01000021), (225, 0x01000020), (226, 0x01000023),
    (227, 0x01000022), (228, 0x01000021), (229, 0x01000020), (230, 0x01000023),
    (231, 0x01000022),
    *zip(range(58, 70), range(0x01000030, 0x0100003C)),
    *zip(range(104, 116), range(0x0100003C, 0x01000048)),
]


@pytest.mark.parametrize("scancode,expected", _SPECIAL)
def test_special_keys(scancode, expected):
    assert map_key(_MASK | scancode, 0, 0, macos=False) == (expected, 0)
    assert map_key(0, scancode, 0, macos=False) == (expected, 0)


@pytest.mark.parametrize("character", "abcdefghijklmnopqrstuvwxyz0123456789-=[]\\;',./` !@#$%^&*()_+{}|:\"<>?~")
def test_printable_keys(character):
    assert map_key(ord(character), 0, 0) == (ord(character.upper()), 0)


@pytest.mark.parametrize("scancode,expected", [*zip(range(89, 99), "1234567890"), (84, "/"), (99, ".")])
def test_keypad_characters(scancode, expected):
    assert map_key(_MASK | scancode, scancode, 0x1000) == (ord(expected), 0x20000000)


@pytest.mark.parametrize(
    "keycode,mods,expected",
    [
        (27, 0, (0x01000000, 0)),
        (13, 0, (0x01000004, 0)),
        (8, 0, (0x01000003, 0)),
        (9, 0, (0x01000001, 0)),
        (9, 1, (0x01000002, 0x02000000)),
        (127, 0, (0x01000007, 0)),
        (_MASK | 88, 0, (0x01000005, 0x20000000)),
        (_MASK | 500, 0, (0x01FFFFFF, 0)),
        (0, 0, (0x01FFFFFF, 0)),
    ],
)
def test_control_keys(keycode, mods, expected):
    assert map_key(keycode, 0, mods) == expected


def test_mac_modifier_swap():
    assert map_modifiers(0x0040, macos=True) == 0x10000000
    assert map_modifiers(0x0800, macos=True) == 0x04000000
    assert map_modifiers(0x0101, macos=True) == 0x0A000000
    assert map_key(_MASK | 224, 224, 0x0040, macos=True) == (0x01000022, 0x10000000)
    assert map_key(_MASK | 227, 227, 0x0400, macos=True) == (0x01000021, 0x04000000)
