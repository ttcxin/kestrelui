"""Compatibility enums with both scoped and flat member access."""

from enum import EnumType, IntEnum, IntFlag
import re

from ._signedflag import _SignedFlag


_RICH_TEXT = re.compile(
    r"<\s*(?:(?:b|i|u|s|br|p|span|font|a|html|body)(?=[\s/>])[^<>]*>|!doctype\s+html\s*>)",
    re.IGNORECASE,
)


class Qt:
    """Namespace for enums shared across KestrelUI layers."""

    @staticmethod
    def mightBeRichText(text):
        """Return whether the text contains markup recognized by KestrelUI."""
        return _RICH_TEXT.search(text) is not None or "&lt;" in text


class _IdempotentEnumType(EnumType):
    def __setattr__(cls, name, value):
        # QtPy installs these two legacy aliases on the Qt 6 binding.
        if name in cls.__members__ and cls.__members__[name] is value:
            return
        super().__setattr__(name, value)


class _AliasIntEnum(IntEnum, metaclass=_IdempotentEnumType):
    pass


class _AliasIntFlag(IntFlag, metaclass=_IdempotentEnumType):
    pass


def _install(name, members, *, flags=False):
    """Publish one enum and expose its members on the namespace."""
    base = IntEnum
    if flags:
        base = _SignedFlag if any(value < 0 for value in members.values()) else IntFlag
    if name == "ItemDataRole":
        base = _AliasIntEnum
    if name == "MouseButton":
        base = _AliasIntFlag
    enum = base(name, members, module=__name__, qualname=f"Qt.{name}")
    enum.__doc__ = f"Values for {name}."
    setattr(Qt, name, enum)
    for member_name, value in enum.__members__.items():
        setattr(Qt, member_name, value)
    return enum


def _enum(name, members, start=0):
    _install(name, _enumerate_names(members, start))


def _enumerate_names(names, start=0):
    """Map whitespace-separated member names to successive integers."""
    return {name: value for value, name in enumerate(names.split(), start)}


def _flags(name, **members):
    _install(name, members, flags=True)


_flags("AlignmentFlag", AlignLeft=1, AlignLeading=1, AlignRight=2, AlignTrailing=2,
       AlignHCenter=4, AlignJustify=8, AlignAbsolute=16, AlignHorizontal_Mask=31,
       AlignTop=32, AlignBottom=64, AlignVCenter=128, AlignBaseline=256,
       AlignVertical_Mask=480, AlignCenter=132)
_install("Orientation", {"Horizontal": 1, "Vertical": 2}, flags=True)
_flags("KeyboardModifier", NoModifier=0, ShiftModifier=0x02000000,
       ControlModifier=0x04000000, AltModifier=0x08000000, MetaModifier=0x10000000,
       KeypadModifier=0x20000000, GroupSwitchModifier=0x40000000, KeyboardModifierMask=-33554432)
_mouse_buttons = dict(NoButton=0, LeftButton=1, RightButton=2, MiddleButton=4,
                      MidButton=4, BackButton=8, XButton1=8, ForwardButton=16,
                      XButton2=16, TaskButton=32)
_mouse_buttons.update({f"ExtraButton{i}": 1 << (i + 2) for i in range(1, 25)})
_mouse_buttons.update(AllButtons=0x07FFFFFF, MaxMouseButton=0x04000000, MouseButtonMask=0xFFFFFFFF)
_install("MouseButton", _mouse_buttons, flags=True)

_keys = _enumerate_names("Escape Tab Backtab Backspace Return Enter Insert Delete Pause Print SysReq Clear", 0x01000000)
_keys.update(_enumerate_names("Home End Left Up Right Down PageUp PageDown", 0x01000010))
_keys.update(_enumerate_names("Shift Control Meta Alt CapsLock NumLock ScrollLock", 0x01000020))
_keys.update({f"F{i}": 0x0100002F + i for i in range(1, 36)})
_keys.update(Super_L=0x01000053, Super_R=0x01000054, Menu=0x01000055,
             Hyper_L=0x01000056, Hyper_R=0x01000057, Help=0x01000058,
             Direction_L=0x01000059, Direction_R=0x01000060)
_keys.update(_enumerate_names("""
    Space Exclam QuoteDbl NumberSign Dollar Percent Ampersand Apostrophe
    ParenLeft ParenRight Asterisk Plus Comma Minus Period Slash
    0 1 2 3 4 5 6 7 8 9 Colon Semicolon Less Equal Greater Question At
    A B C D E F G H I J K L M N O P Q R S T U V W X Y Z
    BracketLeft Backslash BracketRight AsciiCircum Underscore QuoteLeft
    """, 0x20))
