"""Value objects that describe the input to a style operation."""

from copy import copy
from enum import IntEnum, IntFlag

from kestrelui.core import QPoint, QRect, QRectF, QSize, Qt
from kestrelui.gui import QBrush, QColor, QFont, QFontMetrics, QIcon, QPalette

from .base import QStyle


class _OptionType(IntEnum):
    SO_Default = 0
    SO_FocusRect = 1
    SO_Button = 2
    SO_Tab = 3
    SO_MenuItem = 4
    SO_Frame = 5
    SO_ProgressBar = 6
    SO_ToolBox = 7
    SO_Header = 8
    SO_DockWidget = 9
    SO_ViewItem = 10
    SO_TabWidgetFrame = 11
    SO_TabBarBase = 12
    SO_RubberBand = 13
    SO_ToolBar = 14
    SO_GraphicsItem = 15
    SO_Complex = 0xF0000
    SO_Slider = 0xF0001
    SO_SpinBox = 0xF0002
    SO_ToolButton = 0xF0003
    SO_ComboBox = 0xF0004
    SO_TitleBar = 0xF0005
    SO_GroupBox = 0xF0006
    SO_SizeGrip = 0xF0007
    SO_CustomBase = 0xF00
    SO_ComplexCustomBase = 0xF000000


class QStyleOption:
    """Carry a rectangle, palette, direction, font metrics, and state flags."""

    OptionType = _OptionType
    Type = _OptionType.SO_Default
    Version = 1
    _defaults = {}

    def __init__(self, version=None, type=None):
        self.version = self.Version
        self.type = self.Type
        self.state = QStyle.State_None
        self.direction = Qt.LeftToRight
        self.rect = QRect()
        self.palette = QPalette()
        self.fontMetrics = QFontMetrics(QFont())
        self.styleObject = None
        for cls in reversed(self.__class__.__mro__):
            for name, default in cls.__dict__.get("_defaults", {}).items():
                setattr(self, name, default() if isinstance(default, builtins_type) else default)
        if isinstance(version, QStyleOption):
            for name, value in vars(version).items():
                if name in ("version", "type"):
                    continue
                if isinstance(value, (QPoint, QRect, QRectF, QSize, QBrush, QColor, QPalette, QFont, QIcon)):
                    value = value.__class__(value)
                elif name != "styleObject":
                    value = copy(value)
                setattr(self, name, value)
        else:
            if version is not None:
                self.version = int(version)
            if type is not None:
                self.type = int(type)

    def initFrom(self, widget):
        """Initialize shared fields from a widget's current state."""
        widget_type = type(widget)
        self.styleObject = widget
        self.rect = widget_type.rect(widget)
        self.direction = widget_type.layoutDirection(widget)
        self.fontMetrics = widget_type.fontMetrics(widget)
        self.palette = widget_type.palette(widget)
        state = 0
        for flag, is_set in (
            (QStyle.State_Enabled, widget_type.isEnabled(widget)),
            (QStyle.State_HasFocus, widget_type.hasFocus(widget)),
            (QStyle.State_KeyboardFocusChange, widget_type.window(widget)._keyboard_focus_mode),
            (QStyle.State_MouseOver, widget_type.underMouse(widget)),
            (QStyle.State_Active, widget_type.isActiveWindow(widget)),
            (QStyle.State_Window, widget_type.isWindow(widget)),
        ):
            if is_set:
                state |= int(flag)
        self.state = QStyle.StateFlag(state)

    @classmethod
    def _from_widget(cls, widget):
        # initFrom overwrites all common values.
        option = cls.__new__(cls)
        option.version = cls.Version
        option.type = cls.Type
        option.initFrom(widget)
        return option

    init = initFrom


builtins_type = type
for _name, _value in _OptionType.__members__.items():
    setattr(QStyleOption, _name, _value)


class QStyleOptionComplex(QStyleOption):
    """Describe a control with several independently drawn parts."""

    Type = _OptionType.SO_Complex
    _defaults = dict(subControls=QStyle.SC_All, activeSubControls=QStyle.SC_None)


