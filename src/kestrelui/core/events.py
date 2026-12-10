"""Events delivered to objects and the event loop."""

from enum import IntEnum
from threading import Lock


class QEvent:
    """Carry an event type and its acceptance and origin state."""

    __slots__ = ("_type", "_accepted", "_spontaneous")

    class Type(IntEnum):
        """Built-in event type IDs and bounds for custom event IDs."""

        None_ = 0
        Timer = 1
        MouseButtonPress = 2
        MouseButtonRelease = 3
        MouseButtonDblClick = 4
        MouseMove = 5
        KeyPress = 6
        KeyRelease = 7
        FocusIn = 8
        FocusOut = 9
        Enter = 10
        Leave = 11
        Paint = 12
        Move = 13
        Resize = 14
        Create = 15
        Destroy = 16
        Show = 17
        Hide = 18
        Close = 19
        Quit = 20
        ParentChange = 21
        ThreadChange = 22
        WindowActivate = 24
        WindowDeactivate = 25
        ShowToParent = 26
        HideToParent = 27
        Wheel = 31
        WindowTitleChange = 33
        WindowIconChange = 34
        ApplicationWindowIconChange = 35
        ApplicationFontChange = 36
        ApplicationLayoutDirectionChange = 37
        ApplicationPaletteChange = 38
        PaletteChange = 39
        Clipboard = 40
        MetaCall = 43
        SockAct = 50
        ShortcutOverride = 51
        DeferredDelete = 52
        DragEnter = 60
        DragMove = 61
        DragLeave = 62
        Drop = 63
        ChildAdded = 68
        ChildPolished = 69
        ChildRemoved = 71
        PolishRequest = 74
        Polish = 75
        LayoutRequest = 76
        UpdateRequest = 77
        UpdateLater = 78
        ContextMenu = 82
        InputMethod = 83
        TabletMove = 87
        LocaleChange = 88
        LanguageChange = 89
        LayoutDirectionChange = 90
        Style = 91
        TabletPress = 92
        TabletRelease = 93
        OkRequest = 94
        IconDrag = 96
        FontChange = 97
        EnabledChange = 98
        ActivationChange = 99
        StyleChange = 100
        IconTextChange = 101
        ModifiedChange = 102
        WindowBlocked = 103
        WindowUnblocked = 104
        WindowStateChange = 105
        MouseTrackingChange = 109
        ToolTip = 110
        WhatsThis = 111
        StatusTip = 112
        ActionChanged = 113
        ActionAdded = 114
        ActionRemoved = 115
        FileOpen = 116
        Shortcut = 117
        WhatsThisClicked = 118
        ToolBarChange = 120
        ApplicationActivate = 121
        ApplicationActivated = 121
        ApplicationDeactivate = 122
        ApplicationDeactivated = 122
        ZOrderChange = 126
        HoverEnter = 127
        HoverLeave = 128
        HoverMove = 129
        ParentAboutToChange = 131
        AcceptDropsChange = 152
        GraphicsSceneMouseMove = 155
        GraphicsSceneMousePress = 156
        GraphicsSceneMouseRelease = 157
        GraphicsSceneMouseDoubleClick = 158
        GraphicsSceneContextMenu = 159
        GraphicsSceneHoverEnter = 160
        GraphicsSceneHoverMove = 161
        GraphicsSceneHoverLeave = 162
        GraphicsSceneHelp = 163
        GraphicsSceneDragEnter = 164
        GraphicsSceneDragMove = 165
        GraphicsSceneDragLeave = 166
        GraphicsSceneDrop = 167
        GraphicsSceneWheel = 168
        KeyboardLayoutChange = 169
        TabletEnterProximity = 171
        TabletLeaveProximity = 172
        DynamicPropertyChange = 170
        NonClientAreaMouseMove = 173
        NonClientAreaMouseButtonPress = 174
        NonClientAreaMouseButtonRelease = 175
        NonClientAreaMouseButtonDblClick = 176
        ContentsRectChange = 178
        GraphicsSceneResize = 181
        GraphicsSceneMove = 182
        CursorChange = 183
        ToolTipChange = 184
        GrabMouse = 186
        UngrabMouse = 187
        GrabKeyboard = 188
        UngrabKeyboard = 189
        StateMachineSignal = 192
        StateMachineWrapped = 193
        TouchBegin = 194
        TouchUpdate = 195
        TouchEnd = 196
        NativeGesture = 197
        Gesture = 198
        GestureOverride = 202
        WinIdChange = 203
        ScrollPrepare = 204
        Scroll = 205
        Expose = 206
        InputMethodQuery = 207
        TouchCancel = 209
        ApplicationStateChange = 214
        ScreenChangeInternal = 216
        DevicePixelRatioChange = 222
        PlatformSurface = 217
        User = 1000
        MaxUser = 65535

        @classmethod
        def _missing_(cls, value):
            if isinstance(value, int) and cls.User <= value <= cls.MaxUser:
                member = int.__new__(cls, value)
                member._name_ = None
                member._value_ = value
                return member
            return None
        CloseSoftwareInputPanel = 200
        EnterEditFocus = 150
        EnterWhatsThisMode = 124
        FocusAboutToChange = 23
        LeaveEditFocus = 151
        LeaveWhatsThisMode = 125
        MacSizeChange = 177
        OrientationChange = 208
        PlatformPanel = 212
        QueryWhatsThis = 123
        ReadOnlyChange = 106
        RequestSoftwareInputPanel = 199
        TabletTrackingChange = 219
        WinEventAct = 132

    _registered = set()
    _registration_lock = Lock()
    _next_type = Type.MaxUser

    def __init__(self, type):
        self._type = self.Type(type)
        self._accepted = True
        self._spontaneous = False

    def type(self):
        """Return the event type."""
        return self._type

    def accept(self):
        """Mark this event accepted."""
        self._accepted = True

    def ignore(self):
        """Mark this event ignored."""
        self._accepted = False

    def setAccepted(self, accepted):
        """Set whether this event has been accepted."""
        self._accepted = bool(accepted)

    def isAccepted(self):
        """Return whether this event has been accepted."""
        return self._accepted

    def spontaneous(self):
        """Return whether the event originated outside the application."""
        return self._spontaneous

    @staticmethod
    def registerEventType(hint=-1):
        """Reserve a custom event type, using the hint if it is available."""
        with QEvent._registration_lock:
            if QEvent.User <= hint <= QEvent.MaxUser and hint not in QEvent._registered:
                value = hint
            else:
                while QEvent._next_type in QEvent._registered:
                    QEvent._next_type -= 1
                if QEvent._next_type < QEvent.User:
                    return -1
                value = int(QEvent._next_type)
                QEvent._next_type -= 1
            QEvent._registered.add(value)
            return value