_keys.update(_enumerate_names("BraceLeft Bar BraceRight AsciiTilde", 0x7B))
_keys.update(Any=0x20, nobreakspace=0xA0, yen=0xA5, sterling=0xA3,
             EuroSign=0x20AC, AltGr=0x01001103, Multi_key=0x01001120,
             Back=0x01000061, Forward=0x01000062, Stop=0x01000063, Refresh=0x01000064,
             VolumeDown=0x01000070, VolumeMute=0x01000071, VolumeUp=0x01000072,
             BassBoost=0x01000073, BassUp=0x01000074, BassDown=0x01000075,
             TrebleUp=0x01000076, TrebleDown=0x01000077,
             MediaPlay=0x01000080, MediaStop=0x01000081, MediaPrevious=0x01000082,
             MediaNext=0x01000083, MediaRecord=0x01000084, MediaPause=0x01000085,
             MediaTogglePlayPause=0x01000086, HomePage=0x01000090, Favorites=0x01000091,
             Search=0x01000092, Standby=0x01000093, OpenUrl=0x01000094,
             LaunchMail=0x010000A0, LaunchMedia=0x010000A1,
             MonBrightnessUp=0x010000B2, MonBrightnessDown=0x010000B3,
             PowerOff=0x010000B7, WakeUp=0x010000B8, Eject=0x010000B9,
             Copy=0x010000CF, Cut=0x010000D0, Paste=0x010000E2,
             Select=0x01010000, Cancel=0x01020001,
             Execute=0x01020003, Sleep=0x01020004, Play=0x01020005,
             Zoom=0x01020006, unknown=0x01FFFFFF)
