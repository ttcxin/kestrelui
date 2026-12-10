"""Scoped enum access and registered compatibility values."""

import inspect
from enum import IntEnum, IntFlag
import pickle

import pytest

import kestrelui.core
from kestrelui.core import QEvent, Qt


@pytest.mark.parametrize(("name", "value"), [
    ("AlignLeft", 1), ("AlignRight", 2), ("AlignHCenter", 4),
    ("AlignTop", 32), ("AlignBottom", 64), ("AlignVCenter", 128), ("AlignCenter", 132),
    ("Key_Escape", 0x01000000), ("Key_Return", 0x01000004), ("Key_A", 0x41),
    ("ShiftModifier", 0x02000000), ("ControlModifier", 0x04000000),
    ("LeftButton", 1), ("RightButton", 2), ("MiddleButton", 4),
    ("Horizontal", 1), ("Vertical", 2), ("Checked", 2),
    ("Window", 1), ("Dialog", 3), ("Popup", 9), ("Tool", 11), ("ToolTip", 13),
    ("FramelessWindowHint", 0x800),
])
def test_brief_enum_values(name, value):
    assert getattr(Qt, name) == value


def test_flat_aliases_are_the_scoped_members():
    assert Qt.AlignLeft is Qt.AlignmentFlag.AlignLeft
    assert Qt.AlignLeading is Qt.AlignLeft
    assert Qt.Key_Escape is Qt.Key.Key_Escape


def test_flag_combinations_keep_enum_type():
    result = Qt.AlignLeft | Qt.AlignTop
    assert isinstance(result, Qt.AlignmentFlag)
    assert result == 33
    assert Qt.Window | Qt.FramelessWindowHint == 0x801


def test_compatibility_enum_classes_are_integer_enum_types():
    enums = (
        "AlignmentFlag Orientation KeyboardModifier MouseButton Key CursorShape FocusPolicy FocusReason "
        "WindowType WindowState WidgetAttribute ConnectionType GlobalColor PenStyle PenCapStyle PenJoinStyle "
        "BrushStyle TextFlag TextElideMode ScrollBarPolicy CheckState ItemDataRole ItemFlag SortOrder MatchFlag "
        "CaseSensitivity LayoutDirection AspectRatioMode TransformationMode ContextMenuPolicy ToolButtonStyle "
        "TimerType FillRule SizeMode ArrowType Corner DockWidgetArea ToolBarArea TextFormat TextInteractionFlag "
        "WindowModality ShortcutContext InputMethodQuery ApplicationAttribute Edge ClipOperation"
    )
    for name in enums.split():
        assert issubclass(getattr(Qt, name), (IntEnum, IntFlag))


def test_all_function_keys_are_present():
    assert [getattr(Qt, f"Key_F{number}") for number in range(1, 36)] == list(range(0x01000030, 0x01000053))


def test_digit_and_letter_key_values_are_ascii():
    for name in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        assert getattr(Qt, f"Key_{name}") == ord(name)


def test_enum_is_pickleable_by_qualified_name():
    assert pickle.loads(pickle.dumps(Qt.AlignLeft)) is Qt.AlignLeft


@pytest.mark.parametrize(("name", "value"), [
    ("MouseButtonPress", 2), ("MouseButtonRelease", 3), ("MouseButtonDblClick", 4),
    ("MouseMove", 5), ("KeyPress", 6), ("KeyRelease", 7), ("FocusIn", 8), ("FocusOut", 9),
    ("Enter", 10), ("Leave", 11), ("Paint", 12), ("Move", 13), ("Resize", 14),
    ("Show", 17), ("Hide", 18), ("Close", 19), ("Wheel", 31), ("UpdateRequest", 77),
    ("DeferredDelete", 52), ("MetaCall", 43), ("Timer", 1), ("ChildAdded", 68),
    ("ChildRemoved", 71), ("DynamicPropertyChange", 170), ("InputMethod", 83),
    ("User", 1000), ("MaxUser", 65535),
])
def test_brief_event_type_numbers(name, value):
    assert getattr(QEvent.Type, name) == value
    assert getattr(QEvent, name) is getattr(QEvent.Type, name)


def test_wildcard_exports_are_documented():
    exported = {}
    exec("from kestrelui.core import *", exported)
    for name in kestrelui.core.__all__:
        assert exported[name] is getattr(kestrelui.core, name)
        assert inspect.getdoc(exported[name])


def test_modifier_and_mouse_event_enums():
    from kestrelui.core import Qt
    assert Qt.CTRL == Qt.Modifier.CTRL == Qt.ControlModifier
    assert int(Qt.SHIFT | Qt.Key_A) == 0x02000041
    assert Qt.UNICODE_ACCEL == 0 and Qt.MODIFIER_MASK == -0x02000000
    assert Qt.MouseEventSynthesizedByApplication == 3
    assert Qt.MouseEventCreatedDoubleClick == 1
    assert (Qt.NoScrollPhase, Qt.ScrollBegin, Qt.ScrollUpdate, Qt.ScrollEnd, Qt.ScrollMomentum) == (0, 1, 2, 3, 4)


def test_qflags_aliases():
    from kestrelui.core import Qt
    assert Qt.Alignment is Qt.AlignmentFlag
    assert Qt.Alignment(Qt.AlignLeft | Qt.AlignTop) == 33
    assert Qt.KeyboardModifiers(0) == Qt.NoModifier
    assert Qt.WindowFlags is Qt.WindowType and Qt.ItemFlags is Qt.ItemFlag
