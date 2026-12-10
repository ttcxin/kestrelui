"""A rectangular border or line separator drawn by the widget style."""

from enum import IntEnum

from kestrelui.core._dispatch import _virtual
from kestrelui.core import QEvent, QMargins, QRect, QSize, Qt

from .style import QStyle, QStyleOptionFrame, QStylePainter
from .widget import QWidget


class QFrame(QWidget):
    """Provide a styled border around content or a standalone separator."""

    class Shape(IntEnum):
        """Select the geometry of the frame."""

        NoFrame = 0
        Box = 1
        Panel = 2
        WinPanel = 3
        HLine = 4
        VLine = 5
        StyledPanel = 6

    class Shadow(IntEnum):
        """Select the frame's shadow style."""

        Plain = 0x10
        Raised = 0x20
        Sunken = 0x30

        @classmethod
        def _missing_(cls, value):
            if value == 0:
                shadow = int.__new__(cls, 0)
                shadow._name_ = None
                shadow._value_ = 0
                return shadow
            return None

    class StyleMask(IntEnum):
        """Select the shape or shadow bits of a frame style."""

        Shape_Mask = 0x0F
        Shadow_Mask = 0xF0

    NoFrame, Box, Panel, WinPanel, HLine, VLine, StyledPanel = Shape
    Plain, Raised, Sunken = Shadow
    Shape_Mask, Shadow_Mask = StyleMask

    def __init__(self, parent=None, f=Qt.Widget):
        self._frame_style = int(self.Plain)
        self._line_width = 1
        self._mid_line_width = 0
        self._frame_insets = QMargins()
        super().__init__(parent, f)

    def frameShape(self):
        """Return the shape bits of the frame style."""
        return self.Shape(self._frame_style & self.Shape_Mask)

    def setFrameShape(self, shape):
        """Change the shape while retaining the current shadow."""
        type(self).setFrameStyle(self, (self._frame_style & ~self.Shape_Mask) | self.Shape(shape))

    def frameShadow(self):
        """Return the shadow bits of the frame style."""
        return self.Shadow(self._frame_style & self.Shadow_Mask)

    def setFrameShadow(self, shadow):
        """Change the shadow while retaining the frame shape."""
        type(self).setFrameStyle(self, (self._frame_style & ~self.Shadow_Mask) | self.Shadow(shadow))

    def frameStyle(self):
        """Return the combined shape and shadow bits."""
        return self._frame_style

    def setFrameStyle(self, style):
        """Set the frame shape and shadow together."""
        style = int(style)
        shape = self.Shape(style & self.Shape_Mask)
        self.Shadow(style & self.Shadow_Mask)
        if style != self._frame_style:
            self._frame_style = style
            if shape == self.WinPanel:
                self._line_width = 2
            self._contents_changed()

    def lineWidth(self):
        """Return the configured width of a frame line."""
        return self._line_width

    def setLineWidth(self, width):
        """Set the line width used in frame geometry."""
        width = max(0, int(width))
        if width != self._line_width:
            self._line_width = width
            self._contents_changed()

    def midLineWidth(self):
        """Return the configured width of the optional middle line."""
        return self._mid_line_width

    def setMidLineWidth(self, width):
        """Set the middle line width used by raised and sunken line shapes."""
        width = max(0, int(width))
        if width != self._mid_line_width:
            self._mid_line_width = width
            self._contents_changed()

    _qss_background_mode = "auto"

    def frameWidth(self):
        """Return the space reserved for this frame's border."""
        shape = type(self).frameShape(self)
        if shape == self.NoFrame:
            return 0
        if shape == self.StyledPanel:
            return _virtual(type(self).style(self), "pixelMetric")(QStyle.PM_DefaultFrameWidth, None, self)
        if shape == self.WinPanel:
            return 2
        if shape in (self.Box, self.HLine, self.VLine) and type(self).frameShadow(self) in (self.Raised, self.Sunken):
            return self._line_width * 2 + self._mid_line_width
        return self._line_width

    def frameRect(self):
        """Return the frame rectangle adjusted to the current widget size."""
        margins = self._frame_insets
        return type(self).rect(self).adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())

    def setFrameRect(self, rect):
        """Set the frame rectangle, using the widget rectangle for a null value."""
        rect = QRect(rect)
        bounds = type(self).rect(self)
        margins = QMargins() if rect.isNull() else QMargins(
            rect.left(), rect.top(), bounds.right() - rect.right(), bounds.bottom() - rect.bottom())
        if margins != self._frame_insets:
            self._frame_insets = margins
            type(self).updateGeometry(self)
            self._activate_layout()
            self._send(QEvent.ContentsRectChange)

    def contentsMargins(self):
        """Return user margins plus the space occupied by the frame."""
        base = super().contentsMargins()
        width = (0 if self._qss_context is not None and self._qss_rule().box else type(self).frameWidth(self))
        frame = self._frame_insets
        return QMargins(base.left() + frame.left() + width, base.top() + frame.top() + width,
                        base.right() + frame.right() + width, base.bottom() + frame.bottom() + width)

    def sizeHint(self):
        """Return the natural separator thickness or the widget's layout hint."""
        shape = type(self).frameShape(self)
        if shape == self.HLine:
            return QSize(-1, max(3, type(self).frameWidth(self)))
        if shape == self.VLine:
            return QSize(max(3, type(self).frameWidth(self)), -1)
        return super().sizeHint()

    def initStyleOption(self, option):
        """Initialize the style option from the frame's current properties."""
        if option is None:
            return
        option.initFrom(self)
        option.rect = type(self).frameRect(self)
        option.frameShape = type(self).frameShape(self)
        option.lineWidth = type(self).lineWidth(self)
        option.midLineWidth = type(self).midLineWidth(self)
        if type(self).frameShadow(self) == self.Sunken:
            option.state |= QStyle.State_Sunken
        elif type(self).frameShadow(self) == self.Raised:
            option.state |= QStyle.State_Raised

    def drawFrame(self, painter):
        """Draw the frame using the active style and supplied painter."""
        if type(self).frameShape(self) != self.NoFrame:
            option = QStyleOptionFrame()
            type(self).initStyleOption(self, option)
            _virtual(type(self).style(self), "drawControl")(QStyle.CE_ShapedFrame, option, painter, self)

    def paintEvent(self, event):
        """Draw the frame into the widget's paint device."""
        if type(self).frameShape(self) != self.NoFrame:
            with QStylePainter(self) as painter:
                type(self).drawFrame(self, painter)

    def changeEvent(self, event):
        """Refresh frame metrics when the style changes."""
        if event.type() == QEvent.StyleChange:
            self._contents_changed()
        super().changeEvent(event)