_keys.update({
    'AE': 0xc6, 'Aacute': 0xc1, 'Acircumflex': 0xc2, 'AddFavorite': 0x10000c0, 'Adiaeresis':
    0xc4, 'Agrave': 0xc0, 'ApplicationLeft': 0x10000c7, 'ApplicationRight': 0x10000c8, 'Aring':
    0xc5, 'Atilde': 0xc3, 'AudioCycleTrack': 0x1000106, 'AudioForward': 0x1000102,
    'AudioRandomPlay': 0x1000104, 'AudioRepeat': 0x1000103, 'AudioRewind': 0x10000c5, 'Away':
    0x10000f8, 'BackForward': 0x10000c6, 'Battery': 0x10000fe, 'Blue': 0x1000117, 'Bluetooth':
    0x10000ff, 'Book': 0x10000c9, 'BrightnessAdjust': 0x10000c2, 'CD': 0x10000ca, 'Calculator':
    0x10000cb, 'Calendar': 0x10000e4, 'Call': 0x1100004, 'Camera': 0x1100020, 'CameraFocus':
    0x1100021, 'Ccedilla': 0xc7, 'ChannelDown': 0x1000119, 'ChannelUp': 0x1000118, 'ClearGrab':
    0x10000cd, 'Close': 0x10000ce, 'Codeinput': 0x1001137, 'Community': 0x10000c4, 'Context1':
    0x1100000, 'Context2': 0x1100001, 'Context3': 0x1100002, 'Context4': 0x1100003,
    'ContrastAdjust': 0x100010d, 'DOS': 0x10000d2, 'Dead_A': 0x1001281, 'Dead_Abovecomma':
    0x1001264, 'Dead_Abovedot': 0x1001256, 'Dead_Abovereversedcomma': 0x1001265,
    'Dead_Abovering': 0x1001258, 'Dead_Aboveverticalline': 0x1001291, 'Dead_Acute': 0x1001251,
    'Dead_Belowbreve': 0x100126b, 'Dead_Belowcircumflex': 0x1001269, 'Dead_Belowcomma':
    0x100126e, 'Dead_Belowdiaeresis': 0x100126c, 'Dead_Belowdot': 0x1001260, 'Dead_Belowmacron':
    0x1001268, 'Dead_Belowring': 0x1001267, 'Dead_Belowtilde': 0x100126a,
    'Dead_Belowverticalline': 0x1001292, 'Dead_Breve': 0x1001255, 'Dead_Capital_Schwa':
    0x100128b, 'Dead_Caron': 0x100125a, 'Dead_Cedilla': 0x100125b, 'Dead_Circumflex': 0x1001252,
    'Dead_Currency': 0x100126f, 'Dead_Diaeresis': 0x1001257, 'Dead_Doubleacute': 0x1001259,
    'Dead_Doublegrave': 0x1001266, 'Dead_E': 0x1001283, 'Dead_Grave': 0x1001250, 'Dead_Greek':
    0x100128c, 'Dead_Hook': 0x1001261, 'Dead_Horn': 0x1001262, 'Dead_I': 0x1001285,
    'Dead_Invertedbreve': 0x100126d, 'Dead_Iota': 0x100125d, 'Dead_Longsolidusoverlay':
    0x1001293, 'Dead_Lowline': 0x1001290, 'Dead_Macron': 0x1001254, 'Dead_O': 0x1001287,
    'Dead_Ogonek': 0x100125c, 'Dead_Semivoiced_Sound': 0x100125f, 'Dead_Small_Schwa': 0x100128a,
    'Dead_Stroke': 0x1001263, 'Dead_Tilde': 0x1001253, 'Dead_U': 0x1001289, 'Dead_Voiced_Sound':
    0x100125e, 'Dead_a': 0x1001280, 'Dead_e': 0x1001282, 'Dead_i': 0x1001284, 'Dead_o':
    0x1001286, 'Dead_u': 0x1001288, 'Display': 0x10000d1, 'Documents': 0x10000d3, 'ETH': 0xd0,
    'Eacute': 0xc9, 'Ecircumflex': 0xca, 'Ediaeresis': 0xcb, 'Egrave': 0xc8, 'Eisu_Shift':
    0x100112f, 'Eisu_toggle': 0x1001130, 'Excel': 0x10000d4, 'Exit': 0x102000a, 'Explorer':
    0x10000d5, 'Finance': 0x10000c3, 'Find': 0x1000122, 'Flip': 0x1100006, 'Game': 0x10000d6,
    'Go': 0x10000d7, 'Green': 0x1000115, 'Guide': 0x100011a, 'Hangul': 0x1001131,
    'Hangul_Banja': 0x1001139, 'Hangul_End': 0x1001133, 'Hangul_Hanja': 0x1001134,
    'Hangul_Jamo': 0x1001135, 'Hangul_Jeonja': 0x1001138, 'Hangul_PostHanja': 0x100113b,
    'Hangul_PreHanja': 0x100113a, 'Hangul_Romaja': 0x1001136, 'Hangul_Special': 0x100113f,
    'Hangul_Start': 0x1001132, 'Hangup': 0x1100005, 'Hankaku': 0x1001129, 'Henkan': 0x1001123,
    'Hibernate': 0x1000108, 'Hiragana': 0x1001125, 'Hiragana_Katakana': 0x1001127, 'History':
    0x10000bf, 'HotLinks': 0x10000c1, 'Iacute': 0xcd, 'Icircumflex': 0xce, 'Idiaeresis': 0xcf,
    'Igrave': 0xcc, 'Info': 0x100011b, 'Kana_Lock': 0x100112d, 'Kana_Shift': 0x100112e, 'Kanji':
    0x1001121, 'Katakana': 0x1001126, 'KeyboardBrightnessDown': 0x10000b6,
    'KeyboardBrightnessUp': 0x10000b5, 'KeyboardLightOnOff': 0x10000b4, 'LastNumberRedial':
    0x1100009, 'Launch0': 0x10000a2, 'Launch1': 0x10000a3, 'Launch2': 0x10000a4, 'Launch3':
    0x10000a5, 'Launch4': 0x10000a6, 'Launch5': 0x10000a7, 'Launch6': 0x10000a8, 'Launch7':
    0x10000a9, 'Launch8': 0x10000aa, 'Launch9': 0x10000ab, 'LaunchA': 0x10000ac, 'LaunchB':
    0x10000ad, 'LaunchC': 0x10000ae, 'LaunchD': 0x10000af, 'LaunchE': 0x10000b0, 'LaunchF':
    0x10000b1, 'LaunchG': 0x100010e, 'LaunchH': 0x100010f, 'LightBulb': 0x10000bd, 'LogOff':
    0x10000d9, 'MailForward': 0x10000fb, 'Market': 0x10000da, 'Massyo': 0x100112c, 'MediaLast':
    0x100ffff, 'Meeting': 0x10000db, 'Memo': 0x10000bc, 'MenuKB': 0x10000dc, 'MenuPB':
    0x10000dd, 'Messenger': 0x10000f9, 'MicMute': 0x1000113, 'MicVolumeDown': 0x100011e,
    'MicVolumeUp': 0x100011d, 'Mode_switch': 0x100117e, 'Muhenkan': 0x1001122,
    'MultipleCandidate': 0x100113d, 'Music': 0x10000fd, 'MySites': 0x10000de, 'New': 0x1000120,
    'News': 0x10000df, 'No': 0x1010002, 'Ntilde': 0xd1, 'Oacute': 0xd3, 'Ocircumflex': 0xd4,
    'Odiaeresis': 0xd6, 'OfficeHome': 0x10000e0, 'Ograve': 0xd2, 'Ooblique': 0xd8, 'Open':
    0x1000121, 'Option': 0x10000e1, 'Otilde': 0xd5, 'Phone': 0x10000e3, 'Pictures': 0x10000fc,
    'PowerDown': 0x100010b, 'PreviousCandidate': 0x100113e, 'Printer': 0x1020002, 'Red':
    0x1000114, 'Redo': 0x1000124, 'Reload': 0x10000e6, 'Reply': 0x10000e5, 'Romaji': 0x1001124,
    'RotateWindows': 0x10000e7, 'RotationKB': 0x10000e9, 'RotationPB': 0x10000e8, 'Save':
    0x10000ea, 'ScreenSaver': 0x10000ba, 'Send': 0x10000eb, 'Settings': 0x100011c, 'Shop':
    0x10000be, 'SingleCandidate': 0x100113c, 'Spell': 0x10000ec, 'SplitScreen': 0x10000ed,
    'Subtitle': 0x1000105, 'Support': 0x10000ee, 'Suspend': 0x100010c, 'THORN': 0xde,
    'TaskPane': 0x10000ef, 'Terminal': 0x10000f0, 'Time': 0x1000107, 'ToDoList': 0x10000cc,
    'ToggleCallHangup': 0x1100007, 'Tools': 0x10000f1, 'TopMenu': 0x100010a, 'TouchpadOff':
    0x1000112, 'TouchpadOn': 0x1000111, 'TouchpadToggle': 0x1000110, 'Touroku': 0x100112b,
    'Travel': 0x10000f2, 'UWB': 0x1000101, 'Uacute': 0xda, 'Ucircumflex': 0xdb, 'Udiaeresis':
    0xdc, 'Ugrave': 0xd9, 'Undo': 0x1000123, 'Video': 0x10000f3, 'View': 0x1000109, 'VoiceDial':
    0x1100008, 'WLAN': 0x1000100, 'WWW': 0x10000bb, 'WebCam': 0x10000fa, 'Word': 0x10000f4,
    'Xfer': 0x10000f5, 'Yacute': 0xdd, 'Yellow': 0x1000116, 'Yes': 0x1010001, 'Zenkaku':
    0x1001128, 'Zenkaku_Hankaku': 0x100112a, 'ZoomIn': 0x10000f6, 'ZoomOut': 0x10000f7, 'acute':
    0xb4, 'brokenbar': 0xa6, 'cedilla': 0xb8, 'cent': 0xa2, 'copyright': 0xa9, 'currency': 0xa4,
    'degree': 0xb0, 'diaeresis': 0xa8, 'division': 0xf7, 'exclamdown': 0xa1, 'guillemotleft':
    0xab, 'guillemotright': 0xbb, 'hyphen': 0xad, 'iTouch': 0x10000d8, 'macron': 0xaf,
    'masculine': 0xba, 'mu': 0xb5, 'multiply': 0xd7, 'notsign': 0xac, 'onehalf': 0xbd,
    'onequarter': 0xbc, 'onesuperior': 0xb9, 'ordfeminine': 0xaa, 'paragraph': 0xb6,
    'periodcentered': 0xb7, 'plusminus': 0xb1, 'questiondown': 0xbf, 'registered': 0xae,
    'section': 0xa7, 'ssharp': 0xdf, 'threequarters': 0xbe, 'threesuperior': 0xb3,
    'twosuperior': 0xb2, 'ydiaeresis': 0xff,
})
_install("Key", {f"Key_{name}": value for name, value in _keys.items()})