for _name, _type in QEvent.Type.__members__.items():
    setattr(QEvent, _name, _type)


class QTimerEvent(QEvent):
    """Event carrying the ID of a timer that has fired."""

    __slots__ = ("_timer_id",)

    def __init__(self, timerId):
        super().__init__(QEvent.Timer)
        self._timer_id = int(timerId)

    def timerId(self):
        """Return the ID of the timer that fired."""
        return self._timer_id


class QChildEvent(QEvent):
    """Report the addition, polishing, or removal of a child object."""

    __slots__ = ("_child",)

    def __init__(self, type, child):
        super().__init__(type)
        self._child = child

    def child(self):
        """Return the child concerned by this event."""
        return self._child

    def added(self):
        """Return whether the child was added."""
        return self._type == QEvent.ChildAdded

    def polished(self):
        """Return whether the child was polished."""
        return self._type == QEvent.ChildPolished

    def removed(self):
        """Return whether the child was removed."""
        return self._type == QEvent.ChildRemoved


class QDynamicPropertyChangeEvent(QEvent):
    """Report a change to a named dynamic property."""

    __slots__ = ("_property_name",)

    def __init__(self, name):
        super().__init__(QEvent.DynamicPropertyChange)
        self._property_name = name.encode() if isinstance(name, str) else bytes(name)

    def propertyName(self):
        """Return the UTF-8 property name as bytes."""
        return self._property_name


class _DeferredDeleteEvent(QEvent):
    __slots__ = ("depth",)

    def __init__(self, depth):
        super().__init__(QEvent.DeferredDelete)
        self.depth = depth


class _MetaCallEvent(QEvent):
    __slots__ = ("connection", "args", "sender", "done")

    def __init__(self, connection, args, sender, done):
        super().__init__(QEvent.MetaCall)
        self.connection = connection
        self.args = args
        self.sender = sender
        self.done = done

    def invoke(self, receiver=None):
        if receiver is not None and receiver._deleted:
            return
        self.connection._invoke(self.args, self.sender(), receiver)

    def complete(self):
        if self.done is not None:
            self.done.set()
