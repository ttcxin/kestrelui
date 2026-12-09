"""Numeric identifiers for the Qt-style accessibility API."""

from enum import IntEnum, IntFlag


class Role(IntEnum):
    """Accessibility role identifiers."""

    NoRole = 0x00000000
    TitleBar = 0x00000001
    MenuBar = 0x00000002
    ScrollBar = 0x00000003
    Grip = 0x00000004
    Sound = 0x00000005
    Cursor = 0x00000006
    Caret = 0x00000007
    AlertMessage = 0x00000008
    Window = 0x00000009
    Client = 0x0000000A
    PopupMenu = 0x0000000B
    MenuItem = 0x0000000C
    ToolTip = 0x0000000D
    Application = 0x0000000E
    Document = 0x0000000F
    Pane = 0x00000010
    Chart = 0x00000011
    Dialog = 0x00000012
    Border = 0x00000013
    Grouping = 0x00000014
    Separator = 0x00000015
    ToolBar = 0x00000016
    StatusBar = 0x00000017
    Table = 0x00000018
    ColumnHeader = 0x00000019
    RowHeader = 0x0000001A
    Column = 0x0000001B
    Row = 0x0000001C
    Cell = 0x0000001D
    Link = 0x0000001E
    HelpBalloon = 0x0000001F
    Assistant = 0x00000020
    List = 0x00000021
    ListItem = 0x00000022
    Tree = 0x00000023
    TreeItem = 0x00000024
    PageTab = 0x00000025
    PropertyPage = 0x00000026
    Indicator = 0x00000027
    Graphic = 0x00000028
    StaticText = 0x00000029
    EditableText = 0x0000002A
    PushButton = 0x0000002B
    CheckBox = 0x0000002C
    RadioButton = 0x0000002D
    ComboBox = 0x0000002E
    ProgressBar = 0x00000030
    Dial = 0x00000031
    HotkeyField = 0x00000032
    Slider = 0x00000033
    SpinBox = 0x00000034
    Canvas = 0x00000035
    Animation = 0x00000036
    Equation = 0x00000037
    ButtonDropDown = 0x00000038
    ButtonMenu = 0x00000039
    ButtonDropGrid = 0x0000003A
    Whitespace = 0x0000003B
    PageTabList = 0x0000003C
    Clock = 0x0000003D
    Splitter = 0x0000003E
    LayeredPane = 0x00000080
    Terminal = 0x00000081
    Desktop = 0x00000082
    Paragraph = 0x00000083
    WebDocument = 0x00000084
    Section = 0x00000085
    Notification = 0x00000086
    ColorChooser = 0x404
    Footer = 0x40E
    Form = 0x410
    Heading = 0x414
    Note = 0x41B
    ComplementaryContent = 0x42C
    UserRole = 0x0000ffff
    Menu = PopupMenu
    Outline = Tree
    OutlineItem = TreeItem
    Button = PushButton


class Event(IntEnum):
    """Accessibility event identifiers."""

    SoundPlayed = 0x0001
    Alert = 0x0002
    ForegroundChanged = 0x0003
    MenuStart = 0x0004
    MenuEnd = 0x0005
    PopupMenuStart = 0x0006
    PopupMenuEnd = 0x0007
    ContextHelpStart = 0x000C
    ContextHelpEnd = 0x000D
    DragDropStart = 0x000E
    DragDropEnd = 0x000F
    DialogStart = 0x0010
    DialogEnd = 0x0011
    ScrollingStart = 0x0012
    ScrollingEnd = 0x0013
    MenuCommand = 0x0018
    ActionChanged = 0x0101
    ActiveDescendantChanged = 0x0102
    AttributeChanged = 0x0103
    DocumentContentChanged = 0x0104
    DocumentLoadComplete = 0x0105
    DocumentLoadStopped = 0x0106
    DocumentReload = 0x0107
    HyperlinkEndIndexChanged = 0x0108
    HyperlinkNumberOfAnchorsChanged = 0x0109
    HyperlinkSelectedLinkChanged = 0x010A
    HypertextLinkActivated = 0x010B
    HypertextLinkSelected = 0x010C
    HyperlinkStartIndexChanged = 0x010D
    HypertextChanged = 0x010E
    HypertextNLinksChanged = 0x010F
    ObjectAttributeChanged = 0x0110
    PageChanged = 0x0111
    SectionChanged = 0x0112
    TableCaptionChanged = 0x0113
    TableColumnDescriptionChanged = 0x0114
    TableColumnHeaderChanged = 0x0115
    TableRowDescriptionChanged = 0x0117
    TableRowHeaderChanged = 0x0118
    TableSummaryChanged = 0x0119
    TextColumnChanged = 0x011D
    VisibleDataChanged = 0x0122
    ObjectCreated = 0x8000
    ObjectDestroyed = 0x8001
    ObjectShow = 0x8002
    ObjectHide = 0x8003
    ObjectReorder = 0x8004
    Focus = 0x8005
    Selection = 0x8006
    SelectionAdd = 0x8007
    SelectionRemove = 0x8008
    SelectionWithin = 0x8009
    WindowActivate = 0x0015
    WindowDeactivate = 0x0016
    LocationChanged = 0x800B
    NameChanged = 0x800C
    DescriptionChanged = 0x800D
    ParentChanged = 0x800F
    HelpChanged = 0x80A0
    DefaultActionChanged = 0x80B0
    AcceleratorChanged = 0x80C0
    StateChanged = 0x800a
    ValueChanged = 0x800e
    TableModelChanged = 0x116
    TextAttributeChanged = 0x11a
    TextCaretMoved = 0x11b
    TextInserted = 0x11e
    TextRemoved = 0x11f
    TextUpdated = 0x120
    TextSelectionChanged = 0x121
    InvalidEvent = 0


class Text(IntEnum):
    """Accessibility text identifiers."""

    Name = 0x0
    Description = 0x1
    Value = 0x2
    Help = 0x3
    Accelerator = 0x4
    DebugDescription = 0x5
    UserText = 0xffff


class InterfaceType(IntEnum):
    """Kinds of optional accessibility interfaces."""

    TextInterface = 0x0
    EditableTextInterface = 0x1
    ValueInterface = 0x2
    ActionInterface = 0x3
    ImageInterface = 0x4
    TableInterface = 0x5
    TableCellInterface = 0x6


class TextBoundaryType(IntEnum):
    """Units for text navigation."""

    CharBoundary = 0x0
    WordBoundary = 0x1
    SentenceBoundary = 0x2
    ParagraphBoundary = 0x3
    LineBoundary = 0x4
    NoBoundary = 0x5


class RelationFlag(IntFlag):
    """Relationships between accessible objects."""

    Label = 0x00000001
    Labelled = 0x00000002
    Controller = 0x00000004
    Controlled = 0x00000008
    AllRelations = 0xffffffff