_cursor_shapes = _enumerate_names("""
    ArrowCursor UpArrowCursor CrossCursor WaitCursor IBeamCursor SizeVerCursor
    SizeHorCursor SizeBDiagCursor SizeFDiagCursor SizeAllCursor BlankCursor
    SplitVCursor SplitHCursor PointingHandCursor ForbiddenCursor WhatsThisCursor
    BusyCursor OpenHandCursor ClosedHandCursor DragCopyCursor DragMoveCursor DragLinkCursor
    """)
_cursor_shapes.update(LastCursor=21, BitmapCursor=24, CustomCursor=25)
_install("CursorShape", _cursor_shapes)
_install("TabFocusBehavior", dict(NoTabFocus=0, TabFocusTextControls=1,
                                  TabFocusListControls=2, TabFocusAllControls=255))
_enum("ColorScheme", "Unknown Light Dark")
_install("FocusPolicy", dict(NoFocus=0, TabFocus=1, ClickFocus=2, StrongFocus=11, WheelFocus=15))
_enum("FocusReason", """
      MouseFocusReason TabFocusReason BacktabFocusReason ActiveWindowFocusReason
      PopupFocusReason ShortcutFocusReason MenuBarFocusReason OtherFocusReason NoFocusReason
      """)
_flags("WindowType", Widget=0, Window=1, Dialog=3, Sheet=5, Drawer=7, Popup=9,
       Tool=11, ToolTip=13, SplashScreen=15, Desktop=17, SubWindow=18,
       ForeignWindow=33, CoverWindow=65, WindowType_Mask=255,
       MSWindowsFixedSizeDialogHint=0x100, MSWindowsOwnDC=0x200, BypassWindowManagerHint=0x400,
       X11BypassWindowManagerHint=0x400, FramelessWindowHint=0x800, WindowTitleHint=0x1000,
       WindowSystemMenuHint=0x2000, WindowMinimizeButtonHint=0x4000, WindowMaximizeButtonHint=0x8000,
       WindowMinMaxButtonsHint=0xC000, WindowContextHelpButtonHint=0x10000,
       WindowShadeButtonHint=0x20000, WindowStaysOnTopHint=0x40000,
       WindowTransparentForInput=0x80000, WindowOverridesSystemGestures=0x100000,
       WindowDoesNotAcceptFocus=0x200000, MaximizeUsingFullscreenGeometryHint=0x400000,
       CustomizeWindowHint=0x02000000, WindowStaysOnBottomHint=0x04000000,
       WindowCloseButtonHint=0x08000000, MacWindowToolBarButtonHint=0x10000000,
       BypassGraphicsProxyWidget=0x20000000, NoDropShadowWindowHint=0x40000000,
       WindowFullscreenButtonHint=-2147483648)
_flags("WindowState", WindowNoState=0, WindowMinimized=1, WindowMaximized=2,
       WindowFullScreen=4, WindowActive=8)
