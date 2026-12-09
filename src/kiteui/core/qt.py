"""Compatibility enums with both scoped and flat member access."""

from enum import IntEnum, IntFlag
import re


_RICH_TEXT = re.compile(
    r"<\s*(?:(?:b|i|u|s|br|p|span|font|a|html|body)(?=[\s/>])[^<>]*>|!doctype\s+html\s*>)",
    re.IGNORECASE,
)


class Qt:
    """Namespace for enums shared across KiteUI layers."""

    @staticmethod
    def mightBeRichText(text):
        """Return whether the text contains markup recognized by KiteUI."""
        return _RICH_TEXT.search(text) is not None or "&lt;" in text


def _install(name, members, *, flags=False):
    """Publish one enum and expose its members on the namespace."""
    base = IntFlag if flags else IntEnum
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
       KeypadModifier=0x20000000, GroupSwitchModifier=0x40000000, KeyboardModifierMask=0xFE000000)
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
       WindowFullscreenButtonHint=0x80000000)
_flags("WindowState", WindowNoState=0, WindowMinimized=1, WindowMaximized=2,
       WindowFullScreen=4, WindowActive=8)
_install("WidgetAttribute", dict(
    WA_Disabled=0, WA_SetPalette=36, WA_SetFont=37, WA_SetCursor=38,
    WA_NoMouseReplay=54, WA_QuitOnClose=76, WA_KeyCompression=33,
    WA_PendingMoveEvent=34, WA_PendingResizeEvent=35, WA_ShowWithoutActivating=98,
    WA_WState_Visible=15, WA_WState_Hidden=16, WA_WState_ExplicitShowHide=77,
    WA_DontShowOnScreen=103, WA_UnderMouse=1, WA_MouseTracking=2, WA_OpaquePaintEvent=4,
    WA_StaticContents=5, WA_LaidOut=7, WA_PaintOnScreen=8, WA_NoSystemBackground=9,
    WA_UpdatesDisabled=10, WA_Mapped=11, WA_InputMethodEnabled=14, WA_NoChildEventsFromChildren=19,
    WA_NoChildEventsForParent=20, WA_DeleteOnClose=55, WA_RightToLeft=56,
    WA_SetLayoutDirection=57, WA_Hover=74,
    WA_TransparentForMouseEvents=51, WA_NoMousePropagation=73, WA_StyledBackground=93,
    WA_AlwaysShowToolTips=84, WA_MacSmallSize=89, WA_MacMiniSize=90,
    WA_MacNormalSize=91, WA_NativeWindow=100, WA_DontCreateNativeAncestors=101,
    WA_TranslucentBackground=120, WA_AcceptTouchEvents=121, WA_AcceptDrops=78,
))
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
       ImhExclusiveInputMask=0xffff0000)
_flags("InputMethodQuery", ImEnabled=1, ImCursorRectangle=2, ImMicroFocus=2, ImFont=4,
       ImCursorPosition=8, ImSurroundingText=16, ImCurrentSelection=32, ImMaximumTextLength=64,
       ImAnchorPosition=128, ImHints=256, ImPreferredLanguage=512, ImAbsolutePosition=1024,
       ImTextBeforeCursor=2048, ImTextAfterCursor=4096, ImEnterKeyType=8192,
       ImAnchorRectangle=16384, ImInputItemClipRectangle=32768,
       ImQueryInput=0xBA, ImPlatformData=0x80000000, ImQueryAll=0xFFFFFFFF)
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
))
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
                          MODIFIER_MASK=0xFE000000, UNICODE_ACCEL=0), flags=True)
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
# In KiteUI the IntFlag enum already combines, so the QFlags names are aliases of it.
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