class QStyleOptionButton(QStyleOption):
    """Carry a button's text, icon, and presentation features."""

    class ButtonFeature(IntFlag):
        """Choose optional button behavior and decoration."""

        None_ = 0
        Flat = 1
        HasMenu = 2
        DefaultButton = 4
        AutoDefaultButton = 8
        CommandLinkButton = 16

    ButtonFeatures = ButtonFeature
    None_ = ButtonFeature.None_
    Flat = ButtonFeature.Flat
    HasMenu = ButtonFeature.HasMenu
    DefaultButton = ButtonFeature.DefaultButton
    AutoDefaultButton = ButtonFeature.AutoDefaultButton
    CommandLinkButton = ButtonFeature.CommandLinkButton
    Type = _OptionType.SO_Button
    _defaults = dict(features=None_, text="", icon=QIcon, iconSize=QSize)


class QStyleOptionToolButton(QStyleOptionComplex):
    """Describe a tool button's content and menu features."""

    class ToolButtonFeature(IntFlag):
        """Select the tool button's arrow and menu behavior."""

        None_ = 0
        Arrow = 1
        Menu = 4
        MenuButtonPopup = 4
        PopupDelay = 8
        HasMenu = 16

    ToolButtonFeatures = ToolButtonFeature
    Type = _OptionType.SO_ToolButton
    _defaults = dict(features=ToolButtonFeature.None_, icon=QIcon, iconSize=QSize, text="",
                     arrowType=Qt.NoArrow, toolButtonStyle=Qt.ToolButtonIconOnly,
                     pos=QPoint, font=QFont)


class QStyleOptionComboBox(QStyleOptionComplex):
    """Describe a combo box's current item and editability."""

    Type = _OptionType.SO_ComboBox
    _defaults = dict(editable=False, frame=True, popupRect=QRect, currentText="",
                     currentIcon=QIcon, iconSize=QSize, popupOpen=False)


class QStyleOptionSpinBox(QStyleOptionComplex):
    """Describe the frame and available steps of a spin box."""

    Type = _OptionType.SO_SpinBox
    _defaults = dict(buttonSymbols=0, stepEnabled=0, frame=False)


class QStyleOptionSlider(QStyleOptionComplex):
    """Carry a slider's range, orientation, position, and tick settings."""

    Type = _OptionType.SO_Slider
    _defaults = dict(orientation=Qt.Horizontal, minimum=0, maximum=0, tickPosition=0,
                     tickInterval=0, upsideDown=False, sliderPosition=0, sliderValue=0,
                     singleStep=0, pageStep=0, notchTarget=0.0, dialWrapping=False)


class QStyleOptionProgressBar(QStyleOption):
    """Carry progress range and label presentation values."""

    Type = _OptionType.SO_ProgressBar
    Version = 2
    _defaults = dict(minimum=0, maximum=0, progress=0, text="", textAlignment=Qt.AlignLeft,
                     textVisible=False, orientation=Qt.Horizontal, invertedAppearance=False,
                     bottomToTop=False)


class QStyleOptionFrame(QStyleOption):
    """Describe line widths, shape, and optional frame features."""

    class FrameFeature(IntFlag):
        """Choose additional details for frame drawing."""

        None_ = 0
        Flat = 1
        Rounded = 2

    FrameFeatures = FrameFeature
    None_, Flat, Rounded = FrameFeature(0), FrameFeature.Flat, FrameFeature.Rounded
    Type = _OptionType.SO_Frame
    Version = 3
    _defaults = dict(lineWidth=0, midLineWidth=0, features=None_, frameShape=0)


class QStyleOptionFocusRect(QStyleOption):
    """Carry the background color beneath a focus indicator."""

    Type = _OptionType.SO_FocusRect
    _defaults = dict(backgroundColor=QColor)


class QStyleOptionTab(QStyleOption):
    """Describe the label, contents, and position of a tab."""

    class TabPosition(IntEnum):
        """Locate a tab within the tab bar."""

        Beginning, Middle, End, OnlyOneTab = range(4)

    class SelectedPosition(IntEnum):
        """Indicate which adjacent tab is selected."""

        NotAdjacent, NextIsSelected, PreviousIsSelected = range(3)

    class CornerWidget(IntFlag):
        """Identify occupied corners next to the tab bar."""

        NoCornerWidgets = 0
        LeftCornerWidget = 1
        RightCornerWidget = 2

    class TabFeature(IntFlag):
        """Select additional tab presentation features."""

        None_ = 0
        HasFrame = 1

    CornerWidgets = CornerWidget
    TabFeatures = TabFeature
    Type = _OptionType.SO_Tab
    Version = 3
    _defaults = dict(shape=0, text="", icon=QIcon, iconSize=QSize, row=0,
                     position=TabPosition.Beginning, selectedPosition=SelectedPosition.NotAdjacent,
                     cornerWidgets=CornerWidget.NoCornerWidgets, features=TabFeature.None_,
                     leftButtonSize=QSize, rightButtonSize=QSize, documentMode=False, tabIndex=-1)