_install("WidgetAttribute", dict(
    WA_Disabled=0, WA_SetPalette=36, WA_SetFont=37, WA_SetCursor=38,
    WA_NoMouseReplay=54, WA_QuitOnClose=76, WA_KeyCompression=33,
    WA_PendingMoveEvent=34, WA_PendingResizeEvent=35, WA_ShowWithoutActivating=98,
    WA_WState_Visible=15, WA_WState_Hidden=16, WA_WState_ExplicitShowHide=69,
    WA_DontShowOnScreen=103, WA_UnderMouse=1, WA_MouseTracking=2, WA_OpaquePaintEvent=4,
    WA_StaticContents=5, WA_LaidOut=7, WA_PaintOnScreen=8, WA_NoSystemBackground=9,
    WA_UpdatesDisabled=10, WA_Mapped=11, WA_InputMethodEnabled=14, WA_NoChildEventsFromChildren=39,
    WA_NoChildEventsForParent=58, WA_DeleteOnClose=55, WA_RightToLeft=56,
    WA_SetLayoutDirection=57, WA_Hover=74,
    WA_TransparentForMouseEvents=51, WA_NoMousePropagation=73, WA_StyledBackground=93,
    WA_AlwaysShowToolTips=84, WA_MacSmallSize=90, WA_MacMiniSize=91,
    WA_MacNormalSize=89, WA_NativeWindow=100, WA_DontCreateNativeAncestors=101,
    WA_TranslucentBackground=120, WA_AcceptTouchEvents=121, WA_AcceptDrops=78,
    WA_AlwaysStackOnTop=128, WA_AttributeCount=132, WA_ContentsMarginsRespectsSafeArea=130,
    WA_CustomWhatsThis=47, WA_ForceDisabled=32, WA_ForceUpdatesDisabled=59, WA_GrabbedShortcut=50,
    WA_GroupLeader=72, WA_InputMethodTransparent=75, WA_InvalidSize=45, WA_KeyboardFocusChange=77,
    WA_LayoutOnEntireRect=48, WA_LayoutUsesWidgetRect=92, WA_MSWindowsUseDirect3D=94,
    WA_MacAlwaysShowToolWindow=96, WA_MacBrushedMetal=46, WA_MacFrameworkScaled=117,
    WA_MacMetalStyle=46, WA_MacNoClickThrough=12, WA_MacNoShadow=127, WA_MacOpaqueSizeGrip=85,
    WA_MacShowFocusRect=88, WA_MacVariableSize=102, WA_MouseNoMask=71, WA_Moved=43,
    WA_NoX11EventCompression=81, WA_OutsideWSRange=49, WA_PaintUnclipped=52, WA_PendingUpdate=44,
    WA_Resized=42, WA_SetLocale=87, WA_SetStyle=86, WA_SetWindowIcon=53, WA_StyleSheet=97,
    WA_StyleSheetTarget=131, WA_TabletTracking=129, WA_TintedBackground=82,
    WA_TouchPadAcceptSingleTouchEvents=123, WA_WState_CompressKeys=61, WA_WState_ConfigPending=64,
    WA_WState_Created=60, WA_WState_InPaintEvent=62, WA_WState_OwnSizePolicy=68,
    WA_WState_Polished=66, WA_WState_Reparented=63, WA_WindowModified=41, WA_WindowPropagation=80,
    WA_X11DoNotAcceptFocus=126, WA_X11NetWmWindowTypeCombo=115, WA_X11NetWmWindowTypeDND=116,
    WA_X11NetWmWindowTypeDesktop=104, WA_X11NetWmWindowTypeDialog=110,
    WA_X11NetWmWindowTypeDock=105, WA_X11NetWmWindowTypeDropDownMenu=111,
    WA_X11NetWmWindowTypeMenu=107, WA_X11NetWmWindowTypeNotification=114,
    WA_X11NetWmWindowTypePopupMenu=112, WA_X11NetWmWindowTypeSplash=109,
    WA_X11NetWmWindowTypeToolBar=106, WA_X11NetWmWindowTypeToolTip=113,
    WA_X11NetWmWindowTypeUtility=108, WA_X11OpenGLOverlay=83))
_flags("ConnectionType", AutoConnection=0, DirectConnection=1, QueuedConnection=2,
       BlockingQueuedConnection=3, UniqueConnection=128)
_enum("GlobalColor", """
      color0 color1 black white darkGray gray lightGray red green blue cyan magenta yellow
      darkRed darkGreen darkBlue darkCyan darkMagenta darkYellow transparent
      """)
_install("PenStyle", dict(NoPen=0, SolidLine=1, DashLine=2, DotLine=3, DashDotLine=4,
                          DashDotDotLine=5, CustomDashLine=6, MPenStyle=15))
_install("PenCapStyle", dict(FlatCap=0, SquareCap=16, RoundCap=32, MPenCapStyle=48))
_install("PenJoinStyle", dict(MiterJoin=0, BevelJoin=64, RoundJoin=128, SvgMiterJoin=256, MPenJoinStyle=448))
_install("BrushStyle", {**_enumerate_names("""
    NoBrush SolidPattern Dense1Pattern Dense2Pattern Dense3Pattern Dense4Pattern Dense5Pattern
    Dense6Pattern Dense7Pattern HorPattern VerPattern CrossPattern BDiagPattern FDiagPattern
    DiagCrossPattern LinearGradientPattern RadialGradientPattern ConicalGradientPattern
    """), "TexturePattern": 24})
_flags("TextFlag", TextSingleLine=0x100, TextDontClip=0x200, TextExpandTabs=0x400,
       TextShowMnemonic=0x800, TextWordWrap=0x1000, TextWrapAnywhere=0x2000,
       TextDontPrint=0x4000, TextIncludeTrailingSpaces=0x08000000, TextHideMnemonic=0x8000,
       TextJustificationForced=0x10000, TextForceLeftToRight=0x20000,
       TextForceRightToLeft=0x40000, TextLongestVariant=0x80000, TextBypassShaping=0x100000)
