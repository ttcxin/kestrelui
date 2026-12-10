"""Widget sizing preferences and policy flags."""

from enum import IntEnum, IntFlag

from kestrelui.core import Qt


class QSizePolicy:
    """Describe how a layout may resize a widget along each axis."""

    class PolicyFlag(IntFlag):
        """Independent sizing capabilities used to construct policies."""

        GrowFlag = 1
        ExpandFlag = 2
        ShrinkFlag = 4
        IgnoreFlag = 8

    class Policy(IntEnum):
        """Standard combinations of grow, expand, shrink, and ignore flags."""

        Fixed = 0
        Minimum = 1
        Maximum = 4
        Preferred = 5
        MinimumExpanding = 3
        Expanding = 7
        Ignored = 13

    class ControlType(IntFlag):
        """Control categories available to style-driven layout metrics."""

        DefaultType = 0x0001
        ButtonBox = 0x0002
        CheckBox = 0x0004
        ComboBox = 0x0008
        Frame = 0x0010
        GroupBox = 0x0020
        Label = 0x0040
        Line = 0x0080
        LineEdit = 0x0100
        PushButton = 0x0200
        RadioButton = 0x0400
        Slider = 0x0800
        SpinBox = 0x1000
        TabWidget = 0x2000
        ToolButton = 0x4000

    ControlTypes = ControlType

    __slots__ = ("_horizontal", "_vertical", "_control", "_h_stretch", "_v_stretch",
                 "_hfw", "_wfh", "_retain")

    def __init__(self, horizontal=Policy.Preferred, vertical=Policy.Preferred,
                 type=ControlType.DefaultType):
        if isinstance(horizontal, QSizePolicy):
            for attr in self.__slots__:
                setattr(self, attr, getattr(horizontal, attr))
            return
        self.setHorizontalPolicy(horizontal)
        self.setVerticalPolicy(vertical)
        self.setControlType(type)
        self._h_stretch = self._v_stretch = 0
        self._hfw = self._wfh = self._retain = False

    def horizontalPolicy(self):
        """Return the horizontal sizing policy."""
        return self._horizontal

    def setHorizontalPolicy(self, policy):
        """Set the horizontal sizing policy."""
        self._horizontal = self.Policy(policy)

    def verticalPolicy(self):
        """Return the vertical sizing policy."""
        return self._vertical

    def setVerticalPolicy(self, policy):
        """Set the vertical sizing policy."""
        self._vertical = self.Policy(policy)

    def horizontalStretch(self):
        """Return the relative horizontal stretch factor."""
        return self._h_stretch

    def setHorizontalStretch(self, stretch):
        """Set the horizontal stretch factor within the range 0–255."""
        self._h_stretch = max(0, min(255, stretch))

    def verticalStretch(self):
        """Return the relative vertical stretch factor."""
        return self._v_stretch

    def setVerticalStretch(self, stretch):
        """Set the vertical stretch factor within the range 0–255."""
        self._v_stretch = max(0, min(255, stretch))

    def hasHeightForWidth(self):
        """Return whether height depends on the available width."""
        return self._hfw

    def setHeightForWidth(self, enabled):
        """Record whether height depends on the available width."""
        self._hfw = bool(enabled)

    def hasWidthForHeight(self):
        """Return whether width depends on the available height."""
        return self._wfh

    def setWidthForHeight(self, enabled):
        """Record whether width depends on the available height."""
        self._wfh = bool(enabled)

    def retainSizeWhenHidden(self):
        """Return whether an explicitly hidden widget still occupies space."""
        return self._retain

    def setRetainSizeWhenHidden(self, enabled):
        """Set whether an explicitly hidden widget still occupies space."""
        self._retain = bool(enabled)

    def controlType(self):
        """Return the control category."""
        return self._control

    def setControlType(self, control_type):
        """Set the control category."""
        self._control = self.ControlType(control_type)

    def expandingDirections(self):
        """Return the orientations carrying the Expand flag."""
        directions = Qt.Orientation(0)
        if self._horizontal & self.ExpandFlag:
            directions |= Qt.Horizontal
        if self._vertical & self.ExpandFlag:
            directions |= Qt.Vertical
        return directions

    def transpose(self):
        """Exchange the policies, stretches, and size dependencies by axis."""
        self._horizontal, self._vertical = self._vertical, self._horizontal
        self._h_stretch, self._v_stretch = self._v_stretch, self._h_stretch
        self._hfw, self._wfh = self._wfh, self._hfw

    def transposed(self):
        """Return a copy with the sizing axes exchanged."""
        result = QSizePolicy(self)
        result.transpose()
        return result

    def __eq__(self, other):
        if not isinstance(other, QSizePolicy):
            return NotImplemented
        return all(getattr(self, attr) == getattr(other, attr) for attr in self.__slots__)


for _enum in (QSizePolicy.PolicyFlag, QSizePolicy.Policy, QSizePolicy.ControlType):
    for _name, _member in _enum.__members__.items():
        setattr(QSizePolicy, _name, _member)