class QStyleOptionTabWidgetFrame(QStyleOption):
    """Describe the outer frame of a tab widget."""

    Type = _OptionType.SO_TabWidgetFrame
    Version = 2
    _defaults = dict(lineWidth=0, midLineWidth=0, shape=0, tabBarSize=QSize,
                     rightCornerWidgetSize=QSize, leftCornerWidgetSize=QSize,
                     tabBarRect=QRect, selectedTabRect=QRect)


class QStyleOptionTabBarBase(QStyleOption):
    """Describe the base underneath a tab bar."""

    Type = _OptionType.SO_TabBarBase
    Version = 2
    _defaults = dict(shape=0, tabBarRect=QRect, selectedTabRect=QRect, documentMode=False)


class QStyleOptionGroupBox(QStyleOptionComplex):
    """Describe a group box with a frame, title, and optional check box."""

    Type = _OptionType.SO_GroupBox
    _defaults = dict(features=QStyleOptionFrame.None_, text="", textAlignment=Qt.AlignLeft,
                     textColor=QColor, lineWidth=0, midLineWidth=0)


class QStyleOptionMenuItem(QStyleOption):
    """Describe a menu item, including its check and submenu state."""

    class MenuItemType(IntEnum):
        """Classify menu entries and decoration."""

        Normal, DefaultItem, Separator, SubMenu, Scroller, TearOff, Margin, EmptyArea = range(8)

    class CheckType(IntEnum):
        """Describe whether and how a menu item can be checked."""

        NotCheckable, Exclusive, NonExclusive = range(3)

    Type = _OptionType.SO_MenuItem
    _defaults = dict(menuItemType=MenuItemType.Normal, checkType=CheckType.NotCheckable,
                     checked=False, menuHasCheckableItems=True, menuRect=QRect, text="",
                     icon=QIcon, maxIconWidth=0, tabWidth=0, font=QFont)


class QStyleOptionHeader(QStyleOption):
    """Describe a header section and its label and sort marker."""

    class SectionPosition(IntEnum):
        """Locate a section along the header."""

        Beginning, Middle, End, OnlyOneSection = range(4)

    class SelectedPosition(IntEnum):
        """Describe adjacent selected sections."""

        NotAdjacent, NextIsSelected, PreviousIsSelected, NextAndPreviousAreSelected = range(4)

    class SortIndicator(IntEnum):
        """Select the direction of a section's sort marker."""

        None_, SortUp, SortDown = range(3)

    Type = _OptionType.SO_Header
    _defaults = dict(section=0, text="", textAlignment=Qt.AlignLeft, icon=QIcon,
                     iconAlignment=Qt.AlignLeft, position=SectionPosition.Beginning,
                     selectedPosition=SelectedPosition.NotAdjacent, sortIndicator=SortIndicator.None_,
                     orientation=Qt.Horizontal)


class QStyleOptionViewItem(QStyleOption):
    """Describe a single item in an item view."""

    class ViewItemFeature(IntFlag):
        """Identify present data and item layout features."""

        None_ = 0
        WrapText = 1
        Alternate = 2
        HasCheckIndicator = 4
        HasDisplay = 8
        HasDecoration = 16

    class Position(IntEnum):
        """Place the decoration relative to the item text."""

        Left, Right, Top, Bottom = range(4)

    class ViewItemPosition(IntEnum):
        """Locate the view item within its visual row."""

        Invalid, Beginning, Middle, End, OnlyOne = range(5)

    ViewItemFeatures = ViewItemFeature
    Type = _OptionType.SO_ViewItem
    Version = 4
    _defaults = dict(displayAlignment=Qt.AlignLeft, decorationAlignment=Qt.AlignLeft,
                     textElideMode=Qt.ElideMiddle, decorationPosition=Position.Left,
                     decorationSize=QSize, font=QFont, showDecorationSelected=False,
                     features=ViewItemFeature.None_, locale=None, widget=None, index=None,
                     checkState=Qt.Unchecked, icon=QIcon, text="",
                     viewItemPosition=ViewItemPosition.Invalid, backgroundBrush=QBrush)