_enum("TextElideMode", "ElideLeft ElideRight ElideMiddle ElideNone")
_enum("ScrollBarPolicy", "ScrollBarAsNeeded ScrollBarAlwaysOff ScrollBarAlwaysOn")
_enum("CheckState", "Unchecked PartiallyChecked Checked")
_install("ItemDataRole", {
    **_enumerate_names("DisplayRole DecorationRole EditRole ToolTipRole StatusTipRole WhatsThisRole FontRole "
                      "TextAlignmentRole BackgroundRole ForegroundRole CheckStateRole AccessibleTextRole "
                      "AccessibleDescriptionRole SizeHintRole"),
    "BackgroundColorRole": 8, "TextColorRole": 9, "InitialSortOrderRole": 14, "UserRole": 256,
})
_flags("ItemFlag", NoItemFlags=0, ItemIsSelectable=1, ItemIsEditable=2, ItemIsDragEnabled=4,
       ItemIsDropEnabled=8, ItemIsUserCheckable=16, ItemIsEnabled=32, ItemIsAutoTristate=64,
       ItemIsTristate=64, ItemNeverHasChildren=128, ItemIsUserTristate=256)
_enum("ItemSelectionMode", "ContainsItemShape IntersectsItemShape ContainsItemBoundingRect IntersectsItemBoundingRect")
_enum("ItemSelectionOperation", "ReplaceSelection AddToSelection")
_enum("AnchorPoint", "AnchorLeft AnchorHorizontalCenter AnchorRight AnchorTop AnchorVerticalCenter AnchorBottom")
_enum("SizeHint", "MinimumSize PreferredSize MaximumSize MinimumDescent NSizeHints")
_enum("CoordinateSystem", "DeviceCoordinates LogicalCoordinates")
_enum("SortOrder", "AscendingOrder DescendingOrder")
_flags("DropAction", IgnoreAction=0, CopyAction=1, MoveAction=2, LinkAction=4,
       ActionMask=255, TargetMoveAction=32770)
_flags("MatchFlag", MatchExactly=0, MatchContains=1, MatchStartsWith=2, MatchEndsWith=3,
       MatchRegExp=4, MatchWildcard=5, MatchFixedString=8, MatchRegularExpression=9,
       MatchCaseSensitive=16, MatchWrap=32, MatchRecursive=64)
Qt.ItemFlags = Qt.ItemFlag
Qt.MatchFlags = Qt.MatchFlag
Qt.DropActions = Qt.DropAction
_enum("CaseSensitivity", "CaseInsensitive CaseSensitive")
_enum("LayoutDirection", "LeftToRight RightToLeft LayoutDirectionAuto")
_enum("AspectRatioMode", "IgnoreAspectRatio KeepAspectRatio KeepAspectRatioByExpanding")
_enum("TransformationMode", "FastTransformation SmoothTransformation")
_enum("ContextMenuPolicy", "NoContextMenu DefaultContextMenu ActionsContextMenu CustomContextMenu PreventContextMenu")
_enum("ToolButtonStyle", "ToolButtonIconOnly ToolButtonTextOnly ToolButtonTextBesideIcon ToolButtonTextUnderIcon ToolButtonFollowStyle")
_enum("TimerType", "PreciseTimer CoarseTimer VeryCoarseTimer")
_enum("FillRule", "OddEvenFill WindingFill")
_enum("SizeMode", "AbsoluteSize RelativeSize")
_enum("ArrowType", "NoArrow UpArrow DownArrow LeftArrow RightArrow")
_enum("Corner", "TopLeftCorner TopRightCorner BottomLeftCorner BottomRightCorner")
_flags("DockWidgetArea", NoDockWidgetArea=0, LeftDockWidgetArea=1, RightDockWidgetArea=2,
       TopDockWidgetArea=4, BottomDockWidgetArea=8, DockWidgetArea_Mask=15, AllDockWidgetAreas=15)
_flags("ToolBarArea", NoToolBarArea=0, LeftToolBarArea=1, RightToolBarArea=2,
       TopToolBarArea=4, BottomToolBarArea=8, ToolBarArea_Mask=15, AllToolBarAreas=15)
_enum("TextFormat", "PlainText RichText AutoText MarkdownText")
_flags("TextInteractionFlag", NoTextInteraction=0, TextSelectableByMouse=1,
       TextSelectableByKeyboard=2, LinksAccessibleByMouse=4, LinksAccessibleByKeyboard=8,
       TextEditable=16, TextEditorInteraction=19, TextBrowserInteraction=13)
_enum("WindowModality", "NonModal WindowModal ApplicationModal")
_enum("ShortcutContext", "WidgetShortcut WindowShortcut ApplicationShortcut WidgetWithChildrenShortcut")
_enum("CursorMoveStyle", "LogicalMoveStyle VisualMoveStyle")
_enum("HitTestAccuracy", "ExactHit FuzzyHit")
_flags("InputMethodHint", ImhNone=0, ImhHiddenText=1, ImhSensitiveData=2,
       ImhNoAutoUppercase=4, ImhPreferNumbers=8, ImhPreferUppercase=16,
       ImhPreferLowercase=32, ImhNoPredictiveText=64, ImhDate=128, ImhTime=256,
       ImhPreferLatin=512, ImhMultiLine=1024, ImhNoEditMenu=2048,
       ImhNoTextHandles=4096, ImhDigitsOnly=65536, ImhFormattedNumbersOnly=131072,
       ImhUppercaseOnly=262144, ImhLowercaseOnly=524288, ImhDialableCharactersOnly=1048576,
       ImhEmailCharactersOnly=2097152, ImhUrlCharactersOnly=4194304, ImhLatinOnly=8388608,
       ImhExclusiveInputMask=-65536)
_flags("InputMethodQuery", ImEnabled=1, ImCursorRectangle=2, ImMicroFocus=2, ImFont=4,
       ImCursorPosition=8, ImSurroundingText=16, ImCurrentSelection=32, ImMaximumTextLength=64,
       ImAnchorPosition=128, ImHints=256, ImPreferredLanguage=512, ImAbsolutePosition=1024,
       ImTextBeforeCursor=2048, ImTextAfterCursor=4096, ImEnterKeyType=8192,
       ImAnchorRectangle=16384, ImInputItemClipRectangle=32768,
       ImQueryInput=16570, ImPlatformData=-2147483648, ImQueryAll=-1)
_install("ApplicationAttribute", dict(
    AA_ImmediateWidgetCreation=0, AA_MSWindowsUseDirect3DByDefault=1, AA_DontShowIconsInMenus=2,
    AA_NativeWindows=3, AA_DontCreateNativeWidgetSiblings=4, AA_PluginApplication=5,
    AA_DontUseNativeMenuBar=6, AA_MacDontSwapCtrlAndMeta=7, AA_Use96Dpi=8,
    AA_SynthesizeTouchForUnhandledMouseEvents=11, AA_SynthesizeMouseForUnhandledTouchEvents=12,
    AA_UseHighDpiPixmaps=13, AA_ForceRasterWidgets=14, AA_UseDesktopOpenGL=15,
    AA_UseOpenGLES=16, AA_UseSoftwareOpenGL=17, AA_ShareOpenGLContexts=18,
    AA_SetPalette=19, AA_EnableHighDpiScaling=20, AA_DisableHighDpiScaling=21,
    AA_UseStyleSheetPropagationInWidgetStyles=22, AA_DontUseNativeDialogs=23,
    AA_CompressHighFrequencyEvents=25, AA_DontCheckOpenGLContextThreadAffinity=26,
    AA_DisableShaderDiskCache=27, AA_DontShowShortcutsInContextMenus=28,
    AA_CompressTabletEvents=29, AA_DisableWindowContextHelpButton=30,
    AA_DisableNativeVirtualKeyboard=9, AA_DisableSessionManager=31, AA_MacPluginApplication=5,
    AA_SynthesizeMouseForUnhandledTabletEvents=24, AA_X11InitThreads=10))
_enum("HighDpiScaleFactorRoundingPolicy", "Round Ceil Floor RoundPreferFloor PassThrough", start=1)
_flags("ImageConversionFlag", AutoColor=0, ColorOnly=3, MonoOnly=2,
       DiffuseDither=0, OrderedDither=0x10, ThresholdDither=0x20,
       ThresholdAlphaDither=0, OrderedAlphaDither=4, DiffuseAlphaDither=8,
       PreferDither=0x40, AvoidDither=0x80, AutoDither=0,
       NoOpaqueDetection=0x100, NoFormatConversion=0x200)
Qt.ImageConversionFlags = Qt.ImageConversionFlag
_flags("Edge", TopEdge=1, LeftEdge=2, RightEdge=4, BottomEdge=8)
_enum("ClipOperation", "NoClip ReplaceClip IntersectClip")
_enum("MaskMode", "MaskInColor MaskOutColor")
_flags("FindChildOption", FindDirectChildrenOnly=0, FindChildrenRecursively=1)
_install("EventPriority", dict(HighEventPriority=1, NormalEventPriority=0, LowEventPriority=-1))
_install("Modifier", dict(META=0x10000000, SHIFT=0x02000000, CTRL=0x04000000, ALT=0x08000000,
                          MODIFIER_MASK=-33554432, UNICODE_ACCEL=0), flags=True)
_flags("TouchPointState", TouchPointPressed=1, TouchPointMoved=2,
       TouchPointStationary=4, TouchPointReleased=8)
_enum("GestureState", "NoGesture GestureStarted GestureUpdated GestureFinished GestureCanceled")
_install("GestureType", dict(TapGesture=1, TapAndHoldGesture=2, PanGesture=3,
                            PinchGesture=4, SwipeGesture=5, CustomGesture=0x100, LastGestureType=0xffffffff))
def _custom_gesture_type(cls, value):
    if 0x100 < value < 0xffffffff:
        member = int.__new__(cls, value)
        member._name_, member._value_ = None, value
        return member
    return None


Qt.GestureType._missing_ = classmethod(_custom_gesture_type)
_flags("GestureFlag", DontStartGestureOnChildren=1, ReceivePartialGestures=2,
       IgnoredGesturesPropagateToParent=4)
_enum("MouseEventSource", "MouseEventNotSynthesized MouseEventSynthesizedBySystem "
      "MouseEventSynthesizedByQt MouseEventSynthesizedByApplication")
_flags("MouseEventFlag", MouseEventCreatedDoubleClick=1, MouseEventFlagMask=0xFF)
_enum("ScrollPhase", "NoScrollPhase ScrollBegin ScrollUpdate ScrollEnd ScrollMomentum")
_enum("Axis", "XAxis YAxis ZAxis")
_enum("BGMode", "TransparentMode OpaqueMode")

_flags("ApplicationState", ApplicationSuspended=0, ApplicationHidden=1,
       ApplicationInactive=2, ApplicationActive=4)
_enum("UIEffect", "UI_General UI_AnimateMenu UI_FadeMenu UI_AnimateCombo "
      "UI_AnimateTooltip UI_FadeTooltip UI_AnimateToolBox")