class QStyleOptionToolBar(QStyleOption):
    """Describe the placement and presentation of a toolbar."""

    class ToolBarPosition(IntEnum):
        """Locate the toolbar along a row or within the dock area."""

        Beginning, Middle, End, OnlyOne = range(4)

    class ToolBarFeature(IntFlag):
        """Describe optional toolbar controls."""

        None_ = 0
        Movable = 1

    ToolBarFeatures = ToolBarFeature
    Type = _OptionType.SO_ToolBar
    _defaults = dict(positionOfLine=ToolBarPosition.Beginning, positionWithinLine=ToolBarPosition.Beginning,
                     toolBarArea=Qt.TopToolBarArea, features=ToolBarFeature.None_,
                     lineWidth=0, midLineWidth=0)


class QStyleOptionDockWidget(QStyleOption):
    """Describe the title and actions of a dock widget."""

    Type = _OptionType.SO_DockWidget
    Version = 2
    _defaults = dict(title="", closable=False, movable=False, floatable=False, verticalTitleBar=False)


class QStyleOptionTitleBar(QStyleOptionComplex):
    """Describe a window title bar and its state."""

    Type = _OptionType.SO_TitleBar
    _defaults = dict(text="", icon=QIcon, titleBarState=0, titleBarFlags=Qt.Widget)


class QStyleOptionSizeGrip(QStyleOptionComplex):
    """Describe the corner containing a resize grip."""

    Type = _OptionType.SO_SizeGrip
    _defaults = dict(corner=Qt.BottomRightCorner)


class QStyleOptionRubberBand(QStyleOption):
    """Describe a rectangular or linear selection outline."""

    Type = _OptionType.SO_RubberBand
    _defaults = dict(shape=0, opaque=False)


class QStyleOptionGraphicsItem(QStyleOption):
    """Describe a graphics item and the portion exposed to painting."""

    Type = _OptionType.SO_GraphicsItem
    _defaults = dict(exposedRect=QRectF)

    @staticmethod
    def levelOfDetailFromTransform(transform):
        """Return the geometric mean of the two mapped unit-axis lengths."""
        from math import hypot, sqrt

        if transform.isAffine():
            return sqrt(hypot(transform.m11(), transform.m12()) *
                        hypot(transform.m21(), transform.m22()))
        from kestrelui.core import QPointF

        origin = transform.map(QPointF())
        x = transform.map(QPointF(1, 0)) - origin
        y = transform.map(QPointF(0, 1)) - origin
        return sqrt(hypot(x.x(), x.y()) * hypot(y.x(), y.y()))


for _cls, _types in (
    (QStyleOptionToolButton, (QStyleOptionToolButton.ToolButtonFeature,)),
    (QStyleOptionTab, (QStyleOptionTab.TabPosition, QStyleOptionTab.SelectedPosition,
                       QStyleOptionTab.CornerWidget, QStyleOptionTab.TabFeature)),
    (QStyleOptionMenuItem, (QStyleOptionMenuItem.MenuItemType, QStyleOptionMenuItem.CheckType)),
    (QStyleOptionHeader, (QStyleOptionHeader.SectionPosition, QStyleOptionHeader.SelectedPosition,
                          QStyleOptionHeader.SortIndicator)),
    (QStyleOptionViewItem, (QStyleOptionViewItem.Position, QStyleOptionViewItem.ViewItemPosition,
                            QStyleOptionViewItem.ViewItemFeature)),
    (QStyleOptionToolBar, (QStyleOptionToolBar.ToolBarPosition, QStyleOptionToolBar.ToolBarFeature)),
):
    for _type in _types:
        for _name, _value in _type.__members__.items():
            setattr(_cls, _name, _value)


class QStyleOptionToolBox(QStyleOption):
    """Describe an accordion tab's label, icon, and page order."""

    class TabPosition(IntEnum):
        """Location of this tab in the accordion."""

        Beginning, Middle, End, OnlyOneTab = range(4)

    class SelectedPosition(IntEnum):
        """Whether the next or previous tab is selected."""

        NotAdjacent, NextIsSelected, PreviousIsSelected = range(3)

    locals().update(TabPosition.__members__)
    locals().update(SelectedPosition.__members__)
    Type = _OptionType.SO_ToolBox
    Version = 2
    _defaults = dict(text="", icon=QIcon, position=Beginning, selectedPosition=NotAdjacent)


QStyleOptionTabV4 = QStyleOptionTab