# PyQt5 exposes a QFlags type next to each flag enum (e.g. ``Qt.Alignment(Qt.AlignLeft)``).
# In KestrelUI the IntFlag enum already combines, so the QFlags names are aliases of it.
for _flags_name, _enum_name in {
    "Alignment": "AlignmentFlag", "ApplicationStates": "ApplicationState", "DockWidgetAreas": "DockWidgetArea",
    "Edges": "Edge", "FindChildOptions": "FindChildOption", "InputMethodQueries": "InputMethodQuery",
    "ItemFlags": "ItemFlag", "KeyboardModifiers": "KeyboardModifier", "MatchFlags": "MatchFlag",
    "TouchPointStates": "TouchPointState", "GestureFlags": "GestureFlag",
    "MouseButtons": "MouseButton", "MouseEventFlags": "MouseEventFlag", "Orientations": "Orientation",
    "TextInteractionFlags": "TextInteractionFlag", "ToolBarAreas": "ToolBarArea", "WindowStates": "WindowState",
    "WindowFlags": "WindowType",
}.items():
    if hasattr(Qt, _enum_name) and not hasattr(Qt, _flags_name):
        setattr(Qt, _flags_name, getattr(Qt, _enum_name))
del _flags_name, _enum_name

_enum("TimeSpec", "LocalTime UTC OffsetFromUTC TimeZone")
_install("DateFormat", dict(TextDate=0, ISODate=1, SystemLocaleDate=2, LocalDate=2,
                           LocaleDate=3, SystemLocaleShortDate=4, SystemLocaleLongDate=5,
                           DefaultLocaleShortDate=6, DefaultLocaleLongDate=7,
                           RFC2822Date=8, ISODateWithMs=9))
_enum("DayOfWeek", "Monday Tuesday Wednesday Thursday Friday Saturday Sunday", start=1)

_enum("NativeGestureType", "BeginNativeGesture EndNativeGesture PanNativeGesture "
      "ZoomNativeGesture SmartZoomNativeGesture RotateNativeGesture SwipeNativeGesture")


_install('ChecksumType', {
    'ChecksumIso3309': 0,
    'ChecksumItuV41': 1,
})
_install('EnterKeyType', {
    'EnterKeyDefault': 0,
    'EnterKeyDone': 2,
    'EnterKeyGo': 3,
    'EnterKeyNext': 6,
    'EnterKeyPrevious': 7,
    'EnterKeyReturn': 1,
    'EnterKeySearch': 5,
    'EnterKeySend': 4,
})
_install('NavigationMode', {
    'NavigationModeCursorAuto': 3,
    'NavigationModeCursorForceVisible': 4,
    'NavigationModeKeypadDirectional': 2,
    'NavigationModeKeypadTabOrder': 1,
    'NavigationModeNone': 0,
})
_install('ScreenOrientation', {
    'InvertedLandscapeOrientation': 8,
    'InvertedPortraitOrientation': 4,
    'LandscapeOrientation': 2,
    'PortraitOrientation': 1,
    'PrimaryOrientation': 0,
}, flags=True)
_install('TileRule', {
    'RepeatTile': 1,
    'RoundTile': 2,
    'StretchTile': 0,
})
_install('WhiteSpaceMode', {
    'WhiteSpaceModeUndefined': -1,
    'WhiteSpaceNoWrap': 2,
    'WhiteSpaceNormal': 0,
    'WhiteSpacePre': 1,
})
_install('WindowFrameSection', {
    'BottomLeftSection': 8,
    'BottomRightSection': 6,
    'BottomSection': 7,
    'LeftSection': 1,
    'NoSection': 0,
    'RightSection': 5,
    'TitleBarArea': 9,
    'TopLeftSection': 2,
    'TopRightSection': 4,
    'TopSection': 3,
})
Qt.ScreenOrientations = Qt.ScreenOrientation
Qt.InputMethodHints = Qt.InputMethodHint


class QKeyCombination(int):
    """A Qt key and its modifiers, with the packed integer used by Qt 5."""

    __slots__ = ()
    _modifier_mask = 0xFE000000

    def __new__(cls, modifiers=Qt.NoModifier, key=Qt.Key_unknown):
        if isinstance(modifiers, Qt.Key):
            key, modifiers = modifiers, Qt.NoModifier
        return super().__new__(cls, int(modifiers) & cls._modifier_mask | int(key))

    @classmethod
    def fromCombined(cls, combined):
        """Create a combination from its packed integer value."""
        return int.__new__(cls, int(combined) & 0xFFFFFFFF)

    def toCombined(self):
        """Return the packed integer value."""
        return int(self)

    def key(self):
        """Return the key with the modifier bits removed."""
        return Qt.Key(int(self) & ~self._modifier_mask)

    def keyboardModifiers(self):
        """Return the modifier flags."""
        return Qt.KeyboardModifier(int(self) & self._modifier_mask)

    def __getnewargs__(self):
        return self.keyboardModifiers(), self.key()


def _key_or(self, other):
    if isinstance(other, (Qt.KeyboardModifier, Qt.Modifier)):
        return QKeyCombination(other, self)
    return IntEnum.__or__(self, other)


def _modifier_or(self, other):
    if isinstance(other, Qt.Key):
        return QKeyCombination(self, other)
    return IntFlag.__or__(self, other)


Qt.Key.__or__ = Qt.Key.__ror__ = _key_or
for _modifier in (Qt.Modifier, Qt.KeyboardModifier):
    _modifier.__or__ = _modifier.__ror__ = _modifier_or
del _modifier
